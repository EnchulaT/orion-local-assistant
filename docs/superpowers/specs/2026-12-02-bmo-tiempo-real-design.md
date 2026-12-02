# BMO en tiempo real: diseño

**Fecha:** 2026-12-02
**Estado:** aprobado por el usuario (2026-12-02)
**Investigación base:** `docs/Asistente de voz local en español (Colombia) con latencia tipo Gemini Live en un i5-12500H_ qué es viable en diciembre de 2026.md` (en adelante, "el informe").

## 1. Intención

Que hablar con BMO se sienta como Gemini Live: respuestas casi instantáneas y la posibilidad de interrumpirlo hablando, sin tener que pulsar una tecla. Todo sigue corriendo en local, el sistema sigue siendo ligero y el tool calling sigue siendo confiable.

Uso real: frente al laptop con audífonos, o a unos 2 m con los parlantes del laptop, en un ambiente con mucho ruido todos los días (incluida la TV).

## 2. Objetivos, no-objetivos y anti-objetivos

### Objetivos (medibles con la Fase 0)

| Métrica | Hoy | Meta |
|---|---|---|
| Fin de habla → primer audio, ruta **comando** (atajo regex) | por medir | ≤ 500 ms (p50) |
| Fin de habla → primer audio, ruta **conversación** (LLM) | por medir | ≤ 1.000 ms (p50) |
| Inicio de mi voz → BMO se calla (barge-in, audífonos) | imposible (solo tecla) | ≤ 500 ms |
| Cortes prematuros del turno, en el corpus con ruido | por medir | ≤ 10 % |
| Auto-interrupciones (BMO se interrumpe al oírse) con parlantes + AEC | n/a | 0 en 20 respuestas largas |

### No-objetivos

- Modelos de voz end-to-end. El "camino C" (LFM3-Audio-2B) queda para una versión aparte, después de este trabajo.
- Cambiar el LLM base. granite4.1:3b se queda; la Fase 5 solo mide si la iGPU ayuda.
- Migrar a Pipecat o LiveKit, o reescribir la GUI.
- Arranque especulativo del LLM con transcripciones parciales. Queda como posible extensión si la Fase 0 muestra que el prefill pesa.

### Anti-objetivos (sería un fracaso aunque "funcione")

- Que una herramienta se ejecute a partir de una transcripción parcial o antes de que se confirme el fin de turno.
- Que BMO se interrumpa a sí mismo, o que la TV lo interrumpa constantemente.
- Que baje la precisión del tool calling o de los atajos (verificable con `check_tools.py` y `benchmarks/benchmark_tools.py`).
- Que el agente deje de ser ligero: nada de PyTorch ni de `transformers` en tiempo de ejecución, y RAM extra total ≤ 1,5 GB.
- Romper el camino `"generic_tools_enabled": false` o el push-to-talk (Enter).

## 3. Restricciones

- Hardware: i5-12500H (4P + 8E, 16 hilos), 23 GB de RAM, Iris Xe (Vulkan), sin CUDA. Linux con PipeWire 1.6.
- Python con el `venv` existente; `onnxruntime` 1.28 ya está instalado. Modelos nuevos solo en ONNX o GGUF.
- No hay suite de tests: la validación es por mediciones (`[LAT]`), por `check_tools.py` y corriendo el agente.
- Español primero. El inglés es aceptable si en alguna pieza no hay alternativa.
- Lo implementa un modelo pequeño (Haiku), así que cada fase se divide en pasos chicos, verificables por separado.
- Convenciones del repo (CLAUDE.md): los módulos `audio/fast_*` son los que se usan; `audio/`, `llm/` y `tools/` no importan `agent.py` y reciben la GUI como `ctx`; el código y los comentarios van en español.
- **Todo cambio de comportamiento queda detrás de una clave de `config.json`**, con el valor anterior disponible. Así se puede volver atrás sin revertir código.

## 4. Enfoques considerados

