> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Que BMO me entienda a mí (wake word, mi voz, mis palabras): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (o subagent-driven-development) para implementar este plan tarea por tarea. Los pasos usan checkbox (`- [ ]`).

**Goal:** Que BMO (1) se active con «bmo» casi sin falsas con la TV y gente hablando, (2) ignore en silencio lo que no dije yo, y (3) transcriba mejor *mis* palabras, aprendiendo de mis turnos reales.

**Architecture:** Tres frentes independientes, cada uno detrás de una clave de `DEFAULT_CONFIG` apagada por defecto, para no cambiar el comportamiento hasta haber medido. Primero se mide (scripts en `benchmarks/`), después se conecta al agente.

**Tech Stack:** Python 3.14, numpy, scikit-learn (cabeza del wake word), sherpa-onnx (WeSpeaker, Nemotron), pytest.

## Contexto (lo que el implementador necesita saber)

- **Grabación de ausencia (2026-12-04, desde ~19:10):** el usuario dejó el portátil en la sala con la TV y gente hablando, **sin estar él**. Se grabó con
  `ffmpeg -f pulse -i default -ar 16000 -ac 1 -f segment -segment_time 300 benchmarks/wakeword/ambiente_largo/%03d.wav`
  → trozos de 5 min, 16 kHz mono, en `benchmarks/wakeword/ambiente_largo/`. **Todo ahí es «no es el usuario»** (salvo quizá el último trozo, si volvió y habló antes de parar: lo revisa él en la Tarea 0).
- Es privado: voces de la casa y de la TV. `benchmarks/wakeword/` ya está en `.gitignore`. **Nunca** commitear audio, `logs/` ni lo que se cree en `benchmarks/turnos/`.
- **Wake word hoy:** cabeza personal `mlp` sobre embeddings de openWakeWord (`benchmarks/entrenar_wakeword.py`, se guarda en `models/wakeword_cabeza.npz`, la carga `audio/wakeword_head.cargar_detector`). El ambiente que usa son 13 min de `benchmarks/wakeword/ambiente/*.wav`, cortados en tramos de 30 s (`TRAMO_AMBIENTE_S`). No se sabe cuántas falsas hay **por hora**.
- **Las 11 activaciones de `benchmarks/wakeword/activaciones/`** (18:57–19:07 del 2026-12-04) son de la última sesión del agente; el usuario las revisa con `entrenar_wakeword.py --revisar-activaciones`.
- **Verificación de hablante ya existe** pero solo para el modo charla: `audio/hablante.py` (`VerificadorVoz.parecido(muestras, sr)` → coseno con `models/hablante/perfil.npy`, o `None` si no hay perfil o el audio es muy corto). El perfil se arma con `scripts/perfil_voz.py` desde `benchmarks/corpus/*.wav` (52 clips). Medido el 2026-12-04: voz ≥ 0,65 acepta 95 % de lo tuyo pero deja pasar ~26 % del ambiente *con sonido* — y ese ambiente quizá tenía la voz del usuario. La grabación de ausencia sirve justo para medirlo bien.
- **STT:** `audio/transcripcion.Transcriptor.transcribir(ruta)` devuelve el texto del turno (Nemotron en vivo; whisper de respaldo). Hoy **no** dice qué motor transcribió, y el WAV del turno (`input.wav`) se sobrescribe en cada turno: no queda corpus de turnos reales. Whisper acepta `stt_initial_prompt`; Nemotron no tiene prompt.
- WER: `benchmarks/metricas.calcular_wer(ref, hyp)`.
- Regla de la casa: **no escuchar sin wake word** (Silero oye «voz» de la TV 4–10 veces/min). Nada de este plan escucha sin wake word.

## Global Constraints

