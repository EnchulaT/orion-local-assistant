"""R19.d: el descargador contra un servidor HTTP local con archivos sintéticos (nada de internet ni datos móviles)."""
import hashlib
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import descargador as d

DATOS = bytes(range(256)) * 4000            # ~1 MB
SHA = hashlib.sha256(DATOS).hexdigest()


class Servidor:
    def __init__(self, datos=DATOS):
        self.datos, self.modo, self.peticiones, self.cortar_en = datos, "normal", [], None
        self.etag = '"v1"'
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.peticiones.append(self.headers.get("Range"))
                if outer.modo == "500":
                    self.send_response(503); self.send_header("Retry-After", "0"); self.end_headers(); return
                if outer.modo == "404":
                    self.send_response(404); self.end_headers(); return
                rango = self.headers.get("Range")
                datos = outer.datos
                if rango and outer.modo != "ignora":
                    ini = int(rango.split("=")[1].split("-")[0])
                    if ini >= len(datos):
                        self.send_response(416); self.send_header("Content-Range", f"bytes */{len(datos)}"); self.end_headers(); return
                    self.send_response(206)
                    fin = len(datos) - 1
                    ini_dicho = ini + 1 if outer.modo == "rango_mal" else ini
                    self.send_header("Content-Range", f"bytes {ini_dicho}-{fin}/{len(datos)}")
                    cuerpo = datos[ini:]
                else:
                    self.send_response(200)
                    cuerpo = datos
                self.send_header("Content-Length", str(len(cuerpo)))
                self.send_header("ETag", outer.etag)
                self.end_headers()
                if outer.cortar_en is not None:
                    n, outer.cortar_en = outer.cortar_en, None
                    self.wfile.write(cuerpo[:n]); self.wfile.flush()
                    self.connection.close()
                    return
                self.wfile.write(cuerpo)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/m.gguf"

    def cerrar(self):
        self.httpd.shutdown()


@pytest.fixture
def srv():
    s = Servidor()
    yield s
    s.cerrar()


def descarga(srv, tmp_path, **kw):
    kw.setdefault("tam", len(DATOS)); kw.setdefault("sha", SHA)
    kw.setdefault("medida", lambda: False); kw.setdefault("dormir", lambda s: None)
    return d.Descarga(srv.url, tmp_path / "m.gguf", **kw)


def test_descarga_completa_y_verifica(srv, tmp_path):
    descarga(srv, tmp_path).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS and not (tmp_path / "m.gguf.part").exists()


def test_corte_a_la_mitad_se_reanuda_con_206_y_content_range(srv, tmp_path):
    srv.cortar_en = 300_000
    descarga(srv, tmp_path).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS
    assert srv.peticiones[0] is None and srv.peticiones[1].startswith("bytes=") and srv.peticiones[1] != "bytes=0-"


def test_reanuda_un_parcial_de_otra_sesion(srv, tmp_path):
    (tmp_path / "m.gguf.part").write_bytes(DATOS[:123_456])
    descarga(srv, tmp_path).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS and srv.peticiones == ["bytes=123456-"]


def test_servidor_que_ignora_range_no_corrompe_el_parcial(srv, tmp_path):
    srv.modo = "ignora"
    (tmp_path / "m.gguf.part").write_bytes(DATOS[:50_000])
    descarga(srv, tmp_path).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS            # reinició desde cero, no anexó un 200 completo


def test_content_range_que_no_coincide_se_rechaza(srv, tmp_path):
    srv.modo = "rango_mal"
    (tmp_path / "m.gguf.part").write_bytes(DATOS[:50_000])
    d_ = descarga(srv, tmp_path)
    srv.modo = "rango_mal"
    # el servidor miente en el rango reanudado: se reinicia el parcial; al pedir de cero (sin Range) responde bien
    d_.bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS


def test_parcial_ya_completo_con_416(srv, tmp_path):
    (tmp_path / "m.gguf.part").write_bytes(DATOS)
    descarga(srv, tmp_path).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS


def test_hash_malo_se_descarta_y_se_agota_el_intento(srv, tmp_path):
    with pytest.raises(d.DescargaError):
        descarga(srv, tmp_path, sha="0" * 64, max_hash=2).bajar()
    assert not (tmp_path / "m.gguf").exists() and not (tmp_path / "m.gguf.part").exists()


def test_archivo_ya_completo_no_se_vuelve_a_descargar(srv, tmp_path):
    (tmp_path / "m.gguf").write_bytes(DATOS)
    descarga(srv, tmp_path).bajar()
    assert srv.peticiones == []


def test_errores_definitivos_no_se_reintentan_y_los_transitorios_si(srv, tmp_path):
    srv.modo = "404"
    with pytest.raises(d.Definitivo):
        descarga(srv, tmp_path).bajar()
    assert len(srv.peticiones) == 1
    srv.modo = "500"
    esperas = []
    with pytest.raises(d.DescargaError):
        descarga(srv, tmp_path, max_intentos=3, dormir=esperas.append).bajar()
    assert len(esperas) == 2


def test_espera_progresiva_crece_y_tiene_tope():
    e = [d.espera_progresiva(i, azar=lambda: 1.0) for i in range(1, 12)]
    assert e[:4] == [2, 4, 8, 16] and max(e) == 300 and e == sorted(e)


