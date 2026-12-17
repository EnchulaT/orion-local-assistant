# Lo que requiere tu intervención (Orión 2.0)

Estado a 2026-12-16. Lo que no está aquí lo puede hacer el agente solo. Las tareas con ✋ están bloqueadas ahora.

## 1. Decisiones (rápidas, desbloquean trabajo)
- **D18** — Repetición mensual: ¿qué pasa con «el 31 de cada mes» en meses sin 31? (a) último día del mes, (b) saltar ese mes.
- **Descargas >300 MB (E09–E17)**: autorizar por tanda (la guía lo exige). Modelos: LFM3-1.7B Q4_K_M, Cohere Transcribe Nano, LFM3-1.7B QAD Q4_0, Nemotron Bolt E2B, Olala mini 7A1B, Salamandra 7B FC, Aion 2.3B, Qwen3.5-2B Conversational, ZONOS3-Mini. Antes el agente comprueba espacio, licencia, formato y hash.
- **Commits**: ninguno hecho; todo sigue sin commitear. Dime cuándo y cómo agrupar.
- **J08–J12 (DeepSeek)**: una prueba real exige tu petición explícita; hasta entonces transporte simulado.

## 2. Sesión de audio física (desbloquea A10–A12 y toda la cadena B)
- ✋ **A09** — Medir rechazo de eco con música y vídeo reproduciéndose + voz cercana (AEC con la fuente `bmo_ec_source`).
- **A12** — Repetir con Spotify, YouTube, juegos y auriculares; escuchar y confirmar «sin estática perceptible».
- **B01–B14** (tras A12): validar «mantener para hablar», calibrar voz cercana / distante / baja (B11), modo de voz baja (B14), verificación del hablante (B13) — cada una pide pruebas con tu voz y metas: falsas activaciones ≤ 0,5/h, acierto a 3 m ≥ 95 %.

## 3. Grabaciones tuyas (desbloquean C06–C17)
- ✋ **C03** — Grabar 150 frases: `./venv/bin/python benchmarks/grabar_corpus.py --orion` (reanuda por ID; ya hay 50).
- ✔ **C04** — Hecha con 30 tomas espontáneas utilizables (ver PROGRESO).
- Después, **C06–C11** (WER, tokenización, vocabulario personal, bloques) y **C12–C17** (comparar modelos, entrenar con NeMo si los datos lo justifican) solo necesitan que existan esos audios; revisar luego resultados.

## 4. Casa y televisor (pruebas físicas)
- **H08** — ¿Se ve la Samsung AU8000 desde la app oficial de Spotify (Spotify Connect)?
- **H09** — Encendido y disponibilidad del televisor.
- **H10** — Confirmar en el TV modelo, región y si existe la app oficial de Spotify en Tizen.
- **H12** — Transferir a la TV y volver al computador desde Spotify Connect; confirmar que se oye en cada sentido.
- **H11** — Revisión de política de Spotify (la hace el agente) y tu OK para un panel manual aislado.
- **H13** — Probar control de YouTube y apps del TV (parte en vivo).
- ✔ **H08–H13** — Hechas con el televisor real (ver PROGRESO).
- **H14** — Spotify con la Web API (nueva): tú creas el Client ID personal y guardas el token donde el agente no pueda leerlo; el agente programa el panel con respuestas simuladas.

## 5. Validaciones en vivo con el agente real
- **D12/D13** — `./start_agent.sh`: oír un aviso de recordatorio, ver la notificación de escritorio; probar tras suspender el equipo.
- **Señal de vídeo/silencio** (D4): hoy el agente no la tiene (`voz_disponible`); decir si quieres que la implemente con estado multimedia (depende de H05/H06).
- **E18–E28** (benchmarks CPU/Vulkan/SYCL/OpenVINO): se pueden correr solas, pero necesitan el equipo libre un rato (sin juegos/vídeo) y E21/E22 el hardware Iris Xe; avísame cuándo.
- **I15** — Conversación continua de una hora: tú hablando.
- **I10, I13** — Escuchar y elegir tono en español colombiano y TTS alternativos (juicio de oído).
- **G09** — Batería: prueba real conectando/desconectando el cargador (la simulación la hace el agente).

## 6. Después, con aprobación tuya
- **D23, J03, C13** — Vistas en el tablero (el agente las construye; tú las revisas visualmente).
- **J17/J18** — Portal instalable y sincronización entre dispositivos: probar desde tu celular.
- **J14–J16** — Captura de pantalla bajo petición: confirmar permisos del sistema.

## 7. Calificaciones a ciegas de modelos (E09 en adelante)
- **E09 y E11** — `benchmarks/results/e09 y e11/charla_ciega.md`: puntúa cada respuesta de 1 a 5 sin saber de qué modelo es (la clave está en `charla_clave.json`; no la abras antes). Con eso se decide si LFM3-1.7B reemplaza o no a Tiny Aya como modelo de la charla.

## Calificaciones a ciegas de charla
- ✔ **E09, E11, E16** — Calificadas el 17 dic 2026 (ver `CALIFICACION-CHARLA.md`). Resultado: ningún modelo pequeño convence (medias 1,75–2,67 de 5). Quedan **en progreso**, pendientes de revisión por un modelo mayor.