| Enfoque | Qué es | A favor | En contra | Decisión |
|---|---|---|---|---|
| **A. Evolucionar el pipeline actual** | Reemplazar etapa por etapa: endpointing, barge-in, TTS, LLM, STT, AEC | Cada fase se entrega y se mide sola; tools y atajos intactos; encaja con pasos chicos | `agent.py` sigue concentrando la orquestación | **Elegido** |
| B. Reescribir sobre Pipecat | Servicios locales (Silero, Smart Turn, Moonshine, Ollama, Piper) dentro de Pipecat | Barge-in y turn-taking ya resueltos | Reescribir el orquestador, adaptar la GUI y el protocolo `SAY::`/`CONFIRM_ACTION::`; dependencia pesada; mal trabajo para Haiku | Descartado |
| C. Modelo end-to-end (LFM3-Audio-2B) | Un solo modelo audio→audio en CPU | Es lo más parecido a Gemini Live | Semanas de vida, sin mediciones; tool calling sin validar | Pospuesto: versión aparte más adelante |

## 5. Diseño

### Fase 0: medir antes de tocar

1. **Marcas de latencia por turno.** Nuevo módulo `core/latency.py` con un objeto `TurnLatency` que guarda tiempos monotónicos de estas marcas:
   - `fin_habla`: último frame con voz.
   - `fin_turno`: momento en que se decide que el turno terminó.
   - `stt_listo`
   - `ruta`: `"atajo"`, `"llm"` o `"confirmacion"`.
   - `llm_primer_token`
   - `tts_primer_audio`: primer `stream.write` de audio real en `fast_tts.speak`.

   Al terminar el turno imprime una línea `[LAT] {json}` con los deltas desde `fin_habla`. `agent.py` crea un `TurnLatency` por turno y lo pasa como `ctx.turn_latency`; los módulos de audio marcan con `getattr(ctx, "turn_latency", None)` y no fallan si no existe. `step_timer` sigue como está.
2. **Reporte.** `benchmarks/latency_report.py` lee un log (archivo o stdin), extrae las líneas `[LAT]` y muestra p50, p90 y máximo por ruta y por etapa.
3. **Corpus de ruido.** `benchmarks/corpus/` con unas 50 grabaciones WAV del usuario, a 16 kHz mono, en su ambiente real: comandos cortos, preguntas largas, frases con pausas a mitad ("pon en youtube… eh… la de…") y unas cuantas con la TV encendida. Cada una lleva su texto esperado en `corpus.csv` (`archivo,texto,tipo`). Se graban con un script `benchmarks/grabar_corpus.py` que lee las frases de un archivo de texto y pide pulsar Enter por cada una. **Esta tarea es del usuario**: el plan la marca como paso manual.
4. **Línea base.** Correr el agente unos 20 turnos (10 comandos y 10 de conversación) y guardar el reporte en `benchmarks/results/latencia_base.md`.

### Fase 1: un solo flujo de micrófono (`audio/bus.py`)

Hoy el wake word (`fast_wakeword._listen_loop`) y la grabación (`fast_recorder.record_voice_*`) abren y cierran cada uno su `sd.InputStream`, y mientras BMO habla nadie escucha. Para el barge-in, el micrófono tiene que estar siempre abierto.

- `AudioBus`: un hilo dueño de **un único** `sd.InputStream`, a la tasa que acepte el dispositivo (reusar `choose_input_samplerate_cached` y la lógica de fallback de `fast_wakeword`). Convierte a 16 kHz mono float32 y publica frames de **512 muestras (32 ms)**.
- Guarda un ring buffer de los últimos ~10 s, que se usa como pre-roll para no perder el inicio de una frase.
- Los consumidores se suscriben con `bus.subscribe()`, que devuelve una cola con límite. Si un consumidor se atrasa, se descartan sus frames más viejos con aviso en el log, sin bloquear al hilo del bus.
- Cierre: el hilo del bus revisa `ctx.exiting` y cierra el stream desde dentro. Se respeta la nota de `safe_exit` sobre el segfault de PortAudio.
- El wake word y la grabación pasan a leer del bus. openWakeWord espera chunks de 1280 muestras (80 ms): se acumulan frames de 512 hasta completarlos.
- Clave `audio_bus: true`. Con `false`, se usa el camino actual.

