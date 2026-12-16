# PENDIENTES — punto de entrada único (actualizado 2026-12-12)

> **Si vienes a continuar: ve directo a la sección 8 (plan en curso y handoff).** Las secciones
> 1–4 son de la etapa BMO (2026-12-06) y en parte están viejas (la cara y la voz de BMO se quitaron).

Este archivo reemplaza a todos los planes anteriores como guía de trabajo. **Léelo entero antes de
tocar nada.** Está escrito para un modelo que no vio las conversaciones anteriores: si algo de aquí
choca con un plan viejo, gana este archivo.

## 0. Reglas (obligatorias)

1. **(Cambiado el 2026-12-12 por la usuaria)** En un plan aprobado (hoy: sección 8) **sigue de un
   punto al siguiente sin preguntar**; preguntar gasta tokens. Para solo cuando de verdad haga falta
   (decisión suya, grabar/oír algo, descargas > 300 MB, servicios nuevos) o al terminar. Al cerrar cada
   punto, actualiza su estado en la sección 8.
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

## 5. Sesión 2026-12-11: lógica de BMO (LLM, router, caché)

- Rama de respaldo de voz: `voz/guardado-2026-12-11` (sin push). Quitar voz de esta rama: **pendiente
  del OK del usuario** (lista propuesta en la conversación: `voz_bmo/`, sus tests y los benchmarks de TTS).
- Hecho, sin commitear: caché del prompt en disco con llama-server (`llm/llamacpp.py`,
  `"llm_backend": "llamacpp"`, apagado por defecto): primer turno 23–35 s → 3,4 s
  (`benchmarks/results/llm_cache_disco.md`). Falta probarlo con voz.
- Router sin entrenamiento (`llm/router.py`): solo en benchmarks; como filtro no conviene
  (`benchmarks/results/router.md`, `eleccion_tools.md`).
- Bonsai 2 2B/4B Q2_0 en `models/llm/` (LFM2.5 se borró: no sirvió). BitNet: pendiente del OK.
- **Router FunctionGemma 270M conectado a BMO** (`llm/router_fg.py`, `"router_tools": true`; turno
  `_turno_router` entre atajo y LLM). Los números y textos libres no se le creen: los saca
  `corregir_args` con las reglas de `core/numeros_habla.py`. Si dice «sin tool», el LLM conversa sin
  tools ni few-shots (Bonsai 2B con tools delante responde nombres de tools).
- Datos del router: sintéticos (`router_bmo/generar_datos.py`) + frases reales de `logs/`
  (`router_bmo/datos_reales.py` → `router_bmo/privado/reales.jsonl`, etiquetas a mano en
  `router_bmo/privado/etiquetas.json`; todo privado, dataset privado de Kaggle). Las frases de
  evaluación (`benchmarks/privado`) nunca entran al entrenamiento.
- **Reentrenar tras agregar tools:** `bash router_bmo/reentrenar.sh` (~30 min, todo de una vez).
- Prueba actual del usuario (`config.local.json`): `llm_backend: llamacpp` con
  `models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf` + router. Para volver a granite con Ollama: borrar
  `llm_backend`, `llamacpp_modelo` y `router_tools` de `config.local.json`.
- **Phonon (Gradium) como motor de voz** (`audio/tts_phonon.py`, `"tts_motor": "phonon"`, paquete `ptts`):
  modelo `hf://gradium/phonon-40m-es` (pide aceptar condiciones en Hugging Face) y voz
  `models/voces/vozcolombiana.safetensors` (hecha por la usuaria en Gradium Studio). Si falla, Piper.
  Volver a Piper: quitar `tts_motor` de `config.local.json`. Phonon va en streaming (`ColaTTS` acepta
  un iterador de pedazos) con `phonon_hilos` 6; el router con `router_hilos` 3. Frase del clima con la
  CPU ocupada: primer audio 6,5–8,5 s → 0,3–0,4 s.
- **Rediseño (2026-12-11, hecho):** se quitó el personaje BMO (cara, ventana tk, `faces/`, sonidos,
  voz Piper de BMO, personalidad en los prompts). Respaldo: rama `bmo/guardado-2026-12-11` (sin push).
  Queda: wake word «bmo», Phonon + vozcolombiana, router, Bonsai 2B, sin interfaz gráfica
  (`gui/vista_consola.py`). Siguiente: interfaz HTML nueva (una culebrita; al «buscar» la cabeza
  persigue la cola formando un círculo, como un «cargando»). En disco quedan sin usar
  `piper/bmo*.onnx` (122 MB; la usuaria pidió dejarlos). `voz_bmo/` se borró (2026-12-11, OK de la usuaria);
  la CLI de Kaggle quedó en `router_bmo/.venv-kaggle`.
