> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Voz de BMO de calidad: examen automático, ciclo automatizado y datos sintéticos

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** bajar los errores de pronunciación de la voz Piper de BMO sin perder el timbre, midiendo cada
cambio con un examen automático en vez de a ciegas.

**Architecture:** tres partes, en este orden. (1) Un examen local (`voz_bmo/examen.py`) que sintetiza
frases fijas con cada `.onnx`, mide WER (whisper) y parecido (WeSpeaker) y ordena las voces; Kaggle
exporta un punto cada 100 épocas para que el examen elija. (2) El ciclo episodios → dataset → Kaggle →
examen con un solo script, y revisión humana solo donde whisper y Nemotron no coinciden. (3) Datos
sintéticos con Qwen3-TTS clonando a BMO para cubrir las palabras que faltan, y entrenamiento en dos
etapas (mezcla → solo reales).

**Tech Stack:** Python del venv (`piper-tts`, `audio/stt_whisper.WhisperSTT`, `audio/stt_nemotron.NemotronSTT`,
WeSpeaker de `voz_bmo/extraer_bmo.Huella`), `llama.cpp/build/bin/llama-tts` (Qwen3-TTS), Kaggle CLI
(`voz_bmo/kaggle.sh`), cuaderno `voz_bmo/entrenar_kaggle.ipynb` (piper-tts 1.8.0, LightningCLI).

**Spec:** esta conversación del 2026-12-04, resumida en «Contexto» abajo.

## Contexto (para retomar)

Estado al 2026-12-04:
- Dataset real: 386 frases, 17,4 min (`voz_bmo/datos/dataset/`, `revision.json` revisado a mano).
- Kaggle v5 reanudó desde la época 1000 (`voz_bmo/datos/kaggle_v2/.../last.ckpt`) hasta la 1877 (corte
  por tiempo). **No mejoró**: el modelo ya había convergido con estos datos. Resultados en
  `benchmarks/results/tts_clonacion.md`. Voces en `voz_bmo/datos/kaggle_salida/voces/`.
- Pruebas con 9 frases tipo agente (`benchmarks/tts_frases_bmo.txt`, muestras en
  `models/voces_prueba/ep1877_2026-12-04/`):

  | Voz | Errores reales | Parecido |
  |---|---|---|
  | `ep1877` (`length_scale` 1,15, la mejor Piper) | «loco»→«lobo»; «YouTube» casi | 0,790 |
  | `ep1877` normal | «YouTube»→«todo en la T», «Te lo»→«Que lo», «¡Listo!» | 0,790 |
  | Qwen3-TTS 1,7 B Q4_K_M clonando `ep1877` (ref `models/tts/ref/ref_ep1877.wav`) | ninguno | 0,757 |

- Al oído (usuario): Qwen3 suena «un poco a BMO y un poco a la voz TTS de mujer mexicana de Instagram»,
  sobre todo en «Abriendo YouTube en la tele». Es el acento por defecto de Qwen en español colándose.
- El criterio actual del cuaderno (`val_mos`, `val_mel`) no mide inteligibilidad: `ep1731` (mejor
  `val_mos`) se entiende peor que la última.
- Fuentes de audio: el usuario busca episodios de mejor calidad por medios legítimos (disco propio;
  si trae 5.1, el canal central es casi solo diálogo: `ffmpeg -af "pan=mono|c0=FC"`). No usar el
  servidor *arr para bajar episodios.
- Disco: 26 GB libres tras la limpieza del 2026-12-04. Kaggle: 30 h de GPU por semana.

**¿Un modelo más grande para los sintéticos?** Qwen3-TTS 1,7 B ya es el tamaño mayor de Qwen3-TTS; lo
que sí se puede subir es la cuantización (Q8_0 o F16 en vez de Q4_K_M: más fiel al timbre de la
referencia, ~2–4× más lento). Otros motores más grandes del `llama.cpp` local (Fish Audio S2 Pro,
Chatterbox, ZONOS3; ver `llama.cpp/docs/multimodal/tts.md`) pueden clonar distinto. No se sabe si eso
quita el acento «de Instagram»: la Tarea 6 lo mide con el examen antes de generar horas. Lo que más
ayuda contra el acento, en este orden: referencia de BMO **real** larga (20–30 s, no la de `ep1877`,
que ya es sintética), filtrar cada clip generado por parecido, y la etapa final de entrenamiento solo
con clips reales (recupera el timbre).

## Global Constraints