**Criterio de salida:** el wake word, el push-to-talk y la grabación funcionan igual que antes, sin cambios de latencia en `[LAT]`, y salir con Escape no produce segfault en 10 intentos.

### Fase 2: fin de turno con VAD + Smart Turn

- **`audio/vad.py`:** Silero VAD (v5) en ONNX con `onnxruntime`, sin torch. Recibe un frame de 512 muestras a 16 kHz y devuelve una probabilidad, manteniendo su estado entre frames. Un hilo. Umbral por configuración.
- **`audio/turn.py`:** Smart Turn v3.2 (ONNX int8, el de 8 MB) en `onnxruntime`. Recibe hasta los últimos 8 s del turno y devuelve la probabilidad de turno completo. Necesita las características log-mel de Whisper: se implementan en numpy (STFT de 400 muestras, salto de 160, 80 bandas mel, la normalización de Whisper) y se verifican una sola vez contra la salida de referencia del repo de Smart Turn. **Riesgo**: si esa verificación no cuadra, se escala la decisión en vez de seguir.
- **Nuevo `record_voice_vad`** en `audio/fast_recorder.py`, que lee del bus:
  - Arranca con 300 ms de pre-roll.
  - Hay voz cuando la probabilidad del VAD supera `vad_threshold` (0,5).
  - Con `vad_min_silence_ms` (250) de silencio tras la voz, consulta Smart Turn. Si da "completo" (≥ `turn_threshold`, 0,5), el turno termina.
  - Si da "incompleto", sigue escuchando; vuelve a consultar con cada nuevo silencio y corta de todas formas al llegar a `turn_max_silence_ms` (1.200).
  - Se mantienen `no_speech_timeout` y `max_record_time`.
  - Registra `fin_habla` y `fin_turno` en `TurnLatency`.
- Clave `endpointing: "vad"` o `"energia"` (la actual).
- `benchmarks/benchmark_turn.py` reproduce el corpus por el mismo código (sin micrófono) y reporta los cortes prematuros, los cortes tardíos y la latencia media de decisión. Con eso se ajustan los umbrales; **el ajuste fino lo revisa el usuario**.

**Criterio de salida:** ≤ 10 % de cortes prematuros en el corpus y una mejora de `fin_habla → fin_turno` de al menos 300 ms frente a la línea base.

### Fase 3: interrumpir con la voz y conversación continua

- **Extraer la lógica de interrupción** de `handle_speaking_interrupt` a un método `interrumpir(motivo)`: vacía la cola de TTS, corta la reproducción y el sonido de "pensando", y marca `interrupted`. La barra espaciadora pasa a llamarlo.
- **Bajar el volumen durante la reproducción (ducking).** `fast_tts.speak` multiplica cada chunk por `ctx.tts_gain` (float, 1,0 por defecto) antes de escribirlo. Así se puede bajar el volumen al instante sin cortar.
- **Vigilante de barge-in.** Un hilo que, mientras el estado es `SPEAKING` o `THINKING`, lee frames del bus y pasa cada uno por el VAD:
  - Con voz continua de `barge_in_duck_ms` (150 ms) → `tts_gain = 0.3`.
  - Si llega a `barge_in_confirm_ms` (350 ms con audífonos, 500 ms con parlantes) → `interrumpir("voz")` y empieza **de inmediato** un turno nuevo con `record_voice_vad`. El pre-roll del bus incluye las palabras con las que el usuario interrumpió.
  - Si la voz no se confirma en 800 ms → `tts_gain = 1.0`.
  - El wake word detectado durante la reproducción interrumpe siempre ("interrupción dura").
- **Historial.** Si se interrumpe, al historial se guarda solo el texto que alcanzó a decirse, más la marca `" [interrumpido]"`.
- **Modos (`barge_in`):**
  - `"off"`: solo tecla, como hoy.
  - `"solo_wakeword"`: valor por defecto si no hay AEC.
  - `"audifonos"`: VAD sin AEC.
  - `"parlantes"`: requiere la Fase 7.