- Modo charla (logs 2026-12-11): el filtro rechazaba a la usuaria (parecido de voz 0,50–0,64, nivel
  0,025–0,039 hablando bajo, una frase con «estoy» ×3 tomada por alucinación). Ahora `charla_voz_min`
  None, `charla_nivel_min` 0,025, `charla_palabras_min` 1 y la regla de repeticiones pide ≥ ⅓ del texto.
  Ojo: sin chequeo de voz puede colarse más la tele.
- TTS: la limpieza ya no borra «¿» «¡» (Phonon los usa para la entonación).
- Wake word «Oriel»: no es un cambio de config; hay que grabar positivos con
  `benchmarks/grabar_wakeword.py` y reentrenar la cabeza (`benchmarks/entrenar_wakeword.py`, local).
  Pendiente del OK de la usuaria.
- **Celular (prueba):** `remoto/` (HTTPS autofirmado en :8443, solo red local, pulsar-para-hablar o
  texto; `"remoto_activo": true` en config.local.json). Requiere abrir el puerto en ufw (sudo, lo hace
  la usuaria). Siguiente paso posible: Tailscale para certificado real y uso fuera de casa.
- 451 tests en verde (se borraron los tests de voz_bmo).

## 6. Ideas NO aprobadas (2026-12-12): no implementar sin el sí de la usuaria

- **Autoaprendizaje:**
  - Registro de hábitos (qué pide, a qué hora) con **máximo una sugerencia al día**.
  - Guardar las correcciones de la usuaria («no, era la tele») como ejemplos nuevos del router
    (entran al próximo `router_bmo/reentrenar.sh`).
  - Comprobar el resultado real de cada acción (¿la tele sí prendió?, ¿la app abrió?) en vez de darla
    por hecha.
  - Revisión nocturna de errores de los logs y reentreno, solo si pasa una batería de pruebas fija.
  - Herramientas propias escritas por el agente en un sandbox, que se activan **solo con el sí** de la
    usuaria.
- **Que Oriel hable por sí mismo (pasos Jarvis):**
  a. En modo charla, terminar con una pregunta o una oferta.
  b. Tras 20 s de silencio, «¿necesitas algo más?», y luego salir del modo charla diciéndolo.
  c. Ofrecer un recordatorio cuando ella mencione algo con fecha (parser de fechas + confirmación sí/no).
  d. Sugerencias al volver (detector de presencia) con límite por hora, horas de silencio y «ahora no» /
     «hoy no».

## 7. Lista de pendientes guardada por la usuaria (2026-12-12)

Estado al escribirla. «Hecho esta noche» = sin commit, con tests; lo demás **no está aprobado** salvo
que se diga.

1. **Wake word «Oriel»:** reentreno con las 40 grabaciones **sin filtro de Whisper** (la usuaria lo
   pidió así: todas dicen «Oriel»), pliegues de la validación cruzada en paralelo y carga de las dos
   palabras a la vez para que «bmo» siga funcionando hasta que pruebe Oriel. *Hecho esta noche.*
2. **Pasos Jarvis a–d:** ver sección 6. No aprobados.
3. **Memoria larga local** liviana (SQLite + FTS5; sqlite-vec o Mem0 local quedan como opción si no
   alcanza), guardada en segundo plano tras responder, latencia medida antes/después; contexto corto de
   2 → 3 turnos. *Hecho esta noche* (aprobado por la usuaria).
4. **Ejecutar todos los tool calls que pida el modelo, en orden** (hoy solo corre el primero), más un
   bucle para pasos que dependen del anterior.
5. **TV Samsung UN60AU8000KXZL, control ampliado:** todas las teclas del control por WebSocket; abrir un
   video exacto de YouTube por ID con DIAL; abrir un canal de YouTube (buscar su último video con
   yt-dlp, o escribir en el buscador de la app); enlace directo a un título/episodio de Netflix
   (depende del firmware, dudoso: «pon un episodio de Dr. House» probablemente necesite navegar con
   teclas); escribir texto en el teclado de la TV. Ejemplos de la usuaria: «abre Netflix y pon un
   episodio de Dr. House», «abre YouTube en el canal de Franco Escamilla».
