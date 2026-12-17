# Handoff — sesión del 17 dic 2026

Objetivo vigente del usuario: «terminar todas las tareas que no necesitan de mí» de `ORION-2.0-GUIA-DE-IMPLEMENTACION.md` (estado en `docs/orion/TAREAS.md`, `PROGRESO.md`, `LO-QUE-TE-TOCA.md`).

## Reglas permanentes (literales)
- Usar code-review-graph MCP cuando se pueda; **no usar skills de superpowers**.
- **Un commit por tarea**, con `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Añadir siempre archivos explícitos (nunca `git add -A`).
- **Nunca commitear:** `router_bmo/`, `tests/datos/`, config de otras IA (`.claude`, `.mcp.json`, `AGENTS.md`, `.codebuddy`, `.cursorrules`, `.gemini`, `.github`, `.kiro`, `.qoder`, `.vscode`, `.windsurfrules`, `CODEBUDDY.md`, `GEMINI.md`, `QODER.md`, `opencode.jsonc`), audio/CSV de `benchmarks/corpus/**`, `benchmarks/wakeword/`, `config*.json` sin necesidad.
- Por tarea: tests primero, tests dirigidos, suite completa (`./venv/bin/python -m pytest tests -q`, última: 1256 passed), luego TAREAS.md y PROGRESO.md. Marcar hecha solo con aceptación verificada.
- Cambiar audio del sistema (PipeWire) requiere OK explícito. DeepSeek (J08, J10–J13) solo si lo pide. No restaurar archivos borrados ni limpiar el árbol; parar solo procesos propios.
- Trampas: no llamar `python -m benchmarks.X --help` sin leer sus args (arranca corridas); en cadenas con `| tail` mirar «failed»; cada tool nuevo necesita caso en `benchmarks/corpus/herramientas_ejecucion.json` y subir contadores en `tests/test_corpus_herramientas.py` y `tests/test_evaluar_herramientas.py`.
- Privacidad: nada personal a servicios externos; benchmarks solo con frases genéricas; el corpus de voz solo local.

## Helpers (scratchpad, pueden haberse borrado)
`/tmp/claude-1000/s/814726325772/scratchpad/cerrar.py ID "Título" "Resultado corto" "Texto PROGRESO"` (desde la raíz del repo): marca `completada` en TAREAS.md y añade sección a PROGRESO.md. Si no existe, editar a mano ambos archivos (TAREAS tiene solo estados `completada`/`hecha`/`pendiente`).

## Estado al cortar
Último commit: `50196b1` (E26). **E27 sin cerrar**: existen sin commitear `benchmarks/competencia_recursos.py`, `benchmarks/results/e27_competencia.md/.json` y `tests/test_competencia_recursos.py` (resultado ya medido: sola→junto STT 0,62→1,29 s, TTS 0,53→2,57, charla 1,8→10,7, trabajador 9,5→74,7 s; pico RAM 2,23 GB; pérdidas STT 6/31, TTS 18/20, charla 5/5, trabajador 1/1). Falta: correr la suite, cerrar E27 en TAREAS/PROGRESO y commitear esos 4 archivos + `docs/orion`.

## Siguiente
1. Cerrar E27 (arriba). 2. **E28** (depende de E08 y E27: selección automática de configuración por función; revisar si E08 está completada). 3. Después, lo que quede sin depender del usuario.
Bloqueado por el usuario: A12 y B01–B14/I01–I15; C07 (hallazgo: Nemotron en sherpa no admite `modified_beam_search`, ver PROGRESO), C08–C12, C14–C17 (corpus/modelos); J04/J05 (sin modelo de embeddings aprobado); J08, J10–J13 (DeepSeek, solo si lo pide).

## Para informar al usuario
- Calificaciones a ciegas pendientes: `benchmarks/results/e09|e11|e16/charla_ciega.md` (clave en `charla_clave.json`).
- `jellyfin_url`, `servicios_casa`, `monitores_activos` van en `config.local.json`.
- Sin cablear al agente: F02/F05/F07/J06/J07/J09/J15/J18/J19. Sin verificar en vivo: D12/D13/D23/J03/C13/J17 (navegador/celular).
- Omitidas con justificación (sin descargar/instalar): E12–E15, E17, E21 (SYCL), E22 (OpenVINO), E23 (otras cuantizaciones).
- Hallazgo: fijar llama.cpp a los 8 núcleos de eficiencia rinde igual que usar todos y es robusto a la carga (E19).
