"""J08, J10, J11 y J12: consulta explícita a DeepSeek (API oficial), apagada por defecto.

Garantías (cada una tiene su prueba, con transporte simulado y sin red):
- J08: adaptador `DeepSeek` (un `Proveedor` remoto de J07). Sin transporte real no sale ni un byte; con tiempo máximo
  y errores traducidos (`ErrorRemoto`) que nunca llevan la clave.
- J10: solo la frase «consulta esto con DeepSeek, …» AL PRINCIPIO del turno activa una consulta; una cita, una
  negativa o una frase de un turno anterior no. El permiso vale para esa consulta y caduca (`vence_s`).
- J11: antes de enviar se muestra lo que saldría; los datos sensibles se omiten salvo orden contraria y el cuerpo
  que se transmite debe ser EXACTAMENTE el aprobado (huella SHA-256).
- J12: límites diarios (consultas y tokens) comprobados ANTES de enviar y uso agregado guardado DESPUÉS; sin
  contenido de las conversaciones, solo contadores.
Nunca se envía historial, audio ni acceso a herramientas: el cuerpo es una sola pregunta del turno actual.
Documentación oficial: https://api-docs.deepseek.com/api/create-chat-completion/
"""
import hashlib
import json
import os
import re
import socket
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import date

from core import llavero
from core.proveedores import Proveedor

URL = "https://api.deepseek.com/chat/completions"
MODELO = "deepseek-flash"
CAPACIDAD = "consulta_remota"


# ---------------------------------------------------------------- errores (J08)

class ErrorRemoto(RuntimeError):
    """Cualquier fallo del envío; el mensaje nunca contiene la clave ni el texto enviado."""


class TiempoAgotado(ErrorRemoto):
    pass


class RespuestaInvalida(ErrorRemoto):
    pass


class ErrorHTTP(ErrorRemoto):
    def __init__(self, estado):
        super().__init__(f"DeepSeek respondió con el código {estado}")
        self.estado = estado


class LimiteExcedido(ErrorRemoto):
    pass


class CuerpoDistinto(ErrorRemoto):
    """Lo que se iba a transmitir no es lo que el usuario aprobó."""


# ---------------------------------------------------------------- J08: cuerpo y adaptador

def construir_cuerpo(pregunta, modelo=MODELO, max_tokens=400):
    """El único contenido que sale: una pregunta del turno actual. Sin sistema, sin historial, sin herramientas."""
    return {"model": modelo, "messages": [{"role": "user", "content": pregunta}], "max_tokens": int(max_tokens),
            "temperature": 0.3, "thinking": {"type": "disabled"}, "stream": False}