- Código, comentarios, commits y mensajes en español.
- Nunca versionar audio de episodios ni la voz del usuario: `voz_bmo/episodios/`, `voz_bmo/datos/`,
  `models/` siguen fuera de git. Sí se versionan scripts y listas de frases.
- El examen usa `whisper_server_port=8181` y `stt_initial_prompt="Bimo, Cali."` (como
  `benchmarks/tts_inteligibilidad.py`), para no chocar con un BMO abierto (8178) ni con `preparar.py` (8179).
- Parecido: huella media de `models/tts/centroide_bmo.npy` (la arma `benchmarks/tts_parecido.py`).
  Clips reales de BMO: 0,85–0,95.
- Síntesis con la librería `piper-tts` del venv (`PiperVoice`): el binario `piper/piper` 1.2.0 aborta
  con estos modelos.
- Tests sin micrófono, GUI, Ollama ni modelos grandes: lo que necesite un modelo se salta si falta.
- Kaggle: `piper-tts==1.8.0` fijo; salida del cuaderno ≤ 20 GB.

## Review Focus

- Números escritos con cifras por whisper («3» por «tres»): el WER del examen debe tratarlos como iguales (Tarea 1).
- Frases de una palabra («¡Listo!»): whisper alucina con audio de < 1 s; el examen debe marcarlas aparte, no promediarlas con el resto (Tarea 1).
- Un `.onnx` sin su `.onnx.json` al lado: el examen lo salta con aviso, no se cae (Tarea 2).
- Auto-aceptar con textos vacíos o de una palabra: no se aceptan solos (Tarea 4).
- Clip sintético que se corta o repite (Qwen a veces se cuelga): el filtro lo descarta por WER y por duración (Tarea 7).

---

## Parte 1: examen automático

### Task 1: métricas del examen

**Files:**
- Create: `voz_bmo/examen_metricas.py`
- Create: `voz_bmo/examen_frases.txt`
- Test: `tests/test_examen_voz.py`

**Interfaces:**
- Produces:
  - `numeros_a_palabras(texto: str) -> str`: enteros 0–999 en cifras → palabras en español («144» → «ciento cuarenta y cuatro», «2 a 1» → «dos a uno»). Sin dependencias nuevas (num2words no está en el venv).
  - `wer_examen(referencia: str, transcrito: str) -> float`: aplica `numeros_a_palabras` a ambos, `bmo`→`bimo`, y llama a `benchmarks.metricas.calcular_wer`.
  - `es_frase_corta(texto: str) -> bool`: True si tiene ≤ 2 palabras.
  - `puntaje(wer_medio: float, parecido_medio: float) -> float`: `parecido_medio - 0.5 * wer_medio` (más alto = mejor).

- [ ] **Step 1: escribir `voz_bmo/examen_frases.txt`**: 40 frases, una por línea, sin cifras (números escritos en palabras). Incluir tal cual las 9 de `benchmarks/tts_frases_bmo.txt` y las 4 de `benchmarks/tts_frases.txt`, y completar con: 5 de horas/fechas, 5 de recordatorios, 5 con nombres en inglés (YouTube, Spotify, Discord, Google, WhatsApp), 4 exclamaciones cortas («¡Listo!», «¡Claro!», «¡Uy!», «¡Hecho!»), 4 preguntas, 4 frases largas (> 15 palabras) de respuesta de búsqueda.
- [ ] **Step 2: tests que fallan** en `tests/test_examen_voz.py`:

```python
from voz_bmo.examen_metricas import numeros_a_palabras, wer_examen, es_frase_corta, puntaje

def test_numeros():
    assert numeros_a_palabras("La raíz de 144 es 12.") == "La raíz de ciento cuarenta y cuatro es doce."
    assert numeros_a_palabras("terminó 2 a 1") == "terminó dos a uno"
    assert numeros_a_palabras("a las 3 de la tarde") == "a las tres de la tarde"
    assert numeros_a_palabras("100 y 21") == "cien y veintiuno"

def test_wer_ignora_cifras():
    assert wer_examen("Son las nueve y media.", "Son las 9 y media.") == 0.0
    assert wer_examen("Hola, soy Bimo.", "Hola, soy BMO.") == 0.0

def test_frase_corta():
    assert es_frase_corta("¡Listo!") and not es_frase_corta("Abriendo YouTube en la tele.")

def test_puntaje_ordena():
    assert puntaje(0.0, 0.76) > puntaje(0.3, 0.80)
```

