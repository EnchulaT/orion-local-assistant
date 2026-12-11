> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# BMO en tiempo real: plan de implementación

> **Para agentes:** SUB-SKILL REQUERIDO: usar superpowers:executing-plans (recomendado aquí) o superpowers:subagent-driven-development para ejecutar este plan tarea por tarea. Los pasos usan casillas (`- [ ]`) para el seguimiento.
>
> **Marcas especiales:**
> - **[USUARIO]**: requiere que el usuario actúe (grabar, escuchar, correr el agente con micrófono). Detente, explícale qué hacer y espera su respuesta.
> - **[ALTO]**: punto de decisión o de verificación con riesgo. Detente, muestra los resultados al usuario y no sigas hasta que confirme.

**Objetivo:** que BMO responda casi al instante y se pueda interrumpir hablando, sin perder ligereza ni la fiabilidad del tool calling.

**Arquitectura:** se evoluciona el pipeline actual fase por fase.
- Un solo flujo de micrófono (`AudioBus`) alimenta al wake word, a la grabación y al vigilante de barge-in.
- El fin de turno pasa de umbral de energía a Silero VAD + Smart Turn (ONNX).
- El TTS arranca por cláusula y usa frases pre-sintetizadas.
- El STT puede pasar a Parakeet (sherpa-onnx) si gana en el corpus del usuario.
- La cancelación de eco se hace en PipeWire.
- Cada cambio queda detrás de una clave de `config.json`.

**Stack:** Python (venv del repo), sounddevice, numpy/scipy, onnxruntime 1.28, openwakeword, Ollama, Piper, sherpa-onnx (Fase 6), PipeWire `module-echo-cancel` (Fase 7), pytest (solo desarrollo).

**Spec:** `docs/superpowers/specs/2026-12-02-bmo-tiempo-real-design.md`. Léelo antes de empezar. La investigación de respaldo está en `docs/Asistente de voz local en español (Colombia)…md`.

## Restricciones globales

- Código, comentarios, mensajes de log y commits en **español** (CLAUDE.md).
- Python: `./venv/bin/python`. Tests: `./venv/bin/python -m pytest tests/ -q`. Los tests no pueden necesitar micrófono, GUI, Ollama ni whisper-server. Si un test necesita un archivo de modelo que no está, se salta con `pytest.skip`.
- Nada de PyTorch ni de `transformers` en tiempo de ejecución. Modelos solo en ONNX o GGUF. RAM extra total ≤ 1,5 GB.
- Los módulos de `audio/`, `core/`, `llm/` y `tools/` **no importan `agent.py`**: reciben la GUI como `ctx`.
- Todo comportamiento nuevo queda detrás de una clave de configuración agregada a `DEFAULT_CONFIG` en `agent.py` (con un comentario en español, como las existentes). El valor anterior debe seguir funcionando.
- Hay que mantener funcionando: el push-to-talk (Enter), la interrupción con la barra espaciadora, las confirmaciones de apagar/reiniciar/suspender y el modo `"generic_tools_enabled": false`.
- Los modelos descargados van a `models/` (fuera de git), igual que `whisper.cpp/` y `piper/`.
- Después de tocar `agent.py` o `tools/`: `./venv/bin/python check_tools.py` debe seguir terminando sin errores.
- Frames de audio del bus: **16.000 Hz, mono, float32 en [-1, 1], 512 muestras (32 ms)**.

## Foco de revisión

1. **Micrófono no disponible o desconectado al arrancar el bus:** el agente debe volver al camino anterior (sin bus) con un aviso en el log, sin caerse. Test en la Tarea 5 (`test_start_falla_devuelve_false`).
2. **Faltan los archivos de modelo** (Silero, Smart Turn, Parakeet): fallback a energía o a whisper con un log claro, sin caerse. Tests en las Tareas 13 y 23.
3. **Un consumidor lento** (CPU ocupada por el LLM) no puede bloquear el micrófono ni hacer crecer la memoria: el bus descarta los frames más viejos. Test en la Tarea 5 (`test_cola_llena_descarta_el_mas_viejo`).
4. **La confirmación de apagar/reiniciar sigue mandando** aunque haya barge-in o conversación continua. Test en la Tarea 16 (`test_confirmacion_tiene_prioridad`).
5. **Salir con Escape en cualquier estado** (escuchando desde el bus, hablando con el vigilante activo) sin segfault y sin hilos colgados. Verificación manual en las Tareas 8 y 17.

---

## Fase 0: preparación y medición

### Tarea 0: rama de trabajo

- [ ] **Paso 1 [USUARIO]:** la rama `feature/tools-simples` tiene mucho trabajo sin commitear. Pregúntale al usuario si quiere commitearlo primero (en esa rama) o cómo prefiere manejarlo. No commitees su trabajo sin permiso.
- [ ] **Paso 2:** con el árbol limpio, crea la rama `feature/bmo-tiempo-real` desde la rama que indique el usuario.
- [ ] **Paso 3:** agrega `models/` a `.gitignore`, en la sección "Submódulos / Repositorios externos grandes".
- [ ] **Paso 4: Commit.**
```bash
git add .gitignore docs/superpowers/specs/2026-12-02-bmo-tiempo-real-design.md docs/superpowers/plans/2026-12-02-bmo-tiempo-real.md "docs/Asistente de voz local en español (Colombia) con latencia tipo Gemini Live en un i5-12500H_ qué es viable en diciembre de 2026.md"
git commit -m "docs: diseño, plan e investigación de BMO en tiempo real"
```

### Tarea 1: infraestructura de tests + `core/latency.py`

**Archivos:**
- Crear: `requirements-dev.txt` (una línea: `pytest`), `tests/__init__.py` (vacío), `tests/conftest.py`, `core/latency.py`, `tests/test_latency.py`

**Interfaces:**
- Produce:
  - `TurnLatency(clock=time.monotonic)`
  - `.mark(nombre: str, t: float | None = None) -> None`: la primera marca gana; las repetidas se ignoran. `t=None` usa `clock()`.
  - `.set_ruta(ruta: str) -> None`
  - `.deltas_ms() -> dict[str, int]`: milisegundos (redondeados) de cada marca respecto de `fin_habla`; si no hay `fin_habla`, respecto de la marca más temprana.
  - `.linea_log() -> str`: `"[LAT] " + json.dumps({"ruta": ruta, **deltas}, sort_keys=True, ensure_ascii=False)`
  - Función `marcar(ctx, nombre: str, t: float | None = None) -> None`: llama a `ctx.turn_latency.mark(...)` si `getattr(ctx, "turn_latency", None)` existe; si no, no hace nada.
  - Nombres de marcas usados en todo el plan: `fin_habla`, `fin_turno`, `stt_listo`, `llm_primer_token`, `tts_primer_audio`. Rutas: `atajo`, `llm`, `confirmacion`.

- [ ] **Paso 1:** instala pytest: `./venv/bin/pip install -r requirements-dev.txt`. `tests/conftest.py` inserta la raíz del repo en `sys.path` (`Path(__file__).resolve().parents[1]`).
- [ ] **Paso 2: escribe `tests/test_latency.py`** (debe fallar):
```python
from types import SimpleNamespace
from core.latency import TurnLatency, marcar

def reloj(valores):
    it = iter(valores)
    return lambda: next(it)

def test_deltas_relativos_a_fin_habla():
    lat = TurnLatency(clock=reloj([10.0, 10.3, 10.9]))
    lat.mark("fin_habla"); lat.mark("fin_turno"); lat.mark("tts_primer_audio")
    assert lat.deltas_ms() == {"fin_habla": 0, "fin_turno": 300, "tts_primer_audio": 900}

def test_primera_marca_gana_y_t_explicito():
    lat = TurnLatency(clock=reloj([5.0, 6.0]))
    lat.mark("fin_habla", t=4.5); lat.mark("fin_turno"); lat.mark("fin_turno")
    assert lat.deltas_ms() == {"fin_habla": 0, "fin_turno": 500}

def test_linea_log_incluye_ruta():
    lat = TurnLatency(clock=reloj([1.0, 1.25]))
    lat.set_ruta("atajo"); lat.mark("fin_habla"); lat.mark("fin_turno")
    assert lat.linea_log() == '[LAT] {"fin_habla": 0, "fin_turno": 250, "ruta": "atajo"}'

def test_marcar_sin_turno_no_falla():
    marcar(SimpleNamespace(), "fin_habla")
```
- [ ] **Paso 3:** corre `./venv/bin/python -m pytest tests/test_latency.py -q`. Esperado: FAIL (`ModuleNotFoundError`).
- [ ] **Paso 4:** implementa `core/latency.py` con las interfaces de arriba.
- [ ] **Paso 5:** corre el test. Esperado: 4 passed.
- [ ] **Paso 6: Commit:** `git add requirements-dev.txt tests core/latency.py && git commit -m "feat(core): TurnLatency para medir latencia por turno + infraestructura pytest"`

### Tarea 2: instrumentar el pipeline con `[LAT]`

**Archivos:**
- Modificar: `agent.py`, `audio/fast_recorder.py`, `audio/fast_tts.py`

**Interfaces:**
- Consume: `TurnLatency` y `marcar` (Tarea 1).
- Produce: el atributo `ctx.turn_latency` (un `TurnLatency` o `None`) y una línea `[LAT] {...}` por turno en stdout.

- [ ] **Paso 1:** en `agent.py`, `safe_main_execution`:
  - Justo antes de grabar (antes de `if trigger_source == "PTT":`), haz `self.turn_latency = TurnLatency()`.
  - Después de `transcribe_audio`, `marcar(self, "stt_listo")`.
  - Después de `chat_and_respond(...)`, llama a `self.wait_for_tts()`, imprime `self.turn_latency.linea_log()` con `flush=True` y pon `self.turn_latency = None`.
  - En los `continue` de "No escuché nada" y "No entendí eso", pon también `self.turn_latency = None`.
  - Inicializa `self.turn_latency = None` en `__init__`, junto a `self.interrupted`.
