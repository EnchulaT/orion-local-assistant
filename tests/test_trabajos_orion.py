"""Cola durable, reinicio, RAM y notas verificadas, sin inferencia ni agenda real."""
import json
import threading
from types import SimpleNamespace

import pytest

from core.recordatorios import Almacen, interpretar
from core.trabajos import ColaTrabajos, Procesador, nota_estructurada
from tools import recordatorios


def test_recupera_encargo_sin_duplicar(tmp_path):
    ruta = tmp_path / "cola.db"
    avisos, procesados = [], []
    ocupado = threading.Event()
    ocupado.set()
    listo = threading.Event()
    def procesar(tipo, texto, datos):
        procesados.append((tipo, texto, datos))
        return "6 gigas disponibles."
    def avisar(texto):
        avisos.append(texto)
        listo.set()
    primera = ColaTrabajos(ruta, procesar, avisar, ocupado.is_set)
    ident = primera.agregar("encargo", "ver memoria", clave="prueba")
    assert primera.agregar("encargo", "ver memoria", clave="prueba") == ident
    assert not primera.paso()
    primera._tomar()  # simular proceso interrumpido
    segunda = ColaTrabajos(ruta, procesar, avisar).iniciar()
    try:
        assert listo.wait(5)
        with pytest.raises(BlockingIOError):
            ColaTrabajos(ruta, procesar, avisar).iniciar()
    finally:
        segunda.parar()
    assert procesados == [("encargo", "ver memoria", {})]
    assert len(avisos) == 1
    assert segunda.recientes()[0]["estado"] == "hecho"
    assert not segunda.paso()


def test_reintento_conserva_literal_y_falla_sin_fingir_exito(tmp_path):
    avisos = []
    def fallo(*args):
        raise RuntimeError("detalle privado")
    cola = ColaTrabajos(tmp_path / "c.db", fallo, avisos.append)
    cola.agregar("encargo", "frase original")
    assert cola.paso() and cola.recientes()[0]["estado"] == "pendiente"
    assert cola.paso() and not cola.paso()
    fila = cola.recientes()[0]
    assert fila["intentos"] == 2 and fila["estado"] == "falló" and fila["texto"] == "frase original"
    assert len(avisos) == 1 and "detalle privado" not in str(fila)


def test_nota_estructurada():
    def chat(**kwargs):
        assert kwargs["esquema"]["additionalProperties"] is False
        return {"message": {"content": json.dumps({"que": "comprar leche", "cuando": "viernes", "repetir": ""})}}
    assert nota_estructurada(SimpleNamespace(chat=chat), "viernes", "por ahí que tienes que comprar leche",
                            "viernes") == "comprar leche"


@pytest.mark.parametrize("mal", ["comprar pan", "comprar leche", "leche", "", "comprar 3 litros", "no comprar"])
def test_no_perder_negacion_ni_inventar(mal):
    srv = SimpleNamespace(chat=lambda **kw: {"message": {"content": json.dumps(
        {"que": mal, "cuando": "", "repetir": ""})}})
    with pytest.raises(ValueError):
        nota_estructurada(srv, "mañana", "no comprar leche")


def test_el_modelo_no_cambia_fecha_ni_repeticion():
    def chat(**kwargs):
        campos = kwargs["esquema"]["properties"]
        assert campos["que"]["enum"] == ["no comprar leche", "tengo que no comprar leche"]
        assert campos["cuando"]["enum"] == ["2026-12-16T10:30"]
        return {"message": {"content": json.dumps(
            {"que": "no comprar leche", "cuando": "otra hora", "repetir": "diario"})}}
    with pytest.raises(ValueError):
        nota_estructurada(SimpleNamespace(chat=chat), "mañana", "tengo que no comprar leche",
                          "2026-12-16T10:30")


def test_guardado_antes_de_modelo_y_sin_ediciones_tardias(tmp_path, monkeypatch):
    almacen = Almacen(str(tmp_path / "agenda.json"))
    monkeypatch.setitem(recordatorios._estado, "almacen", almacen)
    cola = ColaTrabajos(tmp_path / "c.db", Procesador({}, almacen), print)
    ctx = SimpleNamespace(config={"recordatorios_sintetizar": True}, trabajos=cola)
    frase = "Recuérdame en dos minutos que tengo que comprar leche"
    respuesta = recordatorios.handle_crear({"texto": frase}, ctx)
    assert "Listo" in respuesta
    r = almacen.activos()[0]
    assert r.literal == frase and r.cuando and cola.recientes()[0]["estado"] == "pendiente"
    almacen.marcar(r.id, hecho=True)
    assert not almacen.resumir(r.id, r.texto, "comprar leche")
    assert not almacen.activos()


