# Guion de audio: A11 (desconexión real) y A12 (60 minutos)

Para hacerlo tú, con Orión **cerrado** (el micrófono es del script, no del agente). Nada de esto guarda audio: solo contadores y niveles en `logs/a12_<etiqueta>.jsonl`. A09 lo haces aparte con `benchmarks.eco_orion`.

**Antes de empezar (2 min)**
1. `pactl list short sources` y `pactl list short sinks`: anota el nombre de cada fuente/salida que vas a usar (parlantes internos, auriculares, KEF).
2. `wpctl get-volume @DEFAULT_AUDIO_SINK@`: hoy está en 0 % silenciada. Súbela a tu volumen normal para A12 y devuélvela al terminar si quieres.
3. Perfil instalado = `monitor.mode = false` (no lo cambies; si A09 te deja en `true`, vuelve con `config/pipewire/respaldo-2026-12-17/`).

## A11 · Desconexión y retorno reales (≈10 min)
Necesitas una fuente que puedas desconectar de verdad: auriculares USB o Bluetooth con micrófono (el micrófono interno no se desenchufa). Sea `FUENTE` su nombre de `pactl`.

| # | Haz | Esperado (el bus se arregla solo) | Anota |
|---|---|---|---|
| 1 | `./venv/bin/python scripts/vigilar_audio_a12.py --etiqueta a11 --minutos 10 --dispositivo "FUENTE"` y espera 20 s | línea `inicio`, sin errores | — |
| 2 | **Desconecta** los auriculares 5 s y **vuelve a conectarlos** | `estado: ok → recuperando → ok`; `recuperaciones` sube a 1 en el minuto siguiente | ¿cuánto tardó en volver? |
| 3 | Repite 3 veces (separadas ≥30 s) | siempre vuelve; sin ráfagas de reintentos ni hilos duplicados | `n repetición 2/3 ok` |
| 4 | **Desconecta y déjalos fuera 30 s** | tras ~15 s de reintentos (0,5·1·2·4·8 s): `recuperando → caido`, `error` con el motivo, sin bucle infinito | hora de `caido` |
| 5 | Reconecta y reinicia el script | abre de nuevo | — |
| 6 | Durante el paso 2, di una frase: ¿quedó algo roto al volver (estática, volumen raro)? | — | pulsa `c` si oíste algo |

Cierra con `q`. **Pasa** si: vuelve las 3 veces, el fallo persistente termina en `caido` en ≤ 20 s, y no queda un segundo hilo `AudioBus` (`ps -L -p <pid>` o simplemente que `recuperaciones` coincida con tus reconexiones).

## A12 · 60 minutos, por fuente (puerta A)
Una sola sesión de 60 min por **ruta** (altavoces/micrófono internos y auriculares; añade KEF si lo usas). Mientras corre el script en una terminal, haz tu vida normal de audio en este orden aproximado:

| min | Qué suena / haces |
|---|---|
| 0–15 | Spotify a tu volumen de siempre |
| 15–30 | YouTube con voces (vídeo largo) |
| 30–45 | Un juego (o lo más pesado que uses) + Spotify de fondo |
| 45–55 | Llamada o vídeo + tú hablando cerca del micrófono |
| 55–60 | Silencio total (mide el ruido de fondo del micrófono) |

```bash
./venv/bin/python scripts/vigilar_audio_a12.py --etiqueta internos --minutos 60 --dispositivo pulse
./venv/bin/python scripts/vigilar_audio_a12.py --etiqueta auriculares --minutos 60 --dispositivo "FUENTE"
```
(`pulse` con `PULSE_SOURCE=bmo_ec_source` exportada reproduce lo que usa el agente con AEC; sin esa variable es el micrófono crudo. Corre una sesión de cada si quieres comparar.)

Teclas durante la sesión: **`c`** + Enter cada vez que oigas **corte/estática**, **`e`** eco, `n texto` para notas (cambios de ruta, qué estaba sonando).

**Pasa la puerta A si**, por ruta: 0 `caido`; `recuperaciones` = 0 (o solo las que provocaste); `desbordamientos` y `bloques_entrada_descartados` ≈ 0 y sin ráfagas por minuto; el `rms` del minuto 55–60 (silencio) cercano al de A06 (~0,003); **0 cortes/estática oídos** (o los que sí oíste coinciden con minutos concretos del registro, y se investigan).

## Después
Pásame los `logs/a12_*.jsonl` (o solo dime «a11 ok / a12 internos ok…») y lo registro en `PROGRESO`/`TAREAS`. Si algo falla, el log dice el minuto exacto. Con A09, A11 y A12 cerradas, R14 queda completa y se abren R16 y R17.
