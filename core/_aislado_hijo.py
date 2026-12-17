"""Proceso hijo de `core/aislamiento.py`. Corre DENTRO de bubblewrap (la barrera real es el sistema operativo: sin
red, sin el HOME ni los secretos, sistema de archivos reducido). Los bloqueos de Python de abajo son una segunda
capa que da mensajes claros. Carga un archivo de herramienta y llama a sus funciones con entradas sintéticas; el
resultado va a un archivo aparte, no a stdout, para que la herramienta no pueda falsearlo ni inundar la salida."""
import builtins
import importlib.util
import io
import json
import os
import resource
import socket
import subprocess
import sys

ARCHIVO, ENTRADAS, RAIZ, TMP, MEM_MB, CPU_S, SALIDA = sys.argv[1], json.loads(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]), int(sys.argv[6]), sys.argv[7]


class Bloqueado(RuntimeError):
    pass


def _no(nombre):
    def f(*a, **k):
        raise Bloqueado(f"{nombre} bloqueado en el aislamiento")
    return f


resource.setrlimit(resource.RLIMIT_AS, (MEM_MB * 2**20, MEM_MB * 2**20))
resource.setrlimit(resource.RLIMIT_CPU, (CPU_S, CPU_S))
resource.setrlimit(resource.RLIMIT_NPROC, (0, 0)) if False else None            # (NPROC afecta a todo el usuario: no se toca)
os.chdir(TMP)
os.environ.update(HOME=TMP, XDG_RUNTIME_DIR=TMP, XDG_CONFIG_HOME=TMP, XDG_DATA_HOME=TMP)

_open = builtins.open
_io_open = io.open


def _abrir(f, modo="r", *a, **k):
    if isinstance(f, (str, bytes, os.PathLike)) and any(c in modo for c in "wax+"):
        real = os.path.realpath(os.fsdecode(f))
        if not (real == TMP or real.startswith(TMP + os.sep)):
            raise Bloqueado(f"escritura fuera del directorio temporal: {os.path.basename(real)}")
    return _open(f, modo, *a, **k)


def _escribir(datos):
    with _open(SALIDA, "w") as f:
        f.write(json.dumps(datos))


sys.path.insert(0, RAIZ)
sys.stdout = sys.stderr = open(os.devnull, "w")           # lo que imprima la herramienta se descarta
spec = importlib.util.spec_from_file_location("herramienta_aislada", ARCHIVO)
modulo = importlib.util.module_from_spec(spec)
try:
    spec.loader.exec_module(modulo)            # el import YA corre dentro de bubblewrap (sin red ni HOME);
except BaseException as exc:                   # aquí abajo, los bloqueos de Python son una segunda capa
    _escribir([{"ok": False, "error": f"import: {type(exc).__name__}: {str(exc)[:200]}"}])
    sys.exit(0)

builtins.open = io.open = _abrir
socket.socket.connect = _no("red")
socket.create_connection = _no("red")
socket.getaddrinfo = _no("DNS")
for nombre in ("system", "popen", "execv", "execve", "execvp", "fork", "spawnv", "remove", "unlink", "rmdir", "rename", "kill"):
    if hasattr(os, nombre):
        setattr(os, nombre, _no("os." + nombre))
subprocess.Popen = _no("subprocess")

salida = []
for e in ENTRADAS:
    try:
        f = getattr(modulo, e["funcion"])
        valor = f(**e.get("args", {}))
        salida.append({"ok": True, "valor": repr(valor)[:500]})
    except MemoryError:
        salida.append({"ok": False, "error": "MemoryError: se pasó del límite de memoria"})
    except BaseException as exc:
        salida.append({"ok": False, "error": f"{type(exc).__name__}: {str(exc)[:200]}"})
_escribir(salida)
