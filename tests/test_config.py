import json
import re
from pathlib import Path

from core.config import DEFAULT_CONFIG, aplicar_aec, load_config

RAIZ = Path(__file__).resolve().parents[1]


def test_toda_clave_que_lee_el_agente_esta_en_default_config():
    """El agente lee CURRENT_CONFIG["clave"] sin respaldo: una clave que falte aquí revienta al usarse."""
    texto = (RAIZ / "agent.py").read_text(encoding="utf-8")
    claves = set(re.findall(r'CURRENT_CONFIG(?:\["|\.get\(")([a-z0-9_]+)"', texto))
    claves |= {f"{m}_dir" for m in ("parakeet", "nemotron")}      # se arman con f"{motor}_dir"
    assert claves and not claves - set(DEFAULT_CONFIG)


def test_config_json_del_repo_solo_trae_claves_conocidas():
    usuario = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
    assert not set(usuario) - set(DEFAULT_CONFIG)


def test_load_config_mezcla_y_aguanta_json_roto(tmp_path, capsys):
    ruta = tmp_path / "config.json"
    ruta.write_text('{"text_model": "otro"}', encoding="utf-8")
    config = load_config(ruta)
    assert config["text_model"] == "otro" and set(config) == set(DEFAULT_CONFIG)
    ruta.write_text('{"text_model": "otro",}', encoding="utf-8")
    assert load_config(ruta) == DEFAULT_CONFIG
    assert "CONFIG ERROR" in capsys.readouterr().out
    assert load_config(tmp_path / "no_existe.json") == DEFAULT_CONFIG


def test_aplicar_aec(monkeypatch):
    monkeypatch.delenv("PULSE_SOURCE", raising=False)
    config = {**DEFAULT_CONFIG, "aec_enabled": True, "input_device": "mi_mic"}
    aplicar_aec(config)
    assert config["input_device"] == "mi_mic" and config["output_device"] == "pulse"
    import os
    assert os.environ["PULSE_SOURCE"] == "bmo_ec_source"
