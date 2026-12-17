"""Auditoría 2026-12-17: transición a red medida a media descarga, presupuesto exacto y reintentos sin progreso."""
import io

import pytest

from core import descargador as d

TAM = 3 * d.BLOQUE


class Flujo(io.BytesIO):
    def __init__(self, n, alleer=None):
        super().__init__(b"x" * n)
        self.alleer = alleer

    def read(self, n=-1):
        if self.alleer:
            self.alleer()
        return super().read(n)


def descarga(tmp_path, abrir, **kw):
    kw.setdefault("tam", TAM)
    kw.setdefault("medida", lambda: False)
    kw.setdefault("dormir", lambda s: None)
    kw.setdefault("intervalo_medida_s", 0)
    return d.Descarga("http://x/m", tmp_path / "m.gguf", abrir=abrir, **kw)


def test_cambio_a_red_medida_a_media_descarga_pausa_y_conserva_el_parcial(tmp_path):
    estado = {"medida": False, "bloques": 0}

    def tras_bloque():
        estado["bloques"] += 1
        if estado["bloques"] == 1:           # la red pasa a medida justo después de recibir el primer bloque
            estado["medida"] = True

    peticiones = []

    def abrir(url, cab, t):
        peticiones.append(cab.get("Range"))
        return 200, {"content-length": str(TAM)}, Flujo(TAM, tras_bloque)

    dl = descarga(tmp_path, abrir, medida=lambda: estado["medida"])
    with pytest.raises(d.SinPermisoDeDatos):
        dl.bajar()
    assert (tmp_path / "m.gguf.part").stat().st_size == d.BLOQUE      # solo el bloque previo al cambio
    assert len(peticiones) == 1                                       # y no se pidió nada más
    with pytest.raises(d.SinPermisoDeDatos):                          # mientras siga medida, tampoco se reanuda
        dl.bajar()
    assert len(peticiones) == 1


def test_red_desconocida_se_puede_tratar_como_medida(tmp_path):
    dl = descarga(tmp_path, lambda *a: (200, {}, Flujo(TAM)), medida=lambda: None, medida_desconocida_permite=False)
    with pytest.raises(d.SinPermisoDeDatos):
        dl.bajar()


def test_presupuesto_de_un_byte_no_se_supera(tmp_path):
    pres = d.Presupuesto(tmp_path / "p.json", limite=1)
    dl = descarga(tmp_path, lambda *a: (200, {"content-length": str(TAM)}, Flujo(TAM)),
                  medida=lambda: True, permitir_medida=True, presupuesto=pres)
    with pytest.raises(d.SinPermisoDeDatos):
        dl.bajar()
    assert (tmp_path / "m.gguf.part").stat().st_size == 1 and pres.usado() == 1


def test_presupuesto_cero_es_cero_y_none_es_ilimitado(tmp_path):
    assert d.Presupuesto(tmp_path / "a.json", limite=0).restante() == 0
    assert d.Presupuesto(tmp_path / "b.json", limite=None).restante() is None


def test_cierres_prematuros_sin_avance_cuentan_como_intentos(tmp_path):
    n = {"v": 0}

    def abrir(url, cab, t):
        n["v"] += 1
        return 200, {"content-length": "20"}, Flujo(0)

    dl = d.Descarga("http://x/m", tmp_path / "m.gguf", tam=20, abrir=abrir, medida=lambda: False,
                    dormir=lambda s: None, max_intentos=2)
    with pytest.raises(d.DescargaError):
        dl.bajar()
    assert n["v"] == 2
