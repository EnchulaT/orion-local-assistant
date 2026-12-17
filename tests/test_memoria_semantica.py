"""J05: recuperación semántica con retorno a FTS5, borrado y privacidad. Embebedor falso y determinista; el modelo real
solo se usa en una prueba que se salta si no está en disco."""
import sqlite3
import shutil
from pathlib import Path

import numpy as np
import pytest

from core import memoria_larga as ml
from core import memoria_semantica as ms


class Falso:
    """Vectores a mano: cada tema es un eje, para saber exactamente qué debe salir."""
    TEMAS = {"perro": 0, "mascota": 0, "doctor": 1, "médico": 1, "wifi": 2, "clave": 2}

    def __init__(self):
        self.disponible, self.llamadas = True, 0

    def listo(self):
        return self.disponible

    def vectores(self, textos, consulta=False, timeout=5.0):
        self.llamadas += 1
        if not self.disponible:
            return None
        v = np.zeros((len(textos), 8), dtype=np.float32)
        for k, t in enumerate(textos):
            for palabra, eje in self.TEMAS.items():
                if palabra in t.lower():
                    v[k, eje] += 1
            v[k, 7] = 0.01
        return v / np.linalg.norm(v, axis=1, keepdims=True)


@pytest.fixture
def base(tmp_path):
    ruta = tmp_path / "m.db"
    emb = Falso()
    ind = ms.Indice(ruta, emb, "falso-1")
    ml.usar_semantica(None)
    yield ruta, emb, ind
    ml.usar_semantica(None)


def guardar(ruta, *textos):
    for t in textos:
        ml.recordar(t, ruta=ruta)


def test_encuentra_por_significado_sin_palabras_en_comun(base):
    ruta, _, ind = base
    guardar(ruta, "Mi perro se llama Coco", "El doctor es Ríos", "La clave del wifi está en la nevera")
    assert ind.sincronizar() == 0
    assert ind.buscar("¿cómo se llama mi mascota?", 1) == ["Mi perro se llama Coco"]
    assert ml.buscar_fts5("mi mascota", 1, ruta) == []          # FTS5 solo no entiende la paráfrasis


def test_buscar_de_memoria_larga_usa_el_indice_y_cae_a_fts5_sin_embebedor(base):
    ruta, emb, ind = base
    guardar(ruta, "Mi perro se llama Coco", "Mi cumpleaños es en marzo")
    ind.sincronizar()
    ml.usar_semantica(ind)
    assert ml.buscar("¿cómo se llama mi mascota?", 1, ruta) == ["Mi perro se llama Coco"]
    emb.disponible = False                                  # el servidor de embeddings no está: FTS5 como siempre
    assert ml.buscar("cumpleaños", 1, ruta) == ["Mi cumpleaños es en marzo"]
    assert ml.buscar("mascota", 3, ruta) == []              # y sin palabras en común FTS5 no inventa nada


def test_un_recuerdo_sin_vector_se_encuentra_por_fts5_hasta_que_se_indexa(base):
    ruta, _, ind = base
    guardar(ruta, "Mi perro se llama Coco")
    ind.sincronizar()
    ml.usar_semantica(ind)
    guardar(ruta, "La pelota roja está en el garaje")      # sin vector todavía (la notificación corre en otro hilo)
    assert "La pelota roja está en el garaje" in ml.buscar("pelota", 3, ruta)


def test_olvidar_borra_tambien_el_vector(base):
    ruta, _, ind = base
    guardar(ruta, "Mi perro se llama Coco", "El doctor es Ríos")
    ind.sincronizar()
    con = sqlite3.connect(ruta)
    assert con.execute("SELECT COUNT(*) FROM vectores").fetchone()[0] == 2
    assert ml.olvidar("coco", ruta) == 1
    assert con.execute("SELECT COUNT(*) FROM vectores").fetchone()[0] == 1
    assert ind.buscar("mascota", 3) == []                   # ya no hay nada de eso que recuperar


def test_texto_o_modelo_cambiado_se_reindexan(base):
    ruta, emb, ind = base
    guardar(ruta, "Mi perro se llama Coco")
    ind.sincronizar()
    otro = ms.Indice(ruta, emb, "falso-2")                  # otro modelo: los vectores viejos no valen
    assert len(otro.pendientes(sqlite3.connect(ruta))) == 1
    assert otro.buscar("mascota", 1) is None                # sin vectores de ESTE modelo: se usa FTS5
    otro.sincronizar()
    assert otro.buscar("mascota", 1) == ["Mi perro se llama Coco"]
    con = sqlite3.connect(ruta)
    con.execute("UPDATE hechos SET texto='Mi gato se llama Coco'"); con.commit()
    assert len(otro.pendientes(con)) == 1                  # cambió el texto: huella distinta


def test_umbral_frena_lo_ajeno(base):
    ruta, _, ind = base
    guardar(ruta, "Mi perro se llama Coco")
    ind.sincronizar()
    assert ind.buscar("¿qué hora es?", 3) == []


def test_visibilidad_caducados_sesion_y_operativos_no_salen(base):
    ruta, _, ind = base
    guardar(ruta, "Mi perro se llama Coco", "Mi perro come croquetas", "Mi perro es de la sesión")
    con = sqlite3.connect(ruta)
    con.execute("UPDATE hechos SET caduca=1 WHERE texto LIKE '%croquetas%'")
    con.execute("UPDATE hechos SET alcance='sesion', sesion='A' WHERE texto LIKE '%sesión%'"); con.commit()
    ind.sincronizar()
    assert ind.buscar("mascota", 5, sesion="B") == ["Mi perro se llama Coco"]
    assert set(ind.buscar("mascota", 5, sesion="A")) == {"Mi perro se llama Coco", "Mi perro es de la sesión"}


