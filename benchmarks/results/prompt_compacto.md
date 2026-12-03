# Prompt compacto frente al completo (granite4.1:3b, 2026-12-03)

Activar: `"prompt_compacto": true` en `config.json` (o `BMO_PROMPT_COMPACTO=1` para medir). Apagado por defecto.

| | completo | compacto |
|---|---|---|
| Tokens del prompt (system + few-shots + tools) | 3257 | **2149** (-34 %) |
| Fidelidad eligiendo tools (`benchmark_tools.py --repeats 5`, 15 casos) | 70/75 (93 %) | **75/75 (100 %)** |
| Latencia media por caso del benchmark | 2,98 s | **2,14 s** |
| Generación (tok/s, `benchmark_llm_ttft.py`, corridas 2–5) | 8,8–9,8 | **10,4–11,3** |
| TTFT con caché, respuesta abierta / tool | 161 / 1558 ms | 132 / 1354 ms |

- El completo falla siempre «¿Cómo está la batería del computador?» (responde texto, 5 de 5); el compacto no.
- Los tools siguen siendo el 67 % del prompt compacto (1444 tokens): acortar más pasa por tener menos
  tools cargados (hay 23) o filtrarlos por intención.
- **Límites de la medición:** 15 casos, un solo modelo, sin conversación real. El prompt compacto quita
  la regla larga de búsqueda y el ejemplo de batería; hay que probarlo con voz antes de dejarlo encendido.
