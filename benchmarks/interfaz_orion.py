"""Prueba de navegador con respuestas ficticias. Usa Chrome del sistema, Playwright y el certificado local."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
import io

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
from remoto.servidor import Servidor
from ui.tablero import Tablero
from core.latency import TurnLatency
from core.bitacora import guardar, registro
from scripts.demo_orion import pagina


def ejemplo(ruta, texto, herramienta, permiso):
    lat = TurnLatency()
    lat.mark("inicio", 0)
    lat.mark("fin_habla", 2)
    lat.mark("stt_cierre", 2.35)
    lat.mark("stt_listo", 2.52)
    lat.mark("tts_primer_audio", 2.93)
    lat.set_ruta("atajo")
    accion = {"nombre": herramienta, "permiso": permiso, "args": {}, "resultado": "SAY", "ms": 17}
    guardar(ruta, registro(lat, "WAKE", texto, "Nemotron", "completo", [accion]))


def main():
    os.chdir(RAIZ)
    directorio = Path(tempfile.mkdtemp(prefix="prueba-orion-"))
    ruta = directorio / "turnos.jsonl"
    ejemplo(ruta, "¿Qué tengo pendiente?", "listar_recordatorios", "lectura")
    ejemplo(ruta, "Recuérdame el viernes comprar leche", "crear_recordatorio", "pantalla")
    ejemplo(ruta, "¿Qué hora es?", "get_time", "lectura")
    tablero = Tablero(0, ruta).iniciar()
    movil = Servidor(0, lambda _: "Respuesta de prueba. Son las cinco.", lambda _: "", lambda _: None)
    try:
        with redirect_stdout(io.StringIO()):
            movil.iniciar()
        (directorio / "demo.html").write_text(pagina(), encoding="utf-8")
        env = dict(os.environ, PORTAL=movil.url, TABLERO=f"http://127.0.0.1:{tablero.httpd.server_port}",
                   SALIDA=str(directorio))
        subprocess.run(["node", "benchmarks/interfaz_orion.cjs"], env=env, check=True, timeout=70)
        print("Pruebas de navegador correctas. Capturas de ejemplos ficticios en", directorio)
    finally:
        movil.detener()
        tablero.detener()


if __name__ == "__main__":
    main()