def test_sin_modelo_o_apagado_no_hay_indice(tmp_path):
    assert ms.crear({"memoria_larga": True, "memoria_semantica": True, "memoria_semantica_modelo": str(tmp_path / "no.gguf")}) is None
    assert ms.crear({"memoria_larga": False, "memoria_semantica": True}) is None


def test_un_error_del_indice_no_rompe_la_busqueda(base):
    ruta, _, ind = base
    guardar(ruta, "Mi cumpleaños es en marzo")
    ind.buscar = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom"))
    ml.usar_semantica(ind)
    assert ml.buscar("cumpleaños", 1, ruta) == ["Mi cumpleaños es en marzo"]


MODELO = Path("models/embeddings/embeddinggemma-300M-Q8_0.gguf")
SERVIDOR = Path("llama.cpp/build/bin/llama-server")


@pytest.mark.skipif(not (MODELO.exists() and SERVIDOR.exists()), reason="falta el modelo o llama-server")
def test_modelo_real_parafrasis_y_retorno(tmp_path):
    import time
    ruta = tmp_path / "m.db"
    emb = ms.EmbebedorLlama(MODELO, SERVIDOR, 18197, hilos=4)
    ind = ms.Indice(ruta, emb, MODELO.name)
    try:
        guardar(ruta, "Mi perro se llama Coco", "Viajo a Pasto en julio", "Soy alérgico al maní", "La clave del wifi está en la nevera")
        assert ind.buscar("¿Cómo se llama mi mascota?", 1) is None          # frío: no espera, avisa para caer a FTS5
        for _ in range(100):
            if emb.listo():
                break
            time.sleep(0.3)
        assert emb.listo()
        assert ind.sincronizar() == 0
        assert ind.buscar("¿Cómo se llama mi mascota?", 1) == ["Mi perro se llama Coco"]
        assert ind.buscar("¿Qué alimento me hace daño?", 1) == ["Soy alérgico al maní"]
        assert ind.buscar("¿Dónde anoté la contraseña del internet?", 1) == ["La clave del wifi está en la nevera"]
    finally:
        emb.detener()


def test_recuerdo_editado_no_conserva_el_significado_anterior(tmp_path):
    """Auditoría 2026-12-17: corregir un recuerdo debe invalidar su vector (mascota → doctor)."""
    import numpy as np
    from core import memoria_larga as ml, memoria_semantica as ms, memoria_tipos as mt

    ruta = tmp_path / "m.db"
    ejes = {"perro": [1, 0], "doctor": [0, 1]}

    class Emb:
        def listo(self):
            return True

        def vectores(self, textos, consulta=False, timeout=5.0):
            def v(t):
                t = t.lower()
                return ejes["perro"] if ("perro" in t or "mascota" in t) else ejes["doctor"] if ("doctor" in t or "médico" in t) else [0.7, 0.7]
            m = np.asarray([v(t) for t in textos], dtype=np.float32)
            return m / np.linalg.norm(m, axis=1, keepdims=True)

    ml.recordar("Mi perro se llama Coco", ruta)
    idx = ms.Indice(ruta, Emb(), "m")
    idx.sincronizar()
    hid = mt.revisables(ruta)[0]["id"]
    assert idx.buscar("mascota") == ["Mi perro se llama Coco"]
    mt.corregir(hid, "El doctor es Ríos", ruta)
    assert idx.buscar("mascota") in ([], None)          # ya no responde por el significado viejo
    idx.sincronizar()
    assert idx.buscar("médico") == ["El doctor es Ríos"]
    # aun si el vector viejo reapareciera (indexación atrasada), la huella lo descarta
    con = idx._con()
    con.execute("UPDATE vectores SET huella = ? WHERE id = ?", (ms.huella("Mi perro se llama Coco"), hid))
    con.commit(); con.close()
    assert idx.buscar("mascota") in ([], None)


def test_j05b_lo_reemplazado_no_sale_y_los_parecidos_se_proponen(tmp_path):
    import numpy as np
    from core import memoria_larga as ml, memoria_semantica as ms, memoria_tipos as mt

    ruta = tmp_path / "m.db"

    class Emb:
        def listo(self):
            return True

        def vectores(self, textos, consulta=False, timeout=5.0):
            m = np.asarray([[1.0, 0.1] if ("trabajo" in t.lower() or "empleo" in t.lower()) else [0.0, 1.0] for t in textos],
                           dtype=np.float32)
            return m / np.linalg.norm(m, axis=1, keepdims=True)

    ml.recordar("Trabajo en una empresa de telecomunicaciones", ruta)
    ml.recordar("Mi perro se llama Coco", ruta)
    idx = ms.Indice(ruta, Emb(), "m")
    ml.usar_semantica(idx)
    try:
        idx.sincronizar()
        cand = mt.posibles_contradicciones("Ya no trabajo allí", ruta)
        assert [c[1] for c in cand] == ["Trabajo en una empresa de telecomunicaciones"]
        mt.reemplazar(cand[0][0], "Ahora trabajo como desarrollador independiente", ruta)
        idx.sincronizar()
        assert idx.buscar("empleo") == ["Ahora trabajo como desarrollador independiente"]
    finally:
        ml.usar_semantica(None)