6. **Control del PC:** ya existe (apps, apagar/reiniciar/suspender, ver pantalla); revisarlo.
7. **Internet:** búsqueda con SearXNG local; vigilancia de páginas con changedetection.io (servicios
   nuevos: preguntar antes).
8. **Bot de Telegram** para mensajes (no WhatsApp no oficial).
9. **Modelo más grande:** Qwen3.5-4B para el día a día; gpt-oss-20b para escribir herramientas propias
   en un sandbox, solo con el sí de la usuaria (descargas > 300 MB: preguntar).
10. **Interfaz de la culebrita** como ventana transparente siempre encima. *Hecho esta noche* (ui/).
11. **Página del celular:** la usuaria aún debe abrir el puerto 8443 en ufw; Tailscale espera su OK.
12. **Voces de Gradium:** hombre joven colombiano; hombre de ~60 años con acento chileno suave.
13. **Solo ideas, sin plan:** Raspberry Pi + micrófono ReSpeaker en el segundo piso; que Oriel hable por
    los parlantes de la TV.
14. **Recordatorios «habladitos»:** con sus palabras, al prender, al preguntar «¿qué recordatorios
    tengo hoy/mañana?», y «¿y eso para cuándo?» si no tienen fecha. *Hecho esta noche.*

### Resultado de la noche 2026-12-12 (sin commit; 471 tests en verde)

- **Oriel:** `models/wakeword_oriel.npz`, 40 clips, validación cruzada en 5 pliegues en paralelo
  (~1 h 10 min con la CPU entera). Punto elegido: umbral 0,8 y 4 fragmentos → acierto 90 %, 0,6 falsas
  por hora en ruido de la casa, 1/49 frases normales, 2/340 clips de «bmo», 18/100 palabras parecidas.
  `config.local.json` carga las dos palabras (`wake_word_head` lista). Para dejar solo Oriel, quitar
  `wakeword_cabeza.npz` de esa lista. Informe: `benchmarks/entrenar_wakeword.py --palabra oriel --informe …`.
- **Memoria:** `benchmarks/results/memoria.md`: primer token 866 ms → 889 ms (+23 ms) con 3 turnos y
  los datos de la memoria; búsqueda en SQLite 0,3 ms. La extracción con LLM (+58 ms, mala calidad con
  Bonsai 2B) queda apagada: se guarda la frase de la usuaria tal cual.
- **Recordatorios y culebrita:** hechos (ver puntos 10 y 14). La culebrita no se pudo ver en pantalla
  (estaba apagada): se comprobó que la capa se crea abajo a la izquierda y el dibujo en Chromium headless.

## 8. Plan aprobado del 2026-12-12 (errores de los logs del 11 y 12): aún no empezado

Orden: 1 → 2 → 3 → 8 → 7 → 5 → 6 → 9; el 4 cuando la usuaria grabe la tanda de Oriel. Tests después
de cada parte, sin commit.

1. Ding-dong generado antes del timer y de los recordatorios.
2. Culebrita: no se enrolla (círculo solo en «buscando»), 30 % más corta y 30 % más gruesa, deja pasar
   los clics; extra: se enoja con groserías y se pone cariñosa con cumplidos.
3. Quitar recordatorios por número (lista numerada → números → confirmar → borrar) y por nombre
   («quita el recordatorio de X y de Y»; hoy se iba a la búsqueda web).
4. Oriel: el log dice qué palabra disparó (13 de 15 activaciones fueron la cabeza de «bmo»); con la
   tanda: medir por distancia, descartar clips sin voz, reentrenar con validación en paralelo y ajustar
   `wake_word_pico_min`.
