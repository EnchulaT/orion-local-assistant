# PENDIENTES — punto de entrada único (actualizado 2026-12-06, noche)

Este archivo reemplaza a todos los planes anteriores como guía de trabajo. **Léelo entero antes de
tocar nada.** Está escrito para un modelo que no vio las conversaciones anteriores: si algo de aquí
choca con un plan viejo, gana este archivo.

## 0. Reglas (obligatorias)

1. **Una tarea a la vez**, en el orden de la sección 2. Al terminar una, actualiza su línea de estado
   en este archivo y PARA: dile al usuario qué hiciste y qué sigue. No encadenes tareas sin permiso.
2. **No ejecutes los planes viejos** de `docs/superpowers/plans/`. Tienen cientos de casillas `- [ ]`
   sin marcar, pero casi todo está HECHO (ver sección 3). Solo sirven como contexto.
3. Código, comentarios, logs y commits **en español**.
4. Antes de dar algo por terminado: `./venv/bin/python -m pytest tests -q` debe pasar entero
   (hoy: **432 passed**). Si un test falla, arréglalo o detente y avisa; nunca borres ni debilites un test.
5. **Nunca commitear**: `benchmarks/wakeword/` (voz del usuario), `benchmarks/corpus/*.wav`, `logs/`,
   `models/`, `config.local.json`, `memory.json`, `recordatorios.json`, `tv_token.txt`,
   `voz_bmo/episodios/` ni `voz_bmo/datos/` (audio con derechos). Usa `git add <archivo>` uno por uno,
   **nunca** `git add -A` ni `git add .`.
6. Commits solo si el usuario lo pide. Mensaje en español, estilo `fix(cara): …` / `feat(voz): …`.
7. `config.json` es público (GitHub): nada personal ahí; lo personal va en `config.local.json`.
   Toda clave nueva que se lea va también en `DEFAULT_CONFIG` de `core/config.py`.
8. Lo que necesita micrófono, altavoz, el oído del usuario o `sudo` lo hace **el usuario**. Tú le das
   el comando exacto y esperas el resultado.
9. **No escuches sin wake word** (nada de follow-up ni barge-in por voz encendidos): en esta casa la
   TV y la gente disparan el detector de voz 4–10 veces por minuto.
10. Si un paso no sale como dice este archivo (un archivo no existe, un comando da otro resultado),
    **no improvises un plan nuevo**: detente, copia el error y pregunta.
11. Comandos siempre desde la raíz del repo: `cd /home/aln/Proyectos/be-more-agent-personal`.
    El Python del proyecto es `./venv/bin/python` (no `python` a secas). La ventana de la cara usa el
    del sistema: `/usr/bin/python3`.

## 1. Estado del repo

- Rama: `feature/probar-tecnologias-2026-12-03` (40 commits por delante de `main`).
- **Sin commitear** (trabajo del 2026-12-06, ya probado, 432 tests en verde):
  - Arreglo del TTS: `audio/cola_tts.py` (nuevo), `tests/test_cola_tts.py` (nuevo), `audio/fast_tts.py`,
    `agent.py`, `llm/stream_hablado.py`, `tests/test_stream_hablado.py`, `CLAUDE.md`.
  - Planes y notas: los `docs/superpowers/plans/2026-12-0[46]-*.md`, `docs/superpowers/ESTADO-2026-12-02.md`,
    `benchmarks/results/tts_clonacion.md`, `benchmarks/tts_frases_bmo.txt`, `benchmarks/vc_meanvc2.py`.
  - Si el usuario pide commitear, hazlo en dos commits (código del TTS / documentos), con `git add` por archivo.

## 2. Tareas pendientes, en orden

### Tarea A — Voz de BMO: terminar el entrenamiento en dos etapas (Kaggle)

Estado (2026-12-06 22:30): A1–A4 hechos. La etapa «mezcla» terminó (`COMPLETE`, salida disponible a
las 20:41) y se descargó completa a `datos/kaggle_salida_mezcla/` (6 `.onnx` + `last.ckpt` de 846 MB).
El examen (A3) salió en `datos/kaggle_salida_mezcla/examen.md`: la mejor de la mezcla es
**`bmo-ep1097-mel0.478` con WER 0,074 y parecido 0,800** (referencia `ep1877`: 0,084 / 0,79), así que
la mezcla ya cumple el criterio de éxito de A5.