- **Conversación continua.** Al terminar de hablar, BMO escucha durante `follow_up_seconds` (6 s) sin pedir el wake word, con `record_voice_vad`. Si nadie habla, vuelve al wake word. Se reusa el mecanismo que ya existe para `CONFIRM` (que se salta el wake word). *(Decisión mía: es la parte de la experiencia "Gemini Live" que más se nota. Se puede apagar con `follow_up_seconds: 0`.)*
- **Las confirmaciones (apagar, reiniciar, suspender) no cambian**: siguen siendo deterministas, por código.

**Criterio de salida:** con audífonos, hablar encima de una respuesta larga la corta en ≤ 500 ms en 9 de 10 intentos, y el turno nuevo se transcribe completo, incluida la primera palabra. En modo `"audifonos"`, con la TV a volumen normal, no debe haber más de 1 interrupción falsa en 10 respuestas.

### Fase 4: primer audio antes (TTS)

1. **Voz.** Hoy se usa `es_MX-claude-high`; el informe mide las voces *high* de Piper en 1,4–2,1 s de primer audio, frente a ~180 ms de las *medium*. **Decisión del usuario:** pasar a una voz *medium*, de preferencia **femenina**. Se listan las voces `es_*` de calidad `medium` desde el `voices.json` de `rhasspy/piper-voices`, se descargan las femeninas (o los hablantes femeninos de los modelos multi-hablante) y se mide cada una con `[LAT]`. El usuario elige por oído. Si no hay ninguna medium femenina aceptable, se compara la mejor candidata con la voz actual antes de decidir.
2. **Corte por cláusula.** `_split_complete_sentences` corta también en `,`, `;` y `:` cuando el fragmento ya tiene ≥ 6 palabras, solo para el **primer** fragmento de cada respuesta; los siguientes se cortan por oración, para mantener la prosodia. Clave `tts_first_chunk_words: 6` (0 = solo por oración).
3. **Frases pre-sintetizadas.** `fast_tts` gana un caché `texto normalizado → audio int16`, que se llena en `warm_up` con una lista fija: confirmaciones de los atajos ("Listo.", "Abriendo.", "Ya va."), la pregunta de confirmación de apagado, "No entendí eso.", etc. La lista vive en `audio/frases_cache.py`. `speak` consulta el caché antes de llamar a Piper. Los tools siguen devolviendo `SAY::texto`: si el texto está en el caché, sale al instante.

**Criterio de salida:** `fin_turno → tts_primer_audio` ≤ 250 ms en la ruta de comando con una frase cacheada, y una mejora medible en la ruta de conversación.

### Fase 5: LLM

1. **CPU vs iGPU.** Medir con `ollama` (u `llama-bench`, si está a mano) granite4.1:3b en CPU frente a Vulkan (si la versión de Ollama instalada lo soporta). Se elige el ganador en tokens/s de decode y TTFT. Fijar `num_thread` según el resultado. Es una tarea de medición: el resultado se anota en `benchmarks/results/`.
2. **Prefijo estable.** Verificar que el system prompt + los tools + los few-shots sean idénticos byte a byte entre turnos (hoy `build_system_prompt` no mete la hora; hay que mantenerlo así) para que Ollama reuse el KV cache. Medir el TTFT del segundo turno frente al primero.
3. **Frase puente.** En la ruta LLM con tools, si no hay texto hablable ni tool call a los `bridge_after_ms` (600 ms) de haber empezado, BMO dice una frase puente pre-sintetizada (rotando entre 3 o 4: "Mmm…", "A ver…"). Nunca se dice en la ruta de atajos.

**Criterio de salida:** `fin_turno → tts_primer_audio` en la ruta de conversación ≤ 1.000 ms p50, contando la frase puente como primer audio.

### Fase 6: STT más rápido (con compuerta)