def test_conserva_fecha_original(tmp_path):
    almacen = Almacen(str(tmp_path / "r.json"))
    r = almacen.agregar(interpretar("recuérdame mañana que tengo que comprar leche"))
    assert almacen.resumir(r.id, r.texto, "comprar leche")
    nuevo = Almacen(almacen.ruta).activos()[0]
    assert nuevo.cuando == r.cuando and nuevo.original == r.texto and nuevo.texto == "comprar leche"


def test_limite_antes_de_cargar_modelo(tmp_path):
    cfg = {"encargar_modelo": __file__, "llm_backend": "llamacpp", "ram_limite_mib": 1, "encargar_activo": True}
    with pytest.raises(MemoryError):
        Procesador(cfg, None)("encargo", "disco", {})


def test_memoria_idempotente(tmp_path):
    from core import memoria_larga
    ruta = tmp_path / "memoria.db"
    procesar = Procesador({"memoria_archivo": ruta}, None)
    for _ in range(2):
        procesar("memoria", "me gusta la salsa", {"dato":"me gusta la salsa"})
    assert memoria_larga.listar(ruta) == ["me gusta la salsa"]


def _cola(ruta, hechos=None):
    hechos = [] if hechos is None else hechos
    return ColaTrabajos(ruta, lambda t, x, d: hechos.append(x) or "ok", lambda *_: None), hechos


def test_g01_mayor_prioridad_primero_y_empates_por_llegada(tmp_path):
    cola, hechos = _cola(tmp_path / "c.db")
    a = cola.agregar("memoria", "a", {"dato": "x"})
    b = cola.agregar("memoria", "b", {"dato": "x"}, prioridad=5)
    c = cola.agregar("memoria", "c", {"dato": "x"})
    d = cola.agregar("memoria", "d", {"dato": "x"}, prioridad=5)
    assert (a, b, c, d) == (1, 2, 3, 4)
    for _ in range(4):
        assert cola.paso()
    assert hechos == ["b", "d", "a", "c"]


def test_g01_reabre_cola_anterior_sin_prioridad_y_conserva_ids(tmp_path):
    import sqlite3
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as db:  # esquema previo a G01
        db.execute("""CREATE TABLE trabajos (id INTEGER PRIMARY KEY, creado TEXT NOT NULL, tipo TEXT NOT NULL,
            texto TEXT NOT NULL, datos TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente',
            intentos INTEGER NOT NULL DEFAULT 0, resultado TEXT, actualizado TEXT, clave TEXT UNIQUE)""")
        for i in (7, 9):
            db.execute("INSERT INTO trabajos(id,creado,tipo,texto,datos) VALUES(?,?,?,?,?)",
                       (i, "2026-12-01T00:00:00", "memoria", f"v{i}", '{"dato": "x"}'))
    cola, hechos = _cola(ruta)
    assert [r["id"] for r in cola.recientes()] == [9, 7]
    assert all(r["prioridad"] == 0 for r in cola.recientes())
    nuevo = cola.agregar("memoria", "nuevo", {"dato": "x"}, prioridad=1)
    assert nuevo == 10
    for _ in range(3):
        cola.paso()
    assert hechos == ["nuevo", "v7", "v9"]
    again, _ = _cola(ruta)  # reabrir de nuevo no rompe la migración
    assert [r["id"] for r in again.recientes()] == [10, 9, 7]


def test_g02_consulta_por_id_coincide_con_el_listado(tmp_path):
    cola, _ = _cola(tmp_path / "c.db")
    assert cola.listar() == [] and cola.consultar(1) is None  # cola vacía
    a = cola.agregar("memoria", "a", {"dato": "x"})
    b = cola.agregar("memoria", "b", {"dato": "x"}, prioridad=3)
    assert [r["id"] for r in cola.listar()] == [a, b]  # mixta: ambos pendientes
    assert cola.paso()  # atiende b (mayor prioridad)
    assert cola.consultar(b)["estado"] == "hecho" and cola.consultar(a)["estado"] == "pendiente"
    assert {r["id"] for r in cola.listar("pendiente")} == {a}
    assert cola.paso()  # terminada
    assert all(r["estado"] == "hecho" for r in cola.listar())
    assert all(cola.consultar(r["id"]) == r for r in cola.listar())
    assert cola.consultar(999) is None


