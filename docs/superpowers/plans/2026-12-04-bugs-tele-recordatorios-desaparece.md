> **NO EJECUTAR ESTE PLAN DIRECTAMENTE.** El estado real y las tareas pendientes están en `docs/superpowers/PENDIENTES.md` (2026-12-06). Este archivo es solo contexto.

# Bugs del 2026-12-04 (tele, recordatorios, «desaparece» y otros de los logs): plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Corregir los bugs que reportó el usuario (salvo el wake word, que lo hace él) y los que salieron al revisar los logs del 3 y 4 de diciembre.

**Architecture:** Cambios pequeños y aislados en `tools/` y `core/`, cada uno con su test en `tests/`. La única pieza nueva es la síntesis del texto de un recordatorio con el LLM, en un hilo aparte, después de guardarlo.

**Tech Stack:** Python 3.14, pytest, requests, Ollama (`llm.client.ollama_chat_safe`).

**Spec:** la lista de bugs del usuario más el diagnóstico de abajo (no hay documento de diseño aparte).

## Diagnóstico (lo que el implementador necesita saber)

1. **Wake word con ruido ambiente:** lo hace el usuario. No tocar `audio/fast_wakeword.py`, `audio/wakeword_head.py` ni `models/wakeword_cabeza.npz`.
2. **«No logré abrir YouTube en la tele» cuando sí se abre:** `tools/mis_tools/control_tv._esperar_corriendo` exige que DIAL diga `running` dos veces seguidas. Probado contra la tele real el 2026-12-04: con YouTube abierto, DIAL (`http://IP:8080/ws/apps/YouTube`) dice `<state>stopped</state>`, mientras la API REST de Tizen (`http://IP:8001/api/v2/applications/111299001912`) devuelve `{"running":true,"visible":...}`. Netflix (`3201907018807`) sí aparece bien en las dos. Para esta TV la fuente buena es `visible` de la API REST.
3. **Recordatorios difíciles de entender:** los «por favor» guardados vienen de antes del commit `7ba1e1e` (hoy `_RELLENO` ya los quita). Quedan fallos en el código actual:
   - «Agrega un recordatorio para el sábado a la una que tengo mi torneo…» → `texto` = «un recordatorio para que tengo mi torneo…» (`_PEDIDO` no conoce «agrega un recordatorio para»).
   - «…que tengo que ir a alistarme…» → se dice «tienes que ir a alistar**me**» (`a_segunda_persona` no cambia los enclíticos).
   - El usuario pide además que el texto se **sintetice** (en segundo plano) en una nota corta y clara, y que se limpien los recordatorios que ya están guardados.
4. **«BMO, desaparece» responde «Me escondo…»:** el usuario no quiere ninguna respuesta. Hoy no existe ningún resultado de tool que haga que BMO se calle.
5. **Otros, sacados de los logs:**
   - Nemotron transcribe «abre» como «Abro» («Abro YouTube», «Abro YouTube en el televisor»). Ningún atajo coincide y la petición se va al LLM: 3–4 s más, y una vez terminó en el tool equivocado.
   - En modo charla, «Dejemos de hablar» no sale de la charla (solo «chao BMO»): BMO respondió «Ok, podemos tomar un descanso» y siguió escuchando sin wake word.
   - Temporizador: «Listo, timer para diez minutos de 10 minutos en marcha.» El LLM pasó la duración también como `label`.

## Global Constraints