5. Búsquedas y respuestas:
   - Resúmenes con Qwen3.5-4B (Bonsai 2B dice «no encontré» con 13 resultados); si aun así lo dice,
     leer los dos titulares principales. Medir latencia y calidad Qwen vs Bonsai antes de cambiar.
   - **Más verbosidad** (decidido después): resumen de búsqueda de 4–6 frases, cada titular con un dato
     concreto (quién, qué, cuándo); en charla, 3–5 frases con algún comentario y sin la pregunta de
     cierre obligatoria. El TTS va por frases, así que no sube el tiempo hasta la primera palabra.
   - **Texto de las páginas con `trafilatura`** (decidido después; local, gratis, sin clave): tras la
     búsqueda, bajar en paralelo las 2–3 primeras páginas/artículos, extraer el texto principal, tope
     ~1,5 s (lo que no llegue queda como titular) y recortar a ~1500 caracteres por página. Firecrawl
     solo como motor opcional si hay clave en `config.local.json`. Medir el primer token con y sin
     el texto extra.
   - Recordatorios dichos con sus palabras sin saludos ni preguntas de relleno.
6. Router: reentrenar sin las herramientas viejas (`esconder_cara`) y con las frases fallidas de los
   logs (~30 min en Kaggle, privado). Fijos: «paga el televisor» → apagar; quitar «por favor» del
   nombre de la app; «abre Google» → navegador en google.com; «ocúltate»/«aparece» → culebrita.
7. Varias órdenes: partir por «y / luego / después» y pasar cada pedazo por el router (no solo por los
   atajos). En modo charla, seguir escuchando mientras procesa/busca/habla y encolar lo dicho (descartar
   lo que se parezca a lo que él mismo dice); al cerrar el turno, ejecutar la cola en orden.
8. Filtros del modo charla: `charla_nivel_min` 0,025 → 0,018 (la usuaria **no usará el modo charla con
   mucho ruido**, así que el riesgo de la tele es menor); corregir la regla de repeticiones (tiraba
   autocorrecciones como «apaga el modo… perdón, el modo hablar»); tirar lo que Whisper copie de su
   frase de ejemplo («Pon Bad Bunny en YouTube»).
9. Delegar, fase A: tool `encargar` con trabajador en Qwen3.5-4B y herramientas de solo lectura;
   avisa con el ding-dong. «Mirar mensajes» espera al bot de Telegram.

### Handoff (2026-12-12, mañana) — estado de cada punto

Rama `feature/probar-tecnologias-2026-12-03`, **todo sin commit** (la usuaria no lo ha pedido). Tests:
`./venv/bin/python -m pytest tests -q` → 496 passed al cerrar el punto 2.

- **1. Ding-dong — HECHO.** `audio/ding_dong.py` (numpy, Mi5→Do5, ~1,4 s); `fast_tts.tocar_audio` /
  `tocar_ding_dong`; `BotGUI._decir_aviso` toca el timbre completo y LUEGO encola el texto (antes
  `tono.wav` sonaba encima de la voz). Clave `aviso_ding_dong` (True). Tests: `tests/test_ding_dong.py`,
  `test_aviso_toca_el_ding_dong_antes_de_encolar_el_texto` en `tests/test_agent.py`. La usuaria lo oyó y le gustó.
- **2. Culebrita — HECHO** (la usuaria la vio y aprobó; los clics ya pasan).
  - `ui/culebrita/index.html`: N=28 (antes 40), `GROSOR` 14,3 (antes 11). Cada estado tiene una forma
    exacta (*plantilla*): `buscando` anillo y `carino` corazón (`camino()` pone el cuerpo sobre el
    camino detrás de la cabeza); los demás, `onda()` horizontal que nada en su sitio con curva lenta.
    Al cambiar de/hacia anillo o corazón, la cabeza **nada** hasta la forma (`ruta`, `cercano`, entra
    de lado) y el cuerpo sigue su **rastro** (`porRastro`); al llegar, `mezcla` 0→1 en 1 s a la
    plantilla. Entre dos ondas se mezclan las dos ondas vivas (`entreOndas`). La usuaria rechazó la
    versión intermedia por «teletransportarse»: no volver a interpolar puntos en línea recta.
  - `?estado=X` fija un estado. Simulador sin navegador: `benchmarks/culebrita/simular.js` +
    `medir.py` (salto máximo por cuadro; hoy ≤ 7,5 px; tira PNG). Las capturas de Chromium headless o
    del panel de navegador NO animan (sirven poco).
  - Clics: `ui/ventana_culebrita._sin_clics` pone la región vacía con `Gtk.Widget.input_shape_combine_region`
    y en la GdkWindow, en realize, map y tras show_all.
  - Ánimo: `core/animo.animo_de` (regex: groserías → `enojado`, cumplidos → `carino`; «marica» excluido
    a propósito). `VistaCulebrita.texto_usuario` lo pone y dura el turno (pensando/hablando); `buscando` gana; IDLE lo borra.
    Tests: `tests/test_animo.py`, `tests/test_culebrita.py`.
