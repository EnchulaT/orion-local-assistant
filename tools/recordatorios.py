"""Recordatorios por voz: crear, listar y tachar; y el vigilante que los dice cuando toca.

    «recuérdame que mañana a las 3 tengo cita con el médico»
    «recuérdame sacar la ropa en 20 minutos» · «agrega pagar el internet a mis pendientes»
    «la próxima vez que abra Spotify recuérdame…» · «cuando vuelva recuérdame…»
    «¿qué tengo hoy?» · «¿qué tengo pendiente?» · «borra el recordatorio del médico»
    «quita los recordatorios» (lista numerada → «el 1 y el 3» → «¿Quito…?») · «quita el de X y el de Y»

Un aviso solo se dice si estás frente al computador (core/presencia.py): si no, espera a que
vuelvas («Hace 2 horas te tocaba…»). La primera vez que apareces cada día, BMO te dice qué tienes
(resumen del día). Se guardan en recordatorios.db (fuera de git: es tu agenda).
"""
import datetime as dt
import re
import subprocess
import threading

from core import fallos
from core.presencia import Presencia
from core.agenda_sqlite import abrir_almacen
from core.avisos_entrega import Aviso
from core.recordatorios import (Recordatorio, intervalo_de_periodo, nueva_fecha, siguiente_ocurrencia, plazo_de_posponer, a_segunda_persona, con_sus_palabras, consulta_de_periodo, cuando_de,
                                describir_cuando, describir_hora, describir_retraso, es_reconocimiento,
                                interpretar, periodo_de_consulta, periodo_de_seguimiento, pide_recordatorio,
                                plegar, sintetizar_texto)
from tools.registry import register_tool

_estado = {"almacen": None, "ultimos": []}   # ultimos: ids del último aviso dicho (el «eso» de «pospón eso»)
MAX_EN_LISTA = 5
REINTENTO_S = 600      # sin recibo de la voz en este tiempo, se vuelve a intentar


def notificar(texto, clave):
    """Notificación de escritorio. La misma clave reemplaza la anterior en vez de apilarse."""
    try:
        subprocess.run(["notify-send", "-a", "Orión", "-u", "critical", "-h",
                        f"string:x-canonical-private-synchronous:orion-{clave}", "Recordatorio", texto],
                       check=True, timeout=5)
        return True
    except (OSError, subprocess.SubprocessError) as e:
        print(f"[RECORDATORIOS] No pude mostrar el aviso: {e}", flush=True)
        return False


def _almacen(context=None):
    if _estado["almacen"] is None:
        cfg = getattr(context, "config", None) or {}
        _estado["almacen"] = abrir_almacen(cfg.get("recordatorios_archivo", "recordatorios.db"))
    return _estado["almacen"]


def _schema(nombre, descripcion):
    return {"type": "function", "function": {
        "name": nombre, "description": descripcion,
        "parameters": {"type": "object", "properties": {"texto": {
            "type": "string", "description": "What the user said, word for word (in Spanish)."}},
            "required": ["texto"]}}}


def _sin_punto(texto):
    return texto.rstrip(" .")


# --- Tools -------------------------------------------------------------------------------------
# «agrega X a mis pendientes», «anota…»: ya es un pendiente sin fecha, no se pregunta el cuándo.
_ES_PENDIENTE = re.compile(r"\b(?:pendientes?|anota(?:me)?|apunta(?:me)?|lista)\b")
# Respuestas a «¿y eso para cuándo?» que significan «sin fecha»: se guarda como pendiente.
_SIN_FECHA = re.compile(r"\b(?:no\s+s[eé]|cuando\s+(?:sea|puedas|quieras)|sin\s+(?:fecha|hora)|nada\s+mas"
                        r"|no\s+importa|da\s+igual|para\s+cuando\s+sea|en\s+algun\s+momento|pendiente)\b")
_CANCELAR = re.compile(r"^\W*(?:nada|olv[ií]dalo|d[eé]jalo|no(?:\s+importa)?|cancela|ninguno)\W*$", re.IGNORECASE)


def _llamar_llm(context, num_predict=60, temperatura=0.1):
    """`llamar(prompt) -> str` con el modelo de texto (imports aquí para no cargar ollama al importar el tool).
    Va detrás del system prompt del agente, si lo hay: comparte el prefijo que llama-server tiene en caché."""
    from llm.client import ollama_chat_safe
    from llm.opciones import OLLAMA_OPTIONS_ROUTE
    cfg = getattr(context, "config", None) or {}
    memoria = getattr(context, "permanent_memory", None) or []
    sistema = [memoria[0]] if memoria and memoria[0].get("role") == "system" else []

    def llamar(prompt):
        r = ollama_chat_safe(model=cfg.get("text_model"), messages=[*sistema, {"role": "user", "content": prompt}],
                             stream=False, options={**OLLAMA_OPTIONS_ROUTE, "temperature": temperatura,
                                                    "num_predict": num_predict})
        m = r["message"] if isinstance(r, dict) else r.message
        return (m["content"] if isinstance(m, dict) else m.content) or ""
    return llamar


def reformulador(context):
    """`decir(texto) -> texto` con las palabras del LLM (recordatorios_con_sus_palabras), o el mismo
    texto si está apagado o la respuesta no sirve (core/recordatorios.con_sus_palabras)."""
    cfg = getattr(context, "config", None) or {}
    if not cfg.get("recordatorios_con_sus_palabras"):
        return lambda texto: texto
    llamar = _llamar_llm(context, num_predict=90, temperatura=0.4)

    def decir(texto):
        try:
            return con_sus_palabras(texto, llamar) or texto
        except Exception as e:
            print(f"[RECORDATORIOS] No pude reformular ({e}); lo digo literal.", flush=True)
            return texto
    return decir