- Código, comentarios, mensajes y commits en español.
- Sin red ni Ollama en los tests: inyectar las funciones (`llamar`, `_app_visible`…) o usar `monkeypatch`.
- Suite completa antes de cada commit: `./venv/bin/python -m pytest tests -q` (hoy: 339 passed).
- Toda clave nueva que se lea de la config va en `DEFAULT_CONFIG` de `core/config.py` (lo exige `tests/test_config.py`). `config.json` es público: nada personal ahí.
- No commitear `recordatorios.json`, `config.local.json` ni nada de `logs/`.
- Terminar cada commit con la línea `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.

## Review Focus

- La tele está apagada o no responde a `:8001` → `_app_visible` devuelve `None`, se usa DIAL como antes y nunca hay una excepción (el test va en la Tarea 1).
- YouTube ya estaba abierto en segundo plano (`running: true, visible: false`) → eso **no** cuenta como abierto: hay que esperar `visible: true` (test en la Tarea 1).
- El LLM devuelve algo raro al sintetizar (vacío, varias líneas, más largo que el original, o una respuesta de chat como «¡Claro! Aquí tienes…») → se conserva el texto original (tests en la Tarea 4).
- Ollama caído o lento mientras se sintetiza → el hilo atrapa la excepción, imprime `[RECORDATORIOS]` y el recordatorio queda con el texto de las regex (test en la Tarea 4).
- «abro» en mitad de la frase («cuando abro spotify recuérdame…») no se cambia: la corrección solo actúa al principio (test en la Tarea 6).

---

### Task 1: La tele confirma la app abierta con la API REST (`visible`)

**Files:**
- Modify: `tools/mis_tools/control_tv.py` (`APPS` ~línea 65, `_esperar_corriendo` ~línea 193, `_abrir_app`, mensaje de fallo de `tv_abrir_app`)
- Test: `tests/test_control_tv.py`

**Interfaces:**
- Produces: `_app_visible(tizen_id: str) -> bool | None`, que hace un GET a `http://{_ip()}:8001/api/v2/applications/{tizen_id}` con `timeout=2` y devuelve el booleano `visible` del JSON. Si hay error de red, respuesta no-200, JSON inválido o falta `visible`, devuelve `None`.
- Produces: `_esperar_corriendo(nombre: str, segundos: float, tizen_id: str | None = None) -> bool`. En cada lectura cuenta como «abierta» si `_app_visible(tizen_id)` es `True`. Solo si esa lectura es `None` (o no hay `tizen_id`), usa `_estado_dial(nombre) == "running"`. Siguen haciendo falta 2 lecturas seguidas.
- `APPS` gana la clave `"tizen_id"`: netflix `"3201907018807"`, youtube `"111299001912"`, jellyfin `"AprZAARz4r.Jellyfin"` (el mismo `ws_id`).

- [ ] **Step 1: escribir los tests que fallan** en `tests/test_control_tv.py`:

```python
def test_visible_por_rest_cuenta_aunque_dial_diga_stopped(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: True)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "stopped")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("YouTube", 5, tizen_id="111299001912") is True

def test_en_segundo_plano_no_cuenta(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: False)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "running")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("YouTube", 0.05, tizen_id="111299001912") is False

def test_sin_rest_usa_dial(monkeypatch):
    monkeypatch.setattr(tv, "_app_visible", lambda i: None)
    monkeypatch.setattr(tv, "_estado_dial", lambda n: "running")
    monkeypatch.setattr(tv.time, "sleep", lambda s: None)
    assert tv._esperar_corriendo("Netflix", 5, tizen_id="3201907018807") is True

def test_app_visible_sin_red_da_none(monkeypatch):
    import requests
    def falla(*a, **k):
        raise requests.ConnectionError()
    monkeypatch.setattr(tv, "_ip", lambda: "10.0.0.2")
    monkeypatch.setattr(tv.requests, "get", falla)
    assert tv._app_visible("111299001912") is None
```

