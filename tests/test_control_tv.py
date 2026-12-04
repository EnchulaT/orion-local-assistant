"""La TV se configura en config.local.json; sin configurar, sus tools lo dicen en vez de fallar."""
import tools.mis_tools.control_tv as tv


def test_sin_configurar_avisa(monkeypatch):
    monkeypatch.setattr(tv, "_red", lambda: ("", "", ""))
    for herramienta in (tv.tv_encender, tv.tv_apagar, tv.tv_subir_volumen, tv.tv_bajar_volumen):
        assert "config.local.json" in herramienta()
    assert "config.local.json" in tv.tv_abrir_app(app="netflix")
    assert "config.local.json" in tv.tv_fijar_volumen(nivel=10)


def test_broadcast_por_defecto(monkeypatch):
    monkeypatch.setattr(tv, "load_config", lambda ruta: {"tv_ip": "192.168.0.40", "tv_mac": "aa:bb:cc:dd:ee:ff"})
    assert tv._red() == ("192.168.0.40", "aa:bb:cc:dd:ee:ff", "192.168.0.255")