- **3. Quitar recordatorios — HECHO.** Tool nuevo `quitar_recordatorios` en `tools/recordatorios.py`
  (`handle_quitar`): sin nombres → lista numerada (máx. 9) + `context.preguntar` («¿Cuáles quito?») →
  números («el uno y el tres», «todos») → «¿Quito …?» → sí/no (`core.turnos.respuesta_confirmacion`).
  «quita el recordatorio 2» confirma directo; «quita los recordatorios del médico y de la luz» quita por
  nombre sin confirmar (parte por «, » / «y de» / «y el de»; un «y» solo no parte). La ventana de la
  pregunta suma el tiempo de decir la lista. El patrón viejo «borra el recordatorio» salió de
  `completar_recordatorio` (que queda para tachar/«ya hice lo de…»). Tests al final de `tests/test_recordatorios.py`.
- **8. Filtros del modo charla — HECHO.** `charla_nivel_min` 0,018 (`core/config.py`). Regla de bucles
  de `core/alucinaciones.es_alucinacion`: ahora es «trozo de 1–4 palabras repetido 3 veces seguidas» o
  «una palabra ≥ 3 veces y ≥ la mitad del texto» (antes un tercio: tiraba «el modo… perdón, el modo
  hablar»). «Pon Bad Bunny en YouTube.» salió de `stt_initial_prompt` en `config.json` (Whisper la
  copiaba; ese caso ya lo descartaba el respaldo porque Nemotron no oyó nada).
- **7. Varias órdenes y cola de charla — HECHO (sin probar en vivo con micrófono).**
  - `tools/registry.partir_ordenes`: «luego / después / y luego / ;» parten siempre; «y» y «,» solo si
    lo que sigue empieza con un verbo de orden (`_VERBOS_ORDEN`, con enclíticos: «apágalo», «préndeme»).
    `match_varios_con(text, elegir)`: cada pedazo va a atajo o al router; si uno no tiene tool, None.
    En `agent.py`: `_turno_varios` (entre atajo y router, solo con `router_tools`), `_router_elige`
    (None = sin tool; False = falló o tool inactiva).
  - Cola: `audio/oyente_cola.OyenteCola` (hilo) + `BotGUI._iniciar_oyente_cola` / `_grabar_para_cola`
    (`record_from_bus(..., parar=Event)` no corta a media frase; `_CtxCola` sin latencia ni tono). Filtros:
    `es_basura`, `core/turnos.es_eco` (≥ 60 % de las palabras de 3+ letras están en lo dicho o en la
    cola del TTS) y `FiltroCharla.aceptar`. Al anotar suena el tono de «te oí». El bucle principal
    procesa `pendientes` en orden. Clave `charla_cola` (True). **Probar en vivo:** que el eco del
    parlante no se cuele (si se cuela, subir el umbral de `es_eco` o exigir nivel mayor mientras habla).
- **5. Búsquedas y respuestas — HECHO.**
  - Medición (`benchmarks/benchmark_resumen.py` → `benchmarks/results/resumen.md` y `resumen_gpu.md`):
    con el prompt nuevo, **Bonsai 2B ya no dice «no encontré»** (0/8). Qwen3.5-4B en CPU: primer token
    4–7 s y ~7 tok/s (Bonsai 1,6–3 s y ~20 tok/s); con `--ngl 99` (iGPU Vulkan) casi igual. **Decisión:
    resúmenes con Bonsai.** Queda la opción `resumen_modelo` (ruta a un GGUF → segundo llama-server en
    `llamacpp_puerto + 4`, `llm/llamacpp.servidor_resumen`, warmup en segundo plano, y si falla resume
    el de siempre), vacía por defecto.
  - `llm/prompts.PROMPT_RESUMEN_BUSQUEDA`: 4–6 frases, lo más importante primero y 2–3 hallazgos con un
    dato concreto, sin cerrar con pregunta. Respaldo: si aun así empieza con «No encontré…»,
    `tools/web_search.titulares` lee los dos primeros («Aunque los titulares principales dicen: …»).
  - `tools/paginas.py` (trafilatura): texto de las primeras `busqueda_paginas` (2) páginas, tope
    `busqueda_paginas_timeout_s` (1,5 s), `busqueda_paginas_chars` (1200). Cada página suma ~0,5 s al
    primer token. Las notas llevan ahora la URL (4-tupla).
  - **El prompt no basta con Bonsai 2B**: probado con el system prompt real, cerró 6/6 respuestas de
    charla con pregunta. Por eso `core/estilo.FiltroFrases` filtra lo que va al TTS (en
    `llm/stream_hablado.consumir_stream(filtro=...)` y en `core/recordatorios.con_sus_palabras`):
    nunca ofertas genéricas («¿hay algo que te gustaría…?», «¿qué necesitas…?»), máx. 1 pregunta por
    respuesta, 0 en resúmenes y recordatorios (`estricto=True`), y sin «Entiendo.» inicial ahí. Clave
    `filtro_preguntas`. Además `REGLAS_HABLADAS` (llm/contexto.py) pide 2–4 frases en charla y
    `PROMPT_DECIR_RECORDATORIO` prohíbe saludos/ánimos/preguntas. Cambiar el system prompt rehace la
    caché de llama-server la primera vez (~30 s, automático).