- Código, comentarios, mensajes, commits en español.
- Tests sin micrófono, red ni Ollama. Suite completa antes de cada commit: `./venv/bin/python -m pytest tests -q` (hoy: 369 passed).
- Toda clave nueva leída de la config va en `DEFAULT_CONFIG` de `core/config.py` con su comentario (lo exige `tests/test_config.py`). `config.json` es público: lo personal (correcciones con nombres, etc.) va en `config.local.json`.
- No commitear audio, `logs/`, `benchmarks/turnos/`, `config.local.json`. Los informes `.md` de `benchmarks/results/` sí, siempre que no citen frases privadas.
- Cada commit termina con `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- Tareas marcadas **[usuario]** las hace el usuario (necesitan oír audio o decidir); no las simules.

## Review Focus

- La puerta de voz (Tarea 5) debe **fallar abierta**: sin perfil, sin modelo, audio corto o excepción → se acepta el turno (nunca dejar a BMO sordo por un fallo del verificador).
- La puerta no aplica a PTT ni a CONFIRM/PREGUNTA (ahí ya hay intención explícita o contexto).
- Guardar turnos (Tarea 6) apagado por defecto; si la carpeta no se puede escribir, se avisa una vez y el turno sigue normal.
- Las correcciones de STT (Tarea 9) se aplican por palabra completa, sin tildes ni mayúsculas, y nunca dentro de otra palabra («bimo» → «bmo» no debe tocar «bimotor»).

---

## Frente A: wake word con la hora de ausencia

### Tarea 0 [usuario]: cerrar la grabación

- [ ] Parar ffmpeg con `q` (o Ctrl+C) al volver.
- [ ] Si hablaste cerca del portátil antes de pararlo, borrar el último trozo (`ls benchmarks/wakeword/ambiente_largo/`).
- [ ] Revisar las activaciones pendientes: `./venv/bin/python benchmarks/entrenar_wakeword.py --revisar-activaciones`.

### Tarea 1: el entrenamiento usa `ambiente_largo/` y reporta falsas por hora

**Files:** Modify `benchmarks/entrenar_wakeword.py`; Test `tests/test_entrenar_wakeword.py`.

- [ ] Paso 1: test de una función pura nueva `falsas_por_hora(eventos, minutos)` → `eventos * 60 / minutos` redondeado a 1 decimal; con `minutos == 0` devuelve `None`. Casos: `(3, 60) → 3.0`, `(1, 30) → 2.0`, `(0, 0) → None`.
- [ ] Paso 2: test de `clips_ambiente(dir_wake)`: devuelve los `*.wav` de `ambiente/` y luego los de `ambiente_largo/` (ordenados), y no falla si `ambiente_largo/` no existe. Usar `tmp_path` con WAVs vacíos (solo importan los nombres).
- [ ] Paso 3: correr los tests, ver que fallan.
- [ ] Paso 4: implementar ambas funciones. En `reunir_datos`, cambiar `ambientes = clips(DIR_WAKE / "ambiente")` por `ambientes = clips_ambiente(DIR_WAKE)`. Los nombres de los tramos deben distinguir la carpeta (p. ej. `ambiente_largo/003_05`) para que la validación cruzada no mezcle dos archivos con el mismo `stem`.
- [ ] Paso 5: en `informe`, en la fila «falsas en ambiente», añadir una fila nueva debajo: `| falsas por hora en ambiente | …` usando `falsas_por_hora(ev[u], minutos)` para cada umbral.
- [ ] Paso 6: tests verdes + suite completa; commit `feat(wakeword): entrenar con el ambiente largo y reportar falsas por hora`.

### Tarea 2 [usuario + implementador]: reentrenar y elegir umbral

- [ ] Correr (tarda más que antes: ~1 h más de ambiente; dejarlo en segundo plano):
  `./venv/bin/python benchmarks/entrenar_wakeword.py --solo-evaluar --informe benchmarks/results/wakeword_ambiente_largo.md`
- [ ] Leer el informe. **Criterio:** el umbral más bajo con **< 1 falsa por hora** en ambiente y acierto en «bmo» ≥ el actual (ver `benchmarks/results/wakeword_cabeza_personal.md` y el ESTADO). Si ningún umbral cumple, probar `--frames 4` y `--alpha 5` y anotar los resultados en el mismo informe.
- [ ] Guardar con el umbral elegido: `./venv/bin/python benchmarks/entrenar_wakeword.py --sin-cv --umbral <u> --frames <n>`.
- [ ] Commit solo del informe `.md`: `docs(wakeword): validación cruzada con 1 h de ambiente`.

---

## Frente B: que reconozca mi voz e ignore lo demás

### Tarea 3: script de calibración del verificador

**Files:** Create `benchmarks/calibrar_hablante.py`; Test `tests/test_calibrar_hablante.py`.

Qué mide: para cada umbral, qué % de **mis** clips acepta y qué % de **ventanas con sonido de la grabación de ausencia** deja pasar.

- [ ] Paso 1: test de `ventanas(audio, sr, segundos=3.0, nivel_min=0.04)`: corta en ventanas de `segundos` sin solapar y devuelve solo las que tienen `audio.hablante.nivel(v) >= nivel_min`. Caso: 9 s de ceros con 3 s de seno de amplitud 0,5 en el medio → 1 ventana.
- [ ] Paso 2: test de `tabla(pos, neg, umbrales)`: `pos`/`neg` son listas de cosenos; devuelve filas `(umbral, % pos ≥ umbral, % neg ≥ umbral)`. Caso: `pos=[0.8, 0.6]`, `neg=[0.7, 0.2]`, `umbrales=[0.5, 0.75]` → `[(0.5, 100, 50), (0.75, 50, 0)]`.
- [ ] Paso 3: test de `dividir(rutas)`: pares (índice 0, 2, 4…) para armar el perfil, impares para evaluar (así no se evalúa con clips que formaron el perfil).
- [ ] Paso 4: tests en rojo; implementar.
- [ ] Paso 5: `main()`:
  - perfil = media normalizada de los embeddings (`VerificadorVoz.embedding`) de la mitad «par» de `benchmarks/corpus/*.wav`;
  - positivos = mitad «impar» del corpus + los clips de `benchmarks/wakeword/positivos/*/act_*.wav` (activaciones reales tuyas, ya etiquetadas);
  - negativos = `ventanas(...)` de cada archivo de `benchmarks/wakeword/ambiente_largo/*.wav`;
  - umbrales `0.40, 0.45, …, 0.80`; escribe la tabla en markdown por stdout y con `--informe ruta.md` también a archivo. Incluir n de positivos/negativos y la hora del análisis.
  - **No** sobrescribir `models/hablante/perfil.npy`.
- [ ] Paso 6: suite completa; commit `feat(hablante): calibrar el verificador contra la grabación de ausencia`.
- [ ] Paso 7 [usuario]: `./venv/bin/python benchmarks/calibrar_hablante.py --informe benchmarks/results/hablante_calibracion.md`. **Criterio** para elegir `voz_puerta_min`: aceptar ≥ 95 % de lo tuyo con el menor % de ambiente posible. Anotar el umbral elegido al final del informe y commitearlo.

### Tarea 4: perfil de voz más robusto (opcional, si la Tarea 3 da < 95 %)

- [ ] Rearmar el perfil con más variedad (distancias, días): `./venv/bin/python scripts/perfil_voz.py benchmarks/corpus/*.wav benchmarks/wakeword/positivos/*/act_*.wav` y repetir el Paso 7. Cuando exista `benchmarks/turnos/` (Tarea 6), sumar los turnos marcados como correctos.

### Tarea 5: puerta de voz después del wake word

**Files:** Modify `audio/hablante.py`, `core/config.py`, `agent.py`; Test `tests/test_hablante_puerta.py` (nuevo).

- [ ] Paso 1: en `core/config.py`, junto a las claves `charla_*`, añadir con comentario:
  `"voz_puerta_min": None,  # coseno mínimo con tu perfil para aceptar un turno tras el wake word; None = apagada (benchmarks/calibrar_hablante.py)`.
