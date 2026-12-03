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
5. **Entrenar** en Google Colab con GPU: sube el zip a Drive (`bmo_voz/`) y abre
   `voz_bmo/entrenar_colab.ipynb` en Colab. Tu equipo no tiene GPU NVIDIA; en CPU tardaría días.
   Si Colab se queda sin GPU («No se puede establecer conexión con el backend de la GPU»: cuota
   gratuita agotada), usa `voz_bmo/entrenar_kaggle.ipynb` en Kaggle (~30 h de GPU por semana): sube
   el zip como Dataset privado `bmo-voz` y sigue las instrucciones de su primera celda.
6. **Usar**: copia `es_419-bmo-medium.onnx` y su `.json` a `piper/` y cambia `voice_model` en
   `config.json` (detalles al final del cuaderno).

Requisitos locales: `ffmpeg`, `aplay`, el venv del proyecto (Silero, Whisper y `piper-tts`).