def serializar(cuerpo):
    return json.dumps(cuerpo, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def huella(datos):
    return hashlib.sha256(datos).hexdigest()


def transporte_urllib(url, cabeceras, datos, timeout):
    from core import red
    red.exigir()
    """Transporte real. Solo se construye cuando el usuario activó DeepSeek; las pruebas usan uno falso."""
    peticion = urllib.request.Request(url, data=datos, headers=cabeceras, method="POST")
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


class DeepSeek(Proveedor):
    capacidad = CAPACIDAD
    nombre = "deepseek"
    local = False

    def __init__(self, obtener_clave, transporte=None, timeout=20.0, activo=True):
        self._obtener_clave = obtener_clave          # callable: la clave no se guarda en el objeto
        self._transporte = transporte or transporte_urllib
        self.timeout = float(timeout)
        self.activo = bool(activo)

    def disponible(self):
        return self.activo                           # sin tocar la red ni el llavero

    def invocar(self, datos=b"", **_):
        """`datos`: el cuerpo ya serializado y aprobado. Devuelve {"texto", "tokens", "tokens_entrada", "tokens_salida"}."""
        try:
            clave = self._obtener_clave()
        except llavero.LlaveroError as exc:
            raise ErrorRemoto(f"sin clave disponible: {type(exc).__name__}") from None
        cabeceras = {"Authorization": f"Bearer {clave}", "Content-Type": "application/json"}
        try:
            estado, respuesta = self._transporte(URL, cabeceras, datos, self.timeout)
        except (socket.timeout, TimeoutError):
            raise TiempoAgotado(f"DeepSeek no respondió en {self.timeout:g} s") from None
        except OSError as exc:
            raise ErrorRemoto(f"no hubo conexión con DeepSeek ({type(exc).__name__})") from None
        finally:
            clave = None
        if estado != 200:
            raise ErrorHTTP(estado)
        try:
            j = json.loads(respuesta)
            texto = (j["choices"][0]["message"].get("content") or "").strip()
            uso = j.get("usage") or {}
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise RespuestaInvalida("la respuesta de DeepSeek no tiene el formato esperado") from None
        if not texto:
            raise RespuestaInvalida("DeepSeek devolvió una respuesta vacía")
        entrada, salida = int(uso.get("prompt_tokens") or 0), int(uso.get("completion_tokens") or 0)
        return {"texto": texto, "tokens_entrada": entrada, "tokens_salida": salida,
                "tokens": int(uso.get("total_tokens") or entrada + salida)}


# ---------------------------------------------------------------- J10: activación explícita

def _plano(texto):
    t = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_ACTIVACION = re.compile(
    r"^\W*(?:(?:oye|orion|por favor)[\s,]+)*(?:consulta(?:me)?|consultale|preguntale|pregunta(?:le)?)\s+"
    r"(?:esto|eso|lo siguiente|lo que sigue)?\s*(?:a|con)\s+deepseek\b[\s:,;.\-]*(?P<pregunta>.*)$", re.S)


def detectar(texto):
    """None si el turno no pide DeepSeek; si lo pide, la pregunta a enviar ('' si no dijo cuál).
    Solo vale la frase AL PRINCIPIO: «no consultes esto con DeepSeek», «dijo "consulta esto con DeepSeek"» o una
    mención en medio de otra frase no activan nada."""
    original = (texto or "").strip()
    m = _ACTIVACION.match(_plano(original))
    if not m:
        return None
    # La pregunta se toma del texto ORIGINAL (con tildes y mayúsculas): _plano conserva la longitud.
    cola = len(m.group("pregunta").rstrip())
    return original[len(original) - cola:].strip() if cola else ""


# ---------------------------------------------------------------- J11: vista previa y datos sensibles

_SENSIBLES = (
    ("correo", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("clave", re.compile(r"\b(?:sk|pk|ghp|xox[abp])-?[A-Za-z0-9_-]{16,}\b")),
    ("dirección web", re.compile(r"https?://\S+")),
    ("ruta personal", re.compile(r"(?:/home/|/Users/|~/)[^\s,;]+")),
    ("dirección IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("número largo", re.compile(r"(?<![\w.])\+?\d(?:[\s.-]?\d){6,}(?![\w])")),
)


def sensibles(texto):
    """[(tipo, fragmento)] de lo que no debería salir sin que el usuario lo sepa. Cada fragmento cuenta una sola vez:
    lo ya reconocido (una IP) no se vuelve a reconocer como otra cosa (un «número largo»)."""
    trabajo, hallazgos = texto, []
    for tipo, rx in _SENSIBLES:
        for m in rx.finditer(trabajo):
            hallazgos.append((tipo, texto[m.start():m.end()]))
        trabajo = rx.sub(lambda m: "\x00" * len(m.group(0)), trabajo)
    return hallazgos


def omitir(texto):
    for tipo, rx in _SENSIBLES:
        texto = rx.sub(f"[{tipo} omitido]", texto)
    return texto


@dataclass
class Propuesta:
    pregunta: str
    modelo: str = MODELO
    max_tokens: int = 400
    creada: float = field(default_factory=time.monotonic)
    vence_s: float = 60.0
    hallazgos: list = field(default_factory=list)

    def __post_init__(self):
        self.hallazgos = sensibles(self.pregunta)

    def vigente(self, ahora=None):
        return ((ahora if ahora is not None else time.monotonic()) - self.creada) <= self.vence_s

    def vista_previa(self):
        """Lo que se le dice al usuario: el texto mínimo que saldría y qué se omitiría."""
        if not self.hallazgos:
            return f"Voy a enviarle a DeepSeek solo esto: «{self.pregunta}». ¿Lo envío?"
        tipos = ", ".join(sorted({t for t, _ in self.hallazgos}))
        return (f"Voy a enviarle a DeepSeek esto: «{omitir(self.pregunta)}». Omití datos sensibles ({tipos}). "
                f"¿Lo envío así, lo envío completo o lo cancelo?")

    def aprobar(self, modo):
        """modo 'omitir' (quita los datos sensibles) o 'completo'. Devuelve el cuerpo exacto y su huella."""
        if modo not in ("omitir", "completo"):
            raise ValueError("modo desconocido")
        pregunta = omitir(self.pregunta) if modo == "omitir" else self.pregunta
        datos = serializar(construir_cuerpo(pregunta, self.modelo, self.max_tokens))
        return Aprobado(datos, huella(datos), modo, self.pregunta != pregunta)


@dataclass(frozen=True)
class Aprobado:
    datos: bytes
    huella: str
    modo: str
    con_omisiones: bool

    def verificar(self, a_transmitir):
        """Lanza `CuerpoDistinto` si lo que se va a enviar no es byte a byte lo aprobado."""
        if huella(a_transmitir) != self.huella:
            raise CuerpoDistinto("el cuerpo a transmitir no coincide con el aprobado")


# Consentimiento: se acepta solo una frase ENTERA hecha de palabras de afirmación conocidas. Cualquier palabra de
# duda, negación, interrupción, corrección o pregunta bloquea; cualquier palabra desconocida también (no es respuesta).
_BLOQUEO = re.compile(
    r"\b(?:no|nunca|nada|nadie|ni|cancel\w*|espera\w*|aguanta\w*|aguarda\w*|momento|segundo|pero|mejor|olvid\w*|dej\w*|"
    r"deten\w*|para|alto|stop|aun|todavia|segur\w*|duda\w*|creo|quiza\w*|tal vez|talvez|cambi\w*|corrig\w*|perdon|"
    r"omit\w*\s+(?:el|la|los|las|lo)\b|sin\s+(?:el|la|los|las)\b)")
_PREGUNTA = re.compile(r"^\W*(?:ya esta|que|como|cual\w*|quien\w*|donde|cuando|cuanto\w*|por que|porque|para que|acaso)\b")
_AFIRMA = r"(?:si|sip|sii|dale|ok|okay|claro|listo|adelante|hazlo|de una|por favor|enviar|envialo|enviala|mandalo|mandala|asi|asi esta bien|esta bien|bien)"
_COMPLETO = r"(?:completo|completa|entero|tal cual|con todo|sin omitir|como esta)"
_OMITIR = r"(?:omitiendo|omitido|omitelo)"
_PALABRA = re.compile(rf"(?:{_COMPLETO}|{_OMITIR}|{_AFIRMA})(?=\s|$)")


def interpretar(texto, hay_sensibles):
    """'omitir' | 'completo' | 'cancelar' | None (no era una respuesta). Sin duda NO se envía: el silencio, las
    preguntas, las dudas, las correcciones y lo ambiguo no autorizan nada."""
    crudo = texto or ""
    if "?" in crudo or "\u00bf" in crudo:
        return None
    t = re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", _plano(crudo))).strip()
    if not t or _PREGUNTA.match(t):
        return None
    if _BLOQUEO.search(t):
        return "cancelar"
    resto = t
    quiere_completo = quiere_omitir = afirma = False
    while resto:
        m = _PALABRA.match(resto)
        if not m:
            return None                              # una palabra desconocida: no es un consentimiento limpio
        palabra = m.group(0)
        if re.fullmatch(_COMPLETO, palabra):
            quiere_completo = True
        elif re.fullmatch(_OMITIR, palabra):
            quiere_omitir = True
        else:
            afirma = True
        resto = resto[m.end():].lstrip()
    if quiere_completo and quiere_omitir:
        return "cancelar"
    if quiere_completo:
        return "completo"
    if quiere_omitir:
        return "omitir"
    return ("omitir" if hay_sensibles else "completo") if afirma else None


# ---------------------------------------------------------------- J12: presupuesto

class Presupuesto:
    """Contadores diarios en un JSON: {"dia", "consultas", "tokens"}. Sin texto de las conversaciones."""

    def __init__(self, ruta, max_consultas_dia=10, max_tokens_dia=20000, max_tokens_consulta=1500, hoy=date.today):
        self.ruta, self.hoy = str(ruta), hoy
        self.max_consultas_dia, self.max_tokens_dia = int(max_consultas_dia), int(max_tokens_dia)
        self.max_tokens_consulta = int(max_tokens_consulta)
        self._candado = threading.Lock()

    def _leer(self):
        try:
            with open(self.ruta, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("dia") == self.hoy().isoformat():
                return {"dia": d["dia"], "consultas": int(d["consultas"]), "tokens": int(d["tokens"])}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {"dia": self.hoy().isoformat(), "consultas": 0, "tokens": 0}

    def _guardar(self, d):
        tmp = f"{self.ruta}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, self.ruta)

    def uso(self):
        with self._candado:
            return self._leer()

    def _validar(self, d, tokens_estimados):
        if tokens_estimados > self.max_tokens_consulta:
            raise LimiteExcedido(f"la consulta es demasiado grande ({tokens_estimados} tokens; tope {self.max_tokens_consulta})")
        if d["consultas"] >= self.max_consultas_dia:
            raise LimiteExcedido(f"ya hiciste {d['consultas']} consultas hoy; el tope es {self.max_consultas_dia}")
        if d["tokens"] + tokens_estimados > self.max_tokens_dia:
            raise LimiteExcedido(f"se agotó el presupuesto de tokens de hoy ({d['tokens']} de {self.max_tokens_dia})")

    def comprobar(self, tokens_estimados):
        """Solo mira (para avisar antes de pedir permiso); no reserva nada."""
        with self._candado:
            self._validar(self._leer(), tokens_estimados)

    def comprobar_y_reservar(self, tokens_estimados):
        """ANTES de enviar. Reserva la consulta (cuenta aunque el envío falle: un fallo no abre una vía libre)."""
        with self._candado:
            d = self._leer()
            self._validar(d, tokens_estimados)
            d["consultas"] += 1
            self._guardar(d)

    def registrar(self, tokens):
        """DESPUÉS de responder: suma el uso real."""
        with self._candado:
            d = self._leer()
            d["tokens"] += max(0, int(tokens))
            self._guardar(d)


def estimar_tokens(datos, max_tokens):
    """Cota alta sin tokenizador: 1 token por cada 2 caracteres de entrada + todo lo que puede responder."""
    return len(datos) // 2 + int(max_tokens)


# ---------------------------------------------------------------- recorrido completo

class Servicio:
    """Junta contrato (J07), adaptador (J08), presupuesto (J12) y verificación del cuerpo (J11)."""

    def __init__(self, proveedor, presupuesto, max_tokens=400, modelo=MODELO, internet=None):
        from core.proveedores import Registro
        self.internet = internet or (lambda: True)     # el interruptor global manda sobre `deepseek_activo`
        self.proveedor, self.presupuesto, self.max_tokens, self.modelo = proveedor, presupuesto, int(max_tokens), modelo
        self.registro = Registro(remotos_permitidos=proveedor.activo)
        self.registro.registrar(proveedor)

    def propuesta(self, pregunta, vence_s=60.0):
        return Propuesta(pregunta, modelo=self.modelo, max_tokens=self.max_tokens, vence_s=vence_s)

    def verificar_presupuesto(self, pregunta):
        self.presupuesto.comprobar(estimar_tokens(serializar(construir_cuerpo(pregunta, self.modelo, self.max_tokens)), self.max_tokens))

    def enviar(self, aprobado, a_transmitir):
        """Verifica el cuerpo, aplica los límites, envía y registra el uso. Devuelve {"texto", "tokens", …}."""
        if not self.internet():
            raise ErrorRemoto("el modo sin internet está activo")      # antes de reservar cupo o tocar clave y red
        aprobado.verificar(a_transmitir)
        self.presupuesto.comprobar_y_reservar(estimar_tokens(a_transmitir, self.max_tokens))
        # El registro de J07 es la puerta: sin permiso para remotos no hay candidatos. Se invoca al proveedor
        # directamente porque `Registro.invocar` convierte todo fallo en `SinProveedor` y aquí interesa el motivo.
        if self.proveedor not in self.registro.candidatos(CAPACIDAD) or not self.proveedor.disponible():
            raise ErrorRemoto("DeepSeek no está disponible")
        respuesta = self.proveedor.invocar(datos=a_transmitir)
        self.presupuesto.registrar(respuesta["tokens"])
        return respuesta


def crear(config, transporte=None, obtener_clave=None, hoy=date.today):
    """Servicio a partir de la configuración. No toca la red ni el llavero hasta que se envía algo."""
    clave = obtener_clave or (lambda: llavero.resolver(config["deepseek_clave"]))
    proveedor = DeepSeek(clave, transporte=transporte, timeout=config["deepseek_timeout_s"], activo=config["deepseek_activo"])
    presupuesto = Presupuesto(config["deepseek_uso"], config["deepseek_max_consultas_dia"], config["deepseek_max_tokens_dia"],
                              config["deepseek_max_tokens_consulta"], hoy=hoy)
    return Servicio(proveedor, presupuesto, config["deepseek_max_tokens_respuesta"], config["deepseek_modelo"],
                    internet=lambda: bool(config.get("internet", True)))
