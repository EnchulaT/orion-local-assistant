<a id="readme-top"></a>

<!-- INSIGNIAS DEL PROYECTO -->
[![Tests][tests-shield]][tests-url]
[![Contributors][contributors-shield]][contributors-url]
[![Forks][forks-shield]][forks-url]
[![Stargazers][stars-shield]][stars-url]
[![Issues][issues-shield]][issues-url]
[![MIT License][license-shield]][license-url]

<!-- LOGO DEL PROYECTO -->
<br />
<div align="center">
  <a href="https://github.com/EnchulaT/orion-local-assistant">
    <img src="images/banner.png" alt="Orión, 100% local" width="768">
  </a>

  <p align="center">
    Un asistente de voz en español, privado y 100 % local, para portátiles comunes: sin nube, sin GPU dedicada y con menos de 8 GB de RAM.
    <br />
    <a href="#uso"><strong>Míralo funcionando »</strong></a>
    <br />
    <br />
    <a href="README.md">Read in English</a>
    &middot;
    <a href="https://github.com/EnchulaT/orion-local-assistant/issues/new?labels=bug">Reportar un error</a>
    &middot;
    <a href="https://github.com/EnchulaT/orion-local-assistant/issues/new?labels=enhancement">Pedir una función</a>
  </p>
</div>

<!-- TABLA DE CONTENIDO -->
<details>
  <summary>Tabla de contenido</summary>
  <ol>
    <li>
      <a href="#sobre-el-proyecto">Sobre el proyecto</a>
      <ul>
        <li><a href="#cómo-funciona">Cómo funciona</a></li>
        <li><a href="#rendimiento-medido">Rendimiento medido</a></li>
        <li><a href="#modelo-de-seguridad-y-privacidad">Modelo de seguridad y privacidad</a></li>
        <li><a href="#hecho-con">Hecho con</a></li>
        <li><a href="docs/DESIGN.es.md">Por qué Orión está hecho así</a></li>
      </ul>
    </li>
    <li>
      <a href="#primeros-pasos">Primeros pasos</a>
      <ul>
        <li><a href="#requisitos">Requisitos</a></li>
        <li><a href="#instalación">Instalación</a></li>
      </ul>
    </li>
    <li><a href="#uso">Uso</a></li>
    <li><a href="#agregar-tus-propias-herramientas">Agregar tus propias herramientas</a></li>
    <li><a href="#hoja-de-ruta">Hoja de ruta</a></li>
    <li><a href="#contribuir">Contribuir</a></li>
    <li><a href="#licencia">Licencia</a></li>
    <li><a href="#contacto">Contacto</a></li>
    <li><a href="#agradecimientos">Agradecimientos</a></li>
  </ol>
</details>

<!-- SOBRE EL PROYECTO -->
## Sobre el proyecto

