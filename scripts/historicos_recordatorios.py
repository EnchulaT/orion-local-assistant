#!/usr/bin/env python3
"""Ver los recordatorios ya completados y recuperar uno (D10). Verlos no reactiva nada.

    ./venv/bin/python scripts/historicos_recordatorios.py               # listar
    ./venv/bin/python scripts/historicos_recordatorios.py restaurar ID  # vuelve a pendientes, sin sonar
"""
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)

from core.agenda_sqlite import abrir_almacen  # noqa: E402
from core.config import load_config  # noqa: E402


def main(argv):
    os.chdir(RAIZ)
    almacen = abrir_almacen(load_config()["recordatorios_archivo"])
    if len(argv) == 2 and argv[0] == "restaurar":
        if not almacen.restaurar(argv[1]):
            sys.exit(f"No hay un completado con id {argv[1]}.")
        print("Restaurado: vuelve a estar pendiente.")
    elif not argv:
        for r in almacen.historicos():
            print(f"{r.id}  {r.creado[:10]}  {r.cuando or 'sin fecha':16}  {r.texto}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
