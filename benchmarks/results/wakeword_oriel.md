# Cabeza personal del wake word (mlp): validación cruzada (5 pliegues, red de una capa oculta)

Fecha: 2026-12-12

Clips positivos válidos: «oriel» 40, «oriel 1 5m» 60, «oriel 3m» 60, «oriel 50cm» 60, «oriel bajito de lado» 60, «oriel lejos» 60. Descartados (Whisper no oyó la frase y no se marcaron a mano): 0.

## Exigiendo 2 fragmento(s) de 80 ms seguidos sobre el umbral

| | ≥0.5 | ≥0.7 | ≥0.8 | ≥0.9 | ≥0.95 |
|---|---|---|---|---|---|
| acierto «oriel» | 92 % | 90 % | 90 % | 80 % | 78 % |
| acierto «oriel 1 5m» | 100 % | 100 % | 100 % | 100 % | 100 % |
| acierto «oriel 3m» | 100 % | 100 % | 100 % | 100 % | 98 % |
| acierto «oriel 50cm» | 100 % | 100 % | 100 % | 100 % | 100 % |
| acierto «oriel bajito de lado» | 100 % | 98 % | 93 % | 88 % | 83 % |
| acierto «oriel lejos» | 100 % | 100 % | 100 % | 100 % | 95 % |
| falsas: tus frases normales (49 clips) | 20 | 11 | 5 | 4 | 4 |
| falsas: palabras parecidas (100 clips) | 49 | 36 | 32 | 17 | 12 |
| falsas: activaciones minadas (95 clips) | 45 | 29 | 19 | 11 | 6 |
| falsas: la otra palabra de despertar (340 clips) | 100 | 53 | 33 | 13 | 8 |
| falsas en ambiente (188.0 min), total | 124 | 57 | 38 | 13 | 5 |
| falsas por hora en ambiente | 39.6 | 18.2 | 12.1 | 4.1 | 1.6 |

## Exigiendo 3 fragmento(s) de 80 ms seguidos sobre el umbral

| | ≥0.5 | ≥0.7 | ≥0.8 | ≥0.9 | ≥0.95 |
|---|---|---|---|---|---|
| acierto «oriel» | 90 % | 88 % | 88 % | 78 % | 70 % |
| acierto «oriel 1 5m» | 100 % | 100 % | 100 % | 100 % | 98 % |
| acierto «oriel 3m» | 100 % | 98 % | 98 % | 97 % | 97 % |
| acierto «oriel 50cm» | 100 % | 100 % | 100 % | 100 % | 97 % |
| acierto «oriel bajito de lado» | 98 % | 97 % | 92 % | 82 % | 77 % |
| acierto «oriel lejos» | 100 % | 100 % | 98 % | 95 % | 88 % |
| falsas: tus frases normales (49 clips) | 15 | 6 | 4 | 3 | 1 |
| falsas: palabras parecidas (100 clips) | 42 | 30 | 20 | 15 | 11 |
| falsas: activaciones minadas (95 clips) | 32 | 19 | 9 | 4 | 3 |
| falsas: la otra palabra de despertar (340 clips) | 65 | 31 | 16 | 9 | 6 |
| falsas en ambiente (188.0 min), total | 74 | 38 | 24 | 3 | 1 |
| falsas por hora en ambiente | 23.6 | 12.1 | 7.7 | 1.0 | 0.3 |

## Exigiendo 4 fragmento(s) de 80 ms seguidos sobre el umbral

| | ≥0.5 | ≥0.7 | ≥0.8 | ≥0.9 | ≥0.95 |
|---|---|---|---|---|---|
| acierto «oriel» | 90 % | 85 % | 78 % | 75 % | 70 % |
| acierto «oriel 1 5m» | 100 % | 100 % | 100 % | 100 % | 98 % |
| acierto «oriel 3m» | 100 % | 98 % | 97 % | 97 % | 97 % |
| acierto «oriel 50cm» | 100 % | 100 % | 98 % | 97 % | 95 % |
| acierto «oriel bajito de lado» | 98 % | 95 % | 82 % | 80 % | 70 % |
| acierto «oriel lejos» | 100 % | 100 % | 98 % | 93 % | 83 % |
| falsas: tus frases normales (49 clips) | 8 | 3 | 2 | 1 | 1 |
| falsas: palabras parecidas (100 clips) | 31 | 19 | 14 | 12 | 8 |
| falsas: activaciones minadas (95 clips) | 22 | 8 | 6 | 3 | 2 |
| falsas: la otra palabra de despertar (340 clips) | 42 | 17 | 10 | 3 | 2 |
| falsas en ambiente (188.0 min), total | 46 | 19 | 9 | 1 | 1 |
| falsas por hora en ambiente | 14.7 | 6.1 | 2.9 | 0.3 | 0.3 |
