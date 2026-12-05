"""Configuración del agente: DEFAULT_CONFIG (la lista completa de claves) mezclada con config.json.

Como el resultado siempre tiene todas las claves, el agente lee `config["clave"]` sin valor de
respaldo: el valor por defecto vive solo aquí (antes se repetía en cada `.get` y llegó a
contradecirse). Los módulos de audio/ sí usan `.get` con respaldo porque también se usan sueltos.
"""
import json
import os
import subprocess

CONFIG_FILE = "config.json"
# Lo de cada máquina (IP de la TV, micrófono...): encima de config.json y fuera de git.
CONFIG_LOCAL = "config.local.json"
FUENTE_AEC = "bmo_ec_source"

DEFAULT_CONFIG = {
    "text_model": "gemma3:1b",
    "vision_model": "gemma4:e2b",
    "voice_model": "piper/en_GB-semaine-medium.onnx",
    # Hablante dentro de un modelo multi-hablante de Piper (int). None = el único hablante,
    # o el por defecto del modelo. Ej.: es_ES-sharvard-medium tiene 1 = F (femenina).
    "voice_speaker": None,
    # Idioma de los fonemas de Piper (ej. "es-419"). None = el del .onnx.json de la voz. Sirve para
    # que una voz entrenada en inglés (la de BMO original, piper/bmo.onnx) lea español.
    "voice_espeak": None,
    # El primer fragmento de una respuesta puede cortarse en una coma si ya tiene estas palabras,
    # para que BMO empiece a hablar antes. 0 = solo oraciones completas.
    "tts_first_chunk_words": 6,
    # Si el LLM no empezó a hablar en estos ms (y no pidió un tool), BMO dice una frase corta
    # de espera ("A ver…"). Solo en la llamada que decide tools. 0 = desactivado.
    # Apagado por defecto: el LLM casi siempre tarda más de 600 ms, así que sonaba en cada
    # turno y se mezclaba con los sonidos de «pensando» (al usuario le resultó fastidioso).
    "bridge_after_ms": 0,
    # Motor de STT: "whisper", "parakeet" o "nemotron" (sherpa-onnx, CPU). Con los dos últimos,
    # whisper-server sigue arrancando como respaldo y para los turnos de confirmación (usan prompt).
    # Nemotron es streaming: transcribe mientras se graba (ver benchmarks/results/stt_corpus.md).
    "stt_engine": "whisper",
    "parakeet_dir": "models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8",
    "nemotron_dir": "models/sherpa-onnx-nemotron-3.5-asr-streaming-0.6b-560ms-int8-2026-06-11",
    "nemotron_idioma": "es",
    # Sonidos de «pensando» mientras el LLM trabaja (sounds/thinking_sounds). Con respuestas
    # rápidas apenas aportan y al usuario le resultan molestos.
    "thinking_sounds": True,
    # Nemotron empieza a oír este tiempo antes de la voz que confirma Silero (que la confirma tarde).
    # Medido con el endpointer real: 640 ms da WER 0,158 (whisper 0,151 en los mismos turnos);
    # 256 ms, 0,236; 1 s, 0,224.
    "nemotron_margen_ms": 640,
    # Si Nemotron deja el turno vacío, se reintenta con whisper solo si el pico del audio llega a
    # este nivel (0 = siempre). Con audio casi en silencio whisper solo inventa texto, en 3–24 s.
    "stt_respaldo_pico_min": 0.05,
    # Cancelación de eco con PipeWire (config/pipewire/bmo-echo-cancel.conf, ver README): el
    # micrófono lee de bmo_ec_source y el audio de BMO sale por bmo_ec_sink. Para barge-in
    # con parlantes. No cancela el audio de la TV.
    "aec_enabled": False,
    # TV Samsung (tools/mis_tools/control_tv.py), en config.local.json. tv_broadcast vacío = la IP
    # con .255 al final (red /24), para el Wake-on-LAN.
    "tv_ip": "",
    "tv_mac": "",
    "tv_broadcast": "",
    # Dispositivo de salida de sounddevice (None = el por defecto; "pulse" con aec_enabled).
    "output_device": None,
    "chat_memory": True,
    "chat_memory_turns": 2,
    "no_speech_timeout": 4.5,
    # Endpointer por energía (EnergyEndpointer / grabación sin bus): umbral de silencio (RMS),
    # cuánto silencio cierra el turno (s) y tope de grabación (s, también para whisper-cli).
    "silence_threshold": 0.0006,
    "silence_duration": 0.7,
    "max_record_time": 15.0,
    # Pi-era default assumed a dedicated small LCD run in kiosk mode. On a
    # normal desktop (with a WM you also use for everything else) forcing
    # fullscreen just leaves a huge empty/grey area around the 800x480
    # face, since the canvas itself is never resized to match. Default is
    # a normal, fixed-size window; set to true if you ever drive this from
    # a dedicated small screen again.
    "fullscreen": False,
    # "cara": ventanita pixel art abajo a la izquierda (cara/ventana.py, WebKitGTK con el Python
    # del sistema) y la ventana tkinter oculta; atajos por cara/control.py (SUPER+ALT+B/I/H en
    # cara/hyprland.conf). "tk": la ventana vieja de 800×480. Si la cara no arranca, se usa "tk".
    "interfaz": "cara",
    "camera_rotation": 0,
    "system_prompt_extras": "",
    "input_device": None,
    "input_sample_rate": None,
    # Speech-to-text (whisper.cpp). "stt_model" must be a MULTILINGUAL ggml
    # model (no ".en" in the filename) for "stt_language" to have any
    # effect — an ".en" model is English-only regardless of -l. Default
    # here is Spanish since that's the daily-use language; set to "auto"
    # to let whisper detect the language per-utterance (slightly slower,
    # useful if you regularly mix English/Spanish in the same session).
    "stt_model": "./whisper.cpp/models/ggml-base.bin",
    "stt_language": "es",
    # Biases whisper's decoder toward this vocabulary (proper nouns,
    # acronyms, common commands) without slowing anything down — this is
    # whisper.cpp's native "--prompt" flag, not an LLM call. Tune it to
    # whatever names/words you say most and whisper keeps mangling.
    "stt_initial_prompt": "BMO, Cali, Valle del Cauca, Universidad del Valle, Raspberry Pi, iPod, WhatsApp.",
    # Correcciones del STT: {"lo que oye": "lo que debe decir"}, por palabra completa y sin tildes
    # ni mayúsculas (core/correcciones.py). Lo tuyo va en config.local.json.
    "stt_correcciones": {},
    # How many silent RMS chunks (see silence_duration/chunk math below) at
    # the very start of a recording are spent measuring the room's ambient
    # noise floor, instead of comparing straight against "silence_threshold".
    # A fan, traffic, or a noisier mic can sit above a fixed 0.006 RMS at
    # rest — when that happens "silence" never triggers and recording runs
    # all the way to max_record_time, which is the most likely reason BMO
    # feels like it waits too long after you stop talking. 0.25s matches
    # the old fixed warmup, just used on purpose now instead of discarded.
    "noise_calibration_seconds": 0.25,
    # --- DEEP RESEARCH ---
    # Interruptor maestro: ponlo en false para volver EXACTAMENTE al
    # comportamiento anterior (solo search_web, 3 fuentes cortas, sin
    # detección de "investiga.../opiniones sobre..."). No hace falta tocar
    # código ni reinstalar nada para revertir.
    "deep_research_enabled": True,
    # Atajo de búsqueda (tools/web_search.SEARCH_SHORTCUT_PATTERNS): «noticias de…», «quién ganó…»,
    # «busca…» van directo a search_web sin esperar a que el LLM escriba la llamada (~3,5 s).
    "busqueda_atajo": True,
    # Tiempo máximo de cada búsqueda en DuckDuckGo (segundos).
    "search_timeout_s": 6,
    # Ciudad por defecto para «¿cómo está el clima?» (tool clima, Open-Meteo). Va en config.local.json.
    "ciudad": "",
    # Decir «Déjame buscar eso» (audio/frases_cache.FRASES_BUSQUEDA) al empezar search_web. Apagado
    # hasta instalar la voz de BMO entrenada.
    "aviso_busqueda": False,
    # Modo charla («BMO, hablemos»; core/charla.py, audio/hablante.py): escucha sin wake word en
    # tramos de charla_escucha_s y se apaga solo tras charla_inactividad_s sin un turno aceptado.
    # Un turno cuenta si tiene charla_palabras_min palabras, nivel ≥ charla_nivel_min (hablas cerca
    # del micrófono) y, con perfil de voz (scripts/perfil_voz.py), parecido ≥ charla_voz_min.
    "charla_inactividad_s": 120,
    "charla_escucha_s": 15,
    "charla_nivel_min": 0.04,
    "charla_voz_min": 0.65,
    "charla_palabras_min": 2,
    "charla_memoria_turnos": 6,
    "charla_modelo_voz": "models/hablante/wespeaker_en_voxceleb_resnet34.onnx",
    "charla_perfil_voz": "models/hablante/perfil.npy",
    # Puerta de voz tras el wake word: coseno mínimo con tu perfil para aceptar el turno; None = apagada
    # (medir el umbral con benchmarks/calibrar_hablante.py). Falla abierta: sin perfil o sin modelo, acepta.
    "voz_puerta_min": None,
    # Carpeta donde guardar el WAV y el texto de cada turno (corpus para mejorar el STT); "" = no guardar.
    "guardar_turnos_dir": "",
    # Segundos para contestar una pregunta de BMO sin wake word (context.preguntar).
    "pregunta_ventana_s": 20,
    # Recordatorios (tools/recordatorios.py): se guardan en recordatorios_archivo (fuera de git) y se
    # dicen cuando toca si estás frente al computador (core/presencia.py: mouse o ventana activa en
    # los últimos presencia_ausente_min minutos); si no, esperan a que vuelvas. resumen_del_dia: la
    # primera vez que apareces cada día, BMO dice lo de hoy y los pendientes.
    "recordatorios": True,
    "recordatorios_archivo": "recordatorios.json",
    # Al guardar un recordatorio, el LLM lo reescribe en una nota corta en segundo plano (el texto de las
    # regex se dice al instante y se queda si la síntesis falla).
    "recordatorios_sintetizar": True,
    "presencia_ausente_min": 5,
    "resumen_del_dia": True,
    # Cuántos resultados pedir a DDG (search_web pide 3 fijos).
    "deep_research_search_results": 8,
    # De esos resultados, a cuántos les baja la página completa (vía
    # trafilatura) en vez de quedarse con el snippet corto de DDG. Más alto
    # = mejor cobertura pero más lento (cada fetch es una request HTTP real).
    "deep_research_max_sources": 4,
    # Timeout por página individual. Si una tarda más que esto se descarta
    # (se usa su snippet corto como respaldo) en vez de colgar el turno.
    "deep_research_fetch_timeout": 5,
    # --- SISTEMA DE TOOLS GENERICO ---
    # Interruptor maestro: con true, los atajos por frase se leen del registro
    # de tools (cada tool trae las suyas) y se cargan automaticamente
    # tools/mis_tools/*.py y tools.yaml. Ponlo en false para volver EXACTAMENTE
    # al comportamiento anterior (atajos fijos de deep_research/open_youtube,
    # sin cargar tools de usuario). No hace falta tocar codigo para revertir.
    "generic_tools_enabled": True,
    # --- WAKE WORD PERSONAL ---
    # Cabeza entrenada con tu voz (benchmarks/entrenar_wakeword.py) sobre los
    # embeddings de openWakeWord: acepta «bmo», «hey bmo» y «oye bmo». Si el
    # archivo no existe (o "") se usa el wakeword.onnx original con umbral 0.5.
    "wake_word_head": "./models/wakeword_cabeza.npz",
    # null = los que se guardaron al entrenar (umbral 0.9, 3 fragmentos de 80 ms).
    "wake_word_threshold": None,
    "wake_word_frames": None,
    # Ignora el wake word si el pico de los últimos 2 s no llega a este nivel (0 = apagado).
    # La cabeza reconoce «bmo» sin importar el volumen y disparaba con voces lejanas (TV, otra
    # habitación): el turno siguiente era ruido y whisper inventaba texto. Positivos de
    # entrenamiento: pico ≥ 0,071; activaciones lejanas del log 2026-12-03: 0,008–0,07.
    "wake_word_pico_min": 0.05,
    # Fin de turno: "vad" = Silero VAD + Smart Turn (audio/endpointing.py);
    # cualquier otro valor = energía (EnergyEndpointer). Si falta un modelo, cae a energía.
    "endpointing": "vad",
    "vad_model": "models/silero_vad.onnx",
    "turn_model": "models/smart-turn-v3.onnx",
    # Umbral de voz de Silero: probabilidad por encima de la cual un frame cuenta como voz.
    "vad_threshold": 0.5,
    # Silencio mínimo tras la voz para consultar a Smart Turn (ms).
    "vad_min_silence_ms": 250,
    # Umbral de Smart Turn: probabilidad de turno completo para cerrar la grabación.
    "turn_threshold": 0.5,
    # Silencio máximo tras la voz: cierra aunque Smart Turn diga que el turno sigue abierto (ms).
    "turn_max_silence_ms": 1200,
    # Si lo que Nemotron ya transcribió termina a medias («…recuérdame que el viernes», «…y», «…de
    # la»), no se cierra el turno en la pausa: se espera hasta turn_max_silence_incompleta_ms.
    "turno_texto_incompleto": True,
    "turn_max_silence_incompleta_ms": 2500,
    # Interrupción mientras BMO habla: "off", "solo_wakeword" (decir «bmo» corta),
    # "audifonos" (además, voz sostenida) o "parlantes" (voz sostenida, más exigente).
    # "off" por defecto: con parlantes y sin cancelación de eco (aec_enabled), el vigilante oía a
    # BMO mismo y lo interrumpía solo (log real del 2026-12-02). La barra espaciadora sigue sirviendo.
    "barge_in": "off",
    # Tiempos del ducking: bajar el volumen, confirmar la voz y restaurarlo si no era nada (ms).
    "barge_in_duck_ms": 150,
    "barge_in_restore_ms": 800,
    # Voz sostenida para confirmar el corte (ms). None = automático: 350 ms, o 500 ms en "parlantes".
    "barge_in_confirm_ms": None,
    # Tras una respuesta, escuchar sin wake word durante estos segundos (0 = desactivado).
    # Desactivado por defecto: en esta casa Silero oye «voz» (TV, gente) 4–10 veces por minuto
    # en el ambiente, así que sin wake word BMO se pone a responderle a la TV en bucle.
    "follow_up_seconds": 0,
    # Prompt compacto: system, few-shots y descripciones de tools más cortos (menos tokens, el LLM
    # genera más rápido). Apagado: hay que medir que no baje la fidelidad (benchmark_tools.py).
    "prompt_compacto": False,
    # Memoria de largo plazo («recuerda que…», «qué sabes de mí», «olvida que…»), en memoria_larga.json.
    # Apagada: con false los tools ni se registran. Los datos entran al prompt al arrancar BMO.
    "memoria_larga": False,
    # Guarda los ~2 s de audio de cada activación en esta carpeta (ignorada
    # por git). Las falsas se mueven a benchmarks/wakeword/falsas/ y se
    # reentrena: así aprende de sus errores. "" = no guardar.
    "wake_word_save_activations": "./benchmarks/wakeword/activaciones",
    # --- PHONE BRIDGE ---
    # Servidor HTTP para (a) hablarle a BMO desde el celular y (b) el
    # puente de WhatsApp (webhook de notificaciones + tool send_whatsapp).
    # Requiere Flask (pip install flask --break-system-packages). Para
    # hablar desde el celular ADEMÁS hace falta HTTPS real -- los
    # navegadores bloquean el micrófono fuera de HTTPS/localhost -- vía
    # `tailscale cert <tu-hostname>.<tailnet>.ts.net`; sin eso el webhook
    # de WhatsApp funciona igual, pero el mic remoto no.
    "phone_server_enabled": True,
    "phone_server_port": 8420,
    "phone_tls_cert": "",
    "phone_tls_key": "",
    # Puerto donde escucha el bridge de Termux EN EL CELULAR (ver
    # phone/termux_bridge.py) -- lo usa send_whatsapp para pedirle al
    # teléfono que abra un chat con el mensaje precargado.
    "phone_bridge_port": 8421,
    # IP de Tailscale de TU celular (correr `tailscale status` en la
    # laptop y buscar el nombre del teléfono). Vacío = send_whatsapp
    # devuelve un error explicando qué falta en vez de fallar oscuro.
    "phone_tailscale_ip": "",
    # Nombre en minúscula -> número con código de país sin '+' ni espacios
    # (ej. "573001234567"). Permite decir "mandale a mama" en vez de
    # dictar el número completo cada vez.
    "whatsapp_contacts": {}
}


