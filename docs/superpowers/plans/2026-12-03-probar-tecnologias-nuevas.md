> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Siguiente trabajo: probar las tecnologías nuevas contra lo actual (relevo para Opus, tras `/clear`)

**Léelo entero, luego `docs/superpowers/ESTADO-2026-12-02.md` (secciones finales),
`docs/superpowers/REPORTE-NOCHE-2026-12-03.md` y `docs/investigacion/claude-research-2026-12-03.md`.**

## Estado

- `main` está en `d5b950d` (fast-forward desde `feature/bmo-noche-2026-12-03`, 2026-12-03). Sin push.
  Incluye todo `feature/bmo-tiempo-real`. 113 tests pasan.
- Ahí viene, apagado por defecto: `prompt_compacto` (−34 % de tokens, fidelidad 93→100 %, medido
  pero **sin probar con voz**) y `memoria_larga`.

## Decisión del usuario (2026-12-03)

> «Enfoquemos en la nueva información que apareció, probemos los nuevos modelos contra lo que
> tenemos ahora. En cuanto a qwen3.5 y lfm3 o cualquier modelo con la intención de derrocar a
> granite, **por el momento no**.»

- **Fuera de alcance:** cambiar o comparar el LLM de texto (Qwen3.5, LFM3, Gemma 4, etc.). Granite
  4.1 3B se queda. Tampoco LFM3-Audio / voz a voz (es otro camino: memoria `bmo-lfm3-audio-version`).
- **Dentro de alcance:** STT, TTS, wake word, fin de turno, verificación de hablante, ruido; y los
  servidores/aceleradores del LLM **sin cambiar de modelo** (Ollama/Vulkan ya medido; llama-server con
  caché de prompt y OpenVINO, mismo granite).

## Reglas (las de siempre)

Español; commits pequeños con tests; **apagado por defecto**; no tocar `benchmarks/wakeword/`,
`voz_bmo/datos/`, `logs/`, `memory.json`, `tv_token.txt`; nada de PyTorch en el agente; sin subagentes
si el presupuesto de tokens es corto; medir con números antes de afirmar. Rama nueva desde `main`.

## Candidatos, en orden de impacto esperado (cada uno se mide contra lo actual)

1. **STT: Nemotron 3.5 ASR Streaming 0.6B** (sherpa-onnx, int8, español).
   - Línea base (`benchmarks/results/stt_corpus.md`): whisper WER 0,084 a 3,8 s; Parakeet WER 0,171 a
     0,21 s (falla comandos cortos, 2 frases vacías).
   - Descargar el paquete `sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11` (y
     probar 160/1120 ms) a `models/` (añadir a `scripts/descargar_modelos.sh`). Es un reconocedor
     *online*: en `audio/` hay `stt_parakeet.py` como plantilla (offline); crear `stt_nemotron.py`.
   - Medir con `benchmarks/benchmark_stt_corpus.py` (añadir motor): WER por tipo y latencia **desde fin
     de audio**. Ojo con «abre univalle» y «dime la hora», que fallan en todos.
   - Idea de mayor payoff: transcribir **mientras se graba** (streaming), no solo cambiar de motor.
2. **TTS en español:** Pocket TTS (Kyutai, ruta GGUF/audio.cpp o ONNX para no usar PyTorch),
   Supertonic 3 (ONNX), NeuTTS Nano Spanish (GGUF). Comparar contra Piper `es_MX-claude-high`: latencia
   al primer audio (hoy ~159–304 ms, ver ESTADO) y muestras en `models/voces_prueba/` para que el
   usuario las **escuche** (no se puede juzgar la calidad sin oído).
3. **Verificación de hablante** (sherpa-onnx `SpeakerEmbeddingExtractor`, CAM++/ResNet34): para la
   TV y la gente de la casa. Medir con `benchmarks/wakeword/ambiente/` (privado, solo lectura) y los
   clips de voz del usuario: ¿separa su voz de la TV? Es lo que desbloquea `follow_up_seconds` y el
   barge-in por voz (ver memoria `no-listen-without-wakeword`).
4. **Wake word:** cabeza conv-attention de livekit-wakeword v1 frente a la regresión logística actual
   (`benchmarks/entrenar_wakeword.py`, validación cruzada). **No** migrar a livekit v2 (rompe con
   openWakeWord).
5. **Ruido:** GTCRN dentro de sherpa-onnx antes del wake word/STT; medir efecto en WER y wake word.
6. **Servidor del LLM sin cambiar de modelo:** llama-server con Vulkan y caché del prompt (granite 4.1
   3B GGUF) y OVMS/OpenVINO frente a Ollama; MTP solo si hay GGUF de granite con cabeza MTP (dudoso).
   Ya medido: Ollama+Vulkan solo gana en frío.
7. **Prompt compacto:** el usuario debe probarlo con voz; si va bien, encenderlo
   (`"prompt_compacto": true`). Los tools son 67 % del prompt compacto: filtrarlos por intención.

## Pendiente del bloque 2 (sin hacer)

Revisión de código de `git diff` de la rama de tiempo real (hilos, fallbacks, memoria del LLM,
confirmaciones de apagado). Filtro de alucinaciones por poca voz (Silero). `deep_research` (35 s).
Tools propuestos por BMO con aprobación humana (5b).

## Por empezar

Pregunta al usuario cuál de los candidatos 1–3 quiere primero (recomendado: 1, es el cuello de
botella de latencia: ~3,8 s de ~8 s por turno).
