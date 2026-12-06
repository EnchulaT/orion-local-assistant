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

## Episodios: el ciclo completo

Pon cada episodio en `voz_bmo/episodios/` (fuera de git) con **solo la pista en español latino**.
De un `.mkv`/`.mka` con varias pistas: `ffprobe x.mka` para ver cuál es (`language=spa`) y
`ffmpeg -i x.mka -map 0:a:1 -c:a copy x_es.m4a` (sin recodificar). Luego:

```bash
bash voz_bmo/ciclo.sh separar        # quita la música en Kaggle (GPU, ~30 min), baja la voz a datos/episodios_limpio/
bash voz_bmo/ciclo.sh extraer        # frases de BMO (huella de voz) + texto de whisper
bash voz_bmo/ciclo.sh autorevisar    # hereda tu revisión de los episodios que ya revisaste en otra versión
bash voz_bmo/ciclo.sh revisar ep_    # oír a mano solo las dudosas
bash voz_bmo/ciclo.sh seguir         # exportar → entrenar en Kaggle → esperar → examen
```

`bash voz_bmo/ciclo.sh` sin argumentos muestra todas las etapas.

## Examen de voces

```bash
./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida/voces/ --length-scale 1.15 --salida examen.md
```

Sintetiza las 40 frases de `voz_bmo/examen_frases.txt` con cada `.onnx`, las transcribe con whisper
(puerto 8181) y mide el parecido con la huella media de BMO (`models/tts/centroide_bmo.npy`).

- **WER**: palabras que whisper entendió mal (0 = perfecto). No cuenta las frases de 1–2 palabras
  («¡Listo!»), que van aparte en «WER cortas» porque whisper alucina con audio tan corto.
- **Parecido**: 0,85–0,95 en clips reales de BMO; 0,79 la mejor Piper hasta ahora (`ep1877`).
- **Puntaje** = parecido − 0,5 × WER. Más alto = mejor: un 10 % de WER cuesta lo mismo que 0,05 de parecido.

El criterio del cuaderno (`val_mos`, `val_mel`) no mide si se entiende: elegir siempre con el examen.

## Datos sintéticos (Qwen3-TTS) y entrenamiento en dos etapas

```bash
./venv/bin/python -m voz_bmo.sinteticas.referencia --origen AT_T05_Be-More   # ~25 s de BMO real, un episodio
./venv/bin/python -m voz_bmo.sinteticas.frases 1500                          # voz_bmo/sinteticas/frases.txt
./venv/bin/python voz_bmo/sinteticas/generar.py --ref models/tts/ref/<ref>.wav --n 1500 --reanudar
./venv/bin/python voz_bmo/exportar.py --con-sinteticas                       # + dataset_bmo_mezcla.zip
bash voz_bmo/kaggle.sh subir
ETAPA=mezcla bash voz_bmo/kaggle.sh lanzar      # 1.ª etapa: reales ×2 + sintéticas
bash voz_bmo/kaggle.sh punto                    # baja el last.ckpt de la mezcla
BMO_BASE=<last.ckpt de la mezcla> bash voz_bmo/kaggle.sh subir
ETAPA=real bash voz_bmo/kaggle.sh lanzar        # 2.ª etapa: solo reales (recupera el timbre)
```

`generar.py` acepta un clip solo si whisper lo entiende exacto, se parece a BMO (≥ 0,72) y dura
entre 0,6 y 1,6 veces lo que dura en Piper `ep1877` (atrapa cortes y repeticiones de Qwen).
Qwen3-TTS corre con un `llama-server` propio en el puerto 8190.

### ¿Revisar menos a mano?

- `heredar_revision.py --todos`: si un episodio ya revisado vuelve con mejor audio, alinea los dos por
  su envolvente de energía y copia tus decisiones a las frases que caen en el mismo sitio (aceptadas
  solo si whisper oye casi el mismo texto corregido; descartadas si se solapan ≥ 50 %).
- `autorevisar.py` (whisper y Nemotron coinciden + huella de BMO) **no sirve para aceptar sola**:
  auditada contra 890 frases revisadas a mano, acierta solo ~48 % de lo que aceptaría. La huella
  WeSpeaker no separa a BMO de otros personajes del doblaje. Por defecto solo informa.