- [ ] **Step 2:** `./venv/bin/python -m pytest tests/test_control_tv.py -q` → FAIL (`_app_visible` no existe).
- [ ] **Step 3: implementar** `_app_visible` y el nuevo `_esperar_corriendo`, y pasar `app.get("tizen_id")` en las dos llamadas de `_abrir_app`. Cambiar el mensaje de fallo de `tv_abrir_app` a `f"Mandé a abrir {nombre}, pero la tele no me confirmó que se abrió."`: es honesto si la API tampoco responde.
- [ ] **Step 4:** el mismo comando → PASS, y después la suite completa → PASS.
- [ ] **Step 5: verificar en la tele real.** Pedirle al usuario que la tenga prendida y correr `./venv/bin/python check_tools.py --run "abre youtube en la tele"`. Esperado: «Listo, abrí YouTube en la tele.» y YouTube en pantalla. Repetir con «abre netflix en la tele».
- [ ] **Step 6:** `git commit -am "fix(tv): confirmar la app abierta con la API REST de Tizen (DIAL dice stopped en YouTube)"`

### Task 2: «BMO, desaparece» no responde (código `SILENCIO`)

**Files:**
- Modify: `tools/resultados.py` (`interpretar`), `tools/decorator.py` (`_PASSTHROUGH_EXACT`, línea 33), `tools/ventana_bmo.py` (`esconder_cara`)
- Test: `tests/test_resultados.py`, `tests/test_cara.py` (o el archivo donde ya se prueban los tools de `ventana_bmo`; buscar con `grep -rn esconder_cara tests`)

**Interfaces:**
- Produces: la constante `SILENCIO = "SILENCIO"` en `tools/resultados.py`. `interpretar("SILENCIO")` devuelve `Resultado("nada", None)`. `agent._handle_tool_result` ya no hace nada con el tipo `"nada"` (no hay rama para él) y el turno se cierra normal.
- `esconder_cara(context)` devuelve `"SILENCIO"` (sigue poniendo `context.cara_escondida = True`).

- [ ] **Step 1: tests que fallan:**

```python
# tests/test_resultados.py
def test_silencio_no_dice_nada():
    assert interpretar("SILENCIO") == ("nada", None)

# junto a los tests de ventana_bmo
def test_desaparece_no_responde():
    from tools.decorator import _wrap_result
    assert _wrap_result("SILENCIO") == "SILENCIO"
    ctx = types.SimpleNamespace(cara_escondida=False)
    assert tools.execute_tool("esconder_cara", {}, ctx) == "SILENCIO"   # usar la misma forma de llamar que los tests vecinos
    assert ctx.cara_escondida is True
```

- [ ] **Step 2:** correr esos tests → FAIL.
- [ ] **Step 3: implementar.** Añadir `"SILENCIO"` a `_PASSTHROUGH_EXACT`, la rama en `interpretar` y el retorno en `esconder_cara`. En `tools/resultados.py`, la línea del comentario `# tipo:` ya incluye «nada»: añadir en el docstring que `SILENCIO` es la forma de que un tool no diga nada.
- [ ] **Step 4:** tests y suite → PASS. Luego `./venv/bin/python check_tools.py --run "bmo desaparece"`: no debe imprimir nada para decir.
- [ ] **Step 5:** en el bloque «Protocolo de resultados» de `CLAUDE.md`, añadir `SILENCIO` (el tool actúa y BMO no dice nada) después de `SAY::texto`.
- [ ] **Step 6:** `git commit -am "fix(cara): «BMO, desaparece» se esconde sin responder (resultado SILENCIO)"`

### Task 3: Texto de recordatorios con las regex: «agrega un recordatorio para…» y enclíticos

**Files:**
- Modify: `core/recordatorios.py` (`_PEDIDO` ~línea 82, `a_segunda_persona` ~línea 229)
- Test: `tests/test_recordatorios.py`

**Interfaces:**
- Sin funciones nuevas. `interpretar` y `a_segunda_persona` mantienen sus firmas.

- [ ] **Step 1: tests que fallan:**