- [ ] **Paso 2:** fija la ruta con `self.turn_latency.set_ruta(...)` (protegido con `if self.turn_latency`):
  - `"confirmacion"` en la rama `if self.pending_confirmation:` de `chat_and_respond`.
  - `"atajo"` cuando `_try_tool_shortcuts` encuentra un atajo.
  - `"llm"` antes de la primera llamada a `_stream_llm_to_tts` en el camino de texto.
- [ ] **Paso 3:** en `_stream_llm_to_tts`, dentro del `for chunk in stream`, `marcar(self, "llm_primer_token")` en el primer chunk que traiga `content` o `tool_calls`. La primera marca gana, así que basta con llamarla en cada chunk que cumpla.
- [ ] **Paso 4:** en `audio/fast_tts.py`, `speak`: `marcar(ctx, "tts_primer_audio")` justo antes del primer `stream.write`.
- [ ] **Paso 5:** en `audio/fast_recorder.py`, `record_voice_adaptive`: cuando `stop_recording` se activa **por silencio** (la rama `silent_chunks >= num_silent_chunks`), llama a `marcar(ctx, "fin_habla", t=time.monotonic() - silence_duration)` y a `marcar(ctx, "fin_turno")`. En `record_voice_ptt`, al salir del `while`, marca las dos con el tiempo actual.
- [ ] **Paso 6:** `./venv/bin/python -m pytest tests -q` y `./venv/bin/python check_tools.py`. Esperado: ambos sin errores.
- [ ] **Paso 7 [USUARIO]:** pídele al usuario que corra `./start_agent.sh 2>&1 | tee /tmp/bmo.log`, diga un comando ("abre spotify") y una pregunta, y luego `grep '\[LAT\]' /tmp/bmo.log`. Esperado: 2 líneas `[LAT]`, una con `"ruta": "atajo"` y otra con `"ruta": "llm"`, ambas con `fin_turno`, `stt_listo` y `tts_primer_audio`.
- [ ] **Paso 8: Commit:** `git commit -am "feat: marcas [LAT] por turno (fin de habla, STT, primer token, primer audio)"`

### Tarea 3: reporte de latencia

**Archivos:**
- Crear: `benchmarks/latency_report.py`, `tests/test_latency_report.py`

**Interfaces:**
- Produce:
  - `parsear_lineas(lineas: Iterable[str]) -> list[dict]`: toma solo las líneas que contienen `[LAT] `; el JSON va después de ese prefijo; las líneas con JSON inválido se ignoran.
  - `resumir(registros: list[dict]) -> dict[str, dict[str, dict]]`: `{ruta: {etapa: {"n", "p50", "p90", "max"}}}`, con percentil por rango más cercano: `ordenados[ceil(q*n) - 1]`.
  - `main()`: lee un archivo (argumento) o stdin e imprime una tabla Markdown por ruta.

- [ ] **Paso 1: escribe el test:**
```python
from benchmarks.latency_report import parsear_lineas, resumir

LINEAS = [
    'basura',
    '[LAT] {"ruta": "llm", "fin_habla": 0, "fin_turno": 700, "tts_primer_audio": 2100}',
    'x [LAT] {"ruta": "llm", "fin_habla": 0, "fin_turno": 650, "tts_primer_audio": 1900}',
    '[LAT] {roto',
    '[LAT] {"ruta": "atajo", "fin_habla": 0, "fin_turno": 720, "tts_primer_audio": 1500}',
]

def test_parsea_solo_validas():
    assert len(parsear_lineas(LINEAS)) == 3

def test_resumen_por_ruta():
    r = resumir(parsear_lineas(LINEAS))
    assert r["llm"]["tts_primer_audio"] == {"n": 2, "p50": 1900, "p90": 2100, "max": 2100}
    assert r["atajo"]["fin_turno"]["n"] == 1
    assert "ruta" not in r["llm"]
```
- [ ] **Paso 2:** el test falla. **Paso 3:** implementa. **Paso 4:** el test pasa.
- [ ] **Paso 5: Commit:** `git add benchmarks/latency_report.py tests/test_latency_report.py && git commit -m "feat(benchmarks): reporte p50/p90 de líneas [LAT]"`

### Tarea 4: corpus de grabaciones + línea base

**Archivos:**
- Crear: `benchmarks/grabar_corpus.py`, `benchmarks/corpus/frases.txt`
- Generados por el usuario (sí se versionan): `benchmarks/corpus/*.wav`, `benchmarks/corpus/corpus.csv`

**Interfaces:**
- Produce: `benchmarks/corpus/corpus.csv` con las columnas `archivo,texto,tipo` (UTF-8, con encabezado). `tipo` ∈ {`comando`, `pregunta`, `pausa`, `tv`}. Los WAV son de 16 kHz, mono e int16, y se llaman `NNN_tipo.wav`.

- [ ] **Paso 1:** escribe `frases.txt`, una línea `tipo|texto` por frase, en total 50:
  - 20 de `comando`: usa frases que disparen atajos reales. Míralas con `./venv/bin/python check_tools.py` y en `tools/mis_tools/*.py`, por ejemplo "abre spotify", "pon lofi en youtube", "apaga el televisor", "qué hora es", "cuánto es 15 por 4".
  - 15 de `pregunta`: preguntas abiertas de 1 a 3 oraciones ("¿qué me recomiendas cocinar hoy con arroz y huevo?").
  - 10 de `pausa`: con una pausa a mitad, escrita con "…" ("pon en youtube… la de… bohemian rhapsody").
  - 5 de `tv`: cualquiera de las anteriores; se graban con la TV encendida a volumen normal.
- [ ] **Paso 2:** `grabar_corpus.py`:
  - Lee `frases.txt`, muestra cada frase y graba entre dos Enter. Usa `sounddevice.InputStream` a la tasa de `audio.fast_recorder.choose_input_samplerate_cached(None, 44100)` y convierte con `audio.fast_recorder._downsample_to_16k`.
  - Guarda el WAV y agrega la fila a `corpus.csv`.
  - `--desde N` retoma la grabación en la frase N.
  - No importa `agent.py`.
- [ ] **Paso 3:** prueba que arranca: `./venv/bin/python benchmarks/grabar_corpus.py --help`.
- [ ] **Paso 4 [USUARIO]:** el usuario graba las 50 frases en su ambiente real (unos 15 min).
- [ ] **Paso 5 [USUARIO]:** línea base. El usuario corre el agente con `| tee /tmp/bmo_base.log` y hace 10 comandos y 10 preguntas. Luego guarda el reporte:
```bash
./venv/bin/python benchmarks/latency_report.py /tmp/bmo_base.log > benchmarks/results/latencia_base.md
```
- [ ] **Paso 6: Commit:** `git add benchmarks/grabar_corpus.py benchmarks/corpus benchmarks/results/latencia_base.md && git commit -m "feat(benchmarks): corpus de voz con ruido real y línea base de latencia"`

---

## Fase 1: un solo flujo de micrófono

### Tarea 5: `audio/bus.py`

**Archivos:**
- Crear: `audio/bus.py`, `tests/test_bus.py`

**Interfaces:**
- Produce:
  - Constantes `BUS_RATE = 16000` y `FRAME_SAMPLES = 512`.
  - `FrameAssembler()`: `.feed(muestras: np.ndarray) -> list[np.ndarray]`. Acumula float32 a 16 kHz y devuelve frames completos de 512; el sobrante queda para la próxima llamada.
  - `AudioBus(device=None, preferred_rate=None, ring_seconds=10.0, stream_factory=None)`:
    - `.start() -> bool`: abre el stream en un hilo propio y espera hasta 2 s a que abra. Devuelve `False` si falló; el error queda en `.error`.
    - `.stop() -> None`: pone el evento de parada y hace join con timeout de 2 s. El stream se cierra **dentro** de su propio hilo.
    - `.subscribe(maxsize=200, preroll_s=0.0) -> queue.Queue`: bajo un lock, crea la cola y la llena con los frames del anillo de los últimos `preroll_s` segundos. `frames_de_preroll = round(preroll_s * 16000 / 512)`. Usa `maxsize = max(maxsize, frames_de_preroll + 50)`.
    - `.unsubscribe(q) -> None`
    - `._publish(frame) -> None`: lo usa el hilo del stream; se expone para los tests. Agrega el frame al anillo (`collections.deque(maxlen=...)`) y lo pone en cada cola con `put_nowait`. Si la cola está llena, saca el más viejo con `get_nowait`, reintenta e incrementa `.descartados`.
  - `stream_factory(samplerate, blocksize, callback)` devuelve un context manager. Por defecto:
```python
lambda samplerate, blocksize, callback: sd.InputStream(
    samplerate=samplerate, channels=1, dtype="float32",
    blocksize=blocksize, device=device, callback=callback)
```
  - **Tasa:** primero intenta 16000 con `sd.check_input_settings(device=..., samplerate=16000, channels=1, dtype="float32")`. Si falla, usa `choose_input_samplerate_cached(device, preferred_rate)` y convierte cada bloque con `scipy.signal.resample_poly` (up y down a partir del MCD, como `_downsample_to_16k`) antes del `FrameAssembler`.
  - El callback de sounddevice solo copia `indata[:, 0]` a una `queue.Queue` interna; el hilo del bus vacía esa cola, ensambla los frames y publica.

