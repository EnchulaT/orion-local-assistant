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


def test_config_local_va_encima(tmp_path):
    (tmp_path / "config.json").write_text('{"text_model": "a", "tv_ip": "1.2.3.4"}', encoding="utf-8")
    (tmp_path / "config.local.json").write_text('{"tv_ip": "10.0.0.7"}', encoding="utf-8")
    config = load_config(tmp_path / "config.json")
    assert config["text_model"] == "a" and config["tv_ip"] == "10.0.0.7"


def test_aec_sin_la_fuente_de_pipewire_no_rompe_el_microfono(monkeypatch, capsys):
    import core.config as modulo
    monkeypatch.delenv("PULSE_SOURCE", raising=False)
    monkeypatch.setattr(modulo, "existe_fuente_pulse", lambda nombre: False)
    config = {**DEFAULT_CONFIG, "aec_enabled": True}
    aplicar_aec(config)
    assert config["aec_enabled"] is False and config["input_device"] is None
    assert "PULSE_SOURCE" not in __import__("os").environ and "[AEC]" in capsys.readouterr().out


def test_aplicar_aec(monkeypatch):
    import core.config as modulo
    monkeypatch.setattr(modulo, "existe_fuente_pulse", lambda nombre: True)
    monkeypatch.setattr(modulo, "existe_sumidero_pulse", lambda nombre: False)
    monkeypatch.delenv("PULSE_SOURCE", raising=False)
    monkeypatch.delenv("PULSE_SINK", raising=False)
    config = {**DEFAULT_CONFIG, "aec_enabled": True, "input_device": "mi_mic"}
    aplicar_aec(config)
    assert config["input_device"] == "mi_mic" and config["output_device"] == "default"   # modo monitor: «pulse» no abre
    import os
    assert os.environ["PULSE_SOURCE"] == "bmo_ec_source"
    # modo monitor: sin bmo_ec_sink no se fuerza la salida (usa la predeterminada)
    assert "PULSE_SINK" not in os.environ


def test_aplicar_aec_con_sumidero_propio_lo_usa(monkeypatch):
    import core.config as modulo
    monkeypatch.setattr(modulo, "existe_fuente_pulse", lambda nombre: True)
    monkeypatch.setattr(modulo, "existe_sumidero_pulse", lambda nombre: True)
    monkeypatch.delenv("PULSE_SINK", raising=False)
    config = {**DEFAULT_CONFIG, "aec_enabled": True}
    aplicar_aec(config)
    import os
    assert os.environ["PULSE_SINK"] == "bmo_ec_sink" and config["output_device"] == "pulse"
    os.environ.pop("PULSE_SINK")
