> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# TTS en streaming para BMO: pruebas (2026-12-06)

Objetivo: voz que suene a BMO, en español, en tiempo real en la CPU (i5-12500H, sin NVIDIA).
Línea base a superar (`benchmarks/results/tts_examen_2026-12-06.md`, 40 frases de
`voz_bmo/examen_frases.txt`): Piper BMO `ep1763`/`ep1877`, **parecido 0,78–0,79, WER 0,06–0,08**,
~0,5 s por frase de 10 s. Piper `es_MX-claude-high`: WER 0,02, parecido 0,66.

Medir siempre igual: muestras `NN.wav` (NN = línea del examen) en `models/voces_prueba/<prueba>/`
y `examinar_carpeta_wav` de `voz_bmo/examen.py` (WER con whisper + parecido WeSpeaker). Además,
RTF en esta CPU con BMO cerrado y sin el generador de sintéticas.

## Idea principal: Piper (pronuncia bien) + conversor de voz (pone el timbre de BMO)

Separa los dos problemas: `claude-high` ya pronuncia el español casi perfecto y el conversor solo
cambia el timbre. Si funciona, además deja de importar que el Piper de BMO tenga 17 min de datos.

### Paso 1 — MeanVC2 zero-shot (preparado, falta correrlo)

- Repo: `models/vc/MeanVC2` (github.com/ASLP-lab/MeanVC2, Apache 2.0, 18 M parámetros,
  streaming de 40 ms + 40 ms o de 120 ms + 40 ms). No versionado.
- Pesos ya descargados: MeanVC2 + Vocos + ASR Fast-U2++ desde `ASLP-lab/MeanVC2` en Hugging Face;
  WavLM-Large desde `s3prl/converted_ckpts`; ECAPA (`wavlm_large_finetune.pth`) desde el espejo
  `bezzam/wavlm_large_finetune_seed_tts_eval`, sha256 verificado contra el original de Microsoft.
- Entorno propio: `models/vc/venv-meanvc` (Python 3.11, torch 2.5.1 CPU, s3prl). El de BMO no se toca.
- Fuente ya sintetizada: `models/voces_prueba/vc_2026-12-06/fuente_claude/NN.wav` (claude-high, 40 frases).
- Script: `benchmarks/vc_meanvc2.py` (carga una vez, convierte la carpeta, imprime el RTF).

Riesgo conocido: el codificador de contenido (ASR Fast-U2++) se entrenó en chino e inglés (la
ficha dice `en`, `zh`). Si no «entiende» el español, el WER sube. Es justo lo que mide el paso.

Comandos (el modo automático de Claude Code bloqueó ejecutarlos porque cargan pesos y código
descargados; hay que correrlos a mano o darle permiso):

```bash
D=models/voces_prueba/vc_2026-12-06
PY=models/vc/venv-meanvc/bin/python
$PY benchmarks/vc_meanvc2.py $D/fuente_claude $D/claude_mvc120_dlbmo --ref models/tts/ref/ref_real_25s_AT_DL_BMO.wav --modelo 120ms
$PY benchmarks/vc_meanvc2.py $D/fuente_claude $D/claude_mvc40_dlbmo  --ref models/tts/ref/ref_real_25s_AT_DL_BMO.wav --modelo 40ms
$PY benchmarks/vc_meanvc2.py $D/fuente_claude $D/claude_mvc120_real  --ref models/tts/ref/ref_real_25s.wav --modelo 120ms
# Piper BMO + conversor (¿empuja el timbre más allá de 0,79?)
$PY benchmarks/vc_meanvc2.py models/voces_prueba/examen_2026-12-06/bmo-ep1877-mel0.454 $D/ep1877_mvc120_dlbmo --ref models/tts/ref/ref_real_25s_AT_DL_BMO.wav --modelo 120ms
```

Medir las carpetas:

```bash
./venv/bin/python - <<'EOF'
from pathlib import Path
from voz_bmo.examen import Juez, examinar_carpeta_wav, leer_frases
frases, juez = leer_frases(), Juez()
try:
    for c in sorted(Path("models/voces_prueba/vc_2026-12-06").iterdir()):
        r = examinar_carpeta_wav(c, frases, juez)
        print(f"{c.name}: WER {r['wer']:.3f}  parecido {r['parecido']:.3f}  puntaje {r['puntaje']:.3f}")
finally:
    juez.cerrar()
EOF
```

Éxito: parecido ≥ 0,78 con WER ≤ 0,08 y RTF < 0,5 (con el agente corriendo debe sobrar CPU).
Después, escuchar: la huella WeSpeaker no siempre coincide con el oído del usuario.

### Paso 2 — si el paso 1 sirve: integrarlo en streaming

Piper sintetiza la frase (~0,5 s) y el conversor la procesa por trozos de 120 ms (o 40 ms) mientras
suena, como hace `runtime/run_rt.py` del repo. Encaja con el arreglo T1/T2 de
`2026-12-06-bugs-tts-y-cara.md` (hilo sintetizador → hilo reproductor con un solo stream): el
conversor va entre los dos. Salida a 16 kHz (Piper da 22 kHz): verificar a oído que no suene opaco.

### Paso 3 — si el timbre se queda corto: conversor entrenado con BMO

LLVC (github.com/KoeAI/LLVC, < 20 ms, 2,8× tiempo real en CPU según el paper) se entrena para UNA
voz de destino: los 17,7 min reales revisados + el corpus sintético aceptado. Entrenamiento en
Kaggle como el de Piper. MeanVC2 también trae scripts de entrenamiento (`scripts/train_*.sh`) para
afinarlo con BMO.

## Otros candidatos (mismo examen)

- **MOSS-TTS-Nano** (OpenMOSS, 100 M, español, streaming en CPU de 4 núcleos, versión ONNX sin
  PyTorch). Clonado con referencia; la familia MOSS-TTS admite LoRA (sin confirmar para Nano).
- **Chatterbox Multilingual** (Resemble AI, 0,5 B, afinado de español latino; ONNX con streaming por
  trozos; empaquetado GGML/Vulkan de NVIDIA). Sin cifras en CPU: medir RTF primero; si pasa de 1,
  descartar.
- **Supertonic 3** (ONNX, muy rápido, español WER 1,13). Voces fijas y sin código de entrenamiento:
  no puede ser BMO, pero sirve como voz base del conversor en lugar de claude-high.
- **Kokoro** (82 M, voces en español, streaming). Sin clonado ni receta de afinado: solo como base.
- Ya probados (2026-12-03, `benchmarks/results/tts_clonacion.md`): Pocket TTS (0,59), Qwen3-TTS
  (0,72–0,79 pero 0,46× tiempo real), Fish S2 Pro (lento).