- [ ] **Paso 1: escribe los tests:**
```python
import numpy as np, queue
from audio.bus import AudioBus, FrameAssembler, FRAME_SAMPLES

def frame(v):
    return np.full(FRAME_SAMPLES, v, dtype=np.float32)

def test_assembler_corta_en_512_y_guarda_sobrante():
    a = FrameAssembler()
    assert a.feed(np.zeros(700, np.float32)) and len(a.feed(np.zeros(324, np.float32))) == 1

def test_subscribe_con_preroll_entrega_frames_recientes():
    bus = AudioBus(stream_factory=lambda **k: None)
    for i in range(40): bus._publish(frame(i))
    q = bus.subscribe(preroll_s=0.32)   # 10 frames
    vistos = [q.get_nowait()[0] for _ in range(10)]
    assert vistos == list(range(30, 40)) and q.empty()

def test_cola_llena_descarta_el_mas_viejo():
    bus = AudioBus(stream_factory=lambda **k: None)
    q = bus.subscribe(maxsize=3)
    for i in range(5): bus._publish(frame(i))
    assert [q.get_nowait()[0] for _ in range(3)] == [2, 3, 4] and bus.descartados == 2

def test_start_falla_devuelve_false():
    def roto(**k): raise RuntimeError("sin micrófono")
    bus = AudioBus(stream_factory=roto)
    assert bus.start() is False and "sin micrófono" in str(bus.error)
```
  En el test de fallo, `start()` no debe llamar a `sd.check_input_settings` cuando se pasó `stream_factory`: en ese caso usa 16000 directo.
- [ ] **Paso 2:** el test falla. **Paso 3:** implementa. **Paso 4:** los 4 tests pasan.
- [ ] **Paso 5: Commit:** `git add audio/bus.py tests/test_bus.py && git commit -m "feat(audio): AudioBus, un solo flujo de micrófono con pre-roll y descarte de frames viejos"`

### Tarea 6: wake word leyendo del bus

**Archivos:**
- Modificar: `audio/fast_wakeword.py`
- Crear: `tests/test_wakeword_feeder.py`

**Interfaces:**
- Consume: `AudioBus.subscribe` (Tarea 5).
- Produce:
  - `WakeWordFeeder(oww_model, threshold: float)`:
    - `.feed(frame: np.ndarray) -> bool`: convierte a int16 (`np.clip(frame * 32767, -32768, 32767)`) y acumula en chunks de 1280. Por cada chunk completo con `max(abs) > 200` **o si `getattr(oww_model, "sin_compuerta", False)` es verdadero** (la cabeza personal de `audio/wakeword_head.py` necesita TODOS los fragmentos; ver `_listen_loop`), llama a `oww_model.predict(chunk)` y revisa el último score de cada modelo en `oww_model.prediction_buffer`. Si alguno supera `threshold`: `oww_model.reset()`, vacía el acumulador y devuelve `True`.
    - `.reset()`
  - `detect_wake_word_or_ptt_bus(ctx, bus, feeder) -> str` devuelve `"WAKE"`, `"PTT"`, `"CLI"` o `"EXIT"`. Al entrar hace lo mismo que la función actual (`set_state(IDLE, "Esperando...")`, `ptt_event.clear()`, `reset` del modelo). Luego se suscribe (`preroll_s=0`) y en cada vuelta: `q.get(timeout=0.1)`, revisa `ctx.exiting`, `ctx.ptt_event` y stdin (igual que `_listen_loop`) y alimenta al feeder. Hace `unsubscribe` en un `finally`.
  - `_listen_loop` debe usar el mismo bloque de predicción que `feed`: extráelo a `_puntaje_supera(oww_model, chunk_int16, threshold) -> bool` y úsalo en los dos caminos.

- [ ] **Paso 1: escribe el test con un modelo falso:**
```python
import numpy as np
from collections import deque
from audio.fast_wakeword import WakeWordFeeder

class OwwFalso:
    def __init__(self, scores): self.scores = iter(scores); self.prediction_buffer = {"bmo": deque([0.0])}; self.resets = 0; self.llamadas = 0
    def predict(self, chunk): self.llamadas += 1; self.prediction_buffer["bmo"].append(next(self.scores))
    def reset(self): self.resets += 1

def voz(): return np.full(512, 0.1, np.float32)

def test_dispara_al_superar_umbral():
    m = OwwFalso([0.1, 0.9]); f = WakeWordFeeder(m, 0.5)
    res = [f.feed(voz()) for _ in range(5)]   # 2560 muestras = 2 chunks de 1280
    assert res.count(True) == 1 and m.resets == 1

def test_cabeza_sin_compuerta_recibe_silencio():
    m = OwwFalso([0.0] * 10); m.sin_compuerta = True; f = WakeWordFeeder(m, 0.5)
    for _ in range(5): f.feed(np.zeros(512, np.float32))
    assert m.llamadas == 2

def test_silencio_no_llama_al_modelo():
    m = OwwFalso([]); f = WakeWordFeeder(m, 0.5)
    for _ in range(10): assert f.feed(np.zeros(512, np.float32)) is False
    assert m.llamadas == 0
```
- [ ] **Paso 2:** falla. **Paso 3:** implementa. **Paso 4:** pasa, y `pytest tests -q` completo también pasa.
- [ ] **Paso 5: Commit:** `git commit -am "feat(audio): wake word desde el bus (WakeWordFeeder)"` (antes, `git add` del archivo de test).

### Tarea 7: endpointer por energía + grabación desde el bus

**Archivos:**
- Crear: `audio/endpointing.py`, `tests/test_endpointing.py`
- Modificar: `audio/fast_recorder.py`

**Interfaces:**
- Produce, en `audio/endpointing.py`:
  - Constantes `ESPERANDO = "esperando"`, `HABLANDO = "hablando"`, `FIN = "fin"`, `SIN_VOZ = "sin_voz"`. `FRAME_MS = 32`.
  - `EnergyEndpointer(config: dict, no_speech_timeout: float)`. Reproduce la lógica del callback actual de `record_voice_adaptive` sobre frames de 32 ms: calibración durante `noise_calibration_seconds`, umbrales `silence_threshold` y ×1,4, piso de ruido ×2,0 y ×2,4, 2 frames seguidos para declarar voz, `silence_duration` de silencio para cerrar y `no_speech_timeout` sin voz. El volumen es el RMS del frame.
    - `.feed(frame) -> str`: devuelve uno de los 4 estados.
    - Atributos `.primer_voz: int | None` y `.ultima_voz: int | None` (índices de frame contados desde 0 en el primer `feed`).
- Produce, en `audio/fast_recorder.py`:
  - `record_from_bus(ctx, bus, endpointer, config, filename="input.wav", preroll_s=0.3) -> str | None`:
    - Se suscribe con `preroll_s` y alimenta al endpointer con cada frame.
    - Corta en `FIN`, en `SIN_VOZ`, con `ctx.exiting` o al llegar a `max_record_time`.
    - En `FIN`: `marcar(ctx, "fin_habla", t=time.monotonic() - (n_frames - 1 - endpointer.ultima_voz) * 0.032)` y `marcar(ctx, "fin_turno")`.
    - Recorta de `primer_voz - 8` a `ultima_voz + 6` frames y guarda con `save_audio_buffer(ctx, [audio], filename, 16000)`, donde `audio` es la concatenación float32 de shape `(n, 1)`.
    - Devuelve `None` si no hubo voz. Hace `unsubscribe` en un `finally`. Usa `step_timer("Grabación (bus)")`.
  - `record_voice_ptt_bus(ctx, bus, filename="input.wav") -> str | None`: se suscribe con `preroll_s=0.3`, junta frames mientras `ctx.recording_active.is_set()`, marca `fin_habla` y `fin_turno` al salir y guarda.

- [ ] **Paso 1: escribe los tests** (configuración: `{"silence_threshold": 0.01, "silence_duration": 0.32, "noise_calibration_seconds": 0.064}`, `no_speech_timeout=1.0`):
```python
import numpy as np
from audio.endpointing import EnergyEndpointer, FIN, SIN_VOZ, HABLANDO
CFG = {"silence_threshold": 0.01, "silence_duration": 0.32, "noise_calibration_seconds": 0.064}
def f(v): return np.full(512, v, np.float32)

def test_voz_y_silencio_cierra_turno():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(2)] + [e.feed(f(0.2)) for _ in range(5)] + [e.feed(f(0.0)) for _ in range(10)]
    assert FIN in estados and e.primer_voz == 2 and e.ultima_voz == 6
    assert estados.index(FIN) == 6 + 10        # 10 frames de silencio = 320 ms

def test_sin_voz_por_timeout():
    e = EnergyEndpointer(CFG, no_speech_timeout=1.0)
    estados = [e.feed(f(0.0)) for _ in range(40)]
    assert SIN_VOZ in estados and e.primer_voz is None   # 2 de calibración + 32 sin voz (1,0 s)
```
- [ ] **Paso 2:** fallan. **Paso 3:** implementa `EnergyEndpointer`. **Paso 4:** pasan.
- [ ] **Paso 5:** implementa `record_from_bus` y `record_voice_ptt_bus` (sin test unitario; se validan en la Tarea 8).
- [ ] **Paso 6: Commit:** `git add audio/endpointing.py tests/test_endpointing.py && git commit -am "feat(audio): endpointer por energía y grabación desde el bus"`

### Tarea 8: conectar el bus en `agent.py`

**Archivos:**
- Modificar: `agent.py`

**Interfaces:**
- Consume: Tareas 5, 6 y 7.
- Produce:
  - `self.audio_bus: AudioBus | None` y `self.wake_feeder: WakeWordFeeder | None`.
  - `self._crear_endpointer(no_speech_timeout: float)`, que en esta tarea siempre devuelve un `EnergyEndpointer`; la Tarea 14 la amplía.