- [ ] **Step 3:** `./venv/bin/python -m pytest tests/test_examen_voz.py -q` → FAIL (módulo no existe).
- [ ] **Step 4:** implementar las cuatro funciones en `voz_bmo/examen_metricas.py`.
- [ ] **Step 5:** mismo comando → PASS.
- [ ] **Step 6:** `git add voz_bmo/examen_metricas.py voz_bmo/examen_frases.txt tests/test_examen_voz.py && git commit -m "feat(voz): métricas y frases del examen de voces"`

### Task 2: el examen

**Files:**
- Create: `voz_bmo/examen.py`
- Modify: `voz_bmo/README.md` (sección «Examen»)

**Interfaces:**
- Consumes: Tarea 1; `WhisperSTT(config)` con `start_server()/transcribe(ruta)/stop_server()`; `Huella()` y `leer_audio(ruta, SR_VAD)` de `voz_bmo.extraer_bmo` / `voz_bmo.preparar`; centroide de `models/tts/centroide_bmo.npy`.
- Produces: CLI `./venv/bin/python voz_bmo/examen.py <carpeta_o_onnx>... [--frases voz_bmo/examen_frases.txt] [--length-scale 1.0] [--salida informe.md]`. Escribe muestras en `models/voces_prueba/examen_<fecha>/<voz>/NN.wav` y un informe Markdown: una fila por voz (WER medio sin frases cortas, WER de frases cortas, parecido medio, puntaje, segundos de síntesis por segundo de audio), ordenada por puntaje, más las 5 frases con más error de la mejor voz. Función pública `examinar(onnx: Path, frases: list[str], length_scale: float) -> dict` (claves: `voz`, `wer`, `wer_cortas`, `parecido`, `puntaje`, `rtf`, `peores`).

- [ ] **Step 1:** implementar `examen.py` (síntesis con `PiperVoice.load(...).synthesize_wav(texto, wav, syn_config=SynthesisConfig(length_scale=...))`; un `.onnx` sin `.onnx.json` se salta con aviso; whisper se arranca una sola vez).
- [ ] **Step 2: verificar** con las voces existentes: `./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida/voces/ --length-scale 1.15`. Esperado: tabla con 5 voces; `ep1877` con parecido ≈ 0,79 y la frase «Abriendo YouTube…» entre las peores de alguna voz. Si el parecido difiere en más de 0,03 de `benchmarks/tts_parecido.py`, revisar el centroide.
- [ ] **Step 3:** añadir al README la sección «Examen» (comando y cómo leer el puntaje).
- [ ] **Step 4:** `git commit -m "feat(voz): examen automático de voces Piper"`

### Task 3: Kaggle exporta un punto cada 100 épocas y `kaggle.sh evaluar`

**Files:**
- Modify: `voz_bmo/entrenar_kaggle.ipynb` (celda 9: entrenar; celda 11: exportar)
- Modify: `voz_bmo/kaggle.sh` (nuevo subcomando `evaluar`)

**Interfaces:**
- Consumes: `voz_bmo/examen.py` (Tarea 2).
- Produces: salida del cuaderno con `voces/bmo-epNNNN.onnx` cada 100 épocas además de las actuales; `bash voz_bmo/kaggle.sh evaluar` = `bajar` + `examen.py datos/kaggle_salida/voces/ --salida datos/kaggle_salida/examen.md`.

- [ ] **Step 1:** en la celda 9, añadir a la línea de `piper.train fit` un segundo `ModelCheckpoint` de Lightning: `every_n_epochs=100`, `save_top_k=-1`, `filename="periodico-{epoch}"`. Comprobar con `python -m piper.train fit --print_config` (en Kaggle o en un venv local con piper-tts 1.8.0) que LightningCLI acepta la forma `--trainer.callbacks+=...` elegida.
- [ ] **Step 2:** en la celda 11, exportar también cada `periodico-epoch=*.ckpt` como `bmo-epNNNN.onnx` y borrar ese `.ckpt` después de exportarlo (cada uno pesa ~800 MB; la salida no puede pasar de 20 GB).
- [ ] **Step 3:** quitar la exportación de los 3 mejores por `val_mos` (ya no se eligen así); dejar `val_mel`, la última y `bmo-antes`.
- [ ] **Step 4:** subcomando `evaluar` en `kaggle.sh` y su línea en el encabezado de uso.
- [ ] **Step 5: verificar** con una corrida corta: `MAX_TIEMPO_S` de 40 min y `EPOCAS` hasta 200 → `lanzar`, esperar, `evaluar`. Esperado: ≥ 2 `bmo-epNNNN.onnx` y `examen.md` con su tabla. Luego devolver `MAX_TIEMPO_S` a 10 h 30 min.
- [ ] **Step 6:** `git commit -m "feat(voz): Kaggle exporta cada 100 épocas; kaggle.sh evaluar"`

