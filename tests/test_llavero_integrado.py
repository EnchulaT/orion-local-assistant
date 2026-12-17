"""J09 en el arranque: la configuración real está limpia y una clave escrita ahí se avisa sin imprimirla."""
import agent
from core.config import DEFAULT_CONFIG, load_config


def test_la_configuracion_real_no_guarda_credenciales():
    assert agent.avisar_claves_en_config(load_config()) == []
    assert agent.avisar_claves_en_config(DEFAULT_CONFIG) == []


def test_una_clave_en_la_configuracion_se_avisa_con_la_ruta_y_no_con_el_valor(capsys):
    cfg = {"deepseek": {"api_key": "sk-abcdefghijklmnopqrstuvwxyz123456"}, "otra": "llavero:deepseek"}
    rutas = agent.avisar_claves_en_config(cfg)
    salida = capsys.readouterr().out
    assert rutas == ["deepseek.api_key"]
    assert "deepseek.api_key" in salida and "abcdefghijkl" not in salida