```python
AHORA = dt.datetime(2026, 12, 4, 17, 58)   # viernes; reutilizar la constante si el archivo ya tiene una

@pytest.mark.parametrize("dicho, que", [
    ("Agrega un recordatorio para el sábado a la una que tengo mi torneo de ajedrez en la sede de San Fernando",
     "tengo mi torneo de ajedrez en la sede de San Fernando"),
    ("Ponme un recordatorio para mañana a las 3 de llamar a mi mamá", "llamar a mi mamá"),
])
def test_pedido_con_recordatorio_para(dicho, que):
    assert interpretar(dicho, AHORA).texto == que

@pytest.mark.parametrize("texto, esperado", [
    ("tengo que ir a alistarme para ir a la iglesia", "tienes que ir a alistarte para ir a la iglesia"),
    ("sigue llamándome", "sigue llamándote"),
    ("firme el contrato", "firme el contrato"),
    ("mi hermano duerme", "tu hermano duerme"),
])
def test_segunda_persona_enclíticos(texto, esperado):
    assert a_segunda_persona(texto) == esperado
```

- [ ] **Step 2:** `./venv/bin/python -m pytest tests/test_recordatorios.py -q` → FAIL.
- [ ] **Step 3: implementar.**
  - En `_PEDIDO`, poner antes de `agrega(?:me)?` y de `pon(?:me)?\s+un\s+recordatorio` la alternativa `(?:agrega(?:me)?|pon(?:me)?|crea(?:me)?)\s+un\s+recordatorio(?:\s+para)?`. Va primero para que gane la más larga.
  - En `a_segunda_persona`, una palabra que no esté en `_A_SEGUNDA`, mida más de 5 letras, termine (plegada) en `arme|erme|irme|andome|iendome` y no esté en `{"firme", "afirme", "duerme", "enferme"}` cambia su `me` final por `te`, respetando la tilde original («llamándome» → «llamándote»).
- [ ] **Step 4:** test y suite → PASS.
- [ ] **Step 5:** `git commit -am "fix(recordatorios): «agrega un recordatorio para…» y enclíticos (alistarme → alistarte)"`

### Task 4: Síntesis del recordatorio con el LLM, en segundo plano

**Files:**
- Modify: `core/recordatorios.py` (nueva `sintetizar_texto`), `llm/prompts.py` (nuevo `PROMPT_RECORDATORIO`), `tools/recordatorios.py` (`handle_crear` + nueva `_sintetizar_en_fondo`), `core/config.py` (clave nueva)
- Test: `tests/test_recordatorios.py`

**Interfaces:**
- Produces: `sintetizar_texto(texto: str, llamar: Callable[[str], str]) -> str | None` en `core/recordatorios.py`. Arma el prompt con `PROMPT_RECORDATORIO.format(texto=texto)`, llama a `llamar(prompt)`, limpia la respuesta (`strip`, comillas y punto final) y devuelve `None` si la respuesta queda vacía, tiene salto de línea, mide más de `max(len(texto), 30)` caracteres, no comparte con `texto` ninguna palabra plegada de 4 letras o más, o empieza (plegada) por `claro`, `aqui`, `recordatorio:` o `nota:`.
- Produces: `PROMPT_RECORDATORIO` en `llm/prompts.py`, con un hueco `{texto}`. Contenido (copia exacta):

```
Reescribe este recordatorio como una nota corta y clara, en primera persona, como la escribiría yo en mi agenda.
Quita «por favor», «recuérdame», «también», muletillas y repeticiones. No pongas fecha ni hora. No inventes nada.
Responde solo con la nota, sin comillas.

Recordatorio: también, por favor, que debo buscar los modelos de la pantalla del celular de mi hermano en Aliexpress
Nota: buscar en Aliexpress los modelos de pantalla para el celular de mi hermano

Recordatorio: avanzar en el proyecto de vida universitaria, por favor
Nota: avanzar en el proyecto de vida universitaria

Recordatorio: {texto}
Nota:
```