## Parte 2: ciclo automatizado

### Task 4: auto-aceptar frases donde whisper y Nemotron coinciden

**Files:**
- Create: `voz_bmo/autorevisar.py`
- Modify: `voz_bmo/revisar.py` (mostrar solo pendientes; ya lo hace: comprobar)
- Test: `tests/test_examen_voz.py` (añadir)

**Interfaces:**
- Consumes: `transcripciones.json` (texto de whisper por clip), `NemotronSTT(model_dir).transcribe(ruta_wav_16k) -> str`, `REVISION` de `voz_bmo.extraer_bmo`.
- Produces: `coinciden(a: str, b: str) -> bool` (iguales tras minúsculas, sin tildes ni puntuación, `numeros_a_palabras`; False si alguna tiene < 3 palabras). CLI `./venv/bin/python voz_bmo/autorevisar.py [--solo PATRON]`: para cada clip sin revisar con `calidad.json` sin `motivos`, transcribe con Nemotron; si `coinciden`, escribe `{"estado": "ok", "texto": <whisper>, "auto": "coinciden"}`. Respaldo `revision.json.bak-auto-<hora>` antes de escribir. Imprime cuántas aceptó y cuántas quedan para `revisar.py`.

- [ ] **Step 1: tests que fallan:**

```python
from voz_bmo.autorevisar import coinciden

def test_coinciden():
    assert coinciden("¿Quieres jugar videojuegos?", "quieres jugar videojuegos")
    assert coinciden("Son las 9 y media", "son las nueve y media")
    assert not coinciden("Hola Finn", "hola fin")      # < 3 palabras
    assert not coinciden("vamos a la playa hoy", "vamos a la plaza hoy")
    assert not coinciden("", "")
```

- [ ] **Step 2:** correr → FAIL. **Step 3:** implementar. **Step 4:** correr → PASS.
- [ ] **Step 5: verificar contra la revisión humana existente:** un modo `--auditar` que corre `coinciden` sobre las 386 frases ya aceptadas a mano (comparando Nemotron con el texto corregido) y sobre las descartadas. Esperado: ninguna descartada «coincide» (si alguna, endurecer la regla) y anotar en el README qué fracción de las aceptadas se habría aceptado sola.
- [ ] **Step 6:** `git commit -m "feat(voz): auto-aceptar frases donde whisper y Nemotron coinciden"`

### Task 5: `voz_bmo/ciclo.sh`

**Files:**
- Create: `voz_bmo/ciclo.sh`
- Modify: `voz_bmo/README.md`

**Interfaces:**
- Consumes: `separar_voz.py`, `extraer_bmo.py`, `autorevisar.py`, `revisar.py`, `exportar.py`, `kaggle.sh`.
- Produces: `bash voz_bmo/ciclo.sh <etapa> [episodio]` con etapas en orden `separar` → `extraer` → `autorevisar` → `revisar` (interactiva, la única) → `exportar` → `entrenar` (= `kaggle.sh subir && kaggle.sh lanzar`) → `evaluar` (espera a que el cuaderno deje `RUNNING`, revisando cada 5 min, y llama a `kaggle.sh evaluar`). `bash voz_bmo/ciclo.sh todo <episodio>` corre hasta `revisar` y se detiene ahí; `bash voz_bmo/ciclo.sh seguir` corre de `exportar` a `evaluar`.

- [ ] **Step 1:** escribir el script (`set -euo pipefail`, cada etapa una función, encabezado de uso como `kaggle.sh`).
- [ ] **Step 2: verificar** `bash voz_bmo/ciclo.sh` sin argumentos (muestra el uso) y `bash voz_bmo/ciclo.sh autorevisar` sobre lo ya extraído (no debe tocar frases ya revisadas).
- [ ] **Step 3:** README: el ciclo completo en 5 líneas. `git commit -m "feat(voz): ciclo.sh encadena extraer → revisar → Kaggle → examen"`

## Parte 3: datos sintéticos con Qwen3-TTS

### Task 6: elegir motor y referencia (medir antes de generar horas)

**Files:**
- Create: `voz_bmo/sinteticas/qwen.py`
- Create: `voz_bmo/sinteticas/referencia.py`
- Create: `benchmarks/results/tts_sinteticas.md`

