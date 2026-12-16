"""Corpus de tus turnos reales (opt-in: `guardar_turnos_dir` en la config).

Cada turno aceptado se copia como WAV con su hora en el nombre y una línea JSON en turnos.jsonl:
{"archivo", "texto", "motor", "fecha"}. Sirve para medir el WER con tu voz (benchmarks/wer_turnos.py)
y corregir el texto a mano (benchmarks/revisar_turnos.py). Es tu voz: la carpeta no va a git.
"""
import datetime
import json
import shutil
from pathlib import Path

_avisado = False


def _marcar_avisado():
    global _avisado
    _avisado = True


def guardar_turno(carpeta, ruta_wav, texto, motor, ahora=None):
    """True si quedó guardado. Sin carpeta no hace nada; si no puede escribir, avisa y devuelve False."""
    if not carpeta:
        return False
    ahora = ahora or datetime.datetime.now()
    try:
        dir_turnos = Path(carpeta)
        dir_turnos.mkdir(parents=True, exist_ok=True)
        base = ahora.strftime("%Y%m%d-%H%M%S")
        nombre, n = f"{base}.wav", 1
        while (dir_turnos / nombre).exists():   # dos turnos en el mismo segundo no se pisan
            nombre = f"{base}-{n}.wav"
            n += 1
        if isinstance(ruta_wav, bytes):
            (dir_turnos / nombre).write_bytes(ruta_wav)
        else:
            shutil.copyfile(ruta_wav, dir_turnos / nombre)
        linea = {"archivo": nombre, "texto": texto, "motor": motor, "fecha": ahora.isoformat(timespec="seconds")}
        with open(dir_turnos / "turnos.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        return True
    except OSError as e:
        if not _avisado:   # un aviso por proceso: sin permiso fallaría en cada turno
            print(f"[CORPUS] No pude guardar el turno en {carpeta}: {e}", flush=True)
            _marcar_avisado()
        return False
