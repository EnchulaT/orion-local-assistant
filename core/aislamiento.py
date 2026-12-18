"""J20: probar una herramienta nueva SIN efectos reales.

`probar(archivo, entradas)` ejecuta el archivo dentro de un sandbox del sistema operativo (bubblewrap) y SOLO
si el sandbox funciona: sin red (`--unshare-all`), sin procesos ni IPC del anfitrión, con el sistema de archivos
reducido a `/usr` de solo lectura, `core/`, `tools/` y `venv/` del proyecto de solo lectura, y un `/tmp` y un
`/work` en memoria (tmpfs con tope). Ni `$HOME`, ni `config.local.json`, ni tokens, ni la memoria existen para
la herramienta. El archivo se importa YA dentro del sandbox (un import malicioso no escapa). Además hay límites
de memoria, CPU, tamaño de archivo, tiempo de pared y de salida. Si bubblewrap falta o no puede crear el
espacio de nombres, NO se ejecuta nada: el informe queda con `abortado="sin_aislamiento"`.

Las entradas son sintéticas (`[{"funcion": "hora", "args": {}}]`). El `Informe` lleva la huella del código
probado para que J21 sepa que lo probado es lo que se incorpora.
"""
import hashlib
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
SALIDA_MAX = 256 * 1024
CARPETAS_CODIGO = ("core", "tools", "llm", "audio", "gui", "remoto", "ui", "cara", "venv")   # solo código: nada de modelos, logs ni datos
_BWRAP = {}


@dataclass
class Informe:
    resultados: list = field(default_factory=list)       # [{ok, valor|error}] por entrada, en orden
    abortado: str = ""                                   # «tiempo» | «proceso» | «import» | «salida» | «sin_aislamiento»
    aislado: bool = False                                # True solo si de verdad corrió dentro del sandbox
    huella: str = ""                                     # huella del código probado (J21 la compara)

    @property
    def todo_ok(self):
        return self.aislado and not self.abortado and bool(self.resultados) and all(r["ok"] for r in self.resultados)


def huella_texto(texto):
    return hashlib.sha256(texto.encode()).hexdigest()[:16]


def _base(tmpfs_mb=64):
    """Argumentos comunes de bwrap (sin la herramienta ni el comando)."""
    a = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv",
         "--setenv", "PATH", "/usr/bin", "--setenv", "LANG", "C.UTF-8",
         "--setenv", "HOME", "/work", "--setenv", "TMPDIR", "/tmp",
         "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
         # Arch: /lib64 -> usr/lib; Debian/Ubuntu: el cargador está en /usr/lib64
         "--symlink", "usr/lib64" if Path("/usr/lib64").is_dir() else "usr/lib", "/lib64",
         "--proc", "/proc", "--dev", "/dev",
         "--size", str(tmpfs_mb * 2**20), "--tmpfs", "/tmp", "--size", str(tmpfs_mb * 2**20), "--tmpfs", "/work"]
    for d in CARPETAS_CODIGO:
        if Path(RAIZ, d).is_dir():
            a += ["--ro-bind", f"{RAIZ}/{d}", f"{RAIZ}/{d}"]
    # Un Python instalado fuera de /usr (pyenv, uv, el de GitHub Actions) tiene que existir dentro
    for prefijo in sorted({sys.base_prefix, sys.prefix}):
        if not prefijo.startswith(("/usr/", RAIZ + "/")) and prefijo != "/usr" and Path(prefijo).is_dir():
            a += ["--ro-bind", prefijo, prefijo]
    return a


def disponible():
    """¿Puede crearse de verdad el sandbox? (se comprueba una vez)."""
    if "ok" not in _BWRAP:
        ok = False
        if shutil.which("bwrap"):
            try:
                p = subprocess.run(_base() + ["/usr/bin/true"], capture_output=True, timeout=10)
                ok = p.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                ok = False
        _BWRAP["ok"] = ok
    return _BWRAP["ok"]


def _limites(memoria_mb, cpu_s):
    import resource

    def f():
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        resource.setrlimit(resource.RLIMIT_FSIZE, (SALIDA_MAX * 4, SALIDA_MAX * 4))
        resource.setrlimit(resource.RLIMIT_CPU, (cpu_s + 5, cpu_s + 5))
    return f


def probar(archivo, entradas, memoria_mb=512, cpu_s=5, tiempo_s=15):
    try:
        codigo = Path(archivo).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return Informe(abortado="proceso")
    h = huella_texto(codigo)
    if not disponible():
        return Informe(abortado="sin_aislamiento", huella=h)
    prep = os.path.realpath(tempfile.mkdtemp(prefix="orion-aislado-"))
    try:
        (Path(prep) / "herramienta.py").write_text(codigo, encoding="utf-8")
        shutil.copy2(HIJO, Path(prep) / "hijo.py")
        salida = Path(prep) / "salida.json"
        cmd = _base() + ["--ro-bind", prep, "/herramienta", "--bind", str(salida), "/salida.json", "--chdir", "/work",
                         sys.executable, "-I", "/herramienta/hijo.py", "/herramienta/herramienta.py",
                         json.dumps(entradas), RAIZ, "/work", str(memoria_mb), str(cpu_s), "/salida.json"]
        salida.touch()
        try:
            p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               timeout=tiempo_s, preexec_fn=_limites(memoria_mb, cpu_s))
        except subprocess.TimeoutExpired:
            return Informe(abortado="tiempo", aislado=True, huella=h)
        if p.returncode != 0:
            return Informe(abortado="proceso", aislado=True, huella=h)
        if salida.stat().st_size > SALIDA_MAX:
            return Informe(abortado="salida", aislado=True, huella=h)
        try:
            resultados = json.loads(salida.read_text())
        except (ValueError, OSError):
            return Informe(abortado="proceso", aislado=True, huella=h)
        if len(resultados) == 1 and str(resultados[0].get("error", "")).startswith("import:") and len(entradas) != 1:
            return Informe(resultados, "import", True, h)
        return Informe(resultados, "", True, h)
    finally:
        shutil.rmtree(prep, ignore_errors=True)
