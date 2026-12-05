import datetime
import json

from core.corpus_turnos import guardar_turno

AHORA = datetime.datetime(2026, 12, 4, 19, 30, 5)


def _wav(ruta):
    ruta.write_bytes(b"RIFFfake")
    return ruta


def test_copia_el_wav_y_anota_la_linea(tmp_path):
    origen = _wav(tmp_path / "input.wav")
    carpeta = tmp_path / "turnos"
    assert guardar_turno(str(carpeta), str(origen), "hola bmo", "Nemotron", ahora=AHORA) is True
    assert (carpeta / "20261204-193005.wav").read_bytes() == b"RIFFfake"
    lineas = (carpeta / "turnos.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lineas) == 1
    dato = json.loads(lineas[0])
    assert dato["archivo"] == "20261204-193005.wav"
    assert dato["texto"] == "hola bmo"
    assert dato["motor"] == "Nemotron"
    assert dato["fecha"].startswith("2026-12-04T19:30:05")


def test_no_pisa_un_turno_del_mismo_segundo(tmp_path):
    origen = _wav(tmp_path / "input.wav")
    carpeta = str(tmp_path / "turnos")
    guardar_turno(carpeta, str(origen), "uno", "whisper", ahora=AHORA)
    guardar_turno(carpeta, str(origen), "dos", "whisper", ahora=AHORA)
    lineas = (tmp_path / "turnos" / "turnos.jsonl").read_text(encoding="utf-8").splitlines()
    archivos = [json.loads(x)["archivo"] for x in lineas]
    assert len(set(archivos)) == 2
    assert all((tmp_path / "turnos" / a).exists() for a in archivos)


def test_carpeta_vacia_no_hace_nada(tmp_path):
    origen = _wav(tmp_path / "input.wav")
    assert guardar_turno("", str(origen), "hola", "whisper", ahora=AHORA) is False
    assert list(tmp_path.iterdir()) == [origen]


def test_sin_permiso_devuelve_false(tmp_path):
    origen = _wav(tmp_path / "input.wav")
    bloqueo = tmp_path / "archivo"
    bloqueo.write_text("no soy carpeta")
    assert guardar_turno(str(bloqueo), str(origen), "hola", "whisper", ahora=AHORA) is False


def test_avisa_una_sola_vez_si_no_puede_escribir(tmp_path, capsys, monkeypatch):
    import core.corpus_turnos as ct
    monkeypatch.setattr(ct, "_avisado", False)
    origen = _wav(tmp_path / "input.wav")
    bloqueo = tmp_path / "archivo"
    bloqueo.write_text("no soy carpeta")
    guardar_turno(str(bloqueo), str(origen), "uno", "whisper", ahora=AHORA)
    guardar_turno(str(bloqueo), str(origen), "dos", "whisper", ahora=AHORA)
    assert capsys.readouterr().out.count("[CORPUS]") == 1