- [ ] Paso 2: tests de una clase nueva `PuertaVoz(umbral, verificador)` con método `aceptar(muestras, sr)` → `(bool, motivo)`. Con un verificador falso (objeto con `parecido` que devuelve un número fijo, `None` o lanza):
  - `umbral=None` → `(True, "puerta apagada")` sin llamar al verificador;
  - parecido 0,8 con umbral 0,6 → acepta; 0,4 → rechaza, motivo con el número;
  - parecido `None` → acepta («audio corto o sin perfil»);
  - verificador que lanza `RuntimeError` → acepta y el motivo lo dice;
  - `verificador=None` → acepta.
- [ ] Paso 3: rojo; implementar `PuertaVoz` en `audio/hablante.py` y `cargar_puerta(config)` (reusa `VerificadorVoz` con `charla_modelo_voz`/`charla_perfil_voz`; si falta el modelo, verificador `None`).
- [ ] Paso 4: en `agent.py`, `safe_main_execution`, justo antes de `user_text = self.transcriptor.transcribir(...)`: si `trigger_source in ("WAKE", "BARGE")` (`detect_wake_word_or_ptt` devuelve "WAKE", "PTT", "CLI" o "EXIT") y `CURRENT_CONFIG["voz_puerta_min"]` no es `None`, leer el WAV con `audio.hablante.leer_wav`, llamar `self.puerta_voz.aceptar(...)` (cargarla perezosa la primera vez, como `filtro_charla`), imprimir `[VOZ] Acepto/Ignoro: <motivo>` y, si rechaza: `self.transcriptor.descartar_oyente()` si hace falta, `set_state(IDLE, "")`, `self.turn_latency = None`, `continue` — sin decir nada.
- [ ] Paso 5: test en `tests/test_agent.py` si ya hay patrón para `safe_main_execution`; si no, basta con los de `PuertaVoz`. Suite completa; commit `feat(hablante): ignorar en silencio los turnos que no son tu voz (apagado por defecto)`.
- [ ] Paso 6 [usuario]: poner `"voz_puerta_min": <umbral de la Tarea 3>` en `config.local.json`, usar BMO un día y revisar los `[VOZ]` del log (`grep "\[VOZ\]" logs/bmo-*.log`). Si te rechaza alguna vez, bajar 0,05.

