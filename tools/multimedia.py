"""Reproducción pedida por nombre. Sin shell, credenciales ni API de Spotify."""
import re
import subprocess
import webbrowser
from urllib.parse import quote

from tools.decorator import tool


def _resultado_video(consulta):
    """Busca un único resultado y valida su ID antes de usarlo en cualquier dispositivo."""
    if not consulta or len(consulta) > 300:
        return None
    try:
        salida = subprocess.run(
            ["yt-dlp", "--ignore-config", "--no-playlist", "--flat-playlist", "--skip-download",
             "--no-cache-dir", "--socket-timeout", "4", "--retries", "0", "--print", "id", "--print", "title",
             "--", "ytsearch1:" + consulta], timeout=10, capture_output=True, text=True, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    ident, _, titulo = salida.stdout.strip().partition("\n")
    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", ident.strip()):
        return None
    return ident.strip(), " ".join(titulo.split())[:100]


def primer_video(consulta):
    resultado = _resultado_video(consulta)
    return resultado[0] if resultado else None


@tool(descripcion="Play a requested video on YouTube on the computer",
      frases=["abre youtube y pon {consulta}", "abre youtube y ponme {consulta}",
              "abre youtube y reproduce {consulta}", "abre youtube y pon {consulta} en youtube",
              "pon en youtube {consulta}", "reproduce en youtube {consulta}"])
def reproducir_youtube(consulta: str):
    from core import red
    if not red.hay_internet():
        return red.MENSAJE
    video = primer_video(consulta)
    if not video:
        return "No pude encontrar el video ahora. Revisa la conexión a YouTube."
    if webbrowser.open("https://www.youtube.com/watch?v=" + video):
        return f"Abrí el primer resultado de {consulta} en YouTube."
    return "No pude abrir el navegador."


@tool(descripcion="Search for a song in the Spotify desktop app",
      frases=["abre spotify y pon {consulta}", "abre spotify y ponme {consulta}", "abre spotify y reproduce {consulta}",
              "pon {consulta} en spotify", "reproduce {consulta} en spotify", "busca {consulta} en spotify",
              "pon en spotify {consulta}", "busca en spotify {consulta}"])
def spotify_musica(consulta: str):
    consulta = consulta.strip()
    if not consulta or len(consulta) > 300:
        return "¿Qué busco en Spotify?"
    try:
        subprocess.Popen(["spotify", "spotify:search:" + quote(consulta, safe="")],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return "No pude abrir Spotify en el computador."
    return f"Busqué {consulta} en Spotify. Elegí la canción en la aplicación."


_METODOS = {"pausa": "Pause", "reanuda": "Play", "continúa": "Play", "continua": "Play",
            "siguiente": "Next", "anterior": "Previous"}


@tool(descripcion="Pause, resume, skip or go back on Spotify via MPRIS",
      patrones=[r"^\W*(?:(?:oye|ori[oó]n)\W+)*(?P<accion>pausa|reanuda|contin[uú]a|siguiente|anterior)"
                r"(?:\s+(?:la\s+)?(?:m[uú]sica|canci[oó]n))?\s+(?:en\s+)?spotify\W*$"])
def spotify_control(accion: str):
    metodo = _METODOS.get(accion.lower())
    if not metodo:
        return "No entendí el control de Spotify."
    try:
        subprocess.run(["gdbus", "call", "--session", "--dest", "org.mpris.MediaPlayer2.spotify",
                        "--object-path", "/org/mpris/MediaPlayer2", "--method",
                        "org.mpris.MediaPlayer2.Player." + metodo], check=True, capture_output=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return "Spotify no respondió al control de reproducción."
    return "Listo."


_TV = r"(?:la (?:tele|tv|televisi[oó]n)|el televisor)"
_YT = r"(?:el )?you\s*tube"
_DESTINO = rf"(?:en {_YT} (?:en {_TV}|de la (?:tele|tv|televisi[oó]n)|del televisor)|en {_TV} en {_YT})"


def pedido_youtube_tv(texto):
    """Conserva la consulta literal y quita solo el destino expresado en la orden."""
    m = re.fullmatch(r"(pon(?:me)?|reproduce|busca(?:me|r)?|búscame) (.+)", texto, re.I)
    if not m:
        return None
    verbo, resto = m.groups()
    reproducir = verbo.lower().startswith("b") and re.search(
        r"\s+y\s+(?:pon|reproduce|reprodúce)(?:lo|la)(?: por favor)?$", resto, re.I)
    if reproducir:
        resto = resto[:reproducir.start()]
        verbo = "pon"
    for patron in (rf"(.+) {_DESTINO}", rf"{_DESTINO} (.+)", rf"en {_TV} (.+) (?:en|de) {_YT}", rf"(.+) de {_YT} en {_TV}",
                   rf"en {_YT} (.+) en {_TV}"):
        hit = re.fullmatch(patron, resto, re.I)
        if hit:
            consulta = hit[1].strip(" ,.")
            if consulta:
                nombre = "buscar_youtube_tv" if verbo.lower().startswith("b") else "youtube_tv"
                return nombre, {"consulta": consulta}
    return None


@tool(descripcion="Find a YouTube video for the TV and ask before playing it")
def buscar_youtube_tv(consulta: str, context=None):
    from core.alucinaciones import normalizar
    from core.estilo import respuesta_oferta
    resultado = _resultado_video(consulta)
    if not resultado:
        return "No pude encontrar el video en YouTube."
    video, titulo = resultado
    encontrado = f"Encontré «{titulo or consulta}»."
    if context is None or getattr(context, "salida_remota", None) is not None:
        return encontrado

    def responder(texto, aclarar=True):
        decision = respuesta_oferta(texto)
        if decision == "no":
            return "Está bien."
        plano = normalizar(texto)
        if aclarar and re.fullmatch(r"(?:si ){1,3}por(?: lo)?", plano):
            context.preguntar(lambda t: responder(t, aclarar=False), ventana_s=20)
            return "No oí el final. ¿Pongo ese video en el televisor?"
        if decision != "si" and not re.fullmatch(r"si(?: si){1,2}(?: por favor)?", plano):
            return False
        # La aceptación identifica el video. El permiso se comprueba en el turno nuevo.
        args = {"consulta": consulta, "video_id": video}
        return context.execute_action_and_get_result("youtube_tv", args).removeprefix("SAY::")

    context.preguntar(responder, ventana_s=35)
    return encontrado + " ¿Lo pongo en el televisor?"


@tool(descripcion="Send a requested YouTube video to the Samsung TV",
      frases=[f"{verbo} {orden} en {tele}"
              for verbo in ("pon", "ponme", "reproduce")
              for orden in ("{consulta} en youtube", "en youtube {consulta}")
              for tele in ("la tele", "el televisor", "la tv")])
def youtube_tv(consulta: str, video_id: str = ""):
    import requests
    from tools.mis_tools import control_tv as tv
    if not tv._ip():
        return tv.SIN_CONFIGURAR
    if not tv._encendida():
        return "No pude comprobar que la tele esté encendida."
    video = video_id or primer_video(consulta)
    if not video or not re.fullmatch(r"[A-Za-z0-9_-]{11}", video):
        return "No pude encontrar el video en YouTube."
    estaba = tv._app_corriendo(tv.APPS["youtube"]["tizen_id"])
    try:
        r = requests.post(tv._dial_url() + "/YouTube", data="v=" + video, timeout=6, allow_redirects=False,
                          headers={"Origin": tv.APPS["youtube"]["origin"], "Content-Type": "text/plain"})
        if 200 <= r.status_code < 300:
            tv._elegir_perfil_youtube(estaba)
            yt = tv.APPS["youtube"]
            if tv._esperar_corriendo(yt["dial"], yt["espera"], yt["tizen_id"]):
                return "Envié el video y YouTube está abierto en la tele. No puedo comprobar si empezó a sonar."
            return "Envié el video, pero no veo YouTube abierto en la tele."
    except requests.RequestException:
        pass
    return "La tele no confirmó la solicitud del video."