def _sintetizar_en_fondo(ident, texto, almacen, llamar, en_hilo=True):
    """Reescribe el recordatorio guardado como nota corta. Si falla, queda el texto de las regex."""
    def trabajo():
        try:
            nuevo = sintetizar_texto(texto, llamar)
            if nuevo and nuevo != texto:
                almacen.marcar(ident, texto=nuevo, original=texto)
        except Exception as e:
            print(f"[RECORDATORIOS] No pude sintetizar: {e}")
    if en_hilo:
        threading.Thread(target=trabajo, daemon=True, name="sintetizar-recordatorio").start()
    else:
        trabajo()


def handle_crear(args=None, context=None, ahora=None):
    args = args or {}
    texto = args.get("texto") or ""
    ahora = ahora or dt.datetime.now()
    if texto.strip() and not pide_recordatorio(texto):
        return "SAY::No anoté nada."
    r = interpretar(texto, ahora)
    if not r.texto:
        # «Recuérdame que el viernes a las 2» y nada más: se pregunta el qué, y la respuesta se oye
        # sin wake word (context.preguntar).
        preguntar = getattr(context, "preguntar", None)
        if not preguntar:
            return "SAY::No entendí qué quieres que te recuerde."
        cuando = f" {describir_cuando(r.cuando, ahora)}" if r.cuando else ""

        def responder(respuesta):
            if _CANCELAR.search(respuesta or ""):
                return "Listo, no anoto nada."
            return handle_crear({"texto": f"{texto} que {respuesta}", "_respuesta": True}, context, ahora)[len("SAY::"):]
        preguntar(responder)
        return f"SAY::¿Qué te recuerdo{cuando}?"
    cfg = getattr(context, "config", None) or {}
    preguntar = getattr(context, "preguntar", None)
    sin_cuando = not (r.cuando or r.app or r.al_volver or r.al_hablar)
    if (sin_cuando and preguntar and cfg.get("recordatorios_preguntar_cuando") and not args.get("_ya_pregunte")
            and not _ES_PENDIENTE.search(plegar(texto))):
        # «Recuérdame comprar leche» sin cuándo: antes de guardarlo como pendiente, se pregunta.
        def responder_cuando(respuesta):
            plano = plegar(respuesta or "")
            if _CANCELAR.search(respuesta or "") and not _SIN_FECHA.search(plano):
                return "Listo, no anoto nada."
            nuevo = texto if _SIN_FECHA.search(plano) else f"{texto} {respuesta}"
            return handle_crear({"texto": nuevo, "_ya_pregunte": True, "_respuesta": True}, context, ahora)[len("SAY::"):]
        preguntar(responder_cuando)
        return "SAY::¿Y eso para cuándo?"
    if args.get("_respuesta") and hasattr(context, "permisos") and not context.permisos.verificar():
        if not context.confirmar_en_pantalla("crear_recordatorio", {"frase": texto}):
            return "SAY::No anoté nada."
    guardado = _almacen(context).agregar(r, ahora, literal=texto)
    cola = getattr(context, "trabajos", None)
    if cfg.get("recordatorios_sintetizar") and cola and len(guardado.texto.split()) >= 4:
        try:
            cola.agregar("recordatorio", texto, {"id": guardado.id, "nota": guardado.texto},
                         clave="nota:" + guardado.id)
        except Exception as exc:
            print(f"[AGENDA] Guardado sin resumir ({type(exc).__name__}).", flush=True)
    que = _sin_punto(a_segunda_persona(guardado.texto))
    if r.cuando:
        return f"SAY::Listo, te recuerdo {describir_cuando(r.cuando, ahora)}: {que}."
    if r.app:
        return f"SAY::Listo, la próxima vez que abras {r.app} te recuerdo: {que}."
    if r.al_volver:
        return f"SAY::Listo, cuando vuelvas te recuerdo: {que}."
    if r.al_hablar:
        return f"SAY::Listo, la próxima vez que hablemos te recuerdo: {que}."
    return f"SAY::Anotado en tus pendientes: {que}."


def _frase_item(r, ahora, dia=None):
    """Un recordatorio dentro de una lista: «cita con el médico, a las 3 de la tarde». Sin el «tienes»
    del principio (la lista ya dice «Hoy tienes:») ni el día si es el de la lista."""
    que = re.sub(r"^tienes\s+(?:que\s+)?", "", _sin_punto(a_segunda_persona(r.texto)))
    c = cuando_de(r)
    if c and c.date() == (dia or ahora.date()):
        return f"{que}, {describir_hora(c.hour, c.minute)}"
    if c:
        return f"{que}, {describir_cuando(c, ahora)}"
    return que


def _lista_hablada(items, ahora, dia=None):
    frases = [_frase_item(r, ahora, dia) for r in items[:MAX_EN_LISTA]]
    extra = len(items) - len(frases)
    texto = "; ".join(frases)
    return texto + (f"; y {extra} más" if extra > 0 else "")


def _ordenar(items):
    return sorted(items, key=lambda r: (r.cuando is None, r.cuando or ""))


def handle_listar(args=None, context=None, ahora=None):
    """La lista de recordatorios. Con recordatorios_con_sus_palabras sale como REFORMULAR:: y el agente
    la dice con las palabras del LLM, en streaming (empieza a hablar en menos de un segundo)."""
    dicho = _listar(args, context, ahora)
    cfg = getattr(context, "config", None) or {}
    if cfg.get("recordatorios_con_sus_palabras") and dicho.startswith("SAY::"):
        return "REFORMULAR::" + dicho[len("SAY::"):]
    return dicho


_ATRASADOS = re.compile(r"\b(?:falta|queda|atrasad\w*|vencid\w*|se\s+me\s+(?:paso|olvido))\b")


