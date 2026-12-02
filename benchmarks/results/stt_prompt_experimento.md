# Experimento: `stt_initial_prompt` con comandos de ejemplo (2026-12-02)

Whisper large-v3-turbo (whisper-server del agente) sobre el corpus de 50 frases propias
(`benchmarks/corpus`, audio limpio a la distancia habitual de uso). Se cambió solo el prompt
inicial (por llamada, con `prompt_override`). "Atajo correcto" = la transcripción dispara el
mismo atajo que el texto de referencia (30 frases tienen atajo).

| Prompt | WER comandos | WER pausa | WER tv | WER preguntas | Atajos correctos |
|---|---|---|---|---|---|
| A. actual (solo vocabulario) | 20,5 % | 6,0 % | 20,0 % | 1,8 % | 22 / 30 |
| B. solo comandos de ejemplo | 13,1 % | 8,0 % | 0,0 % | 3,2 % | 27 / 30 |
| **C. vocabulario + comandos (elegido)** | 15,6 % | 8,0 % | 0,0 % | 1,8 % | **27 / 30** |

Fallos que quedan con C: "dime la hora" → «Dimela ahora», "abre univalle» → «Abre un iwaje»,
"oye bmo dime la hora" → «Oye, Vimo, dimela ahora».

## Riesgo medido: ¿inventa comandos con ruido?

Un prompt con comandos puede filtrarse a las alucinaciones de Whisper. Se transcribieron las
36 ventanas de 3 s más ruidosas de una grabación real de 180 s del ambiente de la casa
(`benchmarks/wakeword/ambiente/001.wav`):

| Prompt | Coinciden con un atajo | Mencionan palabras de comandos | Vacías/basura |
|---|---|---|---|
| A | 0 | 2 | 2 |
| C | 0 | 3 (p. ej. «¿Cuáles son la tele?», «Como Bad Bunny.») | 0 |

Ningún comando fantasma en ninguno. Con C, el silencio/ruido sintético produjo alguna frase
repetida en bucle, típica de Whisper. Esas frases llegan al LLM como texto sin herramienta; la
guarda de `tools.tiene_evidencia` solo permitiría una herramienta de TV si aparece "tele".

**Para revertir:** restaurar `stt_initial_prompt` en `config.json` al vocabulario sin los comandos.