- [ ] **Paso 1:** agrega `"audio_bus": True` a `DEFAULT_CONFIG`, con un comentario.
- [ ] **Paso 2:** al final de `warm_up_logic`, si `CURRENT_CONFIG.get("audio_bus")`:
  - Crea `AudioBus(device=INPUT_DEVICE_NAME, preferred_rate=CURRENT_CONFIG.get("input_sample_rate"))`.
  - Si `start()` devuelve `False`, imprime `[AUDIO] Bus no disponible (<error>); usando camino anterior` y deja `self.audio_bus = None`.
  - Si `self.oww_model` existe, crea `self.wake_feeder = WakeWordFeeder(self.oww_model, WAKE_WORD_THRESHOLD)`.
  - Inicializa los dos atributos en `None` dentro de `__init__`.
- [ ] **Paso 3:** los wrappers delegan:
  - `detect_wake_word_or_ptt` → `wakeword.detect_wake_word_or_ptt_bus(self, self.audio_bus, self.wake_feeder)` si hay bus y feeder.
  - `record_voice_adaptive` → `recorder.record_from_bus(self, self.audio_bus, self._crear_endpointer(nst), CURRENT_CONFIG, filename)`, con `nst = no_speech_timeout` o el valor de la configuración.
  - `record_voice_ptt` → `recorder.record_voice_ptt_bus(...)`.
  - Sin bus, todo queda como antes.
- [ ] **Paso 4:** en `safe_exit`, antes del `time.sleep(0.2)`, si hay bus llama a `self.audio_bus.stop()`.
- [ ] **Paso 5:** `pytest tests -q` y `check_tools.py` sin errores.
- [ ] **Paso 6 [USUARIO]: verificación manual:**
  - El wake word funciona 5 de 5 veces.
  - Enter (PTT) graba y transcribe.
  - Una pregunta normal se graba completa.
  - Salir con Escape 10 veces (arrancando el agente cada vez) **sin segfault**: probar 3 veces esperando al wake word, 3 grabando y 4 mientras habla.
  - Con `"audio_bus": false` en `config.json`, todo funciona como antes.
  - La latencia `[LAT]` no empeora frente a la línea base.
- [ ] **Paso 7: Commit:** `git commit -am "feat: usar AudioBus para wake word, PTT y grabación (audio_bus)"`

---

## Fase 2: fin de turno con VAD + Smart Turn

### Tarea 9: descargar los modelos

**Archivos:**
- Crear: `scripts/descargar_modelos.sh`

- [ ] **Paso 1:** el script (bash, `set -euo pipefail`, idempotente: no vuelve a bajar lo que ya existe) descarga a `models/`:
  - `models/silero_vad.onnx`, desde `https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx`.
  - Smart Turn v3.2 en ONNX, la variante CPU int8 (~8 MB), desde el repo de Hugging Face `pipecat-ai/smart-turn-v3`. **Revisa el nombre exacto del archivo en la página del repo** y guárdalo como `models/smart-turn-v3.onnx`.
  - Anota en un comentario del script la URL exacta y la fecha.
- [ ] **Paso 2:** corre `bash scripts/descargar_modelos.sh && ls -la models/`. Esperado: los dos `.onnx`, el de Silero ~2 MB y el de Smart Turn ~8 MB.
- [ ] **Paso 3: Commit:** `git add scripts/descargar_modelos.sh && git commit -m "chore: script para descargar modelos de VAD y Smart Turn"`

### Tarea 10: `audio/vad.py` (Silero en ONNX)

**Archivos:**
- Crear: `audio/vad.py`, `tests/test_vad.py`

**Interfaces:**
- Produce: `SileroVAD(model_path: str, threshold: float = 0.5)`, con un `onnxruntime.InferenceSession` en CPU, `intra_op_num_threads=1` e `inter_op_num_threads=1`.
  - `.prob(frame: np.ndarray) -> float`: frame de 512 muestras float32.
  - `.is_speech(frame) -> bool`: `prob(frame) >= threshold`.
  - `.reset() -> None`
  - Detalles del modelo Silero v5 (verificar contra los nombres de entrada de la sesión):
    - Entradas `input` `[1, 64 + 512]`: las últimas 64 muestras del frame anterior (el contexto) concatenadas con el frame actual.
    - `state` `[2, 1, 128]` float32, en ceros al hacer reset.
    - `sr` int64 = 16000.
    - Salidas: probabilidad y estado nuevo.

- [ ] **Paso 1: escribe los tests** (saltar si falta `models/silero_vad.onnx`):
```python
import glob, os, wave, numpy as np, pytest, scipy.signal
from audio.vad import SileroVAD
MODELO = "models/silero_vad.onnx"
pytestmark = pytest.mark.skipif(not os.path.exists(MODELO), reason="falta modelo")

def cargar_voz_16k():
    ruta = sorted(glob.glob("sounds/greeting_sounds/*.wav"))[0]
    with wave.open(ruta) as w:
        sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
        x = np.frombuffer(w.readframes(n), np.int16).reshape(-1, ch)[:, 0].astype(np.float32) / 32768
    return scipy.signal.resample_poly(x, 16000, sr).astype(np.float32)

def test_silencio_baja_probabilidad():
    v = SileroVAD(MODELO)
    assert max(v.prob(np.zeros(512, np.float32)) for _ in range(20)) < 0.2

def test_voz_alta_probabilidad():
    v = SileroVAD(MODELO); x = cargar_voz_16k()
    probs = [v.prob(x[i:i+512]) for i in range(0, len(x) - 512, 512)]
    assert max(probs) > 0.5
```
  Si los saludos no son WAV o no tienen voz, usa otro archivo de `sounds/` que sí la tenga y anótalo en el test.
- [ ] **Paso 2:** fallan. **Paso 3:** implementa. **Paso 4:** pasan.
- [ ] **Paso 5: Commit:** `git add audio/vad.py tests/test_vad.py && git commit -m "feat(audio): Silero VAD en ONNX sin torch"`

### Tarea 11: log-mel de Whisper en numpy (`audio/mel.py`)

**Archivos:**
- Crear: `audio/mel.py`, `tests/test_mel.py`, `tests/fixtures/mel_referencia.npz`, `scripts/generar_fixture_mel.py`

**Interfaces:**
- Produce: `whisper_log_mel(audio: np.ndarray, n_samples: int = 128000) -> np.ndarray` de shape `(80, n_samples // 160)`, float32. Hace lo mismo que `WhisperFeatureExtractor` con `padding="max_length"`, `max_length=n_samples` y `truncation=True`, con el **mismo `do_normalize` que use la inferencia de referencia de Smart Turn** (ver Paso 1).

- [ ] **Paso 1:** lee `inference.py` del repo `github.com/pipecat-ai/smart-turn` y anota en el docstring de `audio/mel.py`:
  - Cómo prepara el audio: truncar a los últimos 8 s, si rellena a la izquierda o a la derecha, y si hace `do_normalize`.
  - El nombre de la entrada del modelo ONNX.
  - Si la salida ya es una probabilidad o hay que aplicar sigmoide.
- [ ] **Paso 2: fixture de referencia (una sola vez, fuera del venv del proyecto):**
  - Crea un venv temporal en el scratchpad e instala `transformers` y `numpy` ahí.
  - `scripts/generar_fixture_mel.py` genera 3 señales deterministas: ruido blanco con `seed=0` de 3 s, un tono de 440 Hz de 8 s y ruido de 10 s.
  - Les aplica la preparación de referencia de Smart Turn y guarda `audio_i` y `mel_i` en `tests/fixtures/mel_referencia.npz`.
  - Córrelo con el python de ese venv temporal. **No** instales `transformers` en el venv del proyecto.
- [ ] **Paso 3: escribe el test:**
```python
import numpy as np
from audio.mel import whisper_log_mel
def test_coincide_con_referencia():
    ref = np.load("tests/fixtures/mel_referencia.npz")
    for i in range(3):
        m = whisper_log_mel(ref[f"audio_{i}"])
        assert m.shape == ref[f"mel_{i}"].shape
        assert np.max(np.abs(m - ref[f"mel_{i}"])) < 1e-3
```
- [ ] **Paso 4:** falla. **Paso 5:** implementa. Algoritmo de Whisper, para guiarte:
```python
# n_fft=400, hop=160, ventana hann periódica (np.hanning(401)[:-1]), center=True con pad reflect de n_fft//2
# stft -> |X|^2 -> quitar la última columna -> filtros mel (80, 201) tipo Slaney (como librosa.filters.mel(sr=16000, n_fft=400, n_mels=80), norm="slaney", htk=False)
# log_spec = log10(max(mel, 1e-10)); log_spec = max(log_spec, log_spec.max() - 8.0); log_spec = (log_spec + 4.0) / 4.0
```
  Los filtros Slaney se implementan en numpy: la escala mel es lineal por debajo de 1000 Hz y logarítmica por encima, con normalización por área (`2 / (f_hi - f_lo)`). Calcúlalos una vez y guárdalos en caché en el módulo.
- [ ] **Paso 6:** pasa. **[ALTO]** si después de 2 intentos la diferencia sigue ≥ 1e-3: detente y muéstrale al usuario el error máximo y en qué señal ocurre.
- [ ] **Paso 7: Commit:** `git add audio/mel.py tests/test_mel.py tests/fixtures scripts/generar_fixture_mel.py && git commit -m "feat(audio): log-mel de Whisper en numpy (para Smart Turn sin transformers)"`

### Tarea 12: `audio/turn.py` (Smart Turn)

**Archivos:**
- Crear: `audio/turn.py`, `tests/test_turn.py`