La etapa «solo reales» se lanzó a las 22:26 y **falló a las 23:04** (`ERROR`), por dos bugs del
cuaderno: (1) `GPUS=2` (DDP) no funciona con `piper.train` — `piper_config` se carga en
`prepare_data()`, que Lightning solo corre en el rango 0; el rango 1 muere en `setup()` y el 0 se
queda colgado ~22 min en NCCL; (2) en el reintento con 1 GPU, Lightning **restaura el Timer del
checkpoint** (5:35:09 acumulados) y `on_fit_start` lo compara con el `max_time` calculado (2:34 h) →
«Time limit reached» en el primer cuadro, sin guardar nada, y el `assert` final marca el run como
ERROR. **Corregido** `voz_bmo/entrenar_kaggle.ipynb`: `GPUS=1`; `timer_del_punto()` lee el
`time_elapsed` del `last.ckpt` y se lo suma a `max_time`; `formato_max_time()` emite `DD:HH:MM:SS`
válido (con horas de 3 dígitos Lightning ignora el tope). Relanzada a las 23:06 (kernel v8) y
**RUNNING**; debería terminar ~02:10. Cuota usada: 5,3 h de 30.

A5 **hecho** (COMPLETE a las 02:23, ~3 h 15 min). Examen en `datos/kaggle_salida/examen.md`:
`ep1334-mel0.480` WER 0,037 / parecido 0,794; `ep1322-mos1.779` 0,059 / 0,814; `ep1210-mos1.792`
0,059 / 0,808; `ep1259-mos1.782` 0,073 / 0,821 (`bmo-antes`: 0,109 / 0,787). Las cuatro cumplen
WER < 0,084 y parecido ≥ 0,78, y superan al `ep1877` (0,084 / 0,79). La salida vieja del 4-dic quedó
en `datos/kaggle_salida_ep1877_dec04/`. Pendiente: A6 [USUARIO] elegir de oído (muestras en
`models/voces_prueba/examen_2026-12-07/<voz>/NN.wav`; muestra corta de Kaggle en
`datos/kaggle_salida/voces/prueba_*.wav`), A7 instalar la elegida.

A7 **provisional**: el usuario pidió probar una en el agente y se instaló `ep1210-mos1.792`:
`piper/bmo-ep1210-mos1.792.onnx(.json)` copiada, `"voice_model": "piper/bmo-ep1210-mos1.792.onnx"`
en `config.local.json` y `"length_scale": 1.15` en su `.onnx.json`. Verificado que `load_config()`
la devuelve y que sintetiza sin errores con 1,15. Falta que el usuario la pruebe con
`./start_agent.sh`; si no le gusta, cambiar a otra es copiar sus dos archivos, apuntar
`voice_model` a ella y ponerle el 1,15. Plan completo de referencia:
`plans/2026-12-04-voz-bmo-calidad.md`, sección «Entrenamiento en dos etapas» (pasos 4–6). Aquí van más
detallados.

A1. Ver si terminó:
```bash
bash voz_bmo/kaggle.sh estado
```
- `KernelWorkerStatus.RUNNING` → todavía no; espera (no relances nada).
- `KernelWorkerStatus.COMPLETE` → sigue a A2.
- `ERROR` o `CANCEL…` → PARA y avisa al usuario. No relances (gasta cuota de GPU: `bash voz_bmo/kaggle.sh cuota`).

A2. Bajar las voces y el punto de control, y apartarlas para que la etapa 2 no las pise:
```bash
bash voz_bmo/kaggle.sh punto
ls voz_bmo/datos/kaggle_salida/voces/            # debe haber varios .onnx + .onnx.json
find voz_bmo/datos/kaggle_salida -name last.ckpt  # debe salir UNA ruta
mv voz_bmo/datos/kaggle_salida voz_bmo/datos/kaggle_salida_mezcla
```
Si `voces/` está vacía o no hay `last.ckpt`, PARA y avisa.

