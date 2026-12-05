"""Recordatorios por voz: crear, listar y tachar; y el vigilante que los dice cuando toca.

    «recuérdame que mañana a las 3 tengo cita con el médico»
    «recuérdame sacar la ropa en 20 minutos» · «agrega pagar el internet a mis pendientes»
    «la próxima vez que abra Spotify recuérdame…» · «cuando vuelva recuérdame…»
    «¿qué tengo hoy?» · «¿qué tengo pendiente?» · «borra el recordatorio del médico»

Un aviso solo se dice si estás frente al computador (core/presencia.py): si no, espera a que
vuelvas («Hace 2 horas te tocaba…»). La primera vez que apareces cada día, BMO te dice qué tienes
(resumen del día). Se guardan en recordatorios.json (fuera de git: es tu agenda).
"""
import datetime as dt
import re
import threading

from core.presencia import Presencia
from core.recordatorios import (Almacen, a_segunda_persona, cuando_de, describir_cuando, describir_hora,
                                describir_retraso, interpretar, plegar, sintetizar_texto)
from tools.registry import register_tool

_estado = {"almacen": None}
MAX_EN_LISTA = 5


def _almacen(context=None):
    if _estado["almacen"] is None:
        cfg = getattr(context, "config", None) or {}
        _estado["almacen"] = Almacen(cfg.get("recordatorios_archivo", "recordatorios.json"))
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
_CANCELAR = re.compile(r"^\W*(?:nada|olv[ií]dalo|d[eé]jalo|no(?:\s+importa)?|cancela|ninguno)\W*$", re.IGNORECASE)


def _llamar_llm(context):
    """`llamar(prompt) -> str` con el modelo de texto (imports aquí para no cargar ollama al importar el tool)."""
    from llm.client import ollama_chat_safe
    from llm.opciones import OLLAMA_OPTIONS_ROUTE
    cfg = getattr(context, "config", None) or {}

    def llamar(prompt):
        r = ollama_chat_safe(model=cfg.get("text_model"), messages=[{"role": "user", "content": prompt}],
                             stream=False, options={**OLLAMA_OPTIONS_ROUTE, "temperature": 0.1,
                                                    "num_predict": 60})
        return r["message"]["content"]
    return llamar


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
    texto = (args or {}).get("texto") or ""
    ahora = ahora or dt.datetime.now()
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
            return handle_crear({"texto": f"{texto} que {respuesta}"}, context, ahora)[len("SAY::"):]
        preguntar(responder)
        return f"SAY::¿Qué te recuerdo{cuando}?"
    guardado = _almacen(context).agregar(r, ahora)
    if ((getattr(context, "config", None) or {}).get("recordatorios_sintetizar")):
        _sintetizar_en_fondo(guardado.id, guardado.texto, _almacen(context), _llamar_llm(context))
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
    texto = plegar((args or {}).get("texto") or "")
    ahora = ahora or dt.datetime.now()
    activos = [r for r in _almacen(context).activos() if not r.avisado]
    if "manana" in texto and "pasado" not in texto:
        dia, nombre = ahora.date() + dt.timedelta(days=1), "Mañana"
    elif "hoy" in texto:
        dia, nombre = ahora.date(), "Hoy"
    else:
        dia, nombre = None, None
    if "semana" in texto:
        fin = ahora + dt.timedelta(days=7)
        con_fecha = [r for r in activos if cuando_de(r) and cuando_de(r) <= fin]
        if not con_fecha:
            return "SAY::No tienes nada agendado esta semana."
        return f"SAY::Esta semana tienes: {_lista_hablada(_ordenar(con_fecha), ahora)}."
    if dia:
        del_dia = [r for r in activos if cuando_de(r) and cuando_de(r).date() == dia]
        pendientes = [r for r in activos if not r.cuando and not r.app and not r.al_volver and not r.al_hablar]
        partes = []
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
    almacen.marcar(r.id, hecho=True)
    return f"SAY::Listo, taché: {_sin_punto(a_segunda_persona(r.texto))}."