- **6. Router — HECHO en código; falta que la usuaria lance Kaggle.**
  - Atajos nuevos (ya no dependen del router): «paga el televisor» → `tv_apagar` (Nemotron se come la
    «a»); «al modo charla / activa / pon el modo charla» → `activar_charla`; «apaga / desactiva el modo
    charla|hablar» → `terminar_charla`; `_ANTES` de tools/charla.py acepta «podrías / puedes / será que
    puedes»; «recortatorios» entra en `quitar_recordatorios`.
  - `tools/apps.py`: `limpiar_pedido` quita «por favor / porfa» y «me / ma» del inicio («abrir por favor
    Google», «Ma Discord»); `SITIOS` (google, gmail, drive, chatgpt, gemini, github, wikipedia) se abren
    en el navegador; `ALIAS` («cloud code» → Claude).
  - `tools/culebrita.py`: `esconder_culebrita` / `mostrar_culebrita` («ocúltate», «desaparece», «aparece»,
    frase completa) → `VistaCulebrita.mostrar(visible)` → `{"visible": …}` → la ventana hace hide/show_all.
  - Datos: `router_bmo/generar_datos.py` sin `esconder_cara`/`mostrar_cara` (ahora las de la culebrita),
    con `quitar_recordatorios`, «paga la tele», modo charla y apps con «por favor». `datos_reales.py`
    vuelve a calcular los argumentos con el atajo de HOY (`args_de_atajo`) y limpia `app`; etiquetas
    nuevas en `router_bmo/privado/etiquetas.json`. Generado: 4030 sintéticos + 221 reales (x3), 39 tools.
  - **Para la usuaria:** `bash router_bmo/reentrenar.sh` (sube a su Kaggle, entrena ~25 min en T4,
    baja `models/llm/router-bmo-q8_0.gguf` y lo mide). Tests: `tests/test_correcciones_router.py`.
- **9. Encargos (fase A) — HECHO.** «Encárgate de ver cuánto disco me queda», «revisa qué gasta más
  memoria y me avisas» → `tools/encargar.py` responde «Dale, me encargo y te aviso» y lanza un hilo con
  `core/trabajador.trabajar` (bucle de tool calls, máx. `encargar_max_pasos`). Herramientas de SOLO
  lectura: `espacio_disco`, `memoria_ram`, `procesos_pesados`, `estado_red`, `archivos_grandes`,
  `recordatorios_pendientes`, `buscar_memoria`. Modelo `encargar_modelo` (Qwen3.5-4B GGUF) en su
  llama-server (`llamacpp_puerto + 5`, se apaga al terminar); con Ollama, el nombre del modelo. Al acabar
  `context.avisos.avisar(...)` → ding-dong + resultado (espera al fin del turno en curso). Un encargo a
  la vez. Probado con Qwen real: 14–20 s por encargo, respuestas correctas. «Mirar mensajes» espera al bot
  de Telegram. Tests: `tests/test_encargar.py`. Plantilla `encargar` añadida a `router_bmo/generar_datos.py`.
- **Ojo (visto al probar):** el disco `/` tiene **2,9 GB libres de 60 (93 %)**. las notas que se vayan agregando. El 4 (Oriel) espera la tanda
  de grabaciones de la usuaria.

