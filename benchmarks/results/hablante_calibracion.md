# Calibración del verificador de voz (2026-12-04 22:44)

Perfil con 25 clips del corpus (mitad par). Positivos evaluados: 234. Ventanas de ambiente con sonido (negativos): 333.

| umbral | % tus clips ≥ umbral | % ambiente ≥ umbral |
|---|---|---|
| 0.40 | 100 % | 100 % |
| 0.45 | 100 % | 99 % |
| 0.50 | 100 % | 97 % |
| 0.55 | 100 % | 82 % |
| 0.60 | 97 % | 63 % |
| 0.65 | 87 % | 47 % |
| 0.70 | 65 % | 33 % |
| 0.75 | 39 % | 15 % |
| 0.80 | 21 % | 4 % |

## Umbral elegido

`voz_puerta_min = 0.60`: es el más alto que acepta ≥ 95 % de tus clips (97 %). Pero deja pasar el 63 % de las
ventanas de ambiente con sonido, así que la puerta solo frena ~1 de cada 3 turnos ajenos: con este perfil
WeSpeaker separa poco tu voz de las de la casa y la TV. Con 0.65 se frena la mitad del ambiente, pero te
rechazaría 13 de cada 100 turnos. Próximo paso para mejorarlo: rearmar el perfil con tus turnos reales
(Tarea 4, cuando haya `benchmarks/turnos/`) y repetir esta medición.