- Produces: `_sintetizar_en_fondo(ident: str, texto: str, almacen, llamar, en_hilo: bool = True) -> None` en `tools/recordatorios.py`. Corre `sintetizar_texto` (en un `threading.Thread(daemon=True, name="sintetizar-recordatorio")` si `en_hilo`). Si da un texto distinto del original, hace `almacen.marcar(ident, texto=nuevo, original=texto)`. Cualquier excepción se atrapa y se imprime como `[RECORDATORIOS] No pude sintetizar: {e}`.
- `handle_crear` llama a `_sintetizar_en_fondo(guardado.id, guardado.texto, almacen, _llamar_llm(context))` justo después de `agregar`, solo si `context` tiene `config` y `config["recordatorios_sintetizar"]` es verdadero. La respuesta hablada no cambia: se dice al instante con el texto de las regex.
- `_llamar_llm(context) -> Callable[[str], str]`: devuelve `lambda p: ollama_chat_safe(model=cfg["text_model"], messages=[{"role": "user", "content": p}], stream=False, options={**OLLAMA_OPTIONS_ROUTE, "temperature": 0.1, "num_predict": 60})["message"]["content"]`. Hace el import de `llm.client` y `llm.opciones` dentro de la función, para que importar el tool no cargue `ollama`.
- `DEFAULT_CONFIG["recordatorios_sintetizar"] = True`.

- [ ] **Step 1: tests que fallan:**

```python
def test_sintetiza():
    r = sintetizar_texto("avanzar en el proyecto de vida universitaria, por favor",
                         lambda p: "avanzar en el proyecto de vida universitaria.")
    assert r == "avanzar en el proyecto de vida universitaria"

@pytest.mark.parametrize("respuesta", ["", "uno\ndos", "¡Claro! Aquí tienes la nota", "x" * 200,
                                       "comprar pan"])
def test_sintesis_rara_se_descarta(respuesta):
    assert sintetizar_texto("llamar a mi mamá por favor", lambda p: respuesta) is None

def test_fondo_actualiza_y_guarda_original(tmp_path):
    alm = Almacen(str(tmp_path / "r.json"))
    g = alm.agregar(interpretar("recuérdame avanzar en el proyecto de vida, por favor también", AHORA), AHORA)
    _sintetizar_en_fondo(g.id, g.texto, alm, lambda p: "avanzar en el proyecto de vida", en_hilo=False)
    r = alm.activos()[0]
    assert r.texto == "avanzar en el proyecto de vida" and r.original == g.texto

def test_fondo_con_ollama_caido_no_revienta(tmp_path, capsys):
    alm = Almacen(str(tmp_path / "r.json"))
    g = alm.agregar(interpretar("recuérdame pagar el internet", AHORA), AHORA)
    def caido(p):
        raise ConnectionError("sin ollama")
    _sintetizar_en_fondo(g.id, g.texto, alm, caido, en_hilo=False)
    assert alm.activos()[0].texto == g.texto
    assert "No pude sintetizar" in capsys.readouterr().out
```

- [ ] **Step 2:** `./venv/bin/python -m pytest tests/test_recordatorios.py -q` → FAIL.
- [ ] **Step 3: implementar** las tres piezas, la clave de config y la llamada en `handle_crear`. Los tests de `handle_crear` que ya existen pasan un `context` sin `config`, así que no deben lanzar ningún hilo. Comprobarlo.
- [ ] **Step 4:** test y suite → PASS (incluido `tests/test_config.py`).
- [ ] **Step 5: verificar con Ollama** (el agente apagado, Ollama prendido):
  `./venv/bin/python -c "from core.recordatorios import sintetizar_texto; from tools.recordatorios import _llamar_llm; import types; from core.config import load_config; ctx=types.SimpleNamespace(config=load_config()); print(sintetizar_texto('también, por favor, que debo buscar los modelos de la pantalla del celular de mi hermano en Aliexpress', _llamar_llm(ctx)))"`
  Esperado: una nota corta sin «por favor». Si sale `None`, imprimir la respuesta cruda y ajustar solo las reglas de descarte, no el prompt. Si `load_config` se llama distinto en `core/config.py`, usar el nombre real.