def test_g03_cancelar_antes_de_ejecutar(tmp_path):
    cola, hechos = _cola(tmp_path / "c.db")
    ident = cola.agregar("memoria", "a", {"dato": "x"})
    assert cola.cancelar(ident) and not cola.cancelar(ident) and not cola.cancelar(99)
    assert not cola.paso() and hechos == []
    reabierta = ColaTrabajos(tmp_path / "c.db", lambda *a: hechos.append("x"), lambda *_: None).iniciar()
    try:
        assert reabierta.consultar(ident)["estado"] == "cancelado"  # no se reactiva
        assert not reabierta.paso() and hechos == []
    finally:
        reabierta.parar()


def test_g03_cancelar_durante_la_ejecucion_no_anuncia_exito(tmp_path):
    avisos = []
    caja = {}
    def procesar(tipo, texto, datos):
        caja["cola"].cancelar(caja["id"])  # se cancela mientras corre
        return "listo"
    cola = ColaTrabajos(tmp_path / "c.db", procesar, avisos.append)
    caja["cola"] = cola
    caja["id"] = cola.agregar("encargo", "revisa disco")
    assert cola.paso()
    fila = cola.consultar(caja["id"])
    assert fila["estado"] == "cancelado" and fila["resultado"] == "Cancelado"
    assert avisos == []
    assert not cola.paso()


def test_g04_trabajo_pesado_espera_a_que_termine_la_conversacion(tmp_path):
    t = [0.0]
    hechos = []
    cola = ColaTrabajos(tmp_path / "c.db", lambda tipo, txt, d: hechos.append(tipo) or "ok", lambda x: None,
                        reloj=lambda: t[0], conversacion_s=30)
    cola.agregar("encargo", "revisar disco")
    cola.agregar("nota", "guardar nota")
    # sin conversación: el pesado (id menor) corre primero
    antes = ColaTrabajos(tmp_path / "otra.db", lambda tipo, txt, d: hechos.append(tipo) or "ok", lambda x: None)
    antes.agregar("encargo", "x")
    assert antes.paso() and hechos == ["encargo"]
    hechos.clear()
    # inicia la conversación: solo corre lo ligero; el encargo queda retenido
    cola.hay_conversacion()
    assert cola.paso() and hechos == ["nota"]
    assert not cola.paso() and hechos == ["nota"]
    assert cola.metricas["retenidos"] >= 1
    t[0] = 20                      # sigue hablando: se renueva la ventana
    cola.hay_conversacion()
    t[0] = 45
    assert cola.conversacion_activa() and not cola.paso()
    t[0] = 51                      # 31 s sin hablar: termina la conversación
    assert not cola.conversacion_activa()
    assert cola.paso() and hechos == ["nota", "encargo"]
    assert len(cola.metricas["espera_s"]) == 2


def test_g04_fin_explicito_libera_lo_retenido(tmp_path):
    t = [0.0]
    hechos = []
    cola = ColaTrabajos(tmp_path / "c.db", lambda tipo, txt, d: hechos.append(tipo) or "ok", lambda x: None,
                        reloj=lambda: t[0])
    cola.agregar("encargo", "x")
    cola.hay_conversacion()
    assert not cola.paso()
    cola.fin_conversacion()
    assert cola.paso() and hechos == ["encargo"]


def test_g05_comprobante_sin_secretos_y_verificable(tmp_path):
    cola = ColaTrabajos(tmp_path / "c.db", lambda *a: "Listo. Bearer abcdefgh12345678 y token=SECRETO123", lambda x: None)
    i = cola.agregar("encargo", "x")
    assert cola.paso()
    t = cola.consultar(i)
    assert "SECRETO123" not in t["resultado"] and "abcdefgh12345678" not in t["resultado"]
    c = cola.comprobante(i)
    assert c["id"] == i and c["completo"] and c["estado"] == "hecho" and len(c["huella"]) == 16
    assert "resultado" not in c and "Listo" not in json.dumps(c)           # el comprobante no lleva el texto
    assert cola.verificar(i)
    with cola._db() as db:                                                  # alterar el resultado lo delata
        db.execute("UPDATE trabajos SET resultado='otro' WHERE id=?", (i,))
    assert not cola.verificar(i)