**Interfaces:**
- Consume: `whisper_log_mel` (Tarea 11).
- Produce: `SmartTurn(model_path: str)`, con una sesión de onnxruntime en CPU e `intra_op_num_threads=2`.
  - `.prob_completo(audio: np.ndarray) -> float`: audio a 16 kHz float32; usa los últimos 8 s con la misma preparación que la referencia (Tarea 11, Paso 1) y devuelve una probabilidad en [0, 1].

- [ ] **Paso 1: escribe el test** (saltar si falta el modelo): la probabilidad está en [0, 1] para 2 s de ceros y para 10 s de ruido; y el tiempo medio de 10 llamadas con 8 s de audio es < 100 ms (para detectar un modelo equivocado o sin int8).
- [ ] **Paso 2:** falla. **Paso 3:** implementa. **Paso 4:** pasa.
- [ ] **Paso 5: Commit:** `git add audio/turn.py tests/test_turn.py && git commit -m "feat(audio): detector de fin de turno Smart Turn v3 en ONNX"`

### Tarea 13: `VadTurnEndpointer`

**Archivos:**
- Modificar: `audio/endpointing.py`, `tests/test_endpointing.py`

**Interfaces:**
- Consume: objetos con `.is_speech(frame) -> bool` (el VAD) y `.prob_completo(audio) -> float` (el detector de turno). Se usan por *duck typing*, para que los tests usen objetos falsos.
- Produce:
  - `VadTurnEndpointer(vad, turn, *, min_silence_ms=250, max_silence_ms=1200, turn_threshold=0.5, no_speech_timeout=4.5, min_speech_frames=3)`, con la misma interfaz que `EnergyEndpointer` (`feed`, `primer_voz`, `ultima_voz`) y además `.consultas_turno: int`.
  - Reglas:
    - Hay voz confirmada tras `min_speech_frames` frames de voz seguidos; `primer_voz` es el primero de ellos.
    - Una vez que hay voz, al cumplirse `ceil(min_silence_ms / 32)` frames de silencio seguidos se consulta **una vez** a `turn.prob_completo(audio_desde_primer_voz)`. Si da ≥ `turn_threshold`, devuelve `FIN`.
    - Si da menos, se sigue escuchando. Si vuelve la voz y luego hay otro silencio, se vuelve a consultar una vez. Con `ceil(max_silence_ms / 32)` frames de silencio, devuelve `FIN` sin consultar.
    - Sin voz confirmada durante `no_speech_timeout`, devuelve `SIN_VOZ`.
  - `cargar_endpointer_vad(config: dict, no_speech_timeout: float) -> VadTurnEndpointer | None`: usa `config["vad_model"]` (por defecto `"models/silero_vad.onnx"`) y `config["turn_model"]` (por defecto `"models/smart-turn-v3.onnx"`). Devuelve `None` e imprime `[VAD] Falta <ruta>; usando endpointing por energía` si falta un archivo. El modelo de turno se carga una sola vez por proceso (caché a nivel de módulo); el VAD es nuevo en cada llamada, porque tiene estado.

- [ ] **Paso 1: agrega los tests:**
```python
from audio.endpointing import VadTurnEndpointer, cargar_endpointer_vad, FIN, SIN_VOZ
class VadFalso:
    def __init__(self, patron): self.p = iter(patron)
    def is_speech(self, frame): return next(self.p)
class TurnoFalso:
    def __init__(self, prob): self.prob = prob; self.llamadas = 0
    def prob_completo(self, audio): self.llamadas += 1; return self.prob
def correr(patron, prob, **kw):
    e = VadTurnEndpointer(VadFalso(patron), t := TurnoFalso(prob), **kw)
    estados = [e.feed(np.zeros(512, np.float32)) for _ in patron]
    return e, t, estados

def test_turno_completo_corta_a_250ms():
    e, t, est = correr([False]*3 + [True]*10 + [False]*20, 0.9)
    assert est.index(FIN) == 3 + 10 + 8 - 1 and t.llamadas == 1 and e.primer_voz == 3 and e.ultima_voz == 12

def test_turno_incompleto_espera_hasta_max_silencio():
    e, t, est = correr([True]*10 + [False]*45, 0.1)
    assert est.index(FIN) == 10 + 38 - 1 and t.llamadas == 1

def test_pausa_y_nueva_voz_reconsulta():
    _, t, est = correr([True]*5 + [False]*10 + [True]*5 + [False]*10, 0.1)
    assert t.llamadas == 2 and FIN not in est

def test_ruido_corto_no_es_voz():
    _, t, est = correr([True, True] + [False]*200, 0.9, no_speech_timeout=1.0)
    assert SIN_VOZ in est and t.llamadas == 0

def test_sin_modelos_devuelve_none(tmp_path):
    assert cargar_endpointer_vad({"vad_model": str(tmp_path / "no.onnx")}, 4.5) is None
```
- [ ] **Paso 2:** fallan. **Paso 3:** implementa. **Paso 4:** pasan.
- [ ] **Paso 5: Commit:** `git commit -am "feat(audio): endpointer VAD + Smart Turn con fallback"`

### Tarea 14: activar `endpointing: "vad"` en el agente

**Archivos:**
- Modificar: `agent.py`

- [ ] **Paso 1:** agrega a `DEFAULT_CONFIG`, con comentarios: `"endpointing": "vad"`, `"vad_model": "models/silero_vad.onnx"`, `"turn_model": "models/smart-turn-v3.onnx"`, `"vad_threshold": 0.5`, `"vad_min_silence_ms": 250`, `"turn_threshold": 0.5` y `"turn_max_silence_ms": 1200`.
- [ ] **Paso 2:** `_crear_endpointer(nst)`:
  - Si `endpointing == "vad"`, intenta `cargar_endpointer_vad(CURRENT_CONFIG, nst)`, pasándole los umbrales de la configuración (amplía la firma de `cargar_endpointer_vad` para leerlos de `config`).
  - Si devuelve `None` o el endpointing es otro, usa `EnergyEndpointer`.
  - En `warm_up_logic`, llama a `_crear_endpointer` una vez para precargar Smart Turn y fijar el log de fallback desde el arranque.
- [ ] **Paso 3:** `pytest tests -q` y `check_tools.py` sin errores.
- [ ] **Paso 4: Commit:** `git commit -am "feat: fin de turno con Silero VAD + Smart Turn (endpointing=vad)"`

### Tarea 15: benchmark de fin de turno sobre el corpus

**Archivos:**
- Crear: `benchmarks/benchmark_turn.py`, `tests/test_benchmark_turn.py`

**Interfaces:**
- Produce:
  - `evaluar_archivo(audio: np.ndarray, crear_endpointer, vad_referencia) -> dict`:
    - Agrega 2 s de ceros al final del audio y lo pasa en frames de 512 por el endpointer.
    - Calcula `ultima_voz_real`: el último frame del **audio original** con `vad_referencia.is_speech`, usando un `SileroVAD` nuevo.
    - Devuelve `{"fin_frame": int | None, "prematuro": bool, "retraso_ms": int | None}`, donde `prematuro = fin_frame < ultima_voz_real` y `retraso_ms = (fin_frame - ultima_voz_real) * 32`.
  - `main()`: recorre `corpus.csv` con el endpointer de energía y con el de VAD, cada uno con la configuración actual o con la que se pase por argumentos (`--min-silence`, `--max-silence`, `--turn-threshold`). Imprime, por tipo de frase y en total, el % de cortes prematuros y la mediana y el p90 de `retraso_ms`.

- [ ] **Paso 1:** test de `evaluar_archivo` con objetos falsos: un VAD falso que marca voz en los frames 0–9 y un endpointer falso que da `FIN` en el frame 5 → `prematuro is True`.
- [ ] **Paso 2:** falla. **Paso 3:** implementa. **Paso 4:** pasa.
- [ ] **Paso 5:** corre `./venv/bin/python benchmarks/benchmark_turn.py` y guarda la salida en `benchmarks/results/turno_v1.md`.
- [ ] **Paso 6 [ALTO]:** muéstrale el resultado al usuario. Criterio del spec: ≤ 10 % de prematuros y una mejora de ≥ 300 ms frente a energía. Si no se cumple, prueba 2 o 3 combinaciones de `--min-silence` y `--turn-threshold`, muéstralas en una tabla y deja que el usuario elija los valores. Ponlos en `config.json`.
- [ ] **Paso 7 [USUARIO]:** sesión real de 10 turnos. Compara `[LAT]` con la línea base y guarda el reporte en `benchmarks/results/latencia_fase2.md`.
- [ ] **Paso 8: Commit:** `git add benchmarks tests && git commit -am "feat(benchmarks): evaluación de fin de turno sobre el corpus + ajuste de umbrales"`

---

## Fase 3: interrumpir con la voz + conversación continua

### Tarea 16: lógica pura de turnos (`core/turnos.py`)

**Archivos:**
- Crear: `core/turnos.py`, `tests/test_turnos.py`

**Interfaces:**
- Produce:
  - `elegir_disparador(confirmacion_pendiente: bool, hubo_barge_in: bool, follow_up_s: float, hubo_respuesta: bool) -> str | None`. Prioridad: `"CONFIRM"` > `"BARGE"` > `"FOLLOW"` (si `follow_up_s > 0` y `hubo_respuesta`) > `None` (esperar el wake word).
  - `texto_para_memoria(texto_completo: str, dicho: list[str], interrumpido: bool) -> str`: si `interrumpido` y hay algo en `dicho`, devuelve `" ".join(dicho) + " [interrumpido]"`. Si `interrumpido` y `dicho` está vacío, devuelve `"[interrumpido]"`. Si no, devuelve `texto_completo`.
  - `BargeInDecider(duck_frames: int, confirm_frames: int, restore_frames: int)` con `.feed(hay_voz: bool) -> str` ∈ {`"nada"`, `"bajar"`, `"confirmar"`, `"restaurar"`} y `.reset()`:
    - Cuenta los frames de voz seguidos. Al llegar a `duck_frames` devuelve `"bajar"` (una vez); al llegar a `confirm_frames`, `"confirmar"` (una vez, y luego se resetea).
    - Si después de `"bajar"` pasan `restore_frames` frames sin confirmar, devuelve `"restaurar"` y se resetea.
    - Un frame sin voz reinicia la racha, pero no el reloj de restauración.