Datos útiles para lo que sigue:
- Los logs de los errores están en `logs/` (11 y 12 de dic.). La lista de errores es la del inicio de esta sección.
- Punto 5: `trafilatura` aprobado (local, sin clave); Firecrawl solo opcional con clave en `config.local.json`.
  Qwen3.5-4B: comprobar si ya está en `ollama list`; si hay que bajarlo (> 300 MB) **preguntar**.
- Punto 6: el reentreno del router en Kaggle lo lanza la usuaria (cuenta suya); aquí se preparan los
  datos (`router_bmo/`) y las correcciones fijas en código.
- Punto 8: la usuaria no usará el modo charla con mucho ruido.

### Log del 12-dic 07:48 (modo charla) — hallazgos

Arreglado ya (pequeño): tartamudeo «qué, qué, qué» tirado como alucinación (regla de repetición de una
palabra, `core/alucinaciones._repite_seguido` ahora desde 2 palabras); «quitar el pendiente … de la
pantalla de mi hermano» abría la visión (`tools/vision.py`: «de la pantalla de X» ya no cuenta);
«quitar unos pendientes» entra en `quitar_recordatorios`; nombres parecidos al quitar («entrenar a Bimo»
→ «reentrenar a Vimo», `core/recordatorios._coinciden`); «y también el de…» parte nombres; región
DDG «wt-wt» → «es-es» (ddgs pedía `wt.wikipedia.org`); «pasado mañana» → «el lunes».

Propuesto, sin hacer (esperan el OK de la usuaria):
1. **Cola de la charla**: junta los pedazos oídos mientras habla en UN turno («Pero» / «Pero no.» /
   «Sismo de chaparral» fueron 3 turnos con respuestas sin sentido) y descarta muletillas sueltas.
2. **Sin whisper de respaldo en charla/cola**: 8 veces inventó «¿Cuáles son las que se han hecho?»
   (bien descartado) pero gastó 4–20 s de CPU cada vez, compitiendo con el LLM. whisper es large-v3-turbo.
3. **Listar recordatorios sin LLM** (o con validación): Bonsai respondió solo «Entendido.» y no dijo la
   lista (el camino en streaming no valida como `con_sus_palabras`).
4. **«¿Qué está ocupando mi RAM?» / «qué procesos…»**: tool directo `estado_pc` (respuesta inmediata con
   las funciones de `core/trabajador.py`); hoy va a search_web o al LLM, que inventa.
5. **Apps dentro de frases largas** («ábreme Spotify, pero yo poner una canción»): atajo de app con nombre
   conocido en cualquier parte de la frase; y en charla, que el LLM no diga «abro Spotify» sin hacerlo.
6. **Búsqueda con contexto en charla**: «si hubo heridos» buscó choques de carro; pegar el tema de la
   búsqueda anterior si la consulta es corta/anafórica.
7. **Router viejo** sigue diciendo `esconder_cara` → reentrenar (punto 6).
8. Cosmético: el log dice «granite4.1:3b» pero responde Bonsai (llama.cpp); `[LAT] tts_primer_audio` negativo.

Modelo solo para charla: `benchmarks/benchmark_charla.py` (velocidad, RAM, versión ciega para calificar).
Candidatos verificados: Tiny Aya Global Q4_K_M 2,14 GB (CC-BY-NC, arquitectura cohere2: soportada);
Trinity Nano Preview (6B MoE, 1B activo; Q3_K_M 2,91 GB, Q4_K_M 3,79 GB; arquitectura afmoe: soportada).

### 2026-12-12 (tarde): whisper y visión fuera

Pedido de la usuaria: whisper y el modelo de visión ya no se usan. Quitados: `audio/stt_whisper.py`,
el respaldo y las confirmaciones con whisper (`audio/transcripcion.py` solo Nemotron/Parakeet; sin
motor, `SinSTT` detiene el agente), `tools/vision.py` (capture_image, ver_pantalla), `core/camara.py`,
`core/pantalla.py`, `_responder_con_vision` y el `img_path` de `agent.py`, claves `vision_model`,
`camera_rotation`, `stt_model`, `stt_initial_prompt`, `stt_respaldo_pico_min`; whisper.cpp de
`instalar.sh`, `scripts/descargar_modelos.sh` y `start_agent.sh`; `benchmark_whisper.py`,
`tts_inteligibilidad.py`, `exploratorio/wake_transcribir.py`. `entrenar_wakeword.py` etiqueta con
Nemotron. Borrados del disco: `whisper.cpp/` (4,1 GB) y `ollama rm gemma4:e2b`.