- [ ] **Step 6:** `git commit -am "feat(recordatorios): sintetizar el texto con el LLM en segundo plano"`

### Task 5: Limpiar los recordatorios ya guardados

**Files:**
- Create: `scripts/limpiar_recordatorios.py`
- Test: `tests/test_recordatorios.py`

**Interfaces:**
- Consumes: `interpretar`, `sintetizar_texto`, `Almacen` (de `core/recordatorios.py`) y `_llamar_llm` (Tarea 4).
- Produces: `limpiar(almacen, llamar, ahora) -> list[tuple[str, str, str | None]]`, con una tupla `(id, antes, despues)` por recordatorio activo. `despues` es `None` cuando se tacha. Para cada activo: `base = interpretar(r.texto, ahora).texto` (quita «por favor», «recuérdame que», horas sueltas). Si `base` queda vacío, se tacha (`marcar(id, hecho=True)`). Si no, `despues = sintetizar_texto(base, llamar) or base`, y si cambió, `marcar(id, texto=despues, original=r.texto)`. **No toca** `cuando`, `app`, `al_volver` ni `al_hablar`.
- CLI: `./venv/bin/python scripts/limpiar_recordatorios.py [--aplicar]`. Sin `--aplicar` trabaja sobre una copia temporal y solo imprime `antes → después` (o `antes → (se tacha)`). Con `--aplicar`, primero copia `recordatorios.json` a `recordatorios.json.bak` y luego aplica. Lee la ruta de `recordatorios_archivo` de la config.

- [ ] **Step 1: test que falla:**

```python
def test_limpiar(tmp_path):
    alm = Almacen(str(tmp_path / "r.json"))
    alm._datos["recordatorios"] += [
        {"id": "a", "texto": "Por favor, recuérdame que de dos a cuatro de la tarde", "cuando": "2026-12-11T09:00",
         "app": None, "al_volver": False, "al_hablar": False, "avisado": False, "hecho": False},
        {"id": "b", "texto": "avanzar en el proyecto de vida universitaria, por favor", "cuando": None,
         "app": None, "al_volver": False, "al_hablar": False, "avisado": False, "hecho": False},
    ]
    cambios = limpiar(alm, lambda p: "avanzar en el proyecto de vida universitaria", AHORA)
    assert ("a", "Por favor, recuérdame que de dos a cuatro de la tarde", None) in cambios
    activos = {r.id: r for r in alm.activos()}
    assert "a" not in activos
    assert activos["b"].texto == "avanzar en el proyecto de vida universitaria"
```

(Si `Almacen` no expone `_datos` así, crear los dos registros con `agregar` y luego `marcar(id, texto=...)`.)

- [ ] **Step 2:** correr → FAIL. **Step 3:** implementar `limpiar` y la CLI en `scripts/limpiar_recordatorios.py` (para importarlo desde el test: `sys.path` o `importlib`, igual que otros tests de `scripts/`). **Step 4:** correr → PASS y suite → PASS.
- [ ] **Step 5: correr en seco** `./venv/bin/python scripts/limpiar_recordatorios.py` y **mostrarle la salida al usuario**. Solo con su visto bueno: `--aplicar`. Esperado hoy: se tacha «Por favor, recuérdame que de dos a cuatro de la tarde» y se limpian los dos de «por favor». «tengo una reunión» y el torneo de ajedrez quedan iguales o con cambios mínimos.
- [ ] **Step 6:** `git add scripts/limpiar_recordatorios.py tests/test_recordatorios.py && git commit -m "feat(recordatorios): script para limpiar los recordatorios guardados"` (`recordatorios.json` y el `.bak` no se commitean: comprobar que `.bak` quede ignorado, y si no, añadir `recordatorios.json.bak` a `.gitignore`).

### Task 6: Arreglos menores de los logs (abro→abre, salir de la charla, etiqueta del timer)

