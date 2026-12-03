# Barrido de umbrales del fin de turno (VAD + Smart Turn)

Corpus: 50 grabaciones (comando 20, pausa 10, pregunta 15, tv 5). Referencia de energía: mediana
de retraso sin prematuros = 448 ms (p90 1056 ms). Criterio del spec: ≤ 10 % prematuros y
≥ 300 ms de mejora frente a energía.

| min_silence (ms) | turn_threshold | prematuros | mediana (ms) | p90 (ms) | mejora mediana vs energía | prematuros en pausa |
|---|---|---|---|---|---|---|
| 250 | 0.5 (actual) | 12 % (6) | 256 | 256 | 192 ms | 5/10 |
| 250 | 0.7 | 10 % (5) | 256 | 259 | 192 ms | — |
| 350 | 0.5 | 8 % (4) | 352 | 352 | 96 ms | 3/10 |
| 350 | 0.7 | 6 % (3) | 352 | 352 | 96 ms | 2/10 |
| 450 | 0.5 | 6 % (3) | 480 | 480 | −32 ms | 3/10 |
| 350 | 0.3 | 12 % (6) | 352 | 352 | 96 ms | — |

Energía en la misma referencia: 34 % prematuros (17 de 50 contando sin FIN), mediana sin prematuros 448 ms.
Nota: con 50 frases, cada caso son 2 puntos porcentuales; las diferencias entre filas son de 1–2 casos.