- Integrar `sherpa-onnx` con **Parakeet TDT 0.6B v3 int8** como STT final, sobre el audio del turno. Clave `stt_engine: "whisper"` (actual) o `"parakeet"`. whisper-server sigue disponible como respaldo y para los turnos de confirmación si Parakeet falla con frases de una palabra.
- **Compuerta:** `benchmarks/benchmark_stt_corpus.py` corre el corpus con ambos motores y reporta el WER (normalizado: minúsculas, sin tildes ni puntuación) y la latencia, por tipo de frase. Parakeet se activa por defecto solo si no empeora el WER de los comandos cortos en más de 2 puntos y baja la latencia. Si falla con comandos cortos, se prueban hotwords con los nombres de apps y de la TV; si sigue fallando, se queda whisper. **La decisión final la ve el usuario.**
- Parciales en streaming con Moonshine (para mostrar el texto en vivo en la GUI y para confirmar el barge-in con parlantes): **opcional**. Solo se hace si la Fase 7 lo necesita.

### Fase 7: cancelación de eco para usar parlantes

- `config/pipewire/bmo-echo-cancel.conf`: módulo `libpipewire-module-echo-cancel` con `aec/libspa-aec-webrtc`, nodos "BMO Echo Cancel Source/Sink" y `priority.session = 0` para no cambiar los dispositivos por defecto del sistema. El README explica cómo instalarlo en `~/.config/pipewire/pipewire.conf.d/`.
- Claves `input_device` y `output_device` en la configuración para apuntar a esos nodos. Todo el audio de BMO (TTS y efectos) sale por el sink con AEC.
- Modo `barge_in: "parlantes"`: confirmación de 500 ms. Si con eso hay auto-interrupciones, se activa la confirmación por texto: la Fase 6 opcional (parciales) y "≥ 2 palabras que no estén en el texto que BMO está diciendo".
- La TV no pasa por el AEC. Mitigación recomendada (a futuro, fuera de este alcance): bajar el volumen de la TV con `control_tv` al detectar el wake word.

**Criterio de salida:** 0 auto-interrupciones en 20 respuestas largas con los parlantes a volumen moderado, y el barge-in funcionando en 8 de 10 intentos a 2 m.

## 6. Configuración nueva (resumen)

Se agrega a `DEFAULT_CONFIG` en `agent.py`. Los valores son iniciales y se ajustan con las mediciones.

```json
{
  "audio_bus": true,
  "endpointing": "vad",
  "vad_threshold": 0.5,
  "vad_min_silence_ms": 250,
  "turn_threshold": 0.5,
  "turn_max_silence_ms": 1200,
  "barge_in": "solo_wakeword",
  "barge_in_duck_ms": 150,
  "barge_in_confirm_ms": 350,
  "follow_up_seconds": 6,
  "tts_first_chunk_words": 6,
  "bridge_after_ms": 600,
  "stt_engine": "whisper",
  "output_device": null
}
```

## 7. Orden y dependencias

```
0 medir ─► 1 bus ─► 2 VAD/turno ─► 3 barge-in + conversación continua
       └─► 4 TTS (independiente de 1-3; puede ir en paralelo)
       └─► 5 LLM (independiente)
2 ─► 6 STT (usa el corpus y el recorder nuevo)
3 + 6(opcional) ─► 7 AEC/parlantes
```

Cada fase termina con su criterio de salida medido y anotado en `benchmarks/results/`. Si una fase no cumple su criterio, no se sigue a la que depende de ella sin revisarlo.

## 8. Lo que queda a criterio del implementador

- Los nombres internos de clases y funciones, salvo los que fija este documento.
- Cómo se reparten los hilos y los tamaños de cola del bus, mientras cumplan con no bloquear el hilo del micrófono.
- La forma exacta de descargar los modelos (script `scripts/descargar_modelos.sh` o instrucciones en el README), siempre que queden fuera de git, como `whisper.cpp/` y `piper/`.

## 9. Riesgos conocidos

- **Español colombiano con ruido**: no hay benchmarks. Por eso la Fase 0 crea el corpus propio.
- **Parakeet con frases cortas** (24 % de WER según el informe): por eso la Fase 6 tiene compuerta.
- **La TV como voz falsa**: el VAD no la distingue de ti. Por eso `"solo_wakeword"` es el valor por defecto.
- **Contención de CPU** entre el VAD, el wake word, el LLM y el TTS: si aparecen cortes de audio, fijar afinidades (`taskset`) se evalúa después de la Fase 5.
- **Smart Turn sin `transformers`**: el log-mel en numpy tiene que coincidir con el de referencia (ver Fase 2).