def _leer_json(ruta):
    """El dict de un JSON; si no se puede leer, avisa muy visible (antes era una línea que se perdía
    en el log) y devuelve {}."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print("=" * 70, flush=True)
        print(f"[CONFIG ERROR] No se pudo leer {ruta}: {e}", flush=True)
        print(f"[CONFIG ERROR] Sigo SIN lo que diga {ruta} (text_model por defecto: "
              f"'{DEFAULT_CONFIG['text_model']}'). Arregla el JSON (comas de más o de menos) y reinicia.",
              flush=True)
        print("=" * 70, flush=True)
        return {}


def load_config(ruta=CONFIG_FILE, local=None):
    """DEFAULT_CONFIG + config.json + config.local.json (por defecto, junto a `ruta`). El local es
    para lo de cada máquina y no se versiona."""
    if local is None:
        local = os.path.join(os.path.dirname(os.path.abspath(ruta)), CONFIG_LOCAL)
    config = DEFAULT_CONFIG.copy()
    for archivo in (ruta, local):
        if os.path.exists(archivo):
            config.update(_leer_json(archivo))
    return config


def existe_fuente_pulse(nombre):
    """¿Hay una fuente de audio con ese nombre en PipeWire/PulseAudio? (False si no hay pactl)."""
    try:
        salida = subprocess.run(["pactl", "list", "short", "sources"], capture_output=True, text=True,
                                timeout=3).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return any(linea.split("\t")[1:2] == [nombre] for linea in salida.splitlines())


def aplicar_aec(config):
    """Cancelación de eco: fija el origen y el destino de PulseAudio ANTES de abrir cualquier
    stream (el plugin «pulse» de ALSA los lee al abrir) y usa «pulse» como dispositivo."""
    if not config["aec_enabled"]:
        return
    if not existe_fuente_pulse(FUENTE_AEC):
        # Sin config/pipewire/bmo-echo-cancel.conf instalado, el micrófono no abriría.
        print(f"[AEC] No existe la fuente {FUENTE_AEC}: sigo sin cancelación de eco "
              "(cómo activarla: «Cancelación de eco» en el README).", flush=True)
        config["aec_enabled"] = False
        return
    os.environ["PULSE_SOURCE"] = FUENTE_AEC
    os.environ["PULSE_SINK"] = "bmo_ec_sink"
    config["input_device"] = config["input_device"] or "pulse"
    config["output_device"] = config["output_device"] or "pulse"