**Files:**
- Modify: `tools/registry.py` (`match_shortcut`, línea 178), `tools/charla.py` (patrones de `terminar_charla`, línea 28), `tools/system_tools.py` (`handle_set_timer`, línea 277)
- Test: `tests/test_registry_evidencia.py` (o el test del registro que ya pruebe `match_shortcut`), `tests/test_charla.py`, `tests/test_system_tools.py`

**Interfaces:**
- Produces: `_corregir_stt(text: str) -> str` en `tools/registry.py`. Cambia «abro» por «abre» **solo** como primera palabra (`^(\W*)abro\b`, sin distinguir mayúsculas, respetando la mayúscula inicial). Tiene la misma longitud, así que las posiciones que usa `_fold` siguen valiendo. `match_shortcut` la aplica a `text` antes de todo.
- Produces: `_etiqueta_util(label: str | None) -> str | None` en `tools/system_tools.py`. Devuelve `None` si, tras plegar y quitar dígitos, números en palabras (`core.recordatorios._numero`), unidades (`segundos?|minutos?|horas?|min`) y conectores (`de|y|un|una|media|para`), no queda ninguna palabra. Si queda alguna, devuelve `label` sin cambios. `handle_set_timer` la usa en lugar de `(label or "").strip() or None`.

- [ ] **Step 1: tests que fallan:**

```python
# registro
def test_abro_es_abre():
    assert tools.match_shortcut("Abro YouTube en el televisor", CONFIG) == ("tv_abrir_app", {"app": "YouTube"})
    assert tools.match_shortcut("abro youtube", CONFIG)[0] == "open_youtube"

def test_abro_en_medio_no_se_toca():
    assert tools.registry._corregir_stt("cuando abro spotify recuérdame algo") == "cuando abro spotify recuérdame algo"

# tests/test_charla.py: añadir a la tabla de test_atajos
("Dejemos de hablar", "terminar_charla"), ("BMO, deja de hablar", "terminar_charla"),

# tests/test_system_tools.py
@pytest.mark.parametrize("label, esperado", [("diez minutos", None), ("10 minutos", None),
                                             ("media hora", None), ("la pasta", "la pasta")])
def test_etiqueta_util(label, esperado):
    assert _etiqueta_util(label) == esperado
```

(Usar el mismo `CONFIG` que ya usan los tests vecinos de `match_shortcut`. Para `test_abro_es_abre`, la config debe tener los tools genéricos activos.)

- [ ] **Step 2:** correr esos tests → FAIL.
- [ ] **Step 3: implementar.** En `tools/charla.py`, añadir a `terminar_charla` los patrones `r"(?:dejemos|deja)\s+de\s+hablar"` y `r"no\s+hablemos\s+m[aá]s"`.
- [ ] **Step 4:** tests y suite → PASS. Luego `./venv/bin/python check_tools.py "abro youtube en la tele" "dejemos de hablar"`. Esperado: `tv_abrir_app` y `terminar_charla`.
- [ ] **Step 5:** `git commit -am "fix: «abro» como «abre» en los atajos, «dejemos de hablar» sale de la charla, timer sin etiqueta repetida"`

### Task 7: Prueba real y cierre

- [ ] **Step 1:** el usuario corre `./start_agent.sh` y prueba:
  - «abre youtube en la tele» (con la tele prendida),
  - «BMO, desaparece» (no debe decir nada),
  - «agrega un recordatorio para mañana a las 9 que tengo que alistarme por favor»,
  - a los ~10 s, «¿qué tengo mañana?» (debe decir la nota sintetizada).
- [ ] **Step 2:** revisar el log nuevo de `logs/`: que no haya `Traceback` y que esté la línea del recordatorio sintetizado (si no hay ninguna, añadir un `print("[RECORDATORIOS] Sintetizado: …")` en `_sintetizar_en_fondo` y commitearlo).
- [ ] **Step 3:** actualizar `docs/superpowers/ESTADO-2026-12-02.md` con una sección corta «2026-12-04: bugs» que diga qué quedó arreglado, y commitear.