def _atrasados(activos, ahora):
    """Lo anterior a este minuto (atrasado) aparte de lo que vence justo ahora; lo hecho no cuenta."""
    minuto = ahora.replace(second=0, microsecond=0)
    atrasados = _ordenar([r for r in activos if cuando_de(r) and cuando_de(r) < minuto])
    justo = [r for r in activos if cuando_de(r) and minuto <= cuando_de(r) < minuto + dt.timedelta(minutes=1)]
    partes = []
    if atrasados:
        partes.append(f"Tienes atrasado: {_lista_hablada(atrasados, ahora)}.")
    if justo:
        partes.append(f"Y justo ahora vence: {_lista_hablada(_ordenar(justo), ahora)}.")
    return "SAY::" + (" ".join(partes) or "No tienes nada atrasado.")


def _listar(args=None, context=None, ahora=None):
    texto = plegar((args or {}).get("texto") or "")
    ahora = ahora or dt.datetime.now()
    if context is not None:
        try:
            context.contexto_agenda = {"tema": "agenda", "periodo": periodo_de_consulta(texto)}
        except Exception:
            pass
    activos = _almacen(context).activos()
    if _ATRASADOS.search(texto):
        return _atrasados(activos, ahora)
    if "manana" in texto and "pasado" not in texto:
        dia, nombre = ahora.date() + dt.timedelta(days=1), "Mañana"
    elif "hoy" in texto:
        dia, nombre = ahora.date(), "Hoy"
    else:
        dia, nombre = None, None
    if "semana" in texto:
        inicio, fin = intervalo_de_periodo(texto, ahora)
        nombre_semana = "la próxima semana" if "proxima" in texto or "que viene" in texto else "esta semana"
        con_fecha = [r for r in activos if cuando_de(r) and inicio <= cuando_de(r) < fin]
        if not con_fecha:
            return f"SAY::No tienes nada agendado {nombre_semana}."
        return f"SAY::{nombre_semana.capitalize()} tienes: {_lista_hablada(_ordenar(con_fecha), ahora)}."
    if dia:
        del_dia = [r for r in activos if cuando_de(r) and cuando_de(r).date() == dia]
        pendientes = [r for r in activos if not r.cuando and not r.app and not r.al_volver and not r.al_hablar]
        atrasados = ([r for r in activos if cuando_de(r) and cuando_de(r).date() < ahora.date()]
                      if nombre == "Hoy" else [])
        partes = []
        if atrasados:
            partes.append(f"Tienes atrasado: {_lista_hablada(_ordenar(atrasados), ahora)}.")
        if del_dia:
            partes.append(f"{nombre} tienes: {_lista_hablada(_ordenar(del_dia), ahora, dia)}.")
        if pendientes and nombre == "Hoy":
            partes.append(f"Y de pendientes: {_lista_hablada(pendientes, ahora)}.")
        return "SAY::" + (" ".join(partes) or f"{nombre} no tienes nada agendado.")
    if not activos:
        return "SAY::No tienes nada pendiente. ¡Qué organizado!"
    return f"SAY::Tienes: {_lista_hablada(_ordenar(activos), ahora)}."


def handle_completar(args=None, context=None):
    texto = (args or {}).get("texto") or ""
    almacen = _almacen(context)
    r = almacen.buscar(texto)
    if r is None:
        return "SAY::No encontré ese recordatorio."
    if not _autorizar_quitar(context, [r]):
        return "SAY::Conservé el recordatorio."
    almacen.marcar(r.id, motivo="completado", hecho=True)
    return f"SAY::Listo, taché: {_sin_punto(a_segunda_persona(r.texto))}."


def handle_posponer(args=None, context=None, ahora=None):
    """«avísame otra vez en diez minutos»: mueve el último recordatorio avisado. Con varios
    candidatos pregunta cuál y no toca ninguno."""
    ahora = ahora or dt.datetime.now()
    almacen = _almacen(context)
    activos = {r.id: r for r in almacen.activos()}
    candidatos = [activos[i] for i in _estado["ultimos"] if i in activos and not activos[i].hecho]
    if not candidatos:
        return "SAY::No tengo un aviso reciente que posponer."
    if len(candidatos) > 1:
        return f"SAY::¿Cuál pospongo? {_y([_nombre(r) for r in candidatos])}."
    r = candidatos[0]
    nuevo = plazo_de_posponer((args or {}).get("texto") or "", ahora)
    almacen.marcar(r.id, motivo="pospuesto", cuando=nuevo.isoformat(timespec="minutes"), avisado=False)
    _estado["ultimos"] = []
    return f"SAY::Listo, te aviso de nuevo {describir_cuando(nuevo, ahora)}."


def handle_reprogramar(args=None, context=None, ahora=None):
    """«pásalo para el viernes»: cambia fecha y/u hora de lo recién avisado (o del que se nombre) y
    conserva lo que no se pidió. Con varios destinos pregunta cuál y no toca nada."""
    ahora = ahora or dt.datetime.now()
    texto = (args or {}).get("texto") or ""
    almacen = _almacen(context)
    activos = {r.id: r for r in almacen.activos()}
    nombrado = almacen.buscar(texto)
    candidatos = [nombrado] if nombrado else [activos[i] for i in _estado["ultimos"] if i in activos]
    if not candidatos:
        return "SAY::No sé cuál recordatorio cambiar."
    if len(candidatos) > 1:
        return f"SAY::¿Cuál cambio? {_y([_nombre(r) for r in candidatos])}."
    r = candidatos[0]
    nuevo = nueva_fecha(texto, ahora, cuando_de(r))
    if nuevo is None:
        return "SAY::¿Para cuándo lo paso?"
    almacen.marcar(r.id, motivo="reprogramado", cuando=nuevo.isoformat(timespec="minutes"), avisado=False)
    _estado["ultimos"] = []
    return f"SAY::Listo, lo pasé {describir_cuando(nuevo, ahora)}."