A3. Medir las voces de la mezcla (~15 min; usa whisper en el puerto 8181, no molesta a BMO):
```bash
./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida_mezcla/voces/ --length-scale 1.15 --salida voz_bmo/datos/kaggle_salida_mezcla/examen.md
```
Copia la tabla al usuario. Referencia actual (Piper `ep1877`): WER 0,084, parecido 0,79. En la mezcla se
espera WER más bajo y parecido igual o un poco menor. Esto es informativo: se sigue a A4 igual.

A4. Lanzar la etapa «solo reales» (~3 h GPU). Pide permiso al usuario antes (gasta cuota):
```bash
BMO_BASE=$(find voz_bmo/datos/kaggle_salida_mezcla -name last.ckpt) bash voz_bmo/kaggle.sh subir
ETAPA=real HORAS=3 bash voz_bmo/kaggle.sh lanzar
```
Comprueba con `bash voz_bmo/kaggle.sh estado` que diga RUNNING.

A5. Cuando termine (otra vez A1): bajar y medir.
**Antes de bajar**, aparta la salida vieja del 4-dic (si no, `bajar` la deja mezclada con la nueva):
`mv voz_bmo/datos/kaggle_salida voz_bmo/datos/kaggle_salida_ep1877_dec04`
```bash
bash voz_bmo/kaggle.sh bajar
./venv/bin/python voz_bmo/examen.py voz_bmo/datos/kaggle_salida/voces/ --length-scale 1.15 --salida voz_bmo/datos/kaggle_salida/examen.md
```
Éxito: alguna voz con **WER < 0,084 y parecido ≥ 0,78**. Copia la tabla al usuario.

A6. [USUARIO] Elegir de oído. Las muestras quedan en `models/voces_prueba/examen_<fecha>/<voz>/NN.wav`
(NN = línea de `voz_bmo/examen_frases.txt`). Dale al usuario, por ejemplo:
`aplay models/voces_prueba/examen_<fecha>/<voz>/03.wav`. **La métrica de parecido NO basta**: el
2026-12-06 un conversor sacó 0,76 y al usuario le sonó a una mujer con acento inglés. Decide el usuario.

A7. Instalar la elegida (solo después de que el usuario elija):
```bash
cp voz_bmo/datos/kaggle_salida/voces/<voz>.onnx voz_bmo/datos/kaggle_salida/voces/<voz>.onnx.json piper/
```
En `config.local.json` (NO en `config.json`) poner `"voice_model": "piper/<voz>.onnx"`.
El agente NO tiene clave de `length_scale` (el examen usa 1,15): para que la voz instalada hable igual
que en el examen, edita `piper/<voz>.onnx.json` y pon `"length_scale": 1.15` dentro de `"inference"`
(la librería piper-tts lo lee de ahí). No inventes claves nuevas en la config. Si `config.local.json` no es JSON válido después de editarlo, el agente no
arranca: valida con `./venv/bin/python -c "import json;json.load(open('config.local.json'))"`.
El usuario prueba con `./start_agent.sh`.

### Tarea B — Cara: dejar de redibujar cuando no hace falta (bug C1)

Problema medido: con la cara **escondida** y BMO en reposo, el proceso `WebKitWebProcess` gastaba
**45 % de CPU**. Causa: `cara/web/bmo.js` pinta el canvas en cada cuadro (60 por segundo) aunque nada
cambie y aunque esté escondida. Solo se toca `cara/web/bmo.js`.

Estado (2026-12-06 22:35): **HECHA** salvo B5. B1–B4 y B6 aplicados y medidos: visible en reposo
10,6–14,7 % → 3,2–4,8 %; escondida 45 % → 0–1,2 %. `pytest` 432 passed. Números en
`plans/2026-12-06-bugs-tts-y-cara.md` (C1). Falta que el usuario mire el `--demo` (parpadeo, mirada,
habla, lupa, timer) y, si nota algo raro, revisar que `const animando` esté antes de `if (p.hacia)`.
La Tarea C (composición por software) NO se tocó: sus pasos necesitan que el usuario compare.

B1. Medir ANTES (deja la cifra anotada). En una terminal:
```bash
sleep 40 | /usr/bin/python3 cara/ventana.py &
sleep 15; top -b -n 3 -d 5 | grep -E "WebKitWeb|PID" | tail -4
```
(La ventana se cierra sola cuando termina el `sleep 40`.)

