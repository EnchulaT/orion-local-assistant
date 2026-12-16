from io import BytesIO

from core.registro_sesion import registrar


def test_rafaga_intercalada_y_error_distinto(tmp_path):
    a = b"Expression 'capture.ready' failed in 'pa_linux_alsa.c'\n"
    b = b"ALSA lib otro error\r\n"
    ruta = tmp_path / "sesion.log"
    consola = BytesIO()
    registrar(BytesIO((a+b)*1000 + b"fallo distinto\n"), ruta, consola)
    datos = ruta.read_bytes()
    assert datos == consola.getvalue()
    assert datos.startswith(a+b+b"fallo distinto\n")
    assert b"999 repeticiones: " + a in datos
    assert b"999 repeticiones: " + b.rstrip() + b"\n" in datos


def test_rotacion_acota_incluso_lineas_sin_salto(tmp_path):
    ruta = tmp_path / "sesion.log"
    consola = BytesIO()
    registrar(BytesIO(b"A"*25000 + b"fin"), ruta, consola, limite=1000)
    assert len(list(tmp_path.iterdir())) == 3
    assert max(p.stat().st_size for p in tmp_path.iterdir()) <= 1000
    assert ruta.read_bytes().endswith(b"fin")
    assert consola.getvalue() == b"A"*25000 + b"fin"