**Interfaces:**
- Produces:
  - `referencia.armar(n_segundos: float = 25.0) -> tuple[Path, str]`: junta las frases reales aprobadas con mejor `calidad.json` (`hablante` alto, sin `motivos`, `ruido_db` bajo) hasta ~25 s con 0,3 s de silencio entre ellas; escribe `models/tts/ref/ref_real_25s.wav` y devuelve (ruta, transcripción concatenada de `revision.json`).
  - `qwen.sintetizar(texto: str, salida: Path, ref_wav: Path, ref_texto: str, modelo: Path, mmproj: Path) -> bool` (llama a `llama-tts` con `--tts-lang es --tts-speaker-file --tts-speaker-text`; False si falla o no hay archivo).

- [ ] **Step 1:** implementar ambos módulos.
- [ ] **Step 2:** bajar Qwen3-TTS 1,7 B en Q8_0 (y F16 si cabe) desde el mismo repo de Hugging Face que el Q4_K_M de `models/tts/qwen3/`; anotar el repo exacto en el informe.
- [ ] **Step 3: comparar** con las 40 frases del examen (WER con `wer_examen`, parecido con el centroide), una carpeta por variante: Q4_K_M + `ref_ep1877.wav`; Q4_K_M + `ref_real_25s.wav`; Q8_0 + `ref_real_25s.wav`; F16 + `ref_real_25s.wav` si cabe. Opcional, si `llama-tts` los trae: Fish Audio S2 Pro o Chatterbox con la ref real. Anotar WER, parecido y velocidad en `benchmarks/results/tts_sinteticas.md`.
- [ ] **Step 4: punto de decisión con el usuario:** que escuche «Abriendo YouTube en la tele» y 3 frases más de cada variante (comando `aplay` en el informe). Se elige la variante con el oído del usuario; a igualdad, la de mayor parecido. Si ninguna le suena a BMO, parar la Parte 3 aquí.
- [ ] **Step 5:** `git commit -m "feat(voz): Qwen3-TTS para datos sintéticos; comparación de variantes"`

### Task 7: generar y filtrar el corpus sintético

**Files:**
- Create: `voz_bmo/sinteticas/frases.py`
- Create: `voz_bmo/sinteticas/generar.py`
- Test: `tests/test_examen_voz.py` (añadir)

**Interfaces:**
- Consumes: Tarea 6 (`qwen.sintetizar`, la variante elegida), Tarea 1 (`wer_examen`).
- Produces:
  - `frases.armar(n: int) -> list[str]`: frases de 3–20 palabras, sin cifras (`numeros_a_palabras`), sin repetidas, sin ninguna de `voz_bmo/examen_frases.txt` (para no examinar con lo entrenado). Fuentes: plantillas de respuestas de BMO (horas, recordatorios, clima, abrir apps, búsquedas) con nombres en inglés frecuentes, más frases que genere `granite4.1:3b` por Ollama con un prompt de «frases cortas que diría BMO de Hora de Aventura» si Ollama responde. Guarda `voz_bmo/sinteticas/frases.txt` (versionado).
  - `generar.py [--n 1500] [--reanudar]`: sintetiza cada frase a `voz_bmo/datos/sinteticas/wavs/s_NNNNN.wav` (22 050 Hz mono), la transcribe con whisper y la acepta solo si `wer_examen == 0`, parecido ≥ 0,72 y duración entre 0,6 y 1,6 × la duración que da Piper `ep1877` para el mismo texto (atrapa cortes y repeticiones). Escribe `voz_bmo/datos/sinteticas/metadata.csv` (`archivo.wav|texto`) e imprime minutos aceptados. Reanudable (salta lo ya hecho).

- [ ] **Step 1: test que falla:**

```python
from voz_bmo.sinteticas.frases import armar

def test_frases_sinteticas():
    fs = armar(200)
    assert len(fs) == len(set(fs)) and len(fs) >= 150
    assert not any(any(c.isdigit() for c in f) for f in fs)
    examen = set(open("voz_bmo/examen_frases.txt").read().splitlines())
    assert not examen & set(fs)
```

- [ ] **Step 2:** correr → FAIL. **Step 3:** implementar `frases.py`. **Step 4:** correr → PASS.
- [ ] **Step 5:** implementar `generar.py`; probar con `--n 20` y escuchar 5 clips aceptados y 2 rechazados.
- [ ] **Step 6:** correr en segundo plano `--n 1500` (meta: ≥ 60 min aceptados; a ~0,3× tiempo real son varias horas de CPU: dejarlo de noche). Disco: ~10 MB por minuto de audio.
- [ ] **Step 7:** `git commit -m "feat(voz): corpus sintético filtrado con Qwen3-TTS"`

