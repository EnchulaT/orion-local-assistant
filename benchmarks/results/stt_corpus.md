# STT sobre el corpus

Motores: whisper, parakeet, nemotron560, nemotron560-es. Whisper: `./whisper.cpp/models/ggml-large-v3-turbo.bin` (con el prompt de config.json). Nemotron: latencia desde el fin del audio (streaming); cómputo = todo el procesamiento del turno.

| tipo | motor | n | WER medio | latencia media (s) | cómputo medio (s) |
|---|---|---|---|---|---|
| comando | whisper | 20 | 0.156 | 5.55 | 5.55 |
| comando | parakeet | 20 | 0.233 | 0.21 | 0.21 |
| comando | nemotron560 | 20 | 0.154 | 0.30 | 0.98 |
| comando | nemotron560-es | 20 | 0.129 | 0.31 | 1.06 |
| pausa | whisper | 10 | 0.080 | 3.19 | 3.19 |
| pausa | parakeet | 10 | 0.100 | 0.23 | 0.23 |
| pausa | nemotron560 | 10 | 0.113 | 0.20 | 1.17 |
| pausa | nemotron560-es | 10 | 0.153 | 0.21 | 1.16 |
| pregunta | whisper | 15 | 0.018 | 4.22 | 4.22 |
| pregunta | parakeet | 15 | 0.160 | 0.21 | 0.21 |
| pregunta | nemotron560 | 15 | 0.041 | 0.16 | 1.01 |
| pregunta | nemotron560-es | 15 | 0.055 | 0.18 | 1.05 |
| tv | whisper | 5 | 0.000 | 3.39 | 3.39 |
| tv | parakeet | 5 | 0.100 | 0.17 | 0.17 |
| tv | nemotron560 | 5 | 0.000 | 0.22 | 0.76 |
| tv | nemotron560-es | 5 | 0.000 | 0.21 | 0.70 |
| TOTAL | whisper | 50 | 0.084 | 4.46 | 4.46 |
| TOTAL | parakeet | 50 | 0.171 | 0.21 | 0.21 |
| TOTAL | nemotron560 | 50 | 0.097 | 0.23 | 1.01 |
| TOTAL | nemotron560-es | 50 | 0.099 | 0.24 | 1.04 |

Medido el 2026-12-03 (i5-12500H, CPU, 4 hilos para sherpa-onnx). Whisper salió algo más lento que el
2026-12-03 de madrugada (3,80 s) porque en paralelo había una descarga; el orden no cambia.

- **Nemotron 3.5 streaming 560 ms** casi iguala a whisper en WER (0,097–0,099 frente a 0,084) y,
  como transcribe mientras se habla, deja solo **~0,24 s tras el fin del audio** (whisper ~4 s).
  El cómputo total (~1 s por frase de ~3 s) va repartido durante la grabación.
- `-es` (idioma fijado con `set_option("language", "es")`): evita salidas en otros alfabetos
  («pon bad bunny en youtube» → hindi en automático) y escribe los números en letras. WER igual.
- Nemotron sí entiende «dime la hora» (whisper y Parakeet oyen «dímela ahora»). Falla «abre
  univalle» («Abre un Ivalle») y «pon bad bunny» (sale vacío o roto), y a veces pierde la primera
  palabra si el audio empieza ya hablando.
- **Nemotron 160 ms** (otra pasada, sin whisper): WER 0,179 y 0,76 s de latencia, porque no da abasto
  en tiempo real (cómputo 3,7 s por frase). Descartado.

### Hotwords de sherpa-onnx con Nemotron (2026-12-03)

Frases favorecidas: los comandos («abre univalle», «pon bad bunny en youtube», «abre youtube»…).
Requieren `modified_beam_search` y un `bpe.vocab` generado de `tokens.txt` (el paquete no lo trae).

| decodificación | WER |
|---|---|
| greedy (lo actual) | 0,099 |
| beam (4 caminos) | 0,108 |
| beam + hotwords, peso 1,5 | 0,110 |
| beam + hotwords, peso 3 | 0,156 |

No arreglan ninguno de los comandos difíciles («Abre un Ivalle», «Ahora YouTube», «pon bad bunny»
vacío) y con más peso rompen otras frases. Descartado. (Medido con BMO corriendo a la vez.)
