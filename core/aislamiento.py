"""J20: probar una herramienta nueva SIN efectos reales.

`probar(archivo, entradas)` lanza un proceso Python aparte (`-I`, entorno vacío, HOME y cwd en un directorio
temporal que se borra después) con límites de memoria y de CPU, un tiempo máximo de pared y, dentro, red, DNS,
subprocesos, borrado y escritura fuera del directorio temporal bloqueados. Las entradas son sintéticas
(`[{"funcion": "hora", "args": {}}]`). Un error, un bucle infinito o un uso excesivo de memoria dejan el
resultado en el `Informe`; el agente que llama nunca se ve afectado.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

RAIZ = str(Path(__file__).resolve().parent.parent)
HIJO = str(Path(__file__).with_name("_aislado_hijo.py"))


@dataclass
class Informe:
    resultados: list = field(default_factory=list)       # [{ok, valor|error}] por entrada, en orden
    abortado: str = ""                                   # «tiempo» | «proceso» | «import» si no se completó

    @property
    def todo_ok(self):
        return not self.abortado and bool(self.resultados) and all(r["ok"] for r in self.resultados)


def probar(archivo, entradas, memoria_mb=512, cpu_s=5, tiempo_s=15):
    tmp = tempfile.mkdtemp(prefix="orion-aislado-")
    tmp = os.path.realpath(tmp)
    try:
        try:
            p = subprocess.run([sys.executable, "-I", HIJO, str(Path(archivo).resolve()), json.dumps(entradas), RAIZ, tmp,
                                str(memoria_mb), str(cpu_s)],
                               capture_output=True, text=True, timeout=tiempo_s, cwd=tmp,
                               env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"})
        except subprocess.TimeoutExpired:
            return Informe(abortado="tiempo")
        if p.returncode != 0:
            return Informe(abortado="proceso")                # cayó por límite de CPU/memoria o señal
        try:
            resultados = json.loads(p.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            return Informe(abortado="proceso")
        if len(resultados) == 1 and str(resultados[0].get("error", "")).startswith("import:") and len(entradas) != 1:
            return Informe(resultados, "import")
        return Informe(resultados)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