def handle_completar_contexto(args=None, context=None):
    """«ya lo hice»: tacha lo último avisado. Con varios candidatos pide aclarar (o se nombra uno) y no toca nada."""
    texto = (args or {}).get("texto") or ""
    almacen = _almacen(context)
    activos = {r.id: r for r in almacen.activos()}
    candidatos = [activos[i] for i in _estado["ultimos"] if i in activos]
    if len(candidatos) > 1:                       # «ya hice lo de pagar el agua» elige entre ellos
        clave = {r.id for r in candidatos}
        nombrado = almacen.buscar(texto)
        if nombrado and nombrado.id in clave:
            candidatos = [nombrado]
    if not candidatos:
        return "SAY::No sé cuál recordatorio ya hiciste."
    if len(candidatos) > 1:
        return f"SAY::¿Cuál ya hiciste? {_y([_nombre(r) for r in candidatos])}."
    r = candidatos[0]
    almacen.marcar(r.id, motivo="completado", hecho=True)
    _estado["ultimos"] = [i for i in _estado["ultimos"] if i != r.id]
    return f"SAY::Listo, taché: {_nombre(r)}."


# --- Quitar varios: por número (lista numerada → números → «¿seguro?») o por nombre ----------------
_NUMEROS_DICHOS = {"uno": 1, "una": 1, "primero": 1, "primer": 1, "primera": 1, "dos": 2, "segundo": 2,
                   "segunda": 2, "tres": 3, "tercero": 3, "tercer": 3, "tercera": 3, "cuatro": 4, "cuarto": 4,
                   "cuarta": 4, "cinco": 5, "quinto": 5, "quinta": 5, "seis": 6, "sexto": 6, "sexta": 6,
                   "siete": 7, "septimo": 7, "septima": 7, "ocho": 8, "octavo": 8, "octava": 8, "nueve": 9,
                   "noveno": 9, "novena": 9, "diez": 10, "decimo": 10, "decima": 10}
_TODOS = re.compile(r"\b(?:todos|todas|todo)\b")
# «quita el recordatorio de X y de Y»: se parte por «, » o «y de / y el de / y lo de»; un «y» solo no
# parte («pagar el agua y la luz» es uno).
_PARTIR_NOMBRES = re.compile(r"\s*(?:,|\by\s+(?:tambi[eé]n\s+)?(?:el\s+|la\s+|lo\s+|los\s+)?(?:de|del)\b)\s*")
_RELLENO_QUITAR = re.compile(
    r"^.*?\b(?:reco?r[dt]atorios?|pendientes?)\b|^.*?\b(?:quita|quitar|quitame|borra|borrar|borrame|elimina|eliminar|cancela|cancelar)"
    r"\b|\bpor\s+favor\b|\bporfa\b|\bgracias\b")
_MAX_EN_LISTA_NUMERADA = 9


def numeros_dichos(texto):
    """Los números de una respuesta como «el uno y el tres», «2, 4», «el primero» (sin repetir, en orden)."""
    vistos = []
    for palabra in re.findall(r"\d+|[a-z]+", plegar(texto or "")):
        n = int(palabra) if palabra.isdigit() else _NUMEROS_DICHOS.get(palabra)
        if n and n not in vistos:
            vistos.append(n)
    return vistos


def _para_quitar(context):
    return _ordenar(_almacen(context).activos())


def _nombre(r):
    return _sin_punto(a_segunda_persona(r.texto))


def _y(frases):
    return frases[0] if len(frases) == 1 else ", ".join(frases[:-1]) + " y " + frases[-1]


def _ventana(context, dicho):
    """Ventana para contestar: la normal más lo que tarda en decirse la pregunta (~14 caracteres/s)."""
    base = float(((getattr(context, "config", None) or {}).get("pregunta_ventana_s")) or 20)
    return base + len(dicho) / 14


def _preguntar(context, responder, dicho):
    try:
        context.preguntar(responder, ventana_s=_ventana(context, dicho))
    except TypeError:               # un context de prueba con preguntar(responder) a secas
        context.preguntar(responder)


def _autorizar_quitar(context, elegidos):
    confirmar = getattr(context, "confirmar_en_pantalla", None)
    return bool(confirmar and confirmar("quitar_recordatorios", {"notas": [
        {"id": r.id, "texto": r.texto, "cuando": r.cuando} for r in elegidos]}))


def _confirmar_y_quitar(context, elegidos):
    """Pregunta «¿Quito …?» y, con un sí, los quita. Devuelve lo que se dice."""
    from core.turnos import respuesta_confirmacion
    dicho = f"¿Quito {_y([_nombre(r) for r in elegidos])}?" if len(elegidos) <= 3 else \
        f"¿Quito esos {len(elegidos)} recordatorios?"

    def responder(respuesta):
        decision = respuesta_confirmacion(respuesta)
        if decision != "si" or not _autorizar_quitar(context, elegidos):
            return "Listo, no quito nada."
        for r in elegidos:
            _almacen(context).marcar(r.id, motivo="completado", hecho=True)
        return f"Listo, quité {len(elegidos)}." if len(elegidos) > 3 else f"Listo, quité {_y([_nombre(r) for r in elegidos])}."
    _preguntar(context, responder, dicho)
    return dicho


def _preguntar_numeros(context, lista, intro=""):
    """Dice la lista numerada y pregunta cuáles quitar (la respuesta va sin wake word)."""
    lista = lista[:_MAX_EN_LISTA_NUMERADA]
    ahora = dt.datetime.now()
    if len(lista) == 1:
        return intro + _confirmar_y_quitar(context, lista)
    items = "; ".join(f"{i}, {_frase_item(r, ahora)}" for i, r in enumerate(lista, 1))
    dicho = f"{intro}Tienes: {items}. ¿Cuáles quito? Dime los números."

    def responder(respuesta):
        if _CANCELAR.search(respuesta or ""):
            return "Listo, no quito nada."
        if _TODOS.search(plegar(respuesta or "")):
            return _confirmar_y_quitar(context, lista)
        elegidos = [lista[n - 1] for n in numeros_dichos(respuesta) if 1 <= n <= len(lista)]
        if not elegidos:
            return "No entendí los números, así que no quito nada."
        return _confirmar_y_quitar(context, elegidos)
    _preguntar(context, responder, dicho)
    return dicho