- [ ] **Paso 1: escribe los tests:**
```python
from core.turnos import elegir_disparador, texto_para_memoria, BargeInDecider

def test_confirmacion_tiene_prioridad():
    assert elegir_disparador(True, True, 6, True) == "CONFIRM"
def test_barge_in_antes_que_follow():
    assert elegir_disparador(False, True, 6, True) == "BARGE"
def test_follow_solo_si_hubo_respuesta():
    assert elegir_disparador(False, False, 6, True) == "FOLLOW"
    assert elegir_disparador(False, False, 6, False) is None
    assert elegir_disparador(False, False, 0, True) is None

def test_memoria_interrumpida():
    assert texto_para_memoria("A. B. C.", ["A.", "B."], True) == "A. B. [interrumpido]"
    assert texto_para_memoria("A. B.", [], True) == "[interrumpido]"
    assert texto_para_memoria("A. B.", ["A."], False) == "A. B."

def test_decider_baja_y_confirma():
    d = BargeInDecider(duck_frames=5, confirm_frames=11, restore_frames=25)
    salidas = [d.feed(True) for _ in range(11)]
    assert salidas[4] == "bajar" and salidas[10] == "confirmar" and salidas.count("nada") == 9

def test_decider_restaura_si_no_confirma():
    d = BargeInDecider(duck_frames=5, confirm_frames=11, restore_frames=25)
    salidas = [d.feed(True) for _ in range(5)] + [d.feed(False) for _ in range(30)]
    assert "restaurar" in salidas and "confirmar" not in salidas
```
- [ ] **Paso 2:** fallan. **Paso 3:** implementa. **Paso 4:** pasan.
- [ ] **Paso 5: Commit:** `git add core/turnos.py tests/test_turnos.py && git commit -m "feat(core): reglas de disparador de turno, memoria interrumpida y decisor de barge-in"`

### Tarea 17: `interrumpir()`, ducking y registro de lo dicho

**Archivos:**
- Modificar: `agent.py`, `audio/fast_tts.py`
- Crear: `tests/test_tts_puro.py`

**Interfaces:**
- Produce:
  - `BotGUI.interrumpir(motivo: str) -> None`: contiene el cuerpo actual de `handle_speaking_interrupt` (sin la condición de estado), más `print(f"[BARGE-IN] {motivo}")` y `self.tts_gain = 1.0`. `handle_speaking_interrupt` conserva su condición de estado y llama a `self.interrumpir("tecla")`.
  - `ctx.tts_gain: float` (1,0 en `__init__`) y `ctx.dicho_en_turno: list[str]`, que se vacía al iniciar cada turno en `safe_main_execution`.
  - `fast_tts.aplicar_ganancia(chunk: np.ndarray, gain: float) -> np.ndarray`: chunk int16. Devuelve el mismo objeto si `gain == 1.0`; si no, escala en float32, recorta y vuelve a int16.
  - `speak` aplica `aplicar_ganancia(chunk, getattr(ctx, "tts_gain", 1.0))` a cada chunk y, antes del primer `write`, hace `ctx.dicho_en_turno.append(clean)` (si el atributo existe).
  - `BotGUI._ajustar_memoria_por_interrupcion()`: si el último elemento de `session_memory` es de `assistant`, reemplaza su `content` por `texto_para_memoria(content, self.dicho_en_turno, True)`.

- [ ] **Paso 1:** tests de `aplicar_ganancia`: con ganancia 1,0 devuelve el mismo objeto (`is`); con 0,3 sobre `[1000, -1000]` da `[300, -300]`; con 2,0 sobre `[30000]` da `[32767]`.
- [ ] **Paso 2:** fallan. **Paso 3:** implementa todo lo de las Interfaces. **Paso 4:** pasan, y `check_tools.py` también.
- [ ] **Paso 5: Commit:** `git add tests/test_tts_puro.py && git commit -am "feat: interrumpir() reutilizable, ducking del TTS y registro de lo dicho"`

### Tarea 18: vigilante de barge-in

**Archivos:**
- Crear: `audio/barge_in.py`

**Interfaces:**
- Consume: `AudioBus`, `SileroVAD`, `WakeWordFeeder`, `BargeInDecider`, `ctx.interrumpir` y `ctx.current_state`.
- Produce: `BargeInWatcher(ctx, bus, modo: str, vad, wake_feeder, decider)`, con `.start()`, `.stop()` y el atributo `.evento: threading.Event` (se activa cuando hubo un barge-in).
  - Corre en un hilo daemon y se suscribe al bus una sola vez (`maxsize=100`, `preroll_s=0`).
  - Solo procesa frames si `ctx.current_state` es `BotStates.SPEAKING` o `BotStates.THINKING`. En cualquier otro estado descarta el frame y hace `decider.reset()` y `wake_feeder.reset()`.
  - Si `wake_feeder.feed(frame)` → `ctx.interrumpir("wakeword")` y `evento.set()`. Esto aplica en todos los modos menos `"off"`.
  - En los modos `"audifonos"` y `"parlantes"`, además pasa `vad.is_speech(frame)` al decider:
    - `"bajar"` → `ctx.tts_gain = 0.3`
    - `"restaurar"` → `ctx.tts_gain = 1.0`
    - `"confirmar"` → `ctx.interrumpir("voz")` y `evento.set()`
  - Termina cuando `ctx.exiting` o al llamar a `.stop()`.

- [ ] **Paso 1:** implementa la clase (la lógica de decisión ya está probada en la Tarea 16; esta clase solo la conecta).
- [ ] **Paso 2:** `./venv/bin/python -c "import audio.barge_in"` sin errores.
- [ ] **Paso 3: Commit:** `git add audio/barge_in.py && git commit -m "feat(audio): vigilante de barge-in por VAD y wake word"`

### Tarea 19: barge-in y conversación continua en el bucle principal

**Archivos:**
- Modificar: `agent.py`

- [ ] **Paso 1:** agrega a `DEFAULT_CONFIG`, con comentarios: `"barge_in": "solo_wakeword"` (valores: `off`, `solo_wakeword`, `audifonos`, `parlantes`), `"barge_in_duck_ms": 150`, `"barge_in_confirm_ms": 350`, `"barge_in_restore_ms": 800` y `"follow_up_seconds": 6`.
- [ ] **Paso 2:** al final de `warm_up_logic`, si hay bus y `barge_in != "off"`:
  - Crea un `SileroVAD` **propio** (un objeto separado del recorder).
  - Crea un **segundo** `openwakeword.model.Model`, igual que `self.oww_model` en `__init__`, envuelto en un `WakeWordFeeder` propio.
  - Crea el `BargeInDecider` con frames = `ceil(ms / 32)`. Para `confirm_frames` usa `barge_in_confirm_ms`, o 500 ms si el modo es `"parlantes"` y la configuración no fija otro valor.
  - Arranca `self.barge_watcher`.
  - Si `barge_in` pide VAD pero no hay modelo VAD, baja a `"solo_wakeword"` con un aviso. Si no hay bus, no hay vigilante, con un aviso.
  - En `safe_exit`, detén el vigilante antes que el bus.
- [ ] **Paso 3:** reestructura el inicio del `while True` de `safe_main_execution` con `elegir_disparador`:
  - Conserva el bloque actual de "confirmación vencida".
  - Calcula `disparo = elegir_disparador(awaiting_confirmation, self.barge_watcher is not None and self.barge_watcher.evento.is_set(), CURRENT_CONFIG.get("follow_up_seconds", 0), self._hubo_respuesta)`.
  - Si da `None`, se usa el wake word como hoy.
  - `self._hubo_respuesta` vale `False` al inicio, en cada `continue` de "No escuché nada" o "No entendí eso" y tras un wake word; vale `True` justo después de `chat_and_respond`.
  - `"BARGE"`: limpia el evento, estado `LISTENING` con `"¡Te escucho!"` y graba con `record_from_bus(..., preroll_s=barge_in_confirm_ms/1000 + 0.5)`.
  - `"FOLLOW"`: estado `LISTENING` con `"Te sigo escuchando..."` y `record_voice_adaptive(no_speech_timeout=follow_up_seconds)`.
  - `"CONFIRM"`: igual que hoy.
- [ ] **Paso 4:** después de `chat_and_respond`, si `self.interrupted.is_set()` o hubo evento de barge-in, llama a `self._ajustar_memoria_por_interrupcion()`. Al empezar cada turno: `self.dicho_en_turno = []` y `self.tts_gain = 1.0`.
- [ ] **Paso 5:** `pytest tests -q` y `check_tools.py` sin errores.
- [ ] **Paso 6 [USUARIO]:** verificación con `"barge_in": "audifonos"` y audífonos puestos:
  - Pídele una respuesta larga ("cuéntame la historia de Colombia") y háblale encima: debe callarse en ≤ 500 ms en 9 de 10 intentos, y la frase nueva debe transcribirse completa, incluida la primera palabra.
  - Después de una respuesta, hablar sin decir "BMO" dentro de 6 s debe funcionar; con silencio, debe volver a "Esperando...".
  - "Apaga el computador" → la confirmación sigue funcionando; responde "no".
  - Con la TV a volumen normal: ≤ 1 interrupción falsa en 10 respuestas.
  - Escape mientras habla, 5 veces, sin segfault.
  - Guarda las notas en `benchmarks/results/barge_in_fase3.md`.
