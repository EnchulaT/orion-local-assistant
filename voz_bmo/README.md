# Voz de BMO en español

Ajuste fino de una voz de Piper en español (`es_MX-ald-medium`) con clips de BMO del doblaje
latino, para que BMO hable español con su timbre. **Uso personal**: los clips y el modelo son la
voz del actor de doblaje (Héctor Emmanuel Gómez, BMO en el doblaje latino desde la temporada 5); `voz_bmo/datos/` no se versiona y el modelo no se publica.

## Pasos

0. **Quitar música y efectos** (si el audio los tiene): pon el audio en `voz_bmo/datos/crudo/` y
   corre `voz_bmo/.venv-separar/bin/python voz_bmo/separar_voz.py` (entorno aparte con PyTorch;
   cómo crearlo, en el encabezado del script). Deja la voz en `voz_bmo/datos/limpio/`.
1. **Audio**: en `voz_bmo/datos/crudo/`, en cualquier formato (si ya viene sin música, salta el
   paso 0). Para la prueba piloto bastan ~10–15 min; para la versión
   final, cuanto más mejor (30–60 min).
2. **Cortar y transcribir**: `./venv/bin/python voz_bmo/preparar.py`
   (frases de 1–12 s con Silero VAD; texto con Whisper). Se puede volver a correr al agregar
   clips: solo procesa los nuevos.
3. **Revisar** (lo más importante para la calidad): `./venv/bin/python voz_bmo/revisar.py`
   Escuchas cada frase y aceptas, corriges o descartas. El texto debe coincidir exactamente con lo
   que se oye y los nombres van como suenan («Bimo», no «BMO»).
4. **Exportar**: `./venv/bin/python voz_bmo/exportar.py` → `voz_bmo/datos/dataset_bmo.zip`.
5. **Entrenar en Kaggle** (gratis, ~30 h de GPU por semana), desde la terminal con `voz_bmo/kaggle.sh`:
   ```bash
   python3 -m venv voz_bmo/.venv-kaggle && voz_bmo/.venv-kaggle/bin/pip install kaggle six
   # token: kaggle.com/settings → API → «Create New Token», a ~/.kaggle/kaggle.json
   bash voz_bmo/kaggle.sh cuota    # horas de GPU que te quedan esta semana
   bash voz_bmo/kaggle.sh subir    # dataset privado: dataset_bmo.zip + punto de partida (.ckpt)
   bash voz_bmo/kaggle.sh lanzar   # corre voz_bmo/entrenar_kaggle.ipynb (2× T4, ~10 h) en segundo plano
   bash voz_bmo/kaggle.sh estado   # en qué va
   bash voz_bmo/kaggle.sh bajar    # voces exportadas (.onnx + muestras) a voz_bmo/datos/kaggle_salida/
   ```
   La primera vez parte de la voz `es_MX-ald-medium`. Para seguir un entrenamiento anterior, `subir`
   incluye el `last.ckpt` más reciente de `voz_bmo/datos/` (o `BMO_BASE=ruta.ckpt`).
   Sin Kaggle: `voz_bmo/entrenar_colab.ipynb` en Google Colab.
   Para comparar las voces exportadas: `benchmarks/tts_inteligibilidad.py` (¿se entiende?) y
   `benchmarks/tts_parecido.py` (¿se parece a los clips originales?).
6. **Usar**: copia el `.onnx` elegido y su `.json` a `piper/` y pon su ruta en `voice_model`
   (en `config.local.json`).

Requisitos locales: `ffmpeg`, `aplay`, el venv del proyecto (Silero, Whisper y `piper-tts`).