### Task 8: entrenar en dos etapas y comparar

**Files:**
- Modify: `voz_bmo/exportar.py` (opción `--con-sinteticas`)
- Modify: `voz_bmo/entrenar_kaggle.ipynb` (celda 3/7/9: variable `ETAPA`)
- Modify: `benchmarks/results/tts_sinteticas.md`

**Interfaces:**
- Consumes: `voz_bmo/datos/sinteticas/metadata.csv` (Tarea 7), examen (Tareas 2–3).
- Produces: `exportar.py --con-sinteticas` arma `dataset_bmo_mezcla.zip` (reales + sintéticas, las reales repetidas 2× en `metadata.csv` para que pesen más). En el cuaderno, `ETAPA = "mezcla"` entrena con ese zip desde el punto de la época 1000; `ETAPA = "real"` reanuda desde el `last.ckpt` de la mezcla con `dataset_bmo.zip` solo (sin reescribir `warmstart_ckpt`; ver el arreglo de la celda 7).

- [ ] **Step 1:** `--con-sinteticas` en `exportar.py`; verificar que el zip tenga ambas partes y que `metadata.csv` cuadre con los `.wav`.
- [ ] **Step 2:** variable `ETAPA` en el cuaderno, y que `kaggle.sh subir` suba el zip que toque.
- [ ] **Step 3:** etapa `mezcla` (~6 h) → `kaggle.sh evaluar`. Anotar el mejor punto: se espera WER bajo y parecido menor.
- [ ] **Step 4:** `kaggle.sh punto` para bajar el `last.ckpt`; etapa `real` desde ahí (~3 h) → `kaggle.sh evaluar`.
- [ ] **Step 5: criterio de éxito** frente a `ep1877` con `length_scale` 1,15 en el examen: WER (sin frases cortas) menor que el de `ep1877` y parecido ≥ 0,78. Anotar la tabla en `benchmarks/results/tts_sinteticas.md`; el usuario escucha y decide.
- [ ] **Step 6:** si gana: copiar a `piper/bmo-es.onnx` (+ `.json` con `length_scale` elegido) y `"voice_model"` en `config.local.json`; probar un turno real con `./start_agent.sh`.
- [ ] **Step 7:** `git commit -m "feat(voz): entrenamiento en dos etapas con datos sintéticos"`

---

## Avance de la noche del 2026-12-06 (todas las tareas menos la 3; sin entrenar)

**Episodios nuevos** (9 `.mka` del usuario, HE-AAC 64 kb/s estéreo, pista 2 = doblaje latino):
originales en `voz_bmo/datos/mka/`, pista española sin recodificar en `voz_bmo/episodios/*_es.m4a`.
Separados en Kaggle (T4 ×2, 20 min) a `voz_bmo/datos/episodios_limpio/`; los separados de YouTube
quedaron en `voz_bmo/datos/episodios_limpio_youtube/`. 5 de los 9 son los mismos episodios que los
de YouTube (BMO Lost = T5·17, Football = T7·5, More You Moe = T7·14, Always BMO Closing = T10·2,
DL BMO = Tierras lejanas 1); nuevos: Be More, Ketchup, Come Along With Me, Jerry (Fionna y Cake).

- Extracción (`extraer_bmo.py --solo AT_`): 1504 candidatas, ~58 min.
- `heredar_revision.py --todos --recortar`: en los 5 repetidos copia la revisión a mano (alineación
  por envolvente, correlación 0,97–0,99) y recorta del audio nuevo las frases ya aprobadas con su
  texto corregido (verificadas con whisper). Resultado: **265 frases aprobadas, 10,4 min, todas de
  audio nuevo**, sin oír nada. Ketchup se emparejó por duración con T10·2 por error (correlación 0,06):
  ahora no hereda si la correlación < 0,5.
- Mismas 180 frases, YouTube frente a nuevo: parecido a BMO 0,86 / 0,85, rango dinámico 49,5 / 53,1 dB
  (nuevo mejor en 54 %), agudos 5–10 kHz iguales. **El audio nuevo es apenas mejor (menos ruido de
  fondo); lo que más aporta es la cantidad: 4 episodios nuevos.**
- **Pendientes de oír: 881 frases, 33 min** (650 de los 4 episodios nuevos). Ya tienen `similitud`:
  `./venv/bin/python voz_bmo/revisar.py --solo ep_at --orden similitud` (las más BMO primero).
- `dataset_bmo.zip` = solo audio nuevo (265 frases, 10,4 min, `exportar.py --solo-origen AT_`). El de
  YouTube (386 frases, 17,4 min) quedó en `dataset_bmo_youtube_2026-12-04.zip`.