def _solo_numeros(resto):
    """«2», «el uno y el tres», «numero 4»: True si el resto son solo números (y artículos)."""
    palabras = re.findall(r"\w+", resto)
    return bool(palabras) and bool(numeros_dichos(resto)) and all(
        w.isdigit() or w in _NUMEROS_DICHOS or w in {"el", "la", "los", "las", "y", "numero", "numeros"}
        for w in palabras)


def handle_quitar(args=None, context=None):
    """«quita los recordatorios» → lista numerada y pregunta cuáles; «quita el 2 y el 4» o «quita el
    recordatorio de X y de Y» → los busca. Siempre se confirma en pantalla la selección final."""
    texto = (args or {}).get("texto") or ""
    lista = _para_quitar(context)
    if not lista:
        return "SAY::No tienes recordatorios."
    puede_preguntar = bool(getattr(context, "preguntar", None))
    resto = re.sub(r"[^\w\s,]", " ", _RELLENO_QUITAR.sub(" ", plegar(texto)))
    resto = re.sub(r"^[\s,]+|[\s,]+$", "", resto)
    resto = re.sub(r"^(?:(?:los|las|el|la|lo|mis|unos|algunos|esos|estos|de|del|que|sobre)\s+)+", "", resto + " ")
    resto = resto.strip()
    if not resto or _TODOS.fullmatch(resto) or resto.startswith(("todos", "todas")) or _solo_numeros(resto):
        if not puede_preguntar:
            return "SAY::Dime cuál recordatorio quito."
        if not resto:
            return "SAY::" + _preguntar_numeros(context, lista)
        if _solo_numeros(resto):
            elegidos = [lista[n - 1] for n in numeros_dichos(resto) if 1 <= n <= len(lista)]
            if not elegidos:
                return "SAY::" + _preguntar_numeros(context, lista, intro="No tengo ese número. ")
            return "SAY::" + _confirmar_y_quitar(context, elegidos)
        return "SAY::" + _confirmar_y_quitar(context, lista)
    encontrados, faltan = [], []
    for pedazo in (p.strip() for p in _PARTIR_NOMBRES.split(resto)):
        if not pedazo:
            continue
        r = _almacen(context).buscar(pedazo)
        if r is None:
            faltan.append(pedazo)
        elif r.id not in {e.id for e in encontrados}:
            encontrados.append(r)
    if not encontrados:
        if puede_preguntar:
            return "SAY::" + _preguntar_numeros(context, lista, intro="No encontré ese. ")
        return "SAY::No encontré ese recordatorio."
    if not _autorizar_quitar(context, encontrados):
        return "SAY::Conservé los recordatorios."
    for r in encontrados:
        _almacen(context).marcar(r.id, motivo="completado", hecho=True)
    dicho = f"Listo, quité {_y([_nombre(r) for r in encontrados])}."
    if faltan:
        dicho += f" No encontré {_y(faltan)}."
    return "SAY::" + dicho


# Listar va antes que crear: «recuérdame qué tengo hoy» empata en largo y gana el primero.
register_tool("listar_recordatorios", _schema(
    "listar_recordatorios", "Tells the user's reminders and pending tasks (today, tomorrow, this week or all)"),
    handle_listar, aliases=["recordatorios", "pendientes", "agenda", "list_reminders"],
    patterns=[
        r"\b(?:recu[eé]rdame\s+)?qu[eé]\s+tengo\s+(?:pendientes?|hoy|para\s+hoy|ma[nñ]ana|para\s+ma[nñ]ana"
        r"|esta\s+semana|la\s+pr[oó]xima\s+semana|que\s+hacer)\b.*",
        r"\bqu[eé]\s+(?:me\s+)?(?:falta|queda|tengo\s+atrasado|tengo\s+vencido)\b.*",
        r"\b(?:mis\s+)?(?:atrasados|vencidos)\b.*|\bqu[eé]\s+se\s+me\s+(?:pas[oó]|olvid[oó])\b.*",
        r"\b(?:cu[aá]les\s+son\s+)?(?:mis|los)\s+(?:pendientes|recordatorios)\b.*",
        r"\bqu[eé]\s+(?:recordatorios|pendientes)\s+tengo\b.*",
        r"\bqu[eé]\s+(?:hay|tengo)\s+en\s+(?:la\s+|mi\s+)?agenda\b.*",
        r"\btengo\s+algo\s+(?:hoy|ma[nñ]ana|pendiente|esta\s+semana)\b.*",
        r"\bresumen\s+del\s+d[ií]a\b.*",
        r"\bqu[eé]\s+cosas\s+tengo\s+(?:que|para)\s+hacer\b.*",
    ], text_arg="texto")

register_tool("posponer_recordatorio", _schema(
    "posponer_recordatorio", "Postpones the reminder that was just announced (e.g. 'avísame otra vez en diez minutos')"),
    handle_posponer, aliases=["posponer", "aplazar_recordatorio", "snooze"],
    patterns=[
        r"\bav[ií]same\s+(?:otra\s+vez|de\s+nuevo|luego|m[aá]s\s+tarde)\b.*",
        r"\b(?:posp[oó]n(?:lo|me)?|aplaza(?:lo)?|posponer|aplazar)\b.*",
        r"\brec[uú]rdamelo\s+(?:otra\s+vez|de\s+nuevo|luego|m[aá]s\s+tarde|en\s+\w+\s+(?:minutos?|horas?))\b.*",
    ], text_arg="texto")

