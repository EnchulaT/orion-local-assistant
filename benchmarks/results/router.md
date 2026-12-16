# Router de tools sin entrenamiento (kNN de n-gramas)

69 casos (15 de benchmark_tools, 54 frases reales de los logs etiquetadas a mano), 18 sin tool. 38 tools.

| ejemplos | cuántos | top-1 | recall@3 (con tool) | ms por frase |
|---|---|---|---|---|
| base | 206 | 30/69 (43%) | 39/51 (76%) | 0.41 |
| base+logs | 302 | 35/69 (51%) | 45/51 (88%) | 0.45 |

Atajo aprendido (con base+logs): ejecutar sin LLM si el mejor parecido pasa el umbral.

| umbral | casos cubiertos | aciertos entre ellos |
|---|---|---|
| 0.5 | 29/69 | 23/29 (79%) |
| 0.6 | 22/69 | 19/22 (86%) |
| 0.7 | 16/69 | 15/16 (94%) |
| 0.8 | 10/69 | 9/10 (90%) |
| 0.9 | 8/69 | 8/8 (100%) |