def test_g05_fallo_y_resultado_incompleto(tmp_path):
    def procesar(tipo, texto, datos):
        if texto == "falla":
            raise RuntimeError("boom")
        return None if texto == "vacio" else "   "
    cola = ColaTrabajos(tmp_path / "c.db", procesar, lambda x: None)
    a, b = cola.agregar("nota", "vacio"), cola.agregar("nota", "blanco")
    f = cola.agregar("nota", "falla", prioridad=-1)
    for _ in range(5):
        cola.paso()
    assert not cola.comprobante(a)["completo"] and not cola.verificar(a)
    assert not cola.comprobante(b)["completo"]
    cf = cola.comprobante(f)
    assert cf["estado"] == "falló" and not cf["completo"] and cf["intento"] == 2
    assert cola.comprobante(9999) is None and not cola.verificar(9999)


def test_g05_cola_anterior_sin_columna_se_reabre(tmp_path):
    import sqlite3
    ruta = tmp_path / "vieja.db"
    with sqlite3.connect(ruta) as db:
        db.execute("""CREATE TABLE trabajos (id INTEGER PRIMARY KEY, creado TEXT NOT NULL, tipo TEXT NOT NULL,
            texto TEXT NOT NULL, datos TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'pendiente',
            intentos INTEGER NOT NULL DEFAULT 0, resultado TEXT, actualizado TEXT, clave TEXT UNIQUE)""")
        db.execute("INSERT INTO trabajos(creado,tipo,texto,datos) VALUES('2026-01-01','nota','a','{}')")
    cola = ColaTrabajos(ruta, lambda *a: "ok", lambda x: None)
    assert cola.paso() and cola.verificar(1)


def _cola_g06(tmp_path, reconciliar=None, procesar=None):
    return ColaTrabajos(tmp_path / "c.db", procesar or (lambda *a: "ok"), lambda x: None, reconciliar=reconciliar)


def test_g06_interrupcion_antes_del_efecto_reintenta_y_despues_no_duplica(tmp_path):
    efectos = []
    estado_externo = {"enviado": False}
    def procesar(tipo, texto, datos):
        efectos.append(texto)
        estado_externo["enviado"] = True
        return "enviado"
    rec = {"envio": lambda t: "hecho" if estado_externo["enviado"] else "no_hecho"}
    # antes del efecto: el proceso murió sin enviar
    c = _cola_g06(tmp_path, rec, procesar)
    a = c.agregar("envio", "mensaje 1")
    c._tomar()
    assert c.recuperar() == {a: "pendiente"}
    assert c.paso() and efectos == ["mensaje 1"]
    # después del efecto: se envió pero el proceso murió antes de anotarlo
    b = c.agregar("envio", "mensaje 2")
    c._tomar()
    assert c.recuperar() == {b: "hecho"}
    assert not c.paso() and efectos == ["mensaje 1"]            # no se reenvió
    assert c.consultar(b)["estado"] == "hecho" and "Ya estaba hecho" in c.consultar(b)["resultado"]


def test_g06_caso_incierto_se_retiene_sin_reintentar(tmp_path):
    efectos = []
    c = _cola_g06(tmp_path, {"envio": lambda t: (_ for _ in ()).throw(OSError("sin red"))},
                  lambda *a: efectos.append(a))
    a = c.agregar("envio", "x")
    d = c.agregar("pago", "y")                                   # sin reconciliador
    c._tomar(); c._tomar()
    assert c.recuperar() == {a: "revisar", d: "revisar"}
    assert not c.paso() and efectos == []
    assert [t["id"] for t in c.listar("revisar")] == [a, d]


def test_g06_idempotentes_vuelven_a_pendiente_y_iniciar_recupera(tmp_path):
    ruta = tmp_path / "c.db"
    primera = ColaTrabajos(ruta, lambda *a: "ok", lambda x: None)
    i = primera.agregar("encargo", "ver disco")
    primera._tomar()
    segunda = ColaTrabajos(ruta, lambda *a: "ok", lambda x: None)
    assert segunda.recuperar() == {i: "pendiente"}
    assert segunda.recuperar() == {}                              # ya resuelto: repetir no hace nada