**Tarea 1–2 (examen)**: hecho. Línea base en `benchmarks/results/tts_examen_2026-12-06.md`:
ep1763 0,752 y ep1877 0,745 de puntaje (WER 0,06–0,08, parecido 0,78–0,79).

**Tarea 4 (autorevisar)**: hecho pero **no sirve para aceptar sola**. Auditada contra 890 frases de
episodios revisadas a mano: aceptaría 56 buenas y 61 malas (~48 %). La huella WeSpeaker no separa a BMO
de otros personajes (mediana 0,83 aceptadas, 0,79 descartadas). Por defecto solo informa (`--aceptar`).

**Tarea 5 (`ciclo.sh`)**: hecho; `separar` sube/corre/baja en Kaggle solo; `autorevisar` = heredar.

**Tarea 6 (Qwen3)**: el mmproj de ggml-org **no trae el codificador de referencia** (el modo ICL con
transcripción caía a «solo huella» sin avisar más que en el log). Convertido en casa con
`convert_hf_to_gguf.py --mmproj` desde `Qwen/Qwen3-TTS-12Hz-1.7B-Base` (`models/tts/qwen3/hf/`, venv
`models/tts/qwen3/.venv-convertir`), y también el talker en Q8_0. 40 frases del examen:

| Variante | WER | Parecido | RTF (CPU ocupada) |
|---|---|---|---|
| Q4 · solo huella · ref `ep1877` | 0,007 | **0,787** | 3,0 |
| Q4 · ICL · ref `ep1877` | 0,007 | 0,720 | 6,8 |
| Q8 · ICL · ref `ep1877` | 0,000 | 0,694 | 6,8 |
| Q4 · ICL · ref real 25 s (mezcla de episodios YouTube) | 0,012 | 0,649 | 7,5 |
| Q8 · ICL · ref real 25 s | 0,007 | 0,638 | 7,8 |
| Q4 · solo huella · ref real 25 s de DL BMO nuevo | 0,000 | 0,781 | 4,4 |
| Q4 · ICL · ref real 25 s de DL BMO nuevo | 0,017 | 0,755 | 7,9 |

Q8 no mejora a Q4. **Falta el oído del usuario (paso 4)**: muestras en
`models/voces_prueba/sinteticas_2026-12-06/<variante>/NN.wav` (NN = línea de `examen_frases.txt`;
03 = «Abriendo YouTube en la tele»). Por ejemplo:
`aplay models/voces_prueba/sinteticas_2026-12-06/qwen-q4-huella_ref_ep1877/03.wav`.

**Tarea 7 (corpus sintético)**: el usuario eligió de oído **Q4 · ICL · ref real de DL BMO** (suena más a BMO aunque la huella dé 0,755); se genera en `voz_bmo/datos/sinteticas/`. El corpus anterior (398 clips, 19,4 min) quedó en `sinteticas_ref_ep1877/`. Antes: generándose de noche con la variante de mejores métricas (Q4 · solo
huella · ref `ep1877`), `logs/generar_sinteticas.log`, reanudable con `--reanudar`. A las 7:45: 430
de 1500, 74 % aceptadas (parecido medio 0,797), 15,6 min aceptados; se esperan ~55 min.
Si al usuario no le gusta cómo suena, se regenera con otra referencia (`--salida` a otra carpeta).

**Tarea 8**: listos `exportar.py --con-sinteticas` (reales ×2 + sintéticas → `dataset_bmo_mezcla.zip`),
`kaggle.sh subir` sube los dos zips y `ETAPA=mezcla|real bash voz_bmo/kaggle.sh lanzar`.

### Estado al 2026-12-06 por la mañana

- Revisión a mano **terminada**: dataset real = 455 frases, 17,7 min, solo audio nuevo
  (`exportar.py --solo-origen AT_` → `dataset_bmo.zip`). El de YouTube: `dataset_bmo_youtube_2026-12-04.zip`.
- `revisar.py` ya no pisa `revision.json` (relee antes de guardar).
- El usuario eligió **de oído** la variante Qwen `qwen-q4_ref_real_25s_AT_DL_BMO` (ICL con 25 s de BMO
  real de DL BMO, `models/tts/ref/ref_real_25s_AT_DL_BMO.wav`). Su corpus se genera en
  `voz_bmo/datos/sinteticas/` (`logs/generar_sinteticas.log`; ~66 % aceptadas; ~5 h para 1500 frases,
  ~40 min). Si se cortó: mismo comando con `--reanudar`:
  `./venv/bin/python voz_bmo/sinteticas/generar.py --ref models/tts/ref/ref_real_25s_AT_DL_BMO.wav --n 1500 --reanudar`
  Oír: `bash voz_bmo/sinteticas/escuchar.sh corpus`. Avance: `grep -c "OK " logs/generar_sinteticas.log`.
  El corpus anterior (copiaba a Piper ep1877; 398 clips, 19,4 min) quedó en `voz_bmo/datos/sinteticas_ref_ep1877/`.