- [ ] **Paso 7: Commit:** `git commit -am "feat: interrupción por voz (barge_in) y conversación continua (follow_up_seconds)"`

---

## Fase 4: primer audio antes

### Tarea 20: voz medium femenina

**Archivos:**
- Crear: `scripts/listar_voces_es.py`
- Modificar: `audio/fast_tts.py`, `agent.py`

**Interfaces:**
- Produce: la clave de configuración `"voice_speaker": None` (int o `None`). Si es un int, `_synthesize_persistent` agrega `"speaker_id": n` al JSON que se le manda a Piper, y `_synthesize_oneshot` agrega `--speaker n`.

- [ ] **Paso 1:** `listar_voces_es.py` descarga `https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json` e imprime las voces con `language.family == "es"` y `quality == "medium"`, con su clave, el número de hablantes y `speaker_id_map`.
- [ ] **Paso 2:** córrelo y muéstrale la lista al usuario.
- [ ] **Paso 3 [USUARIO]:** el usuario indica cuáles son femeninas, o cuáles quiere probar. Descarga el `.onnx` y el `.onnx.json` de cada una a `piper/` y genera una muestra con cada voz o hablante:
```bash
echo "Hola, soy BMO. ¿Quieres jugar videojuegos?" | ./piper/piper --model piper/<voz>.onnx [--speaker N] --output_file /tmp/<voz>.wav
```
  Reprodúcelas con `aplay`.
- [ ] **Paso 4 [ALTO]:** el usuario elige. Pon `voice_model` y `voice_speaker` en `config.json`.
- [ ] **Paso 5:** implementa `voice_speaker` y agrégala a `DEFAULT_CONFIG`.
- [ ] **Paso 6 [USUARIO]:** 10 turnos con `[LAT]`; anota la mejora de `tts_primer_audio` en `benchmarks/results/latencia_fase4.md`.
- [ ] **Paso 7: Commit:** `git add scripts/listar_voces_es.py && git commit -am "feat(tts): voz medium femenina y soporte de speaker_id"`

### Tarea 21: corte por cláusula para el primer fragmento

**Archivos:**
- Crear: `core/text_split.py`, `tests/test_text_split.py`
- Modificar: `agent.py`

**Interfaces:**
- Produce: `dividir_para_tts(buf: str, primer_fragmento: bool, min_palabras: int) -> tuple[list[str], str]`.
  - Primero aplica exactamente la lógica actual de `BotGUI._split_complete_sentences`; muévela aquí sin cambios.
  - Si no hay oraciones completas, `primer_fragmento` es verdadero y `min_palabras > 0`: corta en el primer `[,;:]` **seguido de un espacio** cuyo texto anterior tenga ≥ `min_palabras` palabras.
  - `BotGUI._split_complete_sentences` queda como un envoltorio que llama a `dividir_para_tts(buf, False, 0)`.
  - En `_stream_llm_to_tts`, llama a `dividir_para_tts(sentence_buffer, not started_speaking, CURRENT_CONFIG.get("tts_first_chunk_words", 6))`.
  - Agrega `"tts_first_chunk_words": 6` a `DEFAULT_CONFIG`.

- [ ] **Paso 1: escribe los tests:**
```python
from core.text_split import dividir_para_tts as d
def test_oracion_gana(): assert d("Hola, ¿cómo estás? Bien", True, 6) == (["Hola, ¿cómo estás?"], "Bien")
def test_corta_clausula_larga(): assert d("Bueno, la capital de Francia es París, una ciudad", True, 6) == (["Bueno, la capital de Francia es París,"], "una ciudad")
def test_no_corta_si_no_es_primero(): assert d("Bueno, la capital de Francia es París, una", False, 6) == ([], "Bueno, la capital de Francia es París, una")
def test_no_corta_decimales(): assert d("Unos 3,5 millones de personas viven ahí, más o", True, 6) == (["Unos 3,5 millones de personas viven ahí,"], "más o")
def test_cero_desactiva(): assert d("Bueno, la capital de Francia es París, una", True, 0)[0] == []
```
- [ ] **Paso 2:** fallan. **Paso 3:** implementa. **Paso 4:** pasan, y `check_tools.py` también.
- [ ] **Paso 5: Commit:** `git add core/text_split.py tests/test_text_split.py && git commit -am "feat(tts): primer fragmento por cláusula (tts_first_chunk_words)"`

### Tarea 22: frases pre-sintetizadas

**Archivos:**
- Crear: `audio/frases_cache.py`
- Modificar: `audio/fast_tts.py`, `tests/test_tts_puro.py`

**Interfaces:**
- Produce:
  - `audio/frases_cache.py` con `FRASES_PUENTE = ["Mmm…", "A ver…", "Déjame ver.", "Un momento."]` y `FRASES_CACHE: list[str]`. Esta última son las `FRASES_PUENTE` más **todos los textos literales constantes** que se hablan sin pasar por el LLM. Búscalos con `grep -n '_say("' agent.py` y con `grep -rn 'return "SAY::' tools/` (solo cadenas sin variables) y cópialos tal cual.
  - En `fast_tts`:
    - `clave_cache(texto: str) -> str` = `normalize_for_speech(texto).strip().lower()`.
    - `_AUDIO_CACHE: dict[str, tuple[np.ndarray, int]]`.
    - `precalentar_cache(config) -> int`: sintetiza cada frase con `_synthesize_persistent` y devuelve cuántas guardó. Se llama al final de `warm_up`, con `step_timer("Warmup caché de frases")`.
    - `speak` busca `_AUDIO_CACHE.get(clave_cache(text))` antes de sintetizar.

- [ ] **Paso 1:** test con `monkeypatch` de `fast_tts._synthesize_persistent` (devuelve `(np.ones(10, np.int16), 22050)`):
  - `precalentar_cache({...}) == len(FRASES_CACHE)`.
  - `clave_cache("  Listo. ") == clave_cache("listo.")`.
- [ ] **Paso 2:** falla. **Paso 3:** implementa. **Paso 4:** pasa.
- [ ] **Paso 5: Commit:** `git add audio/frases_cache.py && git commit -am "feat(tts): caché de frases pre-sintetizadas"`

---

## Fase 5: LLM

### Tarea 23: medir CPU vs iGPU y la caché del prefijo

**Archivos:**
- Crear: `benchmarks/benchmark_llm_ttft.py`

**Interfaces:**
- Produce: un script que arma los mensajes **igual que `benchmarks/benchmark_tools.py`** (system prompt real, few-shots, `TOOLS`), con una pregunta abierta fija y otra de tool.
  - Hace 5 llamadas a `ollama.chat(stream=True, tools=TOOLS)` por pregunta y mide el tiempo hasta el primer chunk con contenido o tool_call.
  - Con el chunk final (`done`), reporta `prompt_eval_count`, `prompt_eval_duration` y `eval_count / eval_duration` (tok/s).
  - Imprime la corrida 1 aparte y la mediana de las corridas 2 a 5 (para ver si se reusa la caché del prefijo).
  - `--etiqueta` va en el título de la salida.

- [ ] **Paso 1:** implementa y corre `--help`.
- [ ] **Paso 2 [USUARIO]:** con `ollama serve` normal: `./venv/bin/python benchmarks/benchmark_llm_ttft.py --etiqueta cpu > benchmarks/results/llm_cpu.md`. Luego reinicia Ollama con `OLLAMA_VULKAN=1 OLLAMA_IGPU_ENABLE=1 ollama serve` (sin `OLLAMA_IGPU_ENABLE=1` Ollama descarta la Iris Xe en silencio y corre en CPU) y repite con `--etiqueta vulkan`. Comprueba con `ollama ps` que PROCESSOR diga `100% GPU`.
- **No cambies `num_thread`** (sigue `max(4, cpu_count-4)` = 12): con el prompt real se midió 4 hilos 7,8 tok/s frente a 12 hilos 8,9 tok/s, y 4 hilos duplican el prefill en frío. El informe de `docs/BMO más rápido…md` recomienda 4 basándose en una medición con prompt corto que no aplica. Ya hay mediciones previas en `docs/superpowers/ESTADO-2026-12-02.md`; este script solo las deja reproducibles.
- [ ] **Paso 3 [ALTO]:** muestra la comparación. Si Vulkan gana en tok/s y en TTFT, documenta en el README cómo arrancar Ollama así. Si en las corridas 2 a 5 `prompt_eval_count` no baja mucho frente a la corrida 1, el prefijo no se está reusando: reporta qué cambia entre turnos (`_recent_chat_context`, few-shots) antes de tocar nada.
- [ ] **Paso 4: Commit:** `git add benchmarks && git commit -m "feat(benchmarks): TTFT y tok/s de granite en CPU vs Vulkan"`

### Tarea 24: frase puente

**Archivos:**
- Modificar: `agent.py`, `core/turnos.py`, `tests/test_turnos.py`

**Interfaces:**
- Consume: `FRASES_PUENTE` (Tarea 22).
- Produce:
  - `core.turnos.elegir_frase_puente(frases: list[str], ultima: str | None, rng=random) -> str`: elige al azar y nunca repite `ultima` si hay más de una frase.
  - En `_stream_llm_to_tts`, **solo si `tools_arg`**: un `threading.Timer(bridge_after_ms / 1000, ...)` que, si para entonces no se empezó a hablar, no hay tool calls y no hubo interrupción, apaga el sonido de pensar y encola la frase puente con `_enqueue_spoken_sentence`. El timer se cancela en el `finally` de la función y cuando `started_speaking` pasa a verdadero.
  - Agrega `"bridge_after_ms": 600` a `DEFAULT_CONFIG` (0 = desactivado).