### 2026-12-12: modelo solo para la charla — HECHO

`benchmarks/benchmark_charla.py` (12 frases): Tiny Aya Global Q4_K_M primer token 0,53 s, 14 tok/s, ~2,4 GB,
la mejor charla en español; Trinity Nano Q3_K_M incoherente (descartado, se puede borrar
`models/llm/Trinity-Nano-Preview-Q3_K_M.gguf`); Bonsai 2B el más rápido pero genérico. Conectado:
`charla_modelo` en config.json → `llm/llamacpp.servidor_charla` (puerto +6) → `agent._conversar` en el
camino «sin tool» del router y tras la guarda de evidencia; si falla, Bonsai. Pendiente: que Nala
califique `benchmarks/results/charla_ciega.md` y probarlo en vivo. El primer turno sin warmup tardó 7 s
(procesa el system prompt); el agente lo calienta en segundo plano al arrancar.

### 2026-12-12 (mediodía): log 10:07 — hecho y pendiente

Hecho: Trinity borrado; `tools/cerrar.py` (`cerrar_app`, «cierra/sierra X y Y» → `hyprctl closewindow`, o
Ctrl+W si es la pestaña visible del navegador; sin probar cerrando de verdad); `tools/estado_pc.py`
(RAM/disco/CPU directo, sin LLM; antes iba a search_web); audio entrecortado: PortAudio creaba un
cliente JACK siempre activo que dejaba PipeWire en quantum 256 con miles de xruns →
`PIPEWIRE_NOJACK=1` (audio/__init__.py, start_agent.sh, scripts de grabación; probado mic y salida);
Tiny Aya con prompt propio `llm/prompts.PROMPT_CHARLA` (sin lista de tools, sin listas).
Pendiente: Tiny Aya aún sugiere cosas raras ante texto mal oído («¿Te refieres a "entropía"?»);
probar en vivo que ya no se corta Spotify (`pw-top -b -n 2`: el quantum ya no debe quedar en 256);
reiniciar grabar_wakeword (corre sin el arreglo de JACK); cerrar una ventana de verdad con «cierra X».

### 2026-12-12 (tarde): tests de cerrar/estado_pc y órdenes que caen en la charla — HECHO

- `tests/test_cerrar_estado_pc.py` (20 tests, hyprctl y procesos fingidos). Encontró un bug: «cierra
  spotify» también cerraba una terminal con «nvim spotify.py» en el título. Ahora `cerrar.elegir` usa el
  título solo si ninguna ventana es de esa app por clase (ni hay pestaña de navegador).
- `core/turnos.parece_orden` + `MSG_ORDEN_NO_ENTENDIDA`: si la frase va a la charla (router «sin tool» o
  guarda de evidencia) y empieza con un verbo de orden («abre / pon / apaga / cierra…», o un infinitivo
  tras «podrías / puedes»), `BotGUI._conversar` dice «No entendí bien qué quieres que haga…» sin llamar
  al LLM. Fuera de la lista a propósito: «dime», «cuéntame», «busca», «mira», «para».
- «abre spotify y pon algo» ya lo atrapa el atajo `abrir_spotify`; «pon música» / «pon algo en spotify»
  no tienen atajo y ahora reciben el «no entendí» (antes Tiny Aya decía que lo hacía).
- 574 tests en verde. Sin commit.

### 2026-12-12 (tarde): «Oriel» reentrenado con 340 clips — HECHO

300 clips nuevos (50 cm, 1,5 m, 3 m, lejos, bajito de lado) + los 40 de antes. `models/wakeword_oriel.npz`
(mlp, umbral 0.9, 3 fragmentos; el anterior en `models/wakeword_oriel.antes-2026-12-12.npz`). Validación
cruzada en `benchmarks/results/wakeword_oriel.md`: 95–100 % a 50 cm–3 m y lejos, 82 % bajito de lado,
78 % en los 40 clips viejos; 1 falsa por hora en ambiente; 9 de 340 «bmo» lo disparan. Falta probarlo en vivo.
Posible siguiente paso: reentrenar la cabeza de «bmo» (ahora tiene 300 «oriel» más como negativos).
