"""Limpia los recordatorios ya guardados: quita «por favor», «recuérdame que», horas sueltas y los pasa
a nota corta con el LLM. Los que quedan vacíos se tachan.

Uso:
    ./venv/bin/python scripts/limpiar_recordatorios.py            # solo muestra antes → después
    ./venv/bin/python scripts/limpiar_recordatorios.py --aplicar  # guarda (antes copia a .bak)
"""
import datetime as dt
import os
import shutil
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from core.config import load_config  # noqa: E402
from core.agenda_sqlite import abrir_almacen
from core.recordatorios import interpretar, sintetizar_texto  # noqa: E402


def limpiar(almacen, llamar, ahora):
    """[(id, antes, despues)] por cada recordatorio activo. despues es None si se tacha.

    No toca cuándo, app, al_volver ni al_hablar: solo el texto (y `hecho`, si queda vacío).
    """
    cambios = []
    for r in almacen.activos():
        base = interpretar(r.texto, ahora).texto
        if not base:
            almacen.marcar(r.id, motivo="limpieza", hecho=True)
            cambios.append((r.id, r.texto, None))
            continue
        despues = sintetizar_texto(base, llamar) or r.texto
        if despues != r.texto:
            almacen.marcar(r.id, motivo="limpieza", texto=despues, original=r.texto)
        cambios.append((r.id, r.texto, despues))
    return cambios


def _main(argv):
    from tools.recordatorios import _llamar_llm

    aplicar = "--aplicar" in argv
    cfg = load_config()
    ruta = cfg.get("recordatorios_archivo", "recordatorios.db")
    llamar = _llamar_llm(types.SimpleNamespace(config=cfg))
    ahora = dt.datetime.now()
    if aplicar:
        if os.path.exists(ruta):
            shutil.copy2(ruta, ruta + ".bak")
        cambios = limpiar(abrir_almacen(ruta), llamar, ahora)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            # Se copian la agenda y, si aún no se importó, su JSON: el ensayo no escribe en la real.
            for origen in (ruta, os.path.splitext(ruta)[0] + ".json"):
                if os.path.exists(origen):
                    shutil.copy2(origen, tmp)
            cambios = limpiar(abrir_almacen(os.path.join(tmp, os.path.basename(ruta))), llamar, ahora)
    for _id, antes, despues in cambios:
        if despues != antes:
            print(f"{antes} → {despues if despues is not None else '(se tacha)'}")
    print(f"{len(cambios)} recordatorios revisados" + ("" if aplicar else " (en seco; usa --aplicar para guardar)"))


if __name__ == "__main__":
    _main(sys.argv[1:])