def test_una_segunda_instancia_no_arranca_ni_toca_el_parcial(srv, tmp_path):
    ocupado = threading.Event(); seguir = threading.Event()

    def abrir_lento(url, cab, t):
        ocupado.set(); seguir.wait(5)
        return d.abrir_urllib(url, cab, t)
    primera = descarga(srv, tmp_path, abrir=abrir_lento)
    hilo = threading.Thread(target=primera.bajar); hilo.start()
    assert ocupado.wait(5)
    with pytest.raises(d.YaEnCurso):
        descarga(srv, tmp_path).bajar()
    seguir.set(); hilo.join(10)
    assert (tmp_path / "m.gguf").read_bytes() == DATOS


def test_conexion_medida_no_descarga_y_conserva_el_parcial(srv, tmp_path):
    (tmp_path / "m.gguf.part").write_bytes(DATOS[:1000])
    with pytest.raises(d.SinPermisoDeDatos):
        descarga(srv, tmp_path, medida=lambda: True).bajar()
    assert srv.peticiones == [] and (tmp_path / "m.gguf.part").stat().st_size == 1000
    descarga(srv, tmp_path, medida=lambda: True, permitir_medida=True).bajar()     # con permiso expreso, sí


def test_presupuesto_de_datos_corta_a_media_descarga_y_reanuda_al_dia_siguiente(srv, tmp_path):
    dia = {"v": __import__("datetime").date(2026, 12, 17)}
    pres = d.Presupuesto(tmp_path / "datos.json", limite=300_000, hoy=lambda: dia["v"])
    with pytest.raises(d.SinPermisoDeDatos):
        descarga(srv, tmp_path, medida=lambda: True, permitir_medida=True, presupuesto=pres).bajar()
    parcial = (tmp_path / "m.gguf.part").stat().st_size
    assert parcial == 300_000 and pres.restante() == 0     # el tope se respeta al byte
    for k in range(18, 25):                                 # con 300 kB por día, el megabyte tarda unos días
        dia["v"] = __import__("datetime").date(2026, 12, k)
        try:
            descarga(srv, tmp_path, medida=lambda: True, permitir_medida=True, presupuesto=pres).bajar()
            break
        except d.SinPermisoDeDatos:
            assert pres.usado() <= 300_000
    assert (tmp_path / "m.gguf").read_bytes() == DATOS


def test_pausa_y_reanudacion(srv, tmp_path):
    ctl = d.Control(tmp_path / "pausa")
    ctl.pausar()
    with pytest.raises(d.Pausada):
        descarga(srv, tmp_path, control=ctl).bajar()
    assert srv.peticiones == []
    ctl.reanudar()
    (tmp_path / "pausa").write_text("")
    with pytest.raises(d.Pausada):                    # la bandera en disco también pausa
        descarga(srv, tmp_path, control=ctl).bajar()
    (tmp_path / "pausa").unlink()
    descarga(srv, tmp_path, control=ctl).bajar()
    assert (tmp_path / "m.gguf").read_bytes() == DATOS


def test_velocidad_actual_promedio_y_tiempo_restante():
    t = {"v": 0.0}
    v = d.Velocidad(reloj=lambda: t["v"], ventana_s=10)
    for _ in range(5):
        v.sumar(1_000_000); t["v"] += 1.0
    assert v.promedio() == pytest.approx(1_000_000, rel=0.01) and v.actual() > 0
    assert v.restante_s(10_000_000) == pytest.approx(10, rel=0.5)


def test_cola_por_prioridad_luego_tamano_y_salta_lo_pausado(srv, tmp_path):
    ctl = d.Control(); 
    elementos = [{"destino": "grande", "tam": 9, "prioridad": 0}, {"destino": "chico", "tam": 1, "prioridad": 0},
                 {"destino": "urgente", "tam": 99, "prioridad": 5}]
    assert [e["destino"] for e in d.Cola(elementos).ordenados()] == ["urgente", "chico", "grande"]

    def fabricar(e):
        if e["destino"] == "chico":
            ctl.pausar()
        return d.Descarga(srv.url, tmp_path / (e["destino"] + ".gguf"), tam=len(DATOS), sha=SHA, medida=lambda: False,
                          control=ctl if e["destino"] == "chico" else None)
    r = d.Cola(elementos).correr(fabricar)
    assert r == {"urgente": "completo", "chico": "pausada", "grande": "completo"}


def test_conexion_medida_detecta_la_ruta_por_defecto():
    class R:
        def __init__(self, s): self.stdout = s

    def ejecutar(cmd, **k):
        return R("default via 192.168.1.1 dev enp3s0 proto dhcp\n") if cmd[0] == "ip" else R("yes (guessed)\n" if "wlan0" in cmd else "no\n")
    assert d.conexion_medida(ejecutar) is False
    def movil(cmd, **k):
        return R("default via 10.0.0.1 dev wlan0\n") if cmd[0] == "ip" else R("yes (guessed)\n")
    assert d.conexion_medida(movil) is True
    def roto(cmd, **k):
        raise FileNotFoundError
    assert d.conexion_medida(roto) is None
