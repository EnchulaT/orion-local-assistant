"""RSS de Orión y sus descendientes en Linux, sin enumerar otros usuarios."""
import os
from pathlib import Path


def memoria(pid):
    campos = {}
    for linea in Path(f"/proc/{pid}/status").read_text(errors="replace").splitlines():
        clave, _, valor = linea.partition(":")
        if clave in ("VmRSS", "VmHWM", "RssAnon", "RssFile"):
            campos[clave] = round(int(valor.split()[0]) / 1024, 1)
    return campos


def _propio(nombre, args):
    """No imputar el navegador o Spotify al presupuesto al abrirlos por voz."""
    return (nombre in {"llama-server", "piper", "ffmpeg", "yt-dlp", "zenity", "ssh", "tailscale"} or
            any(Path(a).name == "ventana_culebrita.py" for a in args[1:3]))


def procesos():
    """RSS de Orión, sus motores y la ventana, con los subprocesos de WebKit."""
    raiz = os.getpid()
    pendientes, vistos, filas = [(raiz, False)], set(), []
    while pendientes:
        pid, comprobar = pendientes.pop()
        if pid in vistos:
            continue
        vistos.add(pid)
        try:
            proc = Path(f"/proc/{pid}")
            nombre = (proc / "comm").read_text(errors="replace").strip()
            if comprobar or nombre == "llama-server":
                args = (proc / "cmdline").read_bytes().decode(errors="replace").split("\0")
                if comprobar and not _propio(nombre, args):
                    continue
                if nombre == "llama-server" and "-m" in args:
                    nombre = Path(args[args.index("-m") + 1]).stem
                elif "python" in nombre and comprobar:
                    nombre = "Ventana de Orión"
            if pid == raiz:
                nombre = "Orión · Python"
            rss = memoria(pid).get("VmRSS")
            if rss is not None:
                filas.append({"pid": pid, "nombre": nombre, "rss_mib": rss})
            for hijos in (proc / "task").glob("*/children"):
                try:
                    pendientes.extend((int(h), pid == raiz) for h in hijos.read_text().split())
                except OSError:
                    continue
        except (OSError, ValueError, IndexError):
            continue
    return filas