- [ ] **Paso 1:** test: con `FRASES_PUENTE` y `ultima="A ver…"`, 50 llamadas nunca devuelven `"A ver…"`; con una lista de un solo elemento, devuelve ese elemento.
- [ ] **Paso 2:** falla. **Paso 3:** implementa. **Paso 4:** pasa, y `check_tools.py` también.
- [ ] **Paso 5 [USUARIO]:** 10 turnos de conversación con `[LAT]` y reporte en `benchmarks/results/latencia_fase5.md`. Criterio del spec: `fin_turno → tts_primer_audio` en la ruta llm ≤ 1.000 ms p50.
- [ ] **Paso 6: Commit:** `git commit -am "feat: frase puente cuando el LLM tarda (bridge_after_ms)"`

---

## Fase 6: STT con Parakeet (con compuerta)

### Tarea 25: `audio/stt_parakeet.py`

**Archivos:**
- Crear: `audio/stt_parakeet.py`, `tests/test_stt_parakeet.py`
- Modificar: `requirements.txt` (agregar `sherpa-onnx`), `scripts/descargar_modelos.sh`

**Interfaces:**
- Produce: `ParakeetSTT(model_dir: str, num_threads: int = 4)`.
  - Usa `sherpa_onnx.OfflineRecognizer.from_transducer(encoder=..., decoder=..., joiner=..., tokens=..., num_threads=..., model_type="nemo_transducer")` con los archivos `encoder.int8.onnx`, `decoder.int8.onnx`, `joiner.int8.onnx` y `tokens.txt`. Verifica los nombres reales dentro del tarball.
  - `.transcribe(filename: str, prompt_override=None) -> str | None` (misma firma que `FastWhisperSTT.transcribe`; `prompt_override` se ignora). Envuelve la llamada en `step_timer("Transcripción, Parakeet")`.
  - El script de descarga agrega `sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` desde los releases `asr-models` de `k2-fsa/sherpa-onnx` a `models/`.

- [ ] **Paso 1:** `./venv/bin/pip install sherpa-onnx` y corre el script de descarga.
- [ ] **Paso 2:** test (saltar si falta el modelo o el corpus): la transcripción del primer archivo `comando` del corpus no está vacía, y `calcular_wer` (Tarea 26) frente a su texto es < 0,5.
- [ ] **Paso 3:** implementa. **Paso 4:** pasa.
- [ ] **Paso 5: Commit:** `git add audio/stt_parakeet.py tests/test_stt_parakeet.py && git commit -am "feat(stt): Parakeet TDT v3 int8 vía sherpa-onnx"`

### Tarea 26: WER del corpus y compuerta

**Archivos:**
- Crear: `benchmarks/metricas.py`, `benchmarks/benchmark_stt_corpus.py`, `tests/test_metricas.py`
- Modificar: `agent.py`

**Interfaces:**
- Produce:
  - `benchmarks.metricas.calcular_wer(ref: str, hyp: str) -> float`: normaliza a minúsculas, sin tildes (NFD, quitando los `Mn`), sin puntuación y con espacios colapsados. Es la distancia de Levenshtein entre palabras dividida por el número de palabras de la referencia. Si la referencia está vacía, devuelve 0,0 cuando la hipótesis también lo está, y 1,0 si no.
  - El benchmark transcribe todo el corpus con whisper (`FastWhisperSTT(config)` con `start_server()` y `stop_server()` al final) y con Parakeet, y reporta el WER medio y la latencia media por motor y por tipo de frase.
  - En `agent.py`: `"stt_engine": "whisper"` y `"parakeet_dir": "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8"` en `DEFAULT_CONFIG`.
    - Si `stt_engine == "parakeet"` y el modelo existe, se crea `self.stt_parakeet`.
    - `transcribe_audio` usa Parakeet excepto cuando hay `prompt_override` (los turnos de confirmación siguen con whisper) o cuando Parakeet devuelve vacío o `None`; en esos casos cae a whisper.
    - whisper-server se sigue arrancando como respaldo.

- [ ] **Paso 1: escribe los tests:**
```python
from benchmarks.metricas import calcular_wer as w
def test_normaliza(): assert w("Abre Spotify.", "abre spotify") == 0.0
def test_borrado(): assert w("pon música en youtube", "pon musica youtube") == 0.25
def test_vacios(): assert w("", "") == 0.0 and w("", "hola") == 1.0
```
- [ ] **Paso 2:** fallan. **Paso 3:** implementa `metricas.py`, el benchmark y los cambios en `agent.py`. **Paso 4:** pasan, y `check_tools.py` también.
- [ ] **Paso 5:** corre `./venv/bin/python benchmarks/benchmark_stt_corpus.py > benchmarks/results/stt_corpus.md`.
- [ ] **Paso 6 [ALTO]:** muestra el resultado al usuario. Criterio del spec: Parakeet se activa por defecto solo si no empeora el WER de los `comando` en más de 2 puntos y baja la latencia. Si falla solo en los comandos cortos, propón como siguiente paso los hotwords de sherpa-onnx (requieren `decoding_method="modified_beam_search"` y un archivo de hotwords con nombres de apps y de la TV) y espera la decisión del usuario. **El usuario decide** el valor de `stt_engine` en `config.json`.
- [ ] **Paso 7: Commit:** `git add benchmarks tests && git commit -am "feat(stt): compuerta WER whisper vs Parakeet sobre el corpus (stt_engine)"`

---

## Fase 7: cancelación de eco para los parlantes

### Tarea 27: PipeWire echo-cancel

**Archivos:**
- Crear: `config/pipewire/bmo-echo-cancel.conf`
- Modificar: `README.md`, `agent.py`, `audio/fast_tts.py`

**Interfaces:**
- Produce: la clave `"aec_enabled": False`. Si es `True`, `agent.py` hace `os.environ["PULSE_SOURCE"] = "bmo_ec_source"` y `os.environ["PULSE_SINK"] = "bmo_ec_sink"` **antes de abrir cualquier stream**: justo después de `CURRENT_CONFIG = load_config()`. Además usa el dispositivo `"pulse"` para la entrada (`INPUT_DEVICE_NAME`) y la salida (el `device=` de `RawOutputStream` en `speak` y en `play_sound`), mediante la clave `"output_device"` (`None` por defecto; `"pulse"` cuando `aec_enabled`).

- [ ] **Paso 1:** crea el archivo:
```
context.modules = [
  { name = libpipewire-module-echo-cancel
    args = {
      library.name  = aec/libspa-aec-webrtc
      monitor.mode  = false
      capture.props = { node.name = "bmo_ec_capture" node.passive = true }
      source.props  = { node.name = "bmo_ec_source" node.description = "BMO Echo Cancel Source" priority.session = 0 }
      sink.props    = { node.name = "bmo_ec_sink" node.description = "BMO Echo Cancel Sink" priority.session = 0 }
      playback.props = { node.name = "bmo_ec_playback" node.passive = true }
    }
  }
]
```
- [ ] **Paso 2:** README: una sección "Cancelación de eco (parlantes)" con los pasos `cp config/pipewire/bmo-echo-cancel.conf ~/.config/pipewire/pipewire.conf.d/` y `systemctl --user restart pipewire pipewire-pulse`, cómo activar `aec_enabled` y `"barge_in": "parlantes"`, y la advertencia de que el audio de la TV no se cancela.
- [ ] **Paso 3:** implementa `aec_enabled` y `output_device`.
- [ ] **Paso 4 [USUARIO]:** instala el archivo y reinicia PipeWire. `pactl list short sources | grep bmo_ec_source` debe aparecer.
- [ ] **Paso 5 [ALTO]:** con el agente corriendo y `aec_enabled: true`, `pactl list source-outputs | grep -i -A3 bmo` debe mostrar que el agente lee de `bmo_ec_source`, y `pactl list sink-inputs` que el TTS sale por `bmo_ec_sink`. Si sounddevice no respeta `PULSE_SOURCE`/`PULSE_SINK`, **detente** y reporta qué dispositivos lista `./venv/bin/python -c "import sounddevice as sd; print(sd.query_devices())"`; no inventes otro mecanismo sin consultar.
- [ ] **Paso 6 [USUARIO]:** con los parlantes a volumen moderado y `"barge_in": "parlantes"`:
  - 20 respuestas largas sin hablar: debe haber 0 auto-interrupciones.
  - Interrumpir a 2 m debe funcionar en 8 de 10 intentos.
  - Guarda las notas en `benchmarks/results/aec_fase7.md`.
  - Si hay auto-interrupciones, el siguiente paso (fuera de este plan) es la confirmación por texto con parciales de Moonshine (spec, Fase 7). Anótalo y no lo implementes.
- [ ] **Paso 7: Commit:** `git add config/pipewire && git commit -am "feat: cancelación de eco con PipeWire para barge-in con parlantes (aec_enabled)"`

---

## Cierre

- [ ] Actualizar `README.md` (sección de arquitectura y claves nuevas) y `CLAUDE.md` (nuevos módulos `audio/bus.py`, `audio/endpointing.py`, `audio/vad.py`, `audio/turn.py`, `audio/barge_in.py`, `core/turnos.py`, `core/text_split.py`, los tests con pytest y `models/`).
- [ ] Reporte final de latencia frente a la línea base en `benchmarks/results/latencia_final.md`.
- [ ] Commit: `git commit -am "docs: BMO en tiempo real, arquitectura y resultados"`
- [ ] Revisión de toda la rama con un modelo más capaz antes de integrar (superpowers:requesting-code-review).