- Kaggle: 29,6 h de GPU libres (se renueva el 2026-12-12). Único punto guardado: época 1000
  (`voz_bmo/datos/kaggle_v2/.../last.ckpt`).

### Entrenamiento en dos etapas (opción elegida por el usuario: esperar el corpus)

Pasos 1–3 los puede correr Claude cuando el corpus termine (avisando al lanzar); 4–6 con el usuario
(necesitan su oído).

0. **Corpus sintético** (en marcha). Por qué: los 17,7 min reales son frases de episodios y casi no
   traen palabras de asistente («YouTube», «¡Listo!», horas, recordatorios), que es donde falla hoy.
1. **Exportar** (1 min): `./venv/bin/python voz_bmo/exportar.py --solo-origen AT_ --con-sinteticas`
   → `dataset_bmo.zip` (reales) y `dataset_bmo_mezcla.zip` (reales ×2 + sintéticas). Reales ×2 para que
   el sintético no pese más que lo real.
2. **Subir** (~5 min): `bash voz_bmo/kaggle.sh subir` (los dos zips + punto de la época 1000). Por qué la
   1000 y no la 1877: de 1000 a 1877 no mejoró (ya se sabía el audio de YouTube); la 1000 tiene el
   timbre de BMO en español sin estar tan pegada a ese audio viejo.
3. **Etapa mezcla** (~6 h GPU): `ETAPA=mezcla HORAS=6 bash voz_bmo/kaggle.sh lanzar`. Aprende la
   pronunciación de las palabras nuevas. Esperado: WER baja, parecido baja un poco (algo de Qwen).
   Avance: `bash voz_bmo/kaggle.sh estado`.
4. **Bajar y medir la mezcla** (~15 min):
   `bash voz_bmo/kaggle.sh punto && mv voz_bmo/datos/kaggle_salida voz_bmo/datos/kaggle_salida_mezcla`
   `./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida_mezcla/voces/ --length-scale 1.15 --salida voz_bmo/datos/kaggle_salida_mezcla/examen.md`
   (`punto` baja también `last.ckpt`; se mueve la carpeta para que la etapa 2 no la pise.)
5. **Etapa solo reales** (~3 h GPU):
   `BMO_BASE=$(find voz_bmo/datos/kaggle_salida_mezcla -name last.ckpt) bash voz_bmo/kaggle.sh subir`
   `ETAPA=real HORAS=3 bash voz_bmo/kaggle.sh lanzar`
   Sigue desde la mezcla oyendo solo al BMO real: conserva la pronunciación y quita el acento de Qwen.
6. **Elegir la voz** (~15 min + oído): `bash voz_bmo/kaggle.sh bajar` y
   `./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida/voces/ --length-scale 1.15 --salida voz_bmo/datos/kaggle_salida/examen.md`.
   Éxito: WER < 0,084 (ep1877) y parecido ≥ 0,78; luego el usuario escucha. Si gana: copiar `.onnx` +
   `.onnx.json` a `piper/`, `"voice_model"` en `config.local.json`, probar con `./start_agent.sh`.

Total ~9 h de GPU de 29,6. En reloj: ~5 h corpus + 6 h mezcla + 3 h reales.

### (Antiguo) Para mañana (en orden)

1. Oír las muestras de Qwen y decidir si el corpus sintético sirve (si no, parar la Parte 3).
2. Revisar pendientes: `./venv/bin/python voz_bmo/revisar.py --solo ep_at --orden similitud`.
3. Decidir el dataset: solo audio nuevo (`exportar.py --solo-origen AT_`, hoy 10,4 min) o sumar lo de
   YouTube que no está en los episodios nuevos (las 92 frases de `202612022329`).
4. Entrenar: `exportar.py --solo-origen AT_ --con-sinteticas` → `kaggle.sh subir` →
   `ETAPA=mezcla bash voz_bmo/kaggle.sh lanzar` → `punto` → `BMO_BASE=... subir` → `ETAPA=real lanzar`
   → `examen.py` sobre las voces.