<!-- IMAGEN: captura principal (el asistente en el escritorio: la culebrita animada en la esquina mientras responde) -->
<!-- [![Captura de Orión][product-screenshot]](#uso) -->

<p align="center"><img src="images/estados.png" alt="Orión dormido, escuchando y feliz" width="336"></p>

> 🎨 **En progreso:** la apariencia y la experiencia de usuario (el indicador en pantalla, el tablero, los sonidos y la voz) todavía se están diseñando y podrían cambiar pronto.

Orión es un asistente de voz y automatización que corre **entero en tu computador**. Lo despiertas con la voz, le hablas en español y te responde en voz alta. El audio de tu micrófono nunca sale de tu equipo; lo único que sale son las búsquedas web que le pidas.

La mayoría de los asistentes de voz mandan todo a la nube o necesitan una GPU potente. Orión está hecho para los portátiles que la gente realmente tiene:

* **Privado:** el reconocimiento de voz, los modelos de lenguaje y la síntesis de voz corren en local.
* **Liviano:** todo el sistema usa como máximo 2,9 GiB de RAM y funciona con la gráfica integrada.
* **Rápido:** las órdenes responden en unos 0,9 s y la conversación empieza a hablar en unos 2,5 s.
* **Útil:** además de conversar, pone recordatorios en lenguaje natural, recuerda lo que le cuentas, abre apps, busca en internet, controla una TV Samsung y hace encargos en segundo plano («revisa el disco y me avisas»).

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

### Cómo funciona

```mermaid
flowchart LR
    MIC[Micrófono] --> BUS[AudioBus<br/>16 kHz, un solo stream]
    BUS --> WW[Palabra de despertar<br/>openWakeWord + cabeza propia]
    BUS --> FT[Fin de turno<br/>Silero VAD + Smart Turn]
    BUS --> STT[Nemotron STT<br/>transcribe mientras hablas]
    STT --> AT{¿Atajo?}
    AT -- sí --> TOOLS[Herramientas<br/>recordatorios, apps, TV, búsqueda…]
    AT -- no --> ROUTER[Router LLM<br/>llama.cpp]
    ROUTER -- tool --> TOOLS
    ROUTER -- charla --> CHARLA[LLM de charla<br/>Tiny Aya 3B]
    ROUTER -- encargo --> TRAB[Cola de encargos<br/>Qwen3.5 4B, solo lectura]
    MEM[(Memoria larga<br/>SQLite + FTS5)] <--> CHARLA
    TOOLS --> TTS[Piper TTS<br/>frase por frase]
    CHARLA --> TTS
    TRAB --> AVISO[Aviso con ding-dong] --> TTS
```

* **Palabra de despertar:** openWakeWord con una cabeza pequeña entrenada con tu propia voz; acepta varias palabras, cada una con su umbral.
* **Fin de turno:** Silero VAD y Smart Turn v3 distinguen una pausa para pensar del final de la frase.
* **Voz a texto:** Nemotron en streaming transcribe *mientras* hablas, así que el texto está listo cuando terminas.
* **Enrutamiento:** atajos determinísticos atrapan primero las órdenes comunes (los modelos de 1–3B eligen mal las herramientas); el resto va a un modelo router pequeño.
* **Charla y encargos:** un modelo de 3B para conversar, con memoria larga, y un trabajador de 4B con herramientas de solo lectura para los encargos.
* **Voz:** Piper sintetiza la frase siguiente mientras suena la actual.

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

### Rendimiento medido

Medido en un portátil con Intel i5-12500H, 24 GB de RAM y gráfica integrada. Cada número tiene su informe en [`benchmarks/results/`](benchmarks/results/).

| Medida | Resultado | Informe |
|---|---|---|
| WER del reconocimiento de voz (150 grabaciones de validación, español de Colombia) | **6,40 %** | [`stt_busqueda.json`](benchmarks/results/stt_busqueda.json) |
| Orden: fin de tu voz → primer audio (mediana en caliente) | **0,9 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Charla: fin de tu voz → primera frase hablada (mediana en caliente) | **2,5 s** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Memoria de todo el sistema, pico (Python + 3 modelos) | **2,9 GiB** | [`extremo_a_extremo.md`](benchmarks/results/extremo_a_extremo.md) |
| Costo de la memoria larga en el tiempo de respuesta | **+23 ms** | [`memoria.md`](benchmarks/results/memoria.md) |
| Pruebas automáticas (sin micrófono, GPU ni red) | **1681** | [`tests/`](tests/) |

> **Sobre los «8 GB»:** 8 GB es el presupuesto máximo de memoria del asistente. El pico medido es de 2,9 GiB (en mi portátil de 24 GB), así que en un portátil de 8 GB todavía deja margen cómodo para el sistema operativo y un navegador.

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

### Modelo de seguridad y privacidad

* **Nada personal sale de tu equipo.** El reconocimiento de voz, los modelos de lenguaje y la voz corren en local. Tu configuración (`config.local.json`), la memoria y los recordatorios (`*.db`), los logs y las grabaciones de voz se quedan en el disco y git los ignora; solo salen las búsquedas web que pidas.
* **Los encargos son de solo lectura.** El modelo trabajador puede revisar disco, RAM, procesos, red y archivos y leer tus recordatorios y la memoria, pero no tiene ninguna herramienta que escriba, borre o ejecute comandos arbitrarios.
* **Las acciones peligrosas necesitan tu voz.** Apagar, reiniciar y suspender piden un «sí» hablado dentro de un tiempo corto, y cada herramienta tiene su nivel de permiso. El aislamiento de comandos con bubblewrap está en integración.

El porqué de estas y otras decisiones está en [**Por qué Orión está hecho así**](docs/DESIGN.es.md).

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

### Hecho con

* [![Python][Python-badge]][Python-url]
* [llama.cpp](https://github.com/ggml-org/llama.cpp): modelos de router, charla y encargos
* [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx): reconocimiento de voz con Nemotron en streaming
* [openWakeWord](https://github.com/dscripka/openWakeWord): palabra de despertar
* [Silero VAD](https://github.com/snakers4/silero-vad) y [Smart Turn](https://github.com/pipecat-ai/smart-turn): fin de turno
* [Piper](https://github.com/OHF-Voice/piper1-gpl): voz neuronal
* [![SQLite][SQLite-badge]][SQLite-url] con FTS5: recordatorios y memoria larga
* GTK 3 + WebKit2 + gtk-layer-shell: la interfaz en pantalla

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- PRIMEROS PASOS -->
## Primeros pasos

### Requisitos

* Linux x86_64. Probado en Arch Linux con Hyprland y PipeWire; el instalador también trae la lista de paquetes para Debian/Ubuntu y Fedora (sin probar).
* 8 GB de RAM y unos 8 GB libres en disco.
* Un micrófono. Una gráfica integrada con Vulkan ayuda, pero no es obligatoria.

### Instalación

1. Clona el repositorio
   ```sh
   git clone https://github.com/EnchulaT/orion-local-assistant.git
   cd orion-local-assistant
   ```
2. Corre el instalador. Instala los paquetes del sistema (pregunta antes de usar `sudo`), crea el venv de Python y descarga los modelos. Se puede volver a correr sin problema.
   ```sh
   ./instalar.sh
   ```
3. Pon lo propio de tu máquina (micrófono, IP de la TV, ciudad) en `config.local.json`, que git ignora. Todas las claves y sus valores por defecto están en [`core/config.py`](core/config.py).
   ```json
   {
     "input_device": null,
     "tv_ip": "192.168.1.50",
     "ciudad": "Bogotá"
   }
   ```
4. Arranca Orión. Cada ejecución deja un log en `logs/`.
   ```sh
   ./start_agent.sh
   ```

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- USO -->
## Uso

Di la palabra de despertar, espera el tono y habla. Algunos ejemplos:

| Dices | Qué pasa |
|---|---|
| «recuérdame mañana a las 3 llamar al banco» | Guarda el recordatorio y te lo dice mañana a las 3, cuando estés frente al computador |
| «recuerda que mi hermana no come papa» | Lo guarda en la memoria larga y lo usa en conversaciones posteriores |
| «prende la tele y abre YouTube» | Ejecuta las dos órdenes en orden en la TV |
| «busca quién ganó el partido de anoche» | Busca en varias fuentes gratuitas y resume la respuesta |
| «revisa el disco y me avisas» | Empieza un encargo en segundo plano y suena un ding-dong al terminar |
| «apaga el computador» | Pide un «sí» en voz alta antes de hacerlo |

<!-- IMAGEN: GIF de demostración (decir la palabra de despertar, preguntar algo, oír y ver la respuesta) -->
<p align="center"><img src="images/demo.gif" alt="Demostración ilustrada: Orión despierta, escucha y responde" width="640"></p>
<p align="center"><sub>Ilustración de una conversación típica, no es una grabación de pantalla.</sub></p>

<!-- IMAGEN: opcional, el tablero web o el portal del celular -->
<!-- ![Tablero de Orión][dashboard-screenshot] -->

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

## Agregar tus propias herramientas

Cualquier archivo de Python en `tools/mis_tools/` se carga al arrancar:

```python
from tools.decorator import tool

@tool(descripcion="Abre la página de mi universidad",
      frases=["abre la u", "abre la página de la universidad"])
def abrir_universidad():
    import webbrowser
    webbrowser.open("https://www.ejemplo.edu.co")
    return "Listo, abrí la página."
```

Las `frases` se vuelven atajos que no pasan por el LLM, y el esquema para el LLM sale de la firma de la función. Las acciones simples también se pueden declarar en `tools.yaml`. Para ver qué herramienta atrapa una frase, sin micrófono:

```sh
python check_tools.py "pon lofi en youtube"
```

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- HOJA DE RUTA -->
## Hoja de ruta

- [x] Pipeline de audio en tiempo real: palabra de despertar, fin de turno inteligente, reconocimiento de voz en streaming
- [x] Enrutamiento de herramientas con atajos determinísticos y un modelo router pequeño
- [x] Recordatorios en lenguaje natural con detección de presencia y entrega confirmada
- [x] Memoria larga y encargos en segundo plano
- [x] Niveles de permiso y confirmación por voz para acciones peligrosas
- [ ] Nueva identidad visual y experiencia de usuario (pixel art)
- [ ] Cancelación de eco con música y vídeo de fondo
- [ ] Mejor reconocimiento de nombres propios y vocabulario personal
- [ ] Modelos más livianos con la misma calidad
- [ ] Versión para Windows (audio por WASAPI en lugar de PipeWire)
- [ ] Soporte para más idiomas (STT/TTS en inglés y prompts traducidos)
- [ ] Instalación en un clic para Linux y Windows

Mira los [issues abiertos](https://github.com/EnchulaT/orion-local-assistant/issues) para ver las funciones propuestas y los problemas conocidos.

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- CONTRIBUIR -->
## Contribuir

Las contribuciones son lo que hace de la comunidad de código abierto un lugar increíble para aprender, inspirarse y crear. Cualquier contribución que hagas se **agradece mucho**.

Si tienes una sugerencia para mejorarlo, haz un fork del repositorio y abre un pull request. También puedes abrir un issue con la etiqueta «enhancement».

Lee [`CONTRIBUTING.md`](CONTRIBUTING.md) para la instalación de desarrollo, las convenciones y lo que nunca se debe subir.

1. Haz un fork del proyecto
2. Crea tu rama (`git checkout -b feature/MiFuncion`)
3. Corre las pruebas (`./venv/bin/python -m pytest tests -q`)
4. Haz commit de tus cambios (`git commit -m 'Agrega MiFuncion'`)
5. Sube la rama (`git push origin feature/MiFuncion`)
6. Abre un pull request

### Principales contribuidores:

<a href="https://github.com/EnchulaT/orion-local-assistant/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=EnchulaT/orion-local-assistant" alt="imagen de contrib.rocks" />
</a>

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- LICENCIA -->
## Licencia

Distribuido bajo la licencia MIT. Ver [`LICENSE`](LICENSE) para más información.

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- CONTACTO -->
## Contacto

EnchulaT: [@EnchulaT](https://github.com/EnchulaT)

Enlace del proyecto: [https://github.com/EnchulaT/orion-local-assistant](https://github.com/EnchulaT/orion-local-assistant)

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- AGRADECIMIENTOS -->
## Agradecimientos

* [be-more-agent](https://github.com/brenpoly/be-more-agent) de [brenpoly](https://github.com/brenpoly): Orión empezó como fork de este agente de voz para Raspberry Pi y desde entonces se reescribió casi por completo
* [openWakeWord](https://github.com/dscripka/openWakeWord), [Silero VAD](https://github.com/snakers4/silero-vad), [Smart Turn](https://github.com/pipecat-ai/smart-turn), [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), [llama.cpp](https://github.com/ggml-org/llama.cpp) y [Piper](https://github.com/OHF-Voice/piper1-gpl)
* Los modelos Nemotron (NVIDIA), Tiny Aya (Cohere Labs), Bonsai y Qwen
* [Best-README-Template](https://github.com/othneildrew/Best-README-Template)

<p align="right">(<a href="#readme-top">volver arriba</a>)</p>

<!-- ENLACES E IMÁGENES -->
[tests-shield]: https://img.shields.io/github/actions/workflow/status/EnchulaT/orion-local-assistant/tests.yml?branch=main&style=for-the-badge&label=tests
[tests-url]: https://github.com/EnchulaT/orion-local-assistant/actions/workflows/tests.yml
[contributors-shield]: https://img.shields.io/github/contributors/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[contributors-url]: https://github.com/EnchulaT/orion-local-assistant/graphs/contributors
[forks-shield]: https://img.shields.io/github/forks/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[forks-url]: https://github.com/EnchulaT/orion-local-assistant/network/members
[stars-shield]: https://img.shields.io/github/stars/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[stars-url]: https://github.com/EnchulaT/orion-local-assistant/stargazers
[issues-shield]: https://img.shields.io/github/issues/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[issues-url]: https://github.com/EnchulaT/orion-local-assistant/issues
[license-shield]: https://img.shields.io/github/license/EnchulaT/orion-local-assistant.svg?style=for-the-badge
[license-url]: https://github.com/EnchulaT/orion-local-assistant/blob/main/LICENSE
[product-screenshot]: images/screenshot.png
[demo-gif]: images/demo.gif
[dashboard-screenshot]: images/dashboard.png
[Python-badge]: https://img.shields.io/badge/Python-3776AB?style=for-the-badge&logo=python&logoColor=white
[Python-url]: https://www.python.org/
[SQLite-badge]: https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white
[SQLite-url]: https://www.sqlite.org/