register_tool("reprogramar_recordatorio", _schema(
    "reprogramar_recordatorio", "Moves a reminder to another day or time (e.g. 'pásalo para el viernes')"),
    handle_reprogramar, aliases=["cambiar_fecha_recordatorio", "reschedule_reminder"],
    patterns=[
        r"\bp[aá]sa(?:lo|la|me\s+lo)\s+(?:para|al|a)\b.*",
        r"\b(?:c[aá]mbia(?:lo|la)?|mu[eé]ve(?:lo|la)?|cambiar|mover)\b.*\b(?:para|al|a\s+las?)\b.*\b(?:recordatorio|pendiente|ma[nñ]ana|lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|las?\s+\d+)\b.*",
    ], text_arg="texto")

register_tool("completar_contexto", _schema(
    "completar_contexto", "Marks as done the reminder that was just announced (e.g. 'ya lo hice')"),
    handle_completar_contexto, aliases=["ya_lo_hice"],
    patterns=[
        r"^\W*(?:ya\s+)?(?:lo|la)\s+(?:hice|termin[eé]|pagu[eé]|llam[eé]|entregu[eé]|compr[eé]|envi[eé])\W*$",
        r"^\W*ya\s+(?:est[aá]\s+)?(?:listo|hecho|termin[eé])\W*$",
    ], text_arg="texto")

register_tool("crear_recordatorio", _schema(
    "crear_recordatorio", "Creates a reminder or pending task from what the user said "
    "(e.g. 'recuérdame que mañana a las 3 tengo cita')"),
    handle_crear, aliases=["recordar_evento", "reminder", "set_reminder", "add_reminder", "recordatorio"],
    patterns=[
        r"\brecu[eé]rda(?:me|nos)\b.*",
        r"\bno\s+me\s+dejes\s+olvidar\b.*",
        r"\b(?:an[oó]ta(?:me)?|ap[uú]nta(?:me)?)\s+(?:que\s+)?\w.*",
        r"\bagr[eé]ga(?:me)?\b.*\b(?:a|en)\s+(?:mis\s+)?pendientes\b.*",
        r"\b(?:pon(?:me)?|pongas|agr[eé]ga(?:me|s)?|cr[eé]a(?:me|s)?)\s+un\s+recordatorio\b.*",
        # «recuerda que mañana…» es recordatorio; «recuerda que me gusta el café», memoria larga.
        r"\brecu[eé]rda\s+que\b(?=.*\b(?:ma[nñ]ana|hoy|a\s+las?|en\s+\d+|lunes|martes|mi[eé]rcoles|jueves"
        r"|viernes|s[aá]bado|domingo|esta\s+(?:noche|tarde)|pr[oó]xima)\b).*",
    ], text_arg="texto")

register_tool("completar_recordatorio", _schema(
    "completar_recordatorio", "Marks a reminder or pending task as done or deletes it"),
    handle_completar, aliases=["borrar_recordatorio", "tachar", "complete_reminder", "delete_reminder"],
    patterns=[
        r"\b(?:quita|borra|saca|tacha)\b.*\bde\s+(?:mis\s+|los\s+)?pendientes\b.*",
        r"\bmarca\b.*\bcomo\s+(?:hecho|listo|terminado)\b.*",
        r"\bya\s+(?:hice|termin[eé]|entregu[eé]|pagu[eé])\s+lo\s+de\b.*",
        r"\blisto\s+lo\s+de\b.*",
        r"\btacha\b.*",
    ], text_arg="texto")