B2. En `cara/web/bmo.js`, función `p.cuadro` (dentro de `crearPantalla`). Hoy empieza así:
```js
    p.cuadro = ahora => {
      if (p.hacia) { const k = Math.max(0, Math.min(1, (ahora - p.t0) / p.dur)), e = suave(k);
```
Cámbiala para que al principio decida si hay algo que pintar y, si no, salga. Debe quedar así (el resto
de la función no cambia):
```js
    p.sucio = true;
    p.cuadro = ahora => {
      // Solo pinta si algo se mueve: transición, parpadeo, disuelto entre vistas, vista animada
      // (timer/búsqueda) o un cambio pedido. Pintar 60 veces por segundo una imagen quieta gastaba
      // ~45 % de CPU en WebKit (2026-12-06).
      const animando = p.hacia || (ahora - p.parp0) < 150 || (ahora - p.tv) < 420 || p.vista !== 'cara';
      if (!animando && !p.sucio) return;
      p.sucio = false;
      if (p.hacia) { const k = Math.max(0, Math.min(1, (ahora - p.t0) / p.dur)), e = suave(k);
```
Importante: la línea `const animando = …` tiene que ir ANTES del `if (p.hacia)`, porque ese bloque pone
`p.hacia = null` al terminar la transición y hay que pintar ese último cuadro.

B3. En la misma función `crearPantalla`, la línea de `p.ver`:
```js
    p.ver = v => { if (v === p.vista) return; p.previa = p.vista; p.vista = v; p.tv = performance.now(); };
```
no necesita cambio (el disuelto ya se cubre con `p.tv`). No toques `p.ir`, `p.poner`, `p.mover`.

B4. Escondida = no pintar nada. Busca el bucle principal:
```js
  (function bucle() { P.cuadro(performance.now()); requestAnimationFrame(bucle); })();
```
y cámbialo por:
```js
  // Escondida no se pinta nada; al volver a mostrarse se repinta una vez (P.sucio).
  (function bucle() {
    if (!raiz.classList.contains('oculto')) P.cuadro(performance.now());
    requestAnimationFrame(bucle);
  })();
```
Y en `function recibir(m)`, justo después de la línea que empieza por `if ('esconder' in m)`, añade:
```js
    if ('esconder' in m && !raiz.classList.contains('oculto')) P.sucio = true;
```

B5. Probar que se sigue viendo y moviendo bien (lo mira el usuario):
```bash
/usr/bin/python3 cara/ventana.py --demo
```
El usuario debe ver: parpadeos, mirar a los lados en reposo, hablar (boca), la lupa de búsqueda y el
temporizador. Si algo se queda congelado, revisa que el `const animando` esté antes del `if (p.hacia)`.

B6. Medir DESPUÉS con el mismo comando de B1. Esperado: muy por debajo del número de B1 (en reposo
casi nada). Anota antes/después en `plans/2026-12-06-bugs-tts-y-cara.md` (sección C1) y en el estado
de esta tarea. Corre la suite (`pytest`, regla 4).

### Tarea C — Cara: probar composición por software (bug C2, experimento)

Solo después de B. Hipótesis: la cara se traba mientras Ollama usa la misma GPU integrada.
C1. En `cara/cliente.py`, en `CaraBMO.iniciar`, el `subprocess.Popen([...])` hoy no pasa `env`. Añade
`env={**os.environ, "WEBKIT_DISABLE_COMPOSITING_MODE": "1"}` (y `import os` arriba).
C2. [USUARIO] Abrir BMO con `./start_agent.sh`, hacerle una pregunta larga y mirar si la cara se traba
mientras «piensa» y habla. Comparar con la versión sin el cambio (`git stash` para volver atrás).
C3. Si no mejora o se ve peor, deshacer el cambio. Si mejora, dejarlo con un comentario de por qué.

### Tarea D — Wake word: reentrenar con un solo «bmo»

