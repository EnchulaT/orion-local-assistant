import json
import logging
import subprocess
from pathlib import Path

import pytest

from core import llavero as lv

CLAVE = "sk-ABCDEFGHIJKLMNOP1234567890"


class Falso:
    """Un `secret-tool` simulado: guarda en un dict, o falla como el llavero cerrado."""
    def __init__(self, modo="ok"):
        self.modo, self.datos, self.llamadas = modo, {}, []

    def __call__(self, cmd, entrada=None):
        self.llamadas.append((cmd, entrada))
        if self.modo == "cerrado":
            return subprocess.CompletedProcess(cmd, 1, "", "Cannot autolaunch D-Bus without X11 $DISPLAY")
        servicio = cmd[cmd.index("service") + 1]
        if cmd[1] == "store":
            self.datos[servicio] = entrada
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[1] == "lookup":
            return subprocess.CompletedProcess(cmd, 0 if servicio in self.datos else 1, self.datos.get(servicio, "") + "\n" if servicio in self.datos else "", "")
        self.datos.pop(servicio, None)
        return subprocess.CompletedProcess(cmd, 0, "", "")


def test_j09_ida_y_vuelta_y_la_clave_no_viaja_en_los_argumentos():
    f = Falso()
    lv.guardar("deepseek", CLAVE, f)
    assert lv.obtener("deepseek", f) == CLAVE
    for cmd, _ in f.llamadas:
        assert CLAVE not in " ".join(cmd)                    # nunca en argv (se vería en `ps`)
    assert f.llamadas[0][1] == CLAVE                          # por la entrada estándar
    lv.borrar("deepseek", f)
    with pytest.raises(lv.ClaveAusente):
        lv.obtener("deepseek", f)


def test_j09_clave_ausente_y_llavero_cerrado_son_errores_distintos():
    with pytest.raises(lv.ClaveAusente):
        lv.obtener("nada", Falso())
    for operacion in (lambda f: lv.obtener("x", f), lambda f: lv.guardar("x", CLAVE, f), lambda f: lv.borrar("x", f)):
        with pytest.raises(lv.LlaveroCerrado):
            operacion(Falso("cerrado"))


def test_j09_los_errores_nunca_contienen_la_clave():
    f = Falso("cerrado")
    for hacer in (lambda: lv.guardar("deepseek", CLAVE, f), lambda: lv.obtener("deepseek", f)):
        with pytest.raises(lv.LlaveroError) as e:
            hacer()
        assert CLAVE not in str(e.value) and CLAVE not in repr(e.value)

    def explota(cmd, entrada=None):
        return subprocess.CompletedProcess(cmd, 3, "", f"fallo raro con {entrada}")     # el error trae la clave
    with pytest.raises(lv.LlaveroError) as e:
        lv.guardar("deepseek", CLAVE, explota)
    assert CLAVE not in str(e.value)


def test_j09_sin_secret_tool_o_con_timeout_se_trata_como_llavero_cerrado(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    with pytest.raises(lv.LlaveroCerrado, match="no está instalado"):
        lv.obtener("x")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("secret-tool", 10)))
    with pytest.raises(lv.LlaveroCerrado, match="no respondió"):
        lv.obtener("x")


def test_j09_ocultar_tapa_la_clave_en_registros(caplog):
    texto = f"llamada a la API con {CLAVE} falló; cabecera Authorization: {CLAVE}"
    limpio = lv.ocultar(texto, [CLAVE])
    assert CLAVE not in limpio and limpio.count("***") == 2
    assert CLAVE not in lv.ocultar(f"ghp_{'a' * 30}", []) and "ghp_" not in lv.ocultar(f"ghp_{'a' * 30}", [])
    logging.getLogger("x").warning(lv.ocultar(texto, [CLAVE]))
    assert CLAVE not in caplog.text


def test_j09_la_configuracion_no_guarda_claves_y_acepta_referencias_al_llavero():
    assert lv.sin_claves_en_config({"deepseek": {"api_key": CLAVE}, "ok": "hola"}) == ["deepseek.api_key"]
    assert lv.sin_claves_en_config({"token_remoto": "x" * 40}) == ["token_remoto"]
    assert lv.sin_claves_en_config({"deepseek": {"api_key": "llavero:deepseek"}, "nombre": "Orión", "api_key_vacia": ""}) == []
    assert lv.sin_claves_en_config({"lista": [{"password": "abcdefgh1234"}]}) == ["lista[0].password"]


def test_j09_resolver_referencias():
    f = Falso()
    lv.guardar("deepseek", CLAVE, f)
    assert lv.resolver("llavero:deepseek", f) == CLAVE and lv.resolver("texto normal", f) == "texto normal" and lv.resolver(5, f) == 5
    with pytest.raises(lv.ClaveAusente):
        lv.resolver("llavero:otra", f)


def test_j09_la_configuracion_real_del_proyecto_esta_limpia():
    from core.config import DEFAULT_CONFIG
    assert lv.sin_claves_en_config(DEFAULT_CONFIG) == []
    raiz = Path(__file__).resolve().parent.parent
    for nombre in ("config.json", "config.local.json"):
        ruta = raiz / nombre
        if ruta.exists():
            assert lv.sin_claves_en_config(json.loads(ruta.read_text())) == [], nombre
