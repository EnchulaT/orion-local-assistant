# Fin de turno: energía frente a VAD + Smart Turn

Configuración: vad_threshold=0.5, vad_min_silence_ms=250, turn_threshold=0.5, turn_max_silence_ms=1200

| tipo | endpointer | n | sin FIN | prematuros | mediana retraso (ms) | p90 retraso (ms) | mediana sin prematuros (ms) | p90 sin prematuros (ms) |
|---|---|---|---|---|---|---|---|---|
| comando | energia | 20 | 2 | 5.0 % | 384 | 736 | 416 | 800 |
| comando | vad | 20 | 0 | 5.0 % | 256 | 256 | 256 | 256 |
| pausa | energia | 10 | 4 | 50.0 % | -1088 | -48 | 736 | 736 |
| pausa | vad | 10 | 0 | 50.0 % | -432 | 256 | 256 | 256 |
| pregunta | energia | 15 | 1 | 60.0 % | -144 | 566 | 544 | 922 |
| pregunta | vad | 15 | 0 | 0.0 % | 256 | 845 | 256 | 845 |
| tv | energia | 5 | 0 | 40.0 % | 64 | 640 | 160 | 800 |
| tv | vad | 5 | 0 | 0.0 % | 256 | 256 | 256 | 256 |
| TOTAL | energia | 50 | 7 | 34.0 % | 160 | 704 | 448 | 1056 |
| TOTAL | vad | 50 | 0 | 12.0 % | 256 | 256 | 256 | 256 |
