# Wake word: modelo original vs. cabeza personal sobre embeddings (2026-12-02)

Datos propios: 16 clips por frase («bmo», «oye bmo», «hey bmo»; 40 contienen de verdad la frase
según Whisper), 16 palabras parecidas, 49 frases normales del corpus y 3 min de ruido de la casa.

## Modelo original (`wakeword.onnx`), puntaje máximo por clip

| Frase | Recall a umbral 0,5 | Recall a umbral 0,1 |
|---|---|---|
| «hey bmo» | 44 % | 50 % |
| «bmo» | 19 % | 19 % |
| «oye bmo» | 0 % | 6 % |

Falsos: 0 en palabras parecidas, 0 en habla normal, 0 en ambiente. Los puntajes son **bimodales**
(0,85 o ~0): bajar el umbral no sirve. Whisper transcribe igual («Ey, Vimo») clips que puntúan
0,00 y clips que puntúan 0,87: el modelo es frágil con la pronunciación, no hay un umbral que arregle eso.

## Cabeza personal (regresión logística sobre los embeddings de openWakeWord)

Validación cruzada de 5 pliegues por clip (ningún clip se evalúa con un modelo que lo vio),
C = 0,01, umbral 0,9 y exigiendo 3 fragmentos (240 ms) seguidos:

| Frase | Recall |
|---|---|
| «hey bmo» | 100 % (13/13) |
| «oye bmo» | 71 % |
| «bmo» | 69 % |

| Falsos con ese ajuste | |
|---|---|
| tu habla normal | 1 de 49 clips |
| palabras parecidas | 2 de 16 («hey amigo», «memo») |
| ruido ambiente | 0 en 3 min |

## Limitaciones

- Solo 40 clips positivos de una persona, una sesión y un micrófono: no se sabe cuánto generaliza a otro día.
- 3 min de ambiente no dicen cuántas falsas activaciones hay por hora. Falta recoger horas de negativos.
- Las grabaciones no se versionan: el ambiente contiene voces de la casa y de la TV.