def test_g07_encargo_condicionado_se_libera_una_sola_vez(tmp_path):
    ruta = tmp_path / "c.db"
    hechos = []
    c = ColaTrabajos(ruta, lambda tipo, txt, d: hechos.append(txt) or "ok", lambda x: None)
    i = c.agregar_condicionado("encargo", "avísame de la descarga", "descarga_termino")
    assert c.consultar(i)["estado"] == "esperando" and not c.paso()          # no corre sin el evento
    assert c.notificar("otra_cosa") == [] and not c.paso()
    assert c.notificar("descarga_termino", id_evento="d1") == [i]
    assert c.paso() and hechos == ["avísame de la descarga"]
    assert c.notificar("descarga_termino", id_evento="d1") == []              # misma notificación repetida
    assert c.notificar("descarga_termino") == [] and not c.paso()             # ya no espera nada
    assert hechos == ["avísame de la descarga"]


def test_g07_condicion_y_evento_consumido_sobreviven_al_reinicio(tmp_path):
    ruta = tmp_path / "c.db"
    hechos = []
    proc = lambda tipo, txt, d: hechos.append(txt) or "ok"
    a = ColaTrabajos(ruta, proc, lambda x: None)
    i = a.agregar_condicionado("encargo", "x", "fin")
    b = ColaTrabajos(ruta, proc, lambda x: None)                              # reinicio: sigue esperando
    assert b.consultar(i)["estado"] == "esperando" and b.recuperar() == {}
    assert b.notificar("fin", "e1") == [i]
    c = ColaTrabajos(ruta, proc, lambda x: None)                              # otro reinicio y notificación repetida
    assert c.notificar("fin", "e1") == []
    assert c.paso() and not c.paso() and hechos == ["x"]


def test_g07_dos_trabajos_distintos_con_el_mismo_evento_y_clave_unica(tmp_path):
    c = ColaTrabajos(tmp_path / "c.db", lambda *a: "ok", lambda x: None)
    a = c.agregar_condicionado("encargo", "a", "fin", clave="k")
    assert c.agregar_condicionado("encargo", "a otra vez", "fin", clave="k") == a      # misma clave: un único trabajo
    b = c.agregar_condicionado("encargo", "b", "fin")
    assert c.notificar("fin") == [a, b]


def test_g08_resultados_esperan_al_video_y_salen_juntos_sin_duplicar(tmp_path):
    avisos, libre = [], [False]
    c = ColaTrabajos(tmp_path / "c.db", lambda tipo, txt, d: f"R-{txt}.", avisos.append, disponible=lambda: libre[0])
    c.agregar("encargo", "uno"), c.agregar("encargo", "dos")
    assert c.paso() and c.paso()
    assert avisos == []                                  # vídeo: nada se dice, los resultados siguen guardados
    assert [t["estado"] for t in c.listar()] == ["hecho", "hecho"]
    assert c.entregar() == 0 and avisos == []
    libre[0] = True                                      # pausa el vídeo
    assert c.entregar() == 2
    assert len(avisos) == 1 and "2 encargos" in avisos[0] and "R-uno." in avisos[0] and "R-dos." in avisos[0]
    libre[0] = False; libre[0] = True                    # reanuda y vuelve a pausar
    assert c.entregar() == 0 and len(avisos) == 1        # sin aviso doble


def test_g08_un_resultado_se_dice_igual_y_sobrevive_al_reinicio(tmp_path):
    ruta, avisos, libre = tmp_path / "c.db", [], [False]
    a = ColaTrabajos(ruta, lambda *x: "Disco al 40%.", avisos.append, disponible=lambda: libre[0])
    a.agregar("encargo", "disco")
    assert a.paso() and avisos == []
    b = ColaTrabajos(ruta, lambda *x: "no", avisos.append, disponible=lambda: True)   # reinicio con la voz libre
    assert b.entregar() == 1 and avisos == ["Ya terminé lo que me encargaste. Disco al 40%."]
    assert b.entregar() == 0


def test_g08_fallos_y_exitos_mezclados(tmp_path):
    avisos, libre = [], [False]
    def proc(tipo, txt, d):
        if txt == "malo":
            raise RuntimeError("x")
        return "Bien."
    c = ColaTrabajos(tmp_path / "c.db", proc, avisos.append, disponible=lambda: libre[0])
    c.agregar("encargo", "bueno"); c.agregar("encargo", "malo", prioridad=-1)
    for _ in range(4):
        c.paso()
    libre[0] = True
    assert c.entregar() == 2 and "Terminé 1 encargo." in avisos[0] and "1 no pudo terminarse" in avisos[0]