---

## Frente C: que entienda mejor mis palabras

### Tarea 6: guardar mis turnos reales (opt-in)

**Files:** Create `core/corpus_turnos.py`; Modify `audio/transcripcion.py`, `core/config.py`, `agent.py`, `.gitignore`; Test `tests/test_corpus_turnos.py`.

- [ ] Paso 1: `.gitignore`: añadir `benchmarks/turnos/` con comentario («tus turnos reales: tu voz»).
- [ ] Paso 2: `core/config.py`: `"guardar_turnos_dir": "",  # carpeta donde guardar el WAV y el texto de cada turno (corpus para mejorar el STT); "" = no guardar`.
- [ ] Paso 3: `Transcriptor` guarda `self.ultimo_motor` (`"Nemotron"`, `"Parakeet"`, `"whisper"`) en cada `transcribir`. Test en `tests/test_transcripcion.py` siguiendo los existentes.
- [ ] Paso 4: tests de `guardar_turno(carpeta, ruta_wav, texto, motor, ahora=None)`:
  - copia el WAV como `<carpeta>/<AAAAMMDD-HHMMSS>.wav` y añade una línea JSON a `<carpeta>/turnos.jsonl` con `{"archivo", "texto", "motor", "fecha"}`;
  - crea la carpeta si no existe;
  - `carpeta == ""` → no hace nada;
  - si no puede escribir, devuelve `False` sin lanzar.
- [ ] Paso 5: rojo; implementar.
- [ ] Paso 6: en `agent.py`, tras `transcribir` (y tras la puerta de voz), si `user_text` y `CURRENT_CONFIG["guardar_turnos_dir"]`: `guardar_turno(...)`. Solo turnos normales (no CONFIRM).
- [ ] Paso 7: suite completa; commit `feat(stt): guardar los turnos reales para un corpus propio (apagado por defecto)`.
- [ ] Paso 8 [usuario]: `"guardar_turnos_dir": "benchmarks/turnos"` en `config.local.json` y usar BMO normal unos días.

### Tarea 7: revisar y corregir los turnos guardados

**Files:** Create `benchmarks/revisar_turnos.py`; Test `tests/test_revisar_turnos.py`.

- [ ] Paso 1: tests de las partes puras: `leer_turnos(jsonl)` → lista de dicts; `pendientes(turnos)` → los que no tienen `"correcto"`; `marcar(turno, respuesta)`: `""` → `correcto = texto`; `"x"` → `descartar = True`; otro texto → `correcto = respuesta`; `escribir_turnos(jsonl, turnos)` reescribe el archivo de forma atómica (tmp + `os.replace`).
- [ ] Paso 2: rojo; implementar.
- [ ] Paso 3: `main()` interactivo (como `--revisar-activaciones`): reproduce el WAV con `sounddevice`, muestra el texto, Enter = bien, escribir la frase correcta = corregir, `x` = descartar, `+` = repetir, `q` = salir guardando.
- [ ] Paso 4: suite completa; commit `feat(stt): revisar y corregir los turnos guardados`.