# --- Vigilante ---------------------------------------------------------------------------------
class Vigilante:
    """Hilo que, cada `cada_s`, dice los recordatorios que tocan si estás presente."""

    def __init__(self, almacen, avisar, presencia=None, resumen_del_dia=True, cada_s=10, reloj=dt.datetime.now,
                 al_arrancar=False, mostrar=None, confirma=False, disponible=None):
        self.disponible = disponible or (lambda: True)     # ¿se puede hablar? (no en vídeo ni en silencio)
        self.mostrar = mostrar            # mostrar(texto, clave) → bool: el aviso en pantalla (D4)
        self.confirma = confirma          # True: la voz solo cuenta cuando Aviso.al_sonar lo diga
        self._app_vista = {}              # id → ¿estaba abierta en la lectura anterior? (None = aún sin ver)
        self._app_abierta = set()         # ids cuya app pasó de cerrada a abierta y aún no se avisaron
        self._en_vuelo = {}               # (id, ocurrencia) → cuándo se mandó a la voz
        self._candado = threading.Lock()
        self.al_arrancar = al_arrancar     # la primera vez que te ve tras prenderlo, dice el resumen
        self.almacen = almacen
        self.avisar = avisar
        self.presencia = presencia or Presencia()
        self.resumen_del_dia = resumen_del_dia
        self.cada_s = cada_s
        self.reloj = reloj
        self._estaba_presente = True
        self._parar = threading.Event()

    def iniciar(self):
        threading.Thread(target=self._bucle, daemon=True, name="recordatorios").start()
        return self

    def parar(self):
        self._parar.set()

    def _bucle(self):
        while not self._parar.is_set():
            try:
                self.revisar()
            except Exception as e:       # un fallo aquí no debe tumbar a BMO
                print(f"[RECORDATORIOS] Error revisando: {e}", flush=True)
                fallos.registrar_seguro("recordatorios.vigilante", e)
            self._parar.wait(self.cada_s)

    def usuario_hablo(self):
        """Al empezar un turno: estás presente, y van los «la próxima vez que hable contigo»
        (el buzón de avisos los guarda hasta que termine el turno)."""
        self.presencia.marcar_actividad()
        for r in self.almacen.activos():
            if r.al_hablar and not r.avisado and not self._volando(r):
                self._decir(r, "Me pediste que te recordara")

    # --- entrega por ocurrencia y canal (D12) ---

    @staticmethod
    def _entrega(r, canal):
        """El estado del canal para ESTA ocurrencia (al reprogramar, `cuando` cambia y se empieza)."""
        e = (r.entregas or {}).get(canal) or {}
        return e.get("estado") if e.get("ocurrencia") == (r.cuando or "") else None

    def _anotar(self, ident, ocurrencia, canal, estado, rev=None, **campos):
        """`rev`: la versión que se avisó. Si el recordatorio se editó, aplazó o reprogramó desde entonces, un
        recibo viejo no lo toca (R05)."""
        with self._candado:
            r = next((x for x in self.almacen.activos() if x.id == ident), None)
            if r is None or (r.cuando or "") != ocurrencia:     # ya completado o reprogramado
                return
            if rev is not None and int(r.rev or 0) != rev:      # editado después de avisar
                return
            entregas = {**(r.entregas or {}), canal: {"ocurrencia": ocurrencia, "estado": estado}}
            self.almacen.marcar(ident, motivo=f"{canal} {estado}", entregas=entregas, **campos)

    def _vigente(self, ident, ocurrencia, rev):
        r = next((x for x in self.almacen.activos() if x.id == ident), None)
        return r is not None and (r.cuando or "") == ocurrencia and int(r.rev or 0) == rev

    def _marcar_evento(self, r, canal):
        """R05: «volviste» / «abriste la app» es un EVENTO que ocurre una vez: se guarda en el recordatorio (y en
        disco) hasta que pueda comunicarse, para no perderlo por un vídeo, el silencio, un fallo de voz o un reinicio."""
        if self._entrega(r, canal) != "pendiente":
            self._anotar(r.id, r.cuando or "", canal, "pendiente")

    def _volando(self, r):
        """¿Se mandó hace poco a la voz y aún no hay recibo? Entonces no se repite."""
        desde = self._en_vuelo.get((r.id, r.cuando or ""))
        return desde is not None and (self.reloj() - desde).total_seconds() < REINTENTO_S

    def _ver(self, r):
        if self.mostrar is None or self._entrega(r, "visual") == "entregado":
            return
        ocurrencia = r.cuando or ""
        self._anotar(r.id, ocurrencia, "visual", "enviando")
        if self.mostrar(_sin_punto(a_segunda_persona(r.texto)), r.id):
            self._anotar(r.id, ocurrencia, "visual", "entregado")

    def _decir(self, r, entrada="Oye, te recuerdo", ahora=None):
        que = _sin_punto(a_segunda_persona(r.texto))
        c = cuando_de(r)
        retraso = describir_retraso(c, ahora) if c and ahora else ""
        if retraso:
            entrada = f"Oye, {retraso} te tocaba"
        ident, ocurrencia, rev = r.id, r.cuando or "", int(r.rev or 0)
        self._ver(r)
        print(f"[RECORDATORIOS] Aviso: {que}", flush=True)
        if not self.confirma:
            _estado["ultimos"] = [ident]
            self.avisar(f"{entrada}: {que}.")
            self._anotar(ident, ocurrencia, "voz", "entregado", avisado=True)
            return
        self._en_vuelo[(ident, ocurrencia)] = self.reloj()
        self._anotar(ident, ocurrencia, "voz", "enviando")

        def al_sonar(ok):          # con ok=False queda en vuelo: se reintenta a los REINTENTO_S
            if ok:
                # R05: «ya lo hice» / «pospón eso» solo se refieren a lo que de verdad llegó a sonar
                if self._vigente(ident, ocurrencia, rev):
                    _estado["ultimos"] = [ident]
                self._anotar(ident, ocurrencia, "voz", "entregado", rev=rev, avisado=True)
                self._en_vuelo.pop((ident, ocurrencia), None)
        self.avisar(Aviso(f"{entrada}: {que}.", al_sonar))

    def _encadenar(self, r, ahora):
        """Al vencer una ocurrencia de una serie nace la siguiente (registro propio, misma `serie`).
        Idempotente: si ya existe una con esa fecha no se crea otra."""
        c = cuando_de(r)
        if not r.repite or not c:
            return
        nuevo = siguiente_ocurrencia(c, r.repite, ahora).isoformat(timespec="minutes")
        serie = r.serie or r.id
        # una sola operación del almacén (comprobar + añadir): dos revisiones a la vez no duplican la siguiente
        self.almacen.agregar_siguiente(Recordatorio(texto=r.texto, cuando=dt.datetime.fromisoformat(nuevo), app=None,
                                                    al_volver=None, al_hablar=None, repite=r.repite, serie=serie), ahora)

    def _decir_grupo(self, items, incierto, ahora):
        """Varios vencidos a la vez (suspensión, reinicio, ausencia): un solo aviso con todos.
        Cada uno queda `avisado` solo cuando el aviso entero sonó."""
        claves = [(r.id, r.cuando or "") for r in items]
        que = _y([_sin_punto(a_segunda_persona(r.texto)) for r in items])
        entrada = ("No sé si alcanzaste a oírme. Te recuerdo" if incierto
                   else f"Oye, se vencieron {len(items)} recordatorios")
        revs = {(r.id, r.cuando or ""): int(r.rev or 0) for r in items}
        print(f"[RECORDATORIOS] Aviso agrupado: {que}", flush=True)
        for r in items:
            self._ver(r)
        if not self.confirma:
            _estado["ultimos"] = [r.id for r in items]
            self.avisar(f"{entrada}: {que}.")
            for ident, oc in claves:
                self._anotar(ident, oc, "voz", "entregado", avisado=True)
            return
        for ident, oc in claves:
            self._en_vuelo[(ident, oc)] = self.reloj()
            self._anotar(ident, oc, "voz", "enviando")

        def al_sonar(ok):
            if ok:
                _estado["ultimos"] = [i for i, oc in claves if self._vigente(i, oc, revs[(i, oc)])]
                for ident, oc in claves:
                    self._anotar(ident, oc, "voz", "entregado", rev=revs[(ident, oc)], avisado=True)
                    self._en_vuelo.pop((ident, oc), None)
        self.avisar(Aviso(f"{entrada}: {que}.", al_sonar))

    def revisar(self):
        self.presencia.actualizar()
        ahora = self.reloj()
        presente = self.presencia.presente()
        volvio = presente and not self._estaba_presente
        self._estaba_presente = presente
        clase_, titulo_ = (plegar(x) for x in self.presencia.ventana)
        for r in self.almacen.activos():          # transición cerrada → abierta (aunque la voz no pueda aún)
            if r.app and not r.avisado:
                abierta = plegar(r.app) in clase_ or plegar(r.app) in titulo_
                if abierta and self._app_vista.get(r.id) is False:
                    self._marcar_evento(r, "app")
                self._app_vista[r.id] = abierta
            if volvio and r.al_volver and not r.avisado:
                self._marcar_evento(r, "regreso")
        for r in self.almacen.activos():          # en pantalla se ve a la hora, estés o no
            c = cuando_de(r)
            if c and c <= ahora and not r.avisado:
                self._ver(r)
                self._encadenar(r, ahora)
        if not presente or not self.disponible():     # la voz espera; la pantalla ya salió
            return
        arranque, self.al_arrancar = self.al_arrancar, False
        if arranque or (self.resumen_del_dia and ahora.hour >= 5
                        and not self.almacen.resumen_hecho_hoy(ahora.date())):
            self.almacen.marcar_resumen(ahora.date())
            resumen = self.resumen(ahora)
            if resumen:
                self.avisar(resumen)
        clase, titulo = (plegar(x) for x in self.presencia.ventana)
        vencidos, inciertos = [], False
        for r in self.almacen.activos():
            r = next((x for x in self.almacen.activos() if x.id == r.id), r)       # con los eventos recién anotados
            c = cuando_de(r)
            if r.avisado or self._volando(r):
                continue
            # Se mandó y no hubo recibo (se apagó, se colgó el audio): quizá sí se oyó.
            if self._entrega(r, "voz") == "enviando":
                vencidos.append(r)
                inciertos = True
            elif c and c <= ahora:
                vencidos.append(r)
            elif r.al_volver and self._entrega(r, "regreso") == "pendiente":
                self._decir(r, "Ya volviste. Te recuerdo")
            elif r.app and self._entrega(r, "app") == "pendiente":
                self._decir(r, f"Abriste {r.app}. Te recuerdo")
        if len(vencidos) == 1:
            self._decir(vencidos[0], "No sé si alcanzaste a oírme. Te recuerdo" if inciertos else "Oye, te recuerdo",
                        ahora=None if inciertos else ahora)
        elif vencidos:
            self._decir_grupo(vencidos, inciertos, ahora)

    def resumen(self, ahora):
        activos = self.almacen.activos()
        hoy = _ordenar([r for r in activos if cuando_de(r) and cuando_de(r).date() == ahora.date()])
        pendientes = [r for r in activos if not r.cuando and not r.app and not r.al_volver and not r.al_hablar]
        # lo vencido y ya avisado sin completar (lo no avisado se dice solo como vencido)
        atrasados = _ordenar([r for r in activos if cuando_de(r) and cuando_de(r).date() < ahora.date() and r.avisado])
        if not hoy and not pendientes and not atrasados:
            return ""
        saludo = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
        partes = [f"{saludo}."]
        if atrasados:
            partes.append(f"Tienes atrasado: {_lista_hablada(atrasados, ahora)}.")
        if hoy:
            partes.append(f"Hoy tienes: {_lista_hablada(hoy, ahora)}.")
        if pendientes:
            partes.append(f"{'Y de' if hoy else 'De'} pendientes: {_lista_hablada(pendientes, ahora)}.")
        return " ".join(partes)


