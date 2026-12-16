# Memoria: impacto en el tiempo de respuesta

Modelo: `models/llm/Ternary-Bonsai-2-2B-Q2_0.gguf` (llamacpp). Conversación de 6 turnos, 2 rondas.

| caso | TTFT mediana (ms) | min–max |
|---|---|---|
| antes | 866 | 421–1007 |
| despues_sin_extraer | 889 | 671–1250 |
| despues | 924 | 543–1112 |
| extraccion | 1204 | 974–1777 |

Búsqueda en SQLite: 0.27 ms. Datos al caso: ['Le gusta cocinar los domingos']. Última extracción: 'No tengo información sobre tus gustos o familia.'

Nota (2026-12-12): por defecto la memoria automática guarda la frase tal cual, sin llamar al LLM
(`memoria_auto_llm` false), así que el caso real es «despues_sin_extraer»: +23 ms frente a «antes».
La extracción con Bonsai 2B salía con errores («Le vive en Cali») e inventaba datos.
