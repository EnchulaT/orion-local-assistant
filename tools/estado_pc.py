"""«¿Qué está ocupando mi RAM?», «¿cuánto disco me queda?», «¿qué está gastando la CPU?»: respuesta
inmediata con datos del sistema, sin LLM (antes iba a search_web y leía artículos de Windows, 12-dic).

Los procesos se agrupan por nombre (Chrome son decenas de procesos: se suman).
"""
import collections
import re
import shutil
import subprocess
import unicodedata

from core import recursos
from tools.registry import register_tool


def _plegar(t):
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn")


def _gb(n):
    v = n / 1024 ** 3
    texto = f"{v:.1f}".removesuffix(".0").replace(".", ",") if v < 10 else f"{v:.0f}"
    return texto + " gigas"


def _mb_o_gb(n):
    return _gb(n) if n >= 1024 ** 3 else f"{n / 1024 ** 2:.0f} megas"


_NOMBRES = {"chrome": "Chrome", "google-chrome": "Chrome", "claude": "Claude", "claude-desktop": "Claude",
            "llama-server": "el modelo de lenguaje", "spotify": "Spotify", "python3.14": "Python",
            "python": "Python", "firefox": "Firefox", "code": "VS Code", "discord": "Discord",
            "ollama": "Ollama", "steam": "Steam", "obs": "OBS"}


def procesos(clave):
    """[(nombre, valor)] agrupado por nombre, de mayor a menor. clave: "rss" (bytes) o "cpu" (%)."""
    try:
        r = subprocess.run(["ps", "-eo", "comm=,%cpu=,rss="], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return []
    suma = collections.Counter()
    for linea in r.stdout.splitlines():
        partes = linea.split()
        if len(partes) < 3:
            continue
        nombre = " ".join(partes[:-2]).split("/")[0]
        nombre = _bonito(re.sub(r"^(chrome|google-chrome)\b.*", "chrome", nombre))   # «claude» y «claude-desktop»: uno
        suma[nombre] += float(partes[-2]) if clave == "cpu" else int(partes[-1]) * 1024
    return suma.most_common()


def _ram():
    datos = {}
    with open("/proc/meminfo") as f:
        for linea in f:
            k, v = linea.split(":", 1)
            datos[k] = int(v.split()[0]) * 1024
    return datos.get("MemTotal", 0), datos.get("MemAvailable", 0)


def _bonito(nombre):
    return _NOMBRES.get(nombre.lower(), nombre)


_RAM_PROPIA = (r"\bcu[aá]nt[ao]s?\s+(?:de\s+)?(?:ram[ao]?|memoria(?: ram)?)\s+"
               r"(?:est[aá]s\s+(?:usando|consumiendo|ocupando|gastando)|"
               r"(?:usas|consumes|ocupas|gastas)\b|(?:usa|consume|ocupa|gasta)\s+(?:ori[oó]n|bmo|oriel)\b)")


def respuesta(texto):
    q = _plegar(texto)
    if re.search(_RAM_PROPIA, q):
        filas = recursos.procesos()
        if not filas:
            return "No pude medir mi memoria en este momento."
        mib = sum(fila["rss_mib"] for fila in filas)
        return f"Mis procesos están usando aproximadamente {_mb_o_gb(mib * 1024**2)} de RAM."
    if re.search(r"\b(disco|espacio|almacenamiento|gigas\s+libres)\b", q):
        u = shutil.disk_usage("/")
        import os
        h = shutil.disk_usage(os.path.expanduser("~"))
        frase = f"En el disco del sistema te quedan {_gb(u.free)} de {_gb(u.total)}"
        if (h.total, h.free) != (u.total, u.free):
            frase += f", y en tu carpeta personal {_gb(h.free)} de {_gb(h.total)}"
        return frase + "."
    if re.search(r"\b(cpu|procesador)\b", q):
        top = [(n, v) for n, v in procesos("cpu") if v >= 1][:3]
        if not top:
            return "La CPU está tranquila: ningún programa está gastando casi nada."
        return "Lo que más está usando la CPU ahora: " + ", ".join(
            f"{_bonito(n)} con {v:.0f} por ciento" for n, v in top) + "."
    total, libre = _ram()
    consumo = procesos("rss")
    app = re.search(r"\b(?:ram[ao]?|memoria)\b.*\b(google(?: chrome)?|chrome|firefox|spotify|discord)\b", q)
    if app:
        nombre = "Chrome" if app[1].startswith("google") else _bonito(app[1])
        cantidad = dict(consumo).get(nombre)
        if cantidad is None:
            return f"No encuentro {nombre} entre los procesos que pude medir."
        return f"{nombre} está usando aproximadamente {_mb_o_gb(cantidad)} de RAM."
    top = consumo[:3]
    frase = (f"Estás usando {_gb(total - libre)} de RAM de {_gb(total)}; te quedan {_gb(libre)} libres.")
    if top:
        frase += " Lo que más ocupa: " + ", ".join(f"{_bonito(n)} con {_mb_o_gb(v)}" for n, v in top) + "."
    return frase


def handle_estado_pc(args=None, context=None):
    return "SAY::" + respuesta((args or {}).get("texto") or "ram")


register_tool(
    "estado_pc",
    {"type": "function", "function": {
        "name": "estado_pc",
        "description": "Tells how much RAM, disk space or CPU the computer is using and which programs use the most.",
        "parameters": {"type": "object", "properties": {
            "texto": {"type": "string", "description": "What the user asked (ram, disco, cpu)."}},
            "required": ["texto"]}}},
    handle_estado_pc,
    aliases=["system_status", "uso_ram", "memoria_ram", "espacio_disco", "procesos"],
    # «ramo» / «rama»: así oyó Nemotron «RAM» (logs del 12-dic).
    patterns=[rf"^\W*(?P<texto>{_RAM_PROPIA}.*)",
              r"^\W*(?P<texto>(?:(?:podr[ií]as?|puedes)\s+)?(?:revisa|revisar|consulta|consultar) "
              r"(?:el )?espacio (?:libre )?(?:en|del) disco)(?:,? por favor)?\W*$",
              r"^\W*(?P<texto>c[oó]mo (?:est[aá]|va) (?:el|mi) (?:computador[a]?|pc|port[aá]til|equipo))\W*$",
              r"(?P<texto>.*\bqu[eé]\b.*\b(?:est[aá]|estaba|esta)\s+(?:ocupando|gastando|consumiendo|usando|chupando)\b"
              r".*\b(?:ram[ao]?|memoria|cpu|procesador|disco|espacio)\b.*)",
              r"(?P<texto>.*\bcu[aá]nt[oa]s?\s+(?:ram[ao]?|memoria|disco|espacio)\b.*)",
              r"(?P<texto>.*\bqu[eé]\s+(?:procesos|programas)\s+(?:se\s+)?(?:est[aá]n|hay)\b.*)"],
)