def iniciar(context):
    """Arranca el vigilante con el buzón de avisos del agente (espera si BMO está en un turno)."""
    cfg = context.config
    presencia = Presencia(ausente_tras_s=60 * float(cfg.get("presencia_ausente_min", 5)))
    if not presencia.disponible:
        print("[RECORDATORIOS] Sin hyprctl: asumo que siempre estás frente al computador.", flush=True)
    decir = reformulador(context)
    from core.multimedia import voz_disponible_de        # D4/H06: no hablar encima de un vídeo
    from core import silencio
    base_ok = getattr(context, "voz_disponible", None) or voz_disponible_de(presencia)
    modo_silencio = silencio.de(context)                  # D4: modo silencio explícito; la pantalla sigue a la hora
    voz_ok = lambda: base_ok() and not modo_silencio.activo()
    context.voz_disponible = voz_ok                        # la cola de trabajos (G08) usa la misma señal
    def avisar(texto):
        dicho = decir(texto)
        al_sonar = getattr(texto, "al_sonar", None)
        context.avisos.avisar(Aviso(dicho, al_sonar) if al_sonar else dicho)

    return Vigilante(_almacen(context), avisar, presencia, confirma=True,
                     disponible=voz_ok,
                     mostrar=notificar if cfg.get("aviso_visual", True) else None,
                     resumen_del_dia=bool(cfg.get("resumen_del_dia", True)),
                     al_arrancar=bool(cfg.get("resumen_al_arrancar", True))).iniciar()



register_tool("quitar_recordatorios", _schema(
    "quitar_recordatorios", "Deletes one or several reminders: by name, by number, or asks which ones "
    "(e.g. 'quita los recordatorios', 'borra el recordatorio del médico y el de la luz')"),
    handle_quitar, aliases=["borrar_recordatorios", "eliminar_recordatorios", "delete_reminders"],
    patterns=[
        r"\b(?:borra|borrar|b[oó]rrame|quita|quitar|qu[ií]tame|elimina|eliminar|cancela|cancelar|saca|sacar)"
        r"\s+(?:(?:el|los|un|unos|mis|algunos|esos|estos|todos\s+los)\s+)?(?:reco?r[dt]atorios?|pendientes?)\b.*",   # «recortatorios»: así lo oyó Nemotron
    ], text_arg="texto")