### Tarea 8: mi WER y los errores que se repiten

**Files:** Create `benchmarks/wer_turnos.py`; Test `tests/test_wer_turnos.py`.

- [ ] Paso 1: tests de `sustituciones(ref, hyp)`: alinea por palabras (normalizadas con `core.alucinaciones.normalizar`) y devuelve los pares `(oído, correcto)` sustituidos. Caso: `("abre youtube", "abro youtube") → [("abro", "abre")]`.
- [ ] Paso 2: rojo; implementar con una alineación de Levenshtein por palabras (programación dinámica + retroceso).
- [ ] Paso 3: `main()`: sobre los turnos con `correcto`, imprime WER global y por motor (`calcular_wer`), y las 20 sustituciones más frecuentes con su cuenta. Opción `--reprocesar-whisper` / `--reprocesar-nemotron` para transcribir de nuevo todos los WAV con un motor y comparar (así se ve si cambiar de motor o de prompt ayuda).
- [ ] Paso 4: suite completa; commit `feat(stt): WER sobre mis turnos y errores frecuentes`.
- [ ] Paso 5 [usuario]: correrlo con ≥ 100 turnos corregidos; guardar el resumen (sin frases privadas) en `benchmarks/results/stt_mis_turnos.md`.

### Tarea 9: tabla de correcciones personal

**Files:** Create `core/correcciones.py`; Modify `audio/transcripcion.py`, `core/config.py`; Test `tests/test_correcciones.py`.

- [ ] Paso 1: `core/config.py`: `"stt_correcciones": {},  # {"oído": "correcto"} por palabra o frase completa, sin tildes/mayúsculas; lo tuyo va en config.local.json`.
- [ ] Paso 2: tests de `corregir(texto, tabla)`:
  - `{"bimo": "BMO"}`: «hola bimo» → «hola BMO»; «Bimo, abre» → «BMO, abre»;
  - no toca dentro de palabras: «bimotor» queda igual;
  - frases: `{"you tube": "YouTube"}`: «pon you tube» → «pon YouTube»;
  - tildes: `{"univaye": "Univalle"}` también corrige «Univayé»;
  - tabla vacía → texto igual.
- [ ] Paso 3: rojo; implementar (regex con `\b`, comparando sobre el texto plegado como `tools.registry._fold`, que preserva posiciones 1:1).
- [ ] Paso 4: aplicar `corregir` al final de `Transcriptor.transcribir` (todos los caminos que devuelven texto, incluido el de confirmación). Test en `tests/test_transcripcion.py`.
- [ ] Paso 5: suite completa; commit `feat(stt): tabla de correcciones personal`.
- [ ] Paso 6 [usuario]: llenar `stt_correcciones` en `config.local.json` con las sustituciones repetidas de la Tarea 8, y añadir a `stt_initial_prompt` (whisper) los nombres propios que más fallan.

### Tarea 10 [usuario + implementador]: frases mías que BMO no entiende

- [ ] `./venv/bin/python benchmarks/analizar_logs.py logs/bmo-*.log > $TMPDIR/resumen.md` y revisar las secciones de transcripciones sospechosas y de turnos que fueron al LLM.
- [ ] Por cada forma de pedir algo que se repite y falló un atajo, añadir la frase al `@tool(frases=[...])` correspondiente (comprobar con `python check_tools.py "<frase>"`) — un commit por grupo de frases, con su caso en el test del tool.

---

## Después (no en este plan)

- **Afinar el STT con mi voz** (LoRA de whisper o del Nemotron): solo con 1–2 h de turnos corregidos (Tareas 6–7). Medir antes/después con `wer_turnos.py`.
- **Más horas de ausencia:** repetir la grabación otro día (otra TV, otra gente) y reentrenar; las falsas por hora con una sola hora tienen mucho error.