Problema: las grabaciones de entrenamiento traían «bmo, bmo» seguidos y ahora hay que decirlo dos veces.
Todo lo de grabar y escuchar es del **usuario**.
D1. [USUARIO] Regrabar positivos diciendo **un solo** «bmo» por clip:
`./venv/bin/python benchmarks/grabar_wakeword.py --help` (lee las opciones y dale el comando al usuario).
D2. [USUARIO] Revisar las activaciones guardadas en uso real (cuentan para el entrenamiento):
`./venv/bin/python benchmarks/entrenar_wakeword.py --revisar-activaciones`
D3. Evaluar con validación cruzada (lento, ~2 h por el ambiente largo; corre en segundo plano y deja
la salida en un archivo):
`./venv/bin/python benchmarks/entrenar_wakeword.py --solo-evaluar --informe benchmarks/results/wakeword_ambiente_largo.md`
D4. Elegir con el usuario umbral y frames: **menos de 1 falsa por hora** y acierto en «bmo» igual o
mejor que el actual (umbral 0.8 y 3 fragmentos: `wake_word_threshold` en `config.json`). Guardar:
`./venv/bin/python benchmarks/entrenar_wakeword.py --sin-cv --umbral <u> --frames <n>`
D5. Commitear solo el informe `benchmarks/results/wakeword_ambiente_largo.md` (nunca `benchmarks/wakeword/`).

### Tarea E — Ideas sin diseñar (NO implementar sin hablar antes con el usuario)

- **Netflix por voz** («pon El Mentalista en Netflix»): la tele ignora el título al abrir Netflix por
  DIAL o REST (probado 2026-12-06). Opciones: «¿está X en Netflix?» con la API de TMDB (proveedores,
  Colombia), o navegar con teclas del control (lento y frágil). Hay que decidir con el usuario.
- **Boca sincronizada con el audio** (bug C3): ahora la boca se mueve con un temporizador. Tras el
  arreglo del TTS casi no hay huecos; solo si el usuario lo nota.
- **Conversor de voz entrenado con BMO (RVC)**: solo si el Piper de la Tarea A no convence. MeanVC2
  sin entrenar ya se probó y se descartó (acento inglés, voz de mujer).
- **Prompt compacto** (`"prompt_compacto": true`): falta que el usuario lo pruebe con voz.

## 3. Qué está hecho y qué no (para no repetir trabajo)

| Plan (`docs/superpowers/plans/`) | Estado |
|---|---|
| `2026-12-02-bmo-tiempo-real.md` | Hecho (código). Las casillas no se marcaron. No ejecutar. |
| `2026-12-03-continuacion-sonnet.md` | Hecho. |
| `2026-12-03-probar-tecnologias-nuevas.md` | Hecho lo importante (Nemotron, Ollama Vulkan). Lo que queda está en la Tarea E. |
| `2026-12-04-bugs-tele-recordatorios-desaparece.md` | Hecho (commits `cf26174`, `a8439fa`, `bd7fac3`, `9128326`, `d285ec9`, `7ae61b2`). |
| `2026-12-04-entender-mi-voz.md` | Hecho salvo la Tarea 2 (= Tarea D aquí) y la 4 (opcional). Detalle: `.superpowers/sdd/2026-12-04-entender-mi-voz/progress.md`. |
| `2026-12-04-voz-bmo-calidad.md` | A1–A5 hechos (Tarea A); faltan A6 (elegir de oído) y A7 (instalar). |
| `2026-12-06-bugs-tts-y-cara.md` | T1–T4 (voz) hechos y sin commitear; C1 = Tarea B (hecha, falta vista del usuario), C2 = Tarea C, C3 en E. |
| `2026-12-06-tts-streaming.md` | Cerrado: MeanVC2 descartado por el usuario. No seguir. |

`docs/superpowers/ESTADO-2026-12-02.md` es el historial largo; consúltalo solo si necesitas el porqué
de una decisión vieja.

## 4. Trampas conocidas

- `core/config.py` no exporta `CURRENT_CONFIG`: en scripts usa `from core.config import load_config; C = load_config()`.
- El binario `piper/piper` (1.2.0) aborta con las voces nuevas de BMO: el agente usa la librería `piper-tts`.
- Kaggle: 30 h de GPU por semana, se renueva el sábado (`bash voz_bmo/kaggle.sh cuota`).
- Si cambias el código del agente, el BMO que esté abierto no se entera: hay que reiniciarlo.
- `models/vc/` (MeanVC2, ~3 GB) ya no se usa; se puede borrar si el usuario lo aprueba.