# Listar va antes que crear: «recuérdame qué tengo hoy» empata en largo y gana el primero.
register_tool("listar_recordatorios", _schema(
    "listar_recordatorios", "Tells the user's reminders and pending tasks (today, tomorrow, this week or all)"),
    handle_listar, aliases=["recordatorios", "pendientes", "agenda", "list_reminders"],
    patterns=[
        r"\b(?:recu[eé]rdame\s+)?qu[eé]\s+tengo\s+(?:pendientes?|hoy|para\s+hoy|ma[nñ]ana|para\s+ma[nñ]ana"
        r"|esta\s+semana|que\s+hacer)\b.*",
        r"\b(?:cu[aá]les\s+son\s+)?(?:mis|los)\s+(?:pendientes|recordatorios)\b.*",
        r"\bqu[eé]\s+(?:hay|tengo)\s+en\s+(?:la\s+|mi\s+)?agenda\b.*",
        r"\btengo\s+algo\s+(?:hoy|ma[nñ]ana|pendiente|esta\s+semana)\b.*",
        r"\bresumen\s+del\s+d[ií]a\b.*",
        r"\bqu[eé]\s+cosas\s+tengo\s+(?:que|para)\s+hacer\b.*",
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
        r"\b(?:borra|quita|elimina|cancela)\s+(?:el\s+)?recordatorio\b.*",
        r"\b(?:quita|borra|saca|tacha)\b.*\bde\s+(?:mis\s+|los\s+)?pendientes\b.*",
        r"\bmarca\b.*\bcomo\s+(?:hecho|listo|terminado)\b.*",
        r"\bya\s+(?:hice|termin[eé]|entregu[eé]|pagu[eé])\s+lo\s+de\b.*",
        r"\blisto\s+lo\s+de\b.*",
        r"\btacha\b.*",
    ], text_arg="texto")


# --- Vigilante ---------------------------------------------------------------------------------
class Vigilante:
    """Hilo que, cada `cada_s`, dice los recordatorios que tocan si estás presente."""

    def __init__(self, almacen, avisar, presencia=None, resumen_del_dia=True, cada_s=10, reloj=dt.datetime.now):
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
            self._parar.wait(self.cada_s)

    def usuario_hablo(self):
        """Al empezar un turno: estás presente, y van los «la próxima vez que hable contigo»
        (el buzón de avisos los guarda hasta que termine el turno)."""
        self.presencia.marcar_actividad()
        for r in self.almacen.activos():
            if r.al_hablar:
                self._decir(r, "Me pediste que te recordara")

    def _decir(self, r, entrada="Oye, te recuerdo", ahora=None):
        que = _sin_punto(a_segunda_persona(r.texto))
        c = cuando_de(r)
        retraso = describir_retraso(c, ahora) if c and ahora else ""
        if retraso:
            entrada = f"Oye, {retraso} te tocaba"
        print(f"[RECORDATORIOS] Aviso: {que}", flush=True)
        self.avisar(f"{entrada}: {que}.")
        self.almacen.marcar(r.id, avisado=True, hecho=True)

    def revisar(self):
        self.presencia.actualizar()
        ahora = self.reloj()
        presente = self.presencia.presente()
        volvio = presente and not self._estaba_presente
        self._estaba_presente = presente
        if not presente:
            return
        if self.resumen_del_dia and ahora.hour >= 5 and not self.almacen.resumen_hecho_hoy(ahora.date()):
            self.almacen.marcar_resumen(ahora.date())
            resumen = self.resumen(ahora)
            if resumen:
                self.avisar(resumen)
        clase, titulo = (plegar(x) for x in self.presencia.ventana)
        for r in self.almacen.activos():
            c = cuando_de(r)
            if c and c <= ahora and not r.avisado:
                self._decir(r, ahora=ahora)
            elif r.al_volver and volvio:
                self._decir(r, "Ya volviste. Te recuerdo")
            elif r.app and (plegar(r.app) in clase or plegar(r.app) in titulo):
                self._decir(r, f"Abriste {r.app}. Te recuerdo")

    def resumen(self, ahora):
        activos = [r for r in self.almacen.activos() if not r.avisado]
        hoy = _ordenar([r for r in activos if cuando_de(r) and cuando_de(r).date() == ahora.date()])
        pendientes = [r for r in activos if not r.cuando and not r.app and not r.al_volver and not r.al_hablar]
        if not hoy and not pendientes:
            return ""
        saludo = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
        partes = [f"{saludo}."]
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
    return Vigilante(_almacen(context), context.avisos.avisar, presencia,
                     resumen_del_dia=bool(cfg.get("resumen_del_dia", True))).iniciar()

