# Cara de BMO: ventanita pixel art en el escritorio (diseño)

Fecha: 2026-12-03. Decidido con el usuario en una sesión de brainstorming con maquetas
(`.superpowers/brainstorm/…/content/bmo-cara-v1…v5.html`; la aprobada es la **v5**).

## Por qué

La ventana tkinter de 800×480 ocupa mucho, está siempre abierta y las caras son 1–4 PNG fijos por
estado: no se ve viva. El usuario quiere que BMO se sienta como el personaje de la serie: una
ventanita con su cara animada, que reaccione a lo que pasa.

## Qué se ve (decidido por el usuario)

- **Solo la pantalla de BMO** (sin cuerpo ni botones), abajo a la izquierda, siempre encima.
- **Encogida (50 %) en reposo; crece con rebote** cuando se le habla y se encoge al terminar el turno.
  Se queda en pantalla siempre, salvo que el usuario la esconda.
- **Pixel art**: la cara se dibuja a 91×63 píxeles con una paleta de 5 colores (menta, tinta, verde
  de boca, lengua, blanco) y se amplía ×3. Proporciones de la serie: ojos ovalados pequeños, boca
  chica justo debajo, rayitas/cejas según la emoción. Cara un 20 % más grande que en la v4.
- **Cambios de cara suaves** (~0,4 s, curva que acelera y frena) con un parpadeo que los acompaña.
- **Tres formas de hablar**: *charla* (bocas al azar, rápida), *alegre* (ojitos ^^, bocas grandes,
  rebotito), *explicando* (pausada, ceja arriba, mira de lado).
- **Modos de pantalla**: el timer (cuenta regresiva grande + barra) y la búsqueda (lupa, caja que
  teclea, puntos que saltan) se dibujan en los mismos píxeles, con letra pixelada 3×5. Encogido con
  un timer en marcha, muestra la cuenta. El paso cara↔modo es un disuelto de píxeles (0,4 s).

No-metas: el cuadro de texto de la respuesta (lo dicho queda en `logs/`), la imagen de la cámara en
pantalla, el cuerpo de BMO.

## Enfoques considerados

- **A. Programa aparte con WebKitGTK que carga el HTML/canvas de la maqueta** — elegido. La maqueta
  aprobada es el producto; el diseño se itera editando HTML y viéndolo en el navegador; separa la
  GUI de `agent.py` (si la cara falla, BMO sigue funcionando). Costo: ~100–150 MB de RAM.
- B. Programa aparte en Qt (PySide6): más liviano, pero hay que traducir todo el dibujo a Python.
- C. Cambiar tkinter por Qt dentro de `agent.py`: vuelve a atar la ventana al orquestador. Descartado.

## Cómo se construye

- `cara/web/bmo.js` + `index.html`: el renderizador de la v5 sin el guion de demostración, con una
  API `bmo.recibir({...})`. `index.html?demo` reproduce el guion de la maqueta (para iterar el diseño).
- `cara/ventana.py`: ventana GTK3 + WebKit2 4.1, corre con **el Python del sistema** (`/usr/bin/python3`,
  que trae `gi`; el venv no lo necesita). Fondo transparente, sin bordes, **no recibe clics** (región
  de entrada vacía) ni foco. Lee órdenes JSON, una por línea, de su stdin y se las pasa a la página.
  app-id `bmo-cara` para las reglas de Hyprland.
- `cara/cliente.py` (`CaraBMO`): lo usa `agent.py`. Lanza la ventana como subproceso y le escribe
  órdenes. Si no arranca o muere, se registra en el log y el agente sigue (se vuelve a la ventana
  tkinter si no arrancó). Funciones puras para traducir estados del agente a órdenes y elegir la
  forma de hablar según el texto de la respuesta.
- `cara/control.py`: atajos de teclado. `agent.py` escucha órdenes (`ptt`, `interrumpir`, `esconder`)
  en un socket Unix (`$XDG_RUNTIME_DIR/bmo-control.sock`); el mismo archivo es el comando que llaman
  los atajos de Hyprland. Reemplaza Enter/Espacio de la ventana tkinter, que ya no tendrá foco.
- `cara/hyprland.conf`: reglas de ventana (flotante, fija en todos los escritorios, sin foco, sin
  borde ni sombra, abajo a la izquierda) y atajos; se incluye desde `~/.config/hypr/hyprland.conf`.
- `agent.py`: clave nueva `"interfaz": "cara"` (o `"tk"` para la ventana vieja). Con `cara`, la
  ventana tkinter se oculta (su bucle sigue, `master.after` lo usa todo el agente). Enganches:
  `set_state` → estado de la cara; texto de la respuesta → forma de hablar; `execute_action_and_get_result`
  → modo búsqueda (`search_web`, `deep_research`) y timer (`set_timer`).

### Estados del agente → cara (llamada del constructor)

| Agente | Cara |
|---|---|
| WARMUP | encogida, *pensando* |
| IDLE | encogida, *reposo* (o el timer si hay uno en marcha) |
| LISTENING | grande, *escuchando* |
| THINKING | grande, *pensando* |
| SPEAKING | grande, habla: *alegre* si la respuesta tiene «!» o «jaja»; *explicando* si pasa de ~140 caracteres; si no, *charla* |
| CAPTURING | grande, *sorprendido* |
| ERROR | grande, *preocupado* |

Con varios timers se muestra el que termina primero; al llegar a cero la pantalla vuelve a la cara.

## Pendiente / para después

- Que la boca se mueva solo mientras suena el audio (hoy: todo el estado SPEAKING).
- Esconderla por voz («bmo, escóndete») como tool.
- Más expresiones según el contenido (molesto, nervioso…), que ya existen en el renderizador.
