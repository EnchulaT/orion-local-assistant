# =========================================================================
#  BMO: asistente de voz local (wake word -> STT -> LLM con tools -> TTS).
#  Fork personal de brenpoly/be-more-agent (MIT), adaptado a Linux x86_64.
# =========================================================================

import faulthandler
faulthandler.enable()  # si el proceso muere por una señal (segfault), deja la traza de cada hilo en el log
import atexit
import math
import os
import threading
import time
import tkinter as tk
import traceback
import warnings

import ollama
import sounddevice as sd

warnings.filterwarnings("ignore", category=RuntimeWarning, module="ddgs")

import tools
from tools.web_search import extract_deep_research_query, extract_youtube_query
from audio.transcripcion import Transcriptor
from core.corpus_turnos import guardar_turno
import audio.fast_wakeword as wakeword
from audio.fast_wakeword import WakeWordFeeder
from audio.wakeword_head import cargar_detector
from audio.bus import AudioBus
from audio.endpointing import EnergyEndpointer, cargar_endpointer_vad, FRAME_MS
from audio.vad import SileroVAD
from audio.barge_in import BargeInWatcher
from core.turnos import (MSG_CONFIRMACION_VENCIDA, BargeInDecider, BuzonAvisos, Confirmacion, PreguntaAbierta,
                         elegir_disparador, elegir_frase_puente, preroll_para, texto_para_memoria)
from core.charla import ModoCharla
from audio.frases_cache import FRASES_BUSQUEDA, FRASES_PUENTE
import audio.fast_recorder as recorder
import audio.fast_tts as fast_tts
from core import pantalla
from core.camara import Camara
from core.config import aplicar_aec, load_config

from core.alucinaciones import es_basura
from core.latency import TurnLatency, marcar
from core.state import BotStates
from core.timing import step_timer
from audio.device_utils import resolve_input_device
from cara.cliente import CaraBMO
from cara.control import ServidorControl
from gui.ventana_tk import VistaTk
from llm.client import ollama_chat_safe
from llm.contexto import preparar_llm
from llm.modelos import aviso_modelo_ausente, es_modelo_ausente, modelo_instalado
from llm.opciones import (OLLAMA_OPTIONS_CHAT, OLLAMA_OPTIONS_DEEP_RESEARCH, OLLAMA_OPTIONS_ROUTE,
                           OLLAMA_OPTIONS_VISION)
from llm.prompts import mensajes_resumen
from llm.stream_hablado import PuenteHablado, consumir_stream, encolar_frase
from llm.memory import load_chat_history, save_chat_history, contexto_reciente
from tools.resultados import interpretar as interpretar_resultado

# =========================================================================
# 1. CONFIGURACIÓN
# =========================================================================

MEMORY_FILE = "memory.json"
BMO_IMAGE_FILE = "current_image.jpg"
WAKE_WORD_MODEL = "./wakeword.onnx"     # modelo original (inglés, «hey bmo»): respaldo
WAKE_WORD_THRESHOLD = 0.5

greeting_sounds_dir = "sounds/greeting_sounds"
ack_sounds_dir = "sounds/ack_sounds"
thinking_sounds_dir = "sounds/thinking_sounds"

# Leer config.json no tiene efectos. Lo demás (avisos que consultan a Ollama, el micrófono, los tools
# del usuario y el system prompt) lo hace preparar() al arrancar, no al importar este módulo.
CURRENT_CONFIG = load_config()
TEXT_MODEL = CURRENT_CONFIG["text_model"]
VISION_MODEL = CURRENT_CONFIG["vision_model"]
INPUT_DEVICE_NAME = None
TOOLS, TOOL_FEW_SHOT, SYSTEM_PROMPT = [], [], ""


def avisar_si_no_hay_tools(model_name):
    """Aviso temprano si text_model no declara soporte de tools en `ollama show` (si Ollama no
    responde o no trae «capabilities», calla: _llamar_con_tools lo detecta igual en el primer turno)."""
    try:
        info = ollama.show(model_name)
        capabilities = info.get("capabilities") if isinstance(info, dict) else getattr(info, "capabilities", None)
    except Exception:
        return
    if capabilities is not None and "tools" not in capabilities:
        print("=" * 70, flush=True)
        print(f"[STARTUP WARNING] text_model '{model_name}' no declara 'tools': casi seguro no hace "
              f"tool calling nativo y hora/búsqueda/timers caerán a chat plano. Cambia text_model.", flush=True)
        print("=" * 70, flush=True)


def avisar_si_falta_vision(model_name):
    """Avisa al arrancar si el modelo de visión no está instalado (si Ollama no responde, calla)."""
    try:
        instalados = [m.model for m in ollama.list().models]
    except Exception:
        return
    if not modelo_instalado(model_name, instalados):
        print(f"[VISION] El modelo de visión '{model_name}' no está instalado: la cámara no "
              f"funcionará. Instálalo con: ollama pull {model_name}", flush=True)


def preparar():
    """Arranque: cancelación de eco, avisos de modelos, micrófono, tools y system prompt."""
    global INPUT_DEVICE_NAME, TOOLS, TOOL_FEW_SHOT, SYSTEM_PROMPT
    aplicar_aec(CURRENT_CONFIG)   # antes de abrir cualquier stream de audio
    avisar_si_no_hay_tools(TEXT_MODEL)
    avisar_si_falta_vision(VISION_MODEL)
    INPUT_DEVICE_NAME = resolve_input_device(CURRENT_CONFIG)
    if INPUT_DEVICE_NAME is not None:
        try:
            nombre = sd.query_devices(INPUT_DEVICE_NAME).get('name', INPUT_DEVICE_NAME)
            print(f"[AUDIO] Using input device: {nombre}", flush=True)
        except Exception:
            print(f"[AUDIO] Using input device index: {INPUT_DEVICE_NAME}", flush=True)
    TOOLS, TOOL_FEW_SHOT, SYSTEM_PROMPT = preparar_llm(CURRENT_CONFIG)


# =========================================================================
# 2. GUI CLASS
# =========================================================================

class BotGUI:
    vista = None     # CaraBMO o VistaTk: a dónde va el estado y el texto (ver _iniciar_vista)
    control = None   # ServidorControl de los atajos de teclado
    recordatorios = None   # tools.recordatorios.Vigilante (dice los recordatorios cuando tocan)
    cara_escondida = False   # «BMO, desaparece»: la cara solo sale mientras le hablas

    def __init__(self, master):
        self.master = master
        master.title("BMO")
        master.bind('<Escape>', lambda event=None: self.safe_exit())
        # Inputs
        master.bind('<Return>', self.handle_ptt_toggle)
        master.bind('<space>', self.handle_speaking_interrupt)
        atexit.register(self.safe_exit)
        
        # State
        self.current_state = BotStates.WARMUP
        self.current_volume = 0 
        
        self.permanent_memory = self.load_chat_history()
        self.session_memory = []
        self.thinking_sound_active = threading.Event()
        
        self.last_ptt_time = 0 
        self.ptt_event = threading.Event()       
        self.recording_active = threading.Event() 
        self.interrupted = threading.Event() 
        self.turn_latency = None
        
        self.tts_queue = []          
        self.tts_queue_lock = threading.Lock()
        # Avisos de otros hilos (timer): si llegan en medio de un turno, se dicen al terminarlo.
        self.avisos = BuzonAvisos(self._decir_aviso) 
        self.tts_thread = None       
        self.tts_active = threading.Event()
        # Ganancia del TTS (ducking durante un posible barge-in) y lo dicho en el turno actual.
        self.tts_gain = 1.0
        self.dicho_en_turno = []
        # Vigilante de barge-in (None = desactivado) y si la última vuelta dejó respuesta.
        self.barge_watcher = None
        self._hubo_respuesta = False
        self._ultima_frase_puente = None
        self._ultima_frase_busqueda = None
        self.current_audio_process = None 
        self.exiting = False

        # whisper-server persistente (audio.stt_whisper): lo levanta warm_up_logic(); mientras
        # tanto transcribe() cae a whisper-cli por turno.
        self.config = CURRENT_CONFIG
        # whisper siempre (respaldo y confirmaciones); Parakeet o Nemotron según stt_engine, que se
        # cargan en warm_up_logic, fuera del hilo de la GUI.
        self.transcriptor = Transcriptor(CURRENT_CONFIG)
        self.stt = self.transcriptor.whisper
        # Bus de audio compartido: lo abre warm_up_logic() (_iniciar_bus_audio).
        self.audio_bus = None
        self.wake_feeder = None

        self.camara = Camara(rotacion=CURRENT_CONFIG["camera_rotation"], archivo=BMO_IMAGE_FILE)

        # Apagar / reiniciar / suspender esperan un «sí» (ver core.turnos.Confirmacion).
        self.confirmacion = Confirmacion()
        # Una pregunta de BMO que se contesta sin wake word (tools: context.preguntar).
        self.pregunta = PreguntaAbierta()
        # «BMO, hablemos»: escucha sin wake word hasta «chao BMO» o charla_inactividad_s sin hablarle.
        self.charla = ModoCharla(CURRENT_CONFIG["charla_inactividad_s"])
        self.filtro_charla = None   # audio.hablante.FiltroCharla, se carga la primera vez
        self.puerta_voz = None      # audio.hablante.PuertaVoz (voz_puerta_min), se carga la primera vez

        # Whether TEXT_MODEL actually supports Ollama's native tools=
        # parameter. Starts True (optimistic); chat_and_respond flips it to
        # False the first time Ollama rejects the call with "does not
        # support tools", so a misconfigured/incompatible model degrades to
        # plain chat instead of throwing "¡Se colgó el cerebro!" on every turn.
        self.tools_supported = True

        # --- WAKE WORD INITIALIZATION ---
        print("[INIT] Loading Wake Word...", flush=True)
        self.oww_model, self.wake_threshold = cargar_detector(CURRENT_CONFIG, WAKE_WORD_MODEL, WAKE_WORD_THRESHOLD)

        self.vista = None
        self.control = None
        self._iniciar_vista()
        self._latido()
        if CURRENT_CONFIG["recordatorios"]:
            self.recordatorios = tools.recordatorios.iniciar(self)

        threading.Thread(target=self.safe_main_execution, daemon=True).start()

    def _latido(self):
        """Mientras tkinter espera eventos, el hilo principal está en C y Python no atiende señales:
        sin algo periódico, Ctrl+C (o el SIGINT de `timeout`) no cerraba a BMO con la cara activa.
        Antes lo hacía de rebote la animación de la ventana tk, aun oculta."""
        self.master.after(250, self._latido)

    def _iniciar_vista(self):
        """Interfaz "cara": ventanita aparte + atajos por socket, y la raíz de tkinter queda oculta
        (su bucle sigue: todo el agente usa master.after). Con "tk", o si la cara no arranca, la
        ventana tkinter clásica."""
        if CURRENT_CONFIG["interfaz"] == "cara":
            cara = CaraBMO()
            if cara.iniciar():
                self.vista = cara
                self.master.withdraw()
                try:
                    self.control = ServidorControl({
                        "ptt": lambda: self.master.after(0, self.handle_ptt_toggle),
                        "interrumpir": lambda: self.master.after(0, self.handle_speaking_interrupt),
                        "esconder": cara.alternar_escondida,
                    }).iniciar()
                except OSError as e:
                    print(f"[CONTROL] Sin atajos de teclado: {e}", flush=True)
                return
            print("[CARA] Se usa la ventana tkinter.", flush=True)
        self.vista = VistaTk(self.master, fullscreen=bool(CURRENT_CONFIG["fullscreen"]), al_salir=self.safe_exit)

    # --- HELPERS ---

    def safe_exit(self):
        if self.exiting:
            return
        self.exiting = True
        print("\n--- SHUTDOWN SEQUENCE ---", flush=True)

        # Deja que el hilo de audio (_listen_loop / record_voice_*) note self.exiting
        # y cierre su propio sd.InputStream desde dentro. Forzar el cierre desde este
        # hilo mientras el otro está bloqueado en stream.read() causa un segfault
        # (condición de carrera a nivel de PortAudio/C). El sd.stop() de abajo queda
        # solo como red de seguridad.
        if self.barge_watcher is not None:
            self.barge_watcher.stop()
        if self.audio_bus is not None:
            self.audio_bus.stop()
        time.sleep(0.2)

        if self.current_audio_process:
            try:
                self.current_audio_process.terminate()
                self.current_audio_process.wait(timeout=1)
            except Exception:
                pass

        self.stt.stop_server()
        fast_tts.shutdown()

        self.recording_active.clear()
        self.thinking_sound_active.clear()
        self.tts_active.clear() 
        
        self.save_chat_history()

        if self.control is not None:
            self.control.cerrar()
        if self.vista is not None:
            self.vista.cerrar()

        try:
            ollama.generate(model=TEXT_MODEL, prompt="", keep_alive=0)
        except Exception:
            pass
        try:
            sd.stop()
        except Exception:
            pass

        try:
            self.master.quit()
        except Exception:
            pass
        
    def handle_ptt_toggle(self, event=None):
        current_time = time.time()
        if current_time - self.last_ptt_time < 0.5: 
            return 
        self.last_ptt_time = current_time

        if self.recording_active.is_set():
            print("[PTT] Toggle OFF", flush=True)
            self.recording_active.clear() 
        else:
            if self.current_state == BotStates.IDLE:
                print("[PTT] Toggle ON", flush=True)
                self.recording_active.set() 
                self.ptt_event.set()

    def handle_speaking_interrupt(self, event=None):
        if self.current_state == BotStates.SPEAKING or self.current_state == BotStates.THINKING:
            self.interrumpir("tecla")

    def interrumpir(self, motivo):
        """Corta la respuesta en curso: vacía la cola de TTS, mata el audio y ajusta la memoria."""
        print(f"[BARGE-IN] {motivo}", flush=True)
        self.interrupted.set()
        self.thinking_sound_active.clear()
        with self.tts_queue_lock:
            self.tts_queue.clear()
        if self.current_audio_process:
            try: self.current_audio_process.terminate()
            except Exception:
                pass
        self.tts_gain = 1.0
        self._ajustar_memoria_por_interrupcion()
        self.set_state(BotStates.IDLE, "Interrumpido.")

    def _esperar_tts_callado(self, timeout):
        """Espera (como mucho `timeout` s) a que el TTS en curso termine de cortarse."""
        limite = time.monotonic() + timeout
        while self.tts_active.is_set() and time.monotonic() < limite:
            time.sleep(0.02)

    def _guardar_respuesta_asistente(self, texto):
        """Guarda la respuesta en memoria; si se interrumpió, solo lo dicho (y nada si no dijo nada)."""
        contenido = texto_para_memoria(texto, self.dicho_en_turno, self.interrupted.is_set())
        if contenido:
            self.session_memory.append({"role": "assistant", "content": contenido})

    def _ajustar_memoria_por_interrupcion(self):
        """Si la última respuesta quedó a medias, guarda solo lo que se llegó a decir."""
        if self.session_memory and self.session_memory[-1].get("role") == "assistant":
            contenido = texto_para_memoria(self.session_memory[-1]["content"], self.dicho_en_turno, True)
            if contenido:
                self.session_memory[-1]["content"] = contenido
            else:
                self.session_memory.pop()  # no alcanzó a decir nada: el turno queda sin respuesta

    def set_state(self, state, msg="", cam_path=None):
        if msg:
            print(f"[STATE] {state.upper()}: {msg}", flush=True)
        self.current_state = state
        self.vista.estado(state, msg, cam_path)

    # =========================================================================
    # 3. ACTION ROUTER
    # =========================================================================
    
    def execute_action_and_get_result(self, tool_name, args=None):
        """Ejecuta un tool; las búsquedas y los timers además se muestran en la vista."""
        nombre = tools.nombre_canonico(tool_name)
        busca = nombre in ("search_web", "deep_research")
        if busca:
            self.vista.buscar((args or {}).get("query") or "")
            if nombre == "search_web" and CURRENT_CONFIG["aviso_busqueda"]:
                self._avisar_busqueda()
        try:
            resultado = tools.execute_tool(tool_name, args=args, context=self)
        finally:
            if busca:
                self.vista.fin_busqueda()
        if nombre == "set_timer" and str(resultado).startswith("TIMER_RESULT::"):
            self.vista.timer((args or {}).get("seconds") or 0)
        return resultado

    # =========================================================================
    # 4. CORE LOGIC
    # =========================================================================

    def safe_main_execution(self):
        try:
            self.warm_up_logic()
            self.tts_active.set()
            self.tts_thread = threading.Thread(target=self._tts_worker, daemon=True)
            self.tts_thread.start()
            
            while True:
                # Fin del turno anterior: los avisos que llegaron mientras tanto (timer) se dicen ya.
                if self.avisos.terminar_turno():
                    self.wait_for_tts()
                # Una pregunta sin contestar se descarta aquí: si no, secuestraba la orden siguiente
                # (sin relación) como si fuera una respuesta tardía.
                if self.confirmacion.vencida():
                    self.confirmacion.descartar()
                    self._say(MSG_CONFIRMACION_VENCIDA, log_as_assistant=False)
                    self._cerrar_turno()
                    continue
                if self.pregunta.vencida():
                    self.pregunta.descartar()
                if self.charla.vencida():
                    self.charla.desactivar()
                    self._say("Me quedo callado. Dime BMO cuando me necesites.", log_as_assistant=False)
                    self._cerrar_turno()
                    continue

                motivo_barge = None
                evento_barge = self.barge_watcher is not None and self.barge_watcher.evento.is_set()
                disparo = elegir_disparador(
                    self.confirmacion.pendiente(),
                    evento_barge,
                    float(CURRENT_CONFIG["follow_up_seconds"] or 0),
                    self._hubo_respuesta,
                    pregunta_pendiente=self.pregunta.pendiente(),
                    charla=self.charla.activa,
                )
                if self.exiting:
                    break
                if disparo in ("CONFIRM", "PREGUNTA", "CHARLA"):
                    # Sin wake word: acabamos de preguntar algo, o estamos charlando.
                    trigger_source = disparo
                elif disparo == "BARGE":
                    # El vigilante ya interrumpió la respuesta: escuchar de inmediato.
                    motivo_barge = self.barge_watcher.motivo
                    self.barge_watcher.evento.clear()
                    # `interrupted` sigue activa mientras se graba: el TTS cortado la necesita
                    # para callarse. Se baja después de grabar (ver más abajo).
                    trigger_source = "BARGE"
                elif disparo == "FOLLOW":
                    trigger_source = "FOLLOW"
                else:
                    self._hubo_respuesta = False
                    if self.cara_escondida:
                        self.vista.esconder(True)
                    trigger_source = self.detect_wake_word_or_ptt()
                    if trigger_source == "EXIT" or self.exiting:
                        break
                    if self.cara_escondida:
                        self.vista.esconder(False)      # lo llamaste: sale mientras te atiende
                    if self.interrupted.is_set():
                        self.interrupted.clear()
                        self.set_state(BotStates.IDLE, "Reiniciando...")
                        continue

                self.avisos.empezar_turno()
                if self.recordatorios:
                    self.recordatorios.usuario_hablo()
                if trigger_source == "CONFIRM":
                    self.set_state(BotStates.LISTENING, f"¡Confirma! (~{self.confirmacion.segundos_restantes()}s)")
                elif trigger_source == "CHARLA":
                    self.set_state(BotStates.LISTENING, "Charlando...")
                elif trigger_source in ("FOLLOW", "PREGUNTA"):
                    self.set_state(BotStates.LISTENING, "Te sigo escuchando...")
                else:
                    self.set_state(BotStates.LISTENING, "¡Te escucho!")
                
                self.turn_latency = TurnLatency()
                self.dicho_en_turno = []
                self.tts_gain = 1.0
                audio_file = None
                if trigger_source == "PTT":
                    audio_file = self.record_voice_ptt()
                else:
                    if trigger_source == "CONFIRM":
                        no_speech_timeout = float(self.confirmacion.ventana_s)
                    elif trigger_source == "PREGUNTA":
                        no_speech_timeout = self.pregunta.ventana_s
                    elif trigger_source == "CHARLA":
                        no_speech_timeout = float(CURRENT_CONFIG["charla_escucha_s"])
                    elif trigger_source == "FOLLOW":
                        no_speech_timeout = float(CURRENT_CONFIG["follow_up_seconds"])  # > 0: si no, no habría FOLLOW
                    else:
                        no_speech_timeout = float(CURRENT_CONFIG["no_speech_timeout"])
                    preroll_s = preroll_para(trigger_source, motivo_barge, self._barge_confirm_ms())
                    audio_file = self.record_voice_adaptive(
                        no_speech_timeout=no_speech_timeout, preroll_s=preroll_s)
                if trigger_source == "BARGE":
                    # Antes se bajaba la bandera al instante y la frase que sonaba seguía
                    # hasta el final (7,9 s en un log real), encima de lo que decía el usuario.
                    self._esperar_tts_callado(2.0)
                    self.interrupted.clear()
                
                if not audio_file and trigger_source == "CHARLA":
                    self.turn_latency = None
                    continue            # nadie habló: se sigue escuchando hasta charla_inactividad_s
                if not audio_file and trigger_source == "PREGUNTA":
                    self.pregunta.descartar()
                if not audio_file: 
                    self.set_state(BotStates.IDLE, "No escuché nada.")
                    self._hubo_respuesta = False
                    self.turn_latency = None
                    continue
                
                # En un turno de confirmación, sesga whisper hacia el
                # vocabulario pequeño que realmente esperamos (sí/no/etc.)
                # en vez del stt_initial_prompt genérico de config.json.
                # Los clips de 1 palabra son el peor caso para STT (sin
                # contexto para desambiguar) -- así fue como un "sí" claro
                # se transcribió como "C." en pruebas reales.
                confirm_prompt = (
                    "sí, no, confirmo, cancela, dale, hazlo"
                    if trigger_source == "CONFIRM" else None
                )
                if trigger_source in ("WAKE", "BARGE") and CURRENT_CONFIG["voz_puerta_min"] is not None:
                    if not self._aceptar_voz_puerta(audio_file):
                        self.transcriptor.descartar_oyente()
                        self.set_state(BotStates.IDLE, "")
                        self.turn_latency = None
                        continue
                user_text = self.transcriptor.transcribir(audio_file, prompt_confirmacion=confirm_prompt)
                marcar(self, "stt_listo")
                if trigger_source == "CHARLA" and not self._aceptar_en_charla(audio_file, user_text):
                    self.turn_latency = None
                    continue
                if not user_text or es_basura(user_text):
                    self.set_state(BotStates.IDLE, "No entendí eso.")
                    self._hubo_respuesta = False
                    self.turn_latency = None
                    continue
                if trigger_source != "CONFIRM" and CURRENT_CONFIG["guardar_turnos_dir"]:
                    guardar_turno(CURRENT_CONFIG["guardar_turnos_dir"], audio_file, user_text,
                                  self.transcriptor.ultimo_motor or "desconocido")
                
                self.vista.texto_usuario(user_text)
                self.interrupted.clear()
                self.chat_and_respond(user_text, img_path=None)
                self._hubo_respuesta = True
                self.wait_for_tts()
                if self.interrupted.is_set() or (
                    self.barge_watcher is not None and self.barge_watcher.evento.is_set()
                ):
                    self._ajustar_memoria_por_interrupcion()
                if self.turn_latency is not None:
                    print(self.turn_latency.linea_log(), flush=True)
                self.turn_latency = None
                    
        except Exception as e:
            traceback.print_exc()
            self.set_state(BotStates.ERROR, f"Error fatal: {str(e)[:40]}")

    def warm_up_logic(self):
        self.set_state(BotStates.WARMUP, "Calentando el cerebro...")

        # El arranque de whisper-server (hasta WHISPER_SERVER_STARTUP_TIMEOUT,
        # sobre todo compilando shaders Vulkan la primera vez) y el warmup de
        # Ollama (hasta ~35s en frío, ver [TIMING] en logs reales) son dos
        # procesos completamente independientes -- uno habla con el server de
        # whisper.cpp, el otro con el server de Ollama. Antes se esperaban en
        # serie (uno después del otro), pagando la SUMA de ambos peores casos
        # (hasta ~80s) antes de que el agente pudiera escuchar. No hay ninguna
        # dependencia entre ellos, así que whisper-server arranca en un hilo
        # de fondo mientras el hilo principal hace la llamada de warmup a
        # Ollama, y se hace join() antes de seguir -- la espera total pasa a
        # ser max(a, b) en vez de a + b.
        whisper_thread = threading.Thread(target=self.stt.start_server, daemon=True)
        whisper_thread.start()
        piper_thread = threading.Thread(target=fast_tts.warm_up, args=(CURRENT_CONFIG,), daemon=True)
        piper_thread.start()

        try:
            # ollama.generate(prompt="") solo carga los pesos en memoria --
            # con prompt vacío no hay ningún forward pass real, así que
            # nunca ejercita el camino de cómputo real (en este equipo,
            # sobre la iGPU vía Vulkan). Eso dejaba la compilación de
            # shaders/kernels de la PRIMERA llamada real para la primera
            # pregunta del usuario: 35-36s medidos en logs [TIMING] reales
            # (dos sesiones distintas), contra 1.6-3.4s en todas las
            # llamadas siguientes -- el mismo fenómeno de "primer load" que
            # ya documentamos para whisper-server (ver
            # WHISPER_SERVER_STARTUP_TIMEOUT más arriba), pero sin cubrirlo
            # aquí.
            #
            # Fix: calentar con una llamada REPRESENTATIVA de la real --
            # mismo system prompt + TOOL_FEW_SHOT + tools=TOOLS + las
            # mismas OLLAMA_OPTIONS_ROUTE que usa chat_and_respond() -- y
            # descartar la respuesta. El único propósito es pagar ese costo
            # de compilación aquí, durante "Calentando el cerebro" (donde
            # ya estás esperando de todas formas), en vez de en la primera
            # pregunta real.
            warmup_messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                *TOOL_FEW_SHOT,
                {"role": "user", "content": "Hola"},
            ]
            with step_timer(f"Warmup LLM, llamada real (tools, {TEXT_MODEL})"):
                ollama_chat_safe(
                    model=TEXT_MODEL,
                    messages=warmup_messages,
                    tools=TOOLS,
                    stream=False,
                    options=OLLAMA_OPTIONS_ROUTE,
                )
        except Exception as e:
            print(f"Failed to warm up {TEXT_MODEL}: {e}", flush=True)

        whisper_thread.join()
        piper_thread.join()
        self._iniciar_bus_audio()
        self._iniciar_barge_in()
        self.transcriptor.cargar_alterno()
        # Precarga Smart Turn y deja el aviso de fallback (si falta un modelo) al arrancar.
        self._crear_endpointer(float(CURRENT_CONFIG["no_speech_timeout"]))
        self.play_sound(self.get_random_sound(greeting_sounds_dir))
        print("Models loaded.", flush=True)

    def _barge_confirm_ms(self):
        """Voz sostenida para confirmar un corte: configurable; automático según el modo."""
        valor = CURRENT_CONFIG["barge_in_confirm_ms"]
        if valor is not None:
            return float(valor)
        return 500.0 if CURRENT_CONFIG["barge_in"] == "parlantes" else 350.0

    def _nuevo_modelo_wake(self):
        """Un modelo de wake word nuevo (estado propio) para el vigilante de barge-in."""
        modelo, _ = cargar_detector(CURRENT_CONFIG, WAKE_WORD_MODEL, WAKE_WORD_THRESHOLD, avisar=False)
        if modelo is None:
            print("[BARGE-IN] No se pudo crear el modelo de wake word del vigilante.", flush=True)
        return modelo

    def _iniciar_barge_in(self):
        """Arranca el vigilante de barge-in si hay bus y el modo no es "off"."""
        modo = str(CURRENT_CONFIG["barge_in"])
        if modo == "off":
            return
        vad = None
        if modo in ("audifonos", "parlantes"):
            ruta_vad = CURRENT_CONFIG["vad_model"]
            if os.path.exists(ruta_vad):
                vad = SileroVAD(ruta_vad, threshold=CURRENT_CONFIG["vad_threshold"])
            else:
                print(f"[BARGE-IN] Falta {ruta_vad}; bajo a solo_wakeword.", flush=True)
                modo = "solo_wakeword"
        feeder = None
        if self.oww_model is not None:
            modelo = self._nuevo_modelo_wake()
            if modelo is not None:
                feeder = WakeWordFeeder(modelo, self.wake_threshold,
                                        pico_min=CURRENT_CONFIG["wake_word_pico_min"] or 0)
        def frames(ms):
            return max(1, math.ceil(float(ms) / FRAME_MS))
        decider = BargeInDecider(
            duck_frames=frames(CURRENT_CONFIG["barge_in_duck_ms"]),
            confirm_frames=frames(self._barge_confirm_ms()),
            restore_frames=frames(CURRENT_CONFIG["barge_in_restore_ms"]),
        )
        carpeta = CURRENT_CONFIG["wake_word_save_activations"] or ""
        self.barge_watcher = BargeInWatcher(
            self, self.audio_bus, modo, vad, feeder, decider,
            carpeta_activaciones=os.path.join(carpeta, "barge") if carpeta else "")
        self.barge_watcher.start()
        print(f"[BARGE-IN] Modo '{modo}' activo.", flush=True)

    def _iniciar_bus_audio(self, intentos=3):
        """Abre el AudioBus: el único camino del micrófono (wake word, grabación y barge-in lo comparten).
        Si no abre tras unos intentos, el agente no puede escuchar y se detiene con el motivo."""
        for intento in range(1, intentos + 1):
            bus = AudioBus(device=INPUT_DEVICE_NAME, preferred_rate=CURRENT_CONFIG["input_sample_rate"])
            if bus.start():
                break
            print(f"[AUDIO] No se pudo abrir el micrófono (intento {intento}/{intentos}): {bus.error}", flush=True)
            time.sleep(2)
        else:
            raise RuntimeError(f"sin micrófono ({bus.error}); revisa input_device en config.json")
        self.audio_bus = bus
        if self.oww_model is not None:
            self.wake_feeder = WakeWordFeeder(self.oww_model, self.wake_threshold,
                                              pico_min=CURRENT_CONFIG["wake_word_pico_min"] or 0)
        print("[AUDIO] Bus de audio activo.", flush=True)

    def _crear_endpointer(self, no_speech_timeout):
        """Endpointer del turno: VAD + Smart Turn si está activado y hay modelos; si no, energía."""
        if CURRENT_CONFIG["endpointing"] == "vad":
            endpointer = cargar_endpointer_vad(CURRENT_CONFIG, no_speech_timeout)
            if endpointer is not None:
                return endpointer
        return EnergyEndpointer(CURRENT_CONFIG, no_speech_timeout)

    def detect_wake_word_or_ptt(self):
        return wakeword.detect_wake_word_or_ptt_bus(
            self, self.audio_bus, self.wake_feeder,
            carpeta_activaciones=CURRENT_CONFIG["wake_word_save_activations"] or "")

    def record_voice_adaptive(self, filename="input.wav", no_speech_timeout=None, preroll_s=0.3):
        nst = float(no_speech_timeout if no_speech_timeout is not None else CURRENT_CONFIG["no_speech_timeout"])
        oyente = self.transcriptor.nuevo_oyente()
        endpointer = self._crear_endpointer(nst)
        if oyente is not None and CURRENT_CONFIG["turno_texto_incompleto"] and hasattr(endpointer, "texto_parcial"):
            endpointer.texto_parcial = oyente.parcial
        ruta = recorder.record_from_bus(self, self.audio_bus, endpointer, CURRENT_CONFIG,
                                        filename, preroll_s=preroll_s, oyente=oyente,
                                        oyente_margen_frames=round(float(CURRENT_CONFIG["nemotron_margen_ms"]) / 32))
        self.transcriptor.guardar_oyente(oyente, bool(ruta))
        return ruta

    def record_voice_ptt(self, filename="input.wav"):
        return recorder.record_voice_ptt_bus(self, self.audio_bus, filename)

    def _decir_aviso(self, msg):
        """Dice un aviso fuera de turno: sonido de atención y el texto por la cola del TTS."""
        with self.tts_queue_lock:
            self.tts_queue.append(msg)
        self.play_sound(self.get_random_sound(ack_sounds_dir))

    def capture_image(self):
        self.set_state(BotStates.CAPTURING, "Observando...")
        return self.camara.capturar()

    # =========================================================================
    # 5. CHAT & RESPOND
    # =========================================================================

    def _say(self, text, img_path=None, log_as_assistant=True):
        """Speak `text` right now: pushes it to the on-screen log + TTS
        queue. Small helper so every response branch below doesn't repeat
        the same four lines."""
        self.thinking_sound_active.clear()
        self.set_state(BotStates.SPEAKING, "Hablando...", cam_path=img_path)
        self.vista.inicio_respuesta()
        self.vista.respuesta(text)
        self.vista.fin_respuesta()
        with self.tts_queue_lock:
            self.tts_queue.append(text)
        if log_as_assistant:
            self._guardar_respuesta_asistente(text)

    def _decir_frase_puente(self):
        """Corta el sonido de pensar y encola una frase de espera (la llama PuenteHablado)."""
        self.thinking_sound_active.clear()
        frase = elegir_frase_puente(FRASES_PUENTE, self._ultima_frase_puente)
        self._ultima_frase_puente = frase
        print(f"[PUENTE] {frase}", flush=True)
        encolar_frase(self, frase)

    def _avisar_busqueda(self):
        """«Déjame buscar eso»: llena el silencio de la búsqueda (sin repetir la anterior)."""
        self.thinking_sound_active.clear()
        frase = elegir_frase_puente(FRASES_BUSQUEDA, self._ultima_frase_busqueda)
        self._ultima_frase_busqueda = frase
        print(f"[BUSQUEDA] Aviso: {frase}", flush=True)
        encolar_frase(self, frase)

    def _stream_llm_to_tts(self, model_name, messages, options, img_path=None, tools_arg=None):
        """Ejecuta ollama_chat_safe(..., stream=True) enviando oraciones completas al TTS en tiempo real.

        Si `tools_arg` se pasa y el modelo emite `tool_calls`, devuelve `(tool_calls, None)` sin hablar.
        En caso contrario, devuelve `(None, full_text)`.
        """
        call_kwargs = dict(
            model=model_name,
            messages=messages,
            stream=True,
            options=options,
        )
        if tools_arg:
            call_kwargs["tools"] = tools_arg

        stream = ollama_chat_safe(**call_kwargs)
        puente = None
        bridge_ms = int(CURRENT_CONFIG["bridge_after_ms"] or 0)
        if tools_arg and bridge_ms > 0:
            puente = PuenteHablado(self, bridge_ms / 1000.0)
            puente.iniciar()
        try:
            return consumir_stream(self, stream, tools_arg=tools_arg, tools_conocidas=TOOLS, img_path=img_path,
                                   puente=puente, primeras_palabras=int(CURRENT_CONFIG["tts_first_chunk_words"] or 0))
        finally:
            if puente is not None:
                puente.cancelar()

    def _handle_tool_result(self, tool_name, args, text, img_path=None):
        """Ejecuta un tool call (por atajo o por LLM) y responde según lo que devuelva
        (ver tools/resultados.py)."""
        self.session_memory.append({"role": "user", "content": text})
        with step_timer(f"Tool call ({tool_name})"):
            resultado = interpretar_resultado(self.execute_action_and_get_result(tool_name, args))

        if resultado.tipo == "camara":
            new_img_path = self.capture_image()
            if new_img_path:
                self.chat_and_respond(text, img_path=new_img_path)
                return
            self._say("No pude tomar la foto.", img_path=img_path, log_as_assistant=False)
        elif resultado.tipo == "pantalla":
            captura = pantalla.capturar()
            if captura:
                self.set_state(BotStates.THINKING, "Mirando tu pantalla...")
                self._responder_con_vision(text, captura, es_pantalla=True)
                return
            self._say("No pude ver la pantalla.", log_as_assistant=False)
        elif resultado.tipo == "confirmar":
            friendly = {
                "system_shutdown": "apague el computador",
                "system_reboot": "reinicie el computador",
                "system_suspend": "ponga el computador a dormir",
            }.get(resultado.valor, resultado.valor)
            self._say(
                f"¿Seguro que quieres que {friendly}? Di 'sí' dentro de "
                f"{self.confirmacion.ventana_s} segundos para confirmar.",
                img_path=img_path, log_as_assistant=False,
            )
            self.wait_for_tts()
            self.confirmacion.pedir(resultado.valor)   # la ventana corre desde que terminó la pregunta
            self.set_state(BotStates.IDLE, "Listo")
            return
        elif resultado.tipo == "decir":
            self._say(resultado.valor, img_path=img_path, log_as_assistant=False)
        elif resultado.tipo in ("resumir", "resumir_profundo"):
            profundo = resultado.tipo == "resumir_profundo"
            self.set_state(BotStates.THINKING, "Investigando a fondo..." if profundo else "Leyendo...")
            self.thinking_sound_active.set()
            with step_timer(f"LLM resumen de resultados ({TEXT_MODEL})"):
                _, final_text = self._stream_llm_to_tts(
                    TEXT_MODEL, mensajes_resumen(resultado.valor, text, profundo),
                    OLLAMA_OPTIONS_DEEP_RESEARCH if profundo else OLLAMA_OPTIONS_CHAT, img_path=img_path)
            if final_text:
                self._guardar_respuesta_asistente(final_text)

        self._cerrar_turno()

    # --- Un turno: chat_and_respond prueba los manejadores en orden; el primero que se encarga gana ---

    _FRASES_BORRAR_MEMORIA = ("forget everything", "reset memory", "olvida todo", "olvida la memoria",
                              "borra la memoria", "borra todo", "reinicia la memoria")

    def chat_and_respond(self, text, img_path=None):
        manejadores = (
            ("confirmacion", self._turno_confirmacion),   # antes que nada (ni despierta al LLM)
            ("pregunta", self._turno_pregunta),
            (None, self._turno_borrar_memoria),
            ("atajo", self._turno_atajo),
            ("llm", self._turno_llm),                     # siempre se encarga
        )
        try:
            for ruta, manejar in manejadores:
                if manejar(text, img_path):
                    if ruta and self.turn_latency:
                        self.turn_latency.set_ruta(ruta)
                    return
        except Exception as e:
            # Un fallo de un turno (Ollama caído, un tool roto...) no puede cortar el bucle principal:
            # BMO se queda en ERROR y vuelve a escuchar. Antes solo lo atrapaba el camino del LLM, y un
            # resumen de búsqueda fallido por atajo dejaba al agente sordo hasta reiniciar (issue #1).
            traceback.print_exc()
            self.thinking_sound_active.clear()
            self.set_state(BotStates.ERROR, f"¡Se colgó el cerebro! ({str(e)[:40]})")

    def preguntar(self, responder, ventana_s=None):
        """Para los tools: lo próximo que digas (sin wake word) lo contesta `responder(texto)`, que
        devuelve lo que BMO dice (o False si no era una respuesta y el turno sigue normal)."""
        self.pregunta.abrir(responder, ventana_s or CURRENT_CONFIG["pregunta_ventana_s"])

    def _aceptar_en_charla(self, audio_file, texto):
        """En modo charla no hubo wake word: ¿esto te lo dijeron a ti? (audio.hablante)."""
        if self.filtro_charla is None:
            from audio.hablante import cargar_filtro
            self.filtro_charla = cargar_filtro(CURRENT_CONFIG)
        ok, motivo = self.filtro_charla.aceptar(audio_file, texto)
        print(f"[CHARLA] {'Acepto' if ok else 'Ignoro'} «{(texto or '')[:60]}»: {motivo}", flush=True)
        if ok:
            self.charla.turno_aceptado()
        else:
            self.set_state(BotStates.LISTENING, "Charlando...")
        return ok

    def _aceptar_voz_puerta(self, audio_file):
        """Tras el wake word: ¿este turno es tu voz? Si no, se ignora en silencio (audio.hablante.PuertaVoz)."""
        from audio.hablante import cargar_puerta, leer_wav
        if self.puerta_voz is None:
            self.puerta_voz = cargar_puerta(CURRENT_CONFIG)
        muestras, sr = leer_wav(audio_file)
        ok, motivo = self.puerta_voz.aceptar(muestras, sr)
        print(f"[VOZ] {'Acepto' if ok else 'Ignoro'}: {motivo}", flush=True)
        return ok

    def _turno_pregunta(self, text, img_path):
        """Respuesta a una pregunta de un tool («¿Qué te recuerdo?», «¿Se la paso a Claude Code?»)."""
        responder = self.pregunta.tomar()
        if responder is None:
            return False
        respuesta = responder(text)
        if respuesta is False:
            return False          # no era una respuesta: el turno sigue por el camino normal
        if respuesta:
            self._say(respuesta)
        self._cerrar_turno()
        return True

    def _cerrar_turno(self, msg="Listo"):
        self.wait_for_tts()
        self.set_state(BotStates.IDLE, msg)

    def _turno_confirmacion(self, text, img_path):
        """Respuesta a «¿Seguro que quieres que apague…?»."""
        if self.confirmacion.accion is None:
            return False
        respuesta, accion = self.confirmacion.resolver(text)
        self._say({"vencida": MSG_CONFIRMACION_VENCIDA, "no": "Listo, cancelado."}.get(respuesta)
                  or tools.system_tools.execute_confirmed_system_action(accion), img_path=img_path)
        self._cerrar_turno()
        return True

    def _turno_borrar_memoria(self, text, img_path):
        if not any(p in text.lower() for p in self._FRASES_BORRAR_MEMORIA):
            return False
        self.session_memory = []
        self.permanent_memory = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.save_chat_history()
        self._say("Listo, borré la memoria.", log_as_assistant=False)
        self._cerrar_turno("Memoria borrada")
        return True

    def _turno_atajo(self, text, img_path):
        """Atajo determinístico ANTES del LLM (los modelos de 1-3B no siempre eligen bien el tool).
        Con "generic_tools_enabled" las frases las trae cada tool (tools.match_shortcut); si no, los
        dos atajos fijos de antes. El flujo de visión no usa tools."""
        if img_path is not None:
            return False
        hit = None
        if CURRENT_CONFIG["generic_tools_enabled"]:
            varios = tools.match_varios(text, CURRENT_CONFIG)
            if varios:
                print(f"[SHORTCUT] {len(varios)} órdenes: {varios}", flush=True)
                for nombre, args in varios:     # en orden: «prende la tele y abre youtube»
                    self._handle_tool_result(nombre, args, text)
                return True
            hit = tools.match_shortcut(text, CURRENT_CONFIG)
            if hit:
                print(f"[SHORTCUT] {hit[0]} {hit[1]}", flush=True)
        else:
            deep_query = CURRENT_CONFIG["deep_research_enabled"] and extract_deep_research_query(text)
            yt_query, yt_matched = extract_youtube_query(text)
            if deep_query:
                hit = ("deep_research", {"query": deep_query})
            elif yt_matched:
                hit = ("open_youtube", {"query": yt_query})
        if not hit:
            return False
        self._handle_tool_result(hit[0], hit[1], text)
        return True

    def _turno_llm(self, text, img_path):
        self.set_state(BotStates.THINKING, "Pensando...", cam_path=img_path)
        self._iniciar_sonidos_pensando()
        if img_path:
            self._responder_con_vision(text, img_path)
        else:
            self._responder_con_llm(text)
        return True

    def _responder_con_vision(self, text, img_path, es_pantalla=False):
        que_es = "a screenshot of the user's computer screen" if es_pantalla else "a photo from your camera"
        messages = [{"role": "system", "content": (
                         f"You are BMO, a spoken assistant. The image is {que_es}. Answer the user's "
                         "question about it in the same language as the question (usually Spanish), in "
                         "1-3 short spoken sentences, plain text only (no markdown, no lists). Only say "
                         "what you can actually see.")},
                    {"role": "user", "content": text, "images": [img_path]}]
        try:
            with step_timer(f"LLM visión ({VISION_MODEL})"):
                _, full_text = self._stream_llm_to_tts(VISION_MODEL, messages, OLLAMA_OPTIONS_VISION,
                                                       img_path=None if es_pantalla else img_path)
        except Exception as e:
            if not es_modelo_ausente(e):
                raise
            full_text = aviso_modelo_ausente(VISION_MODEL)
            self.speak(full_text)
        if full_text:
            self._guardar_respuesta_asistente(full_text)
        self._cerrar_turno()

    def _recent_chat_context(self):
        """Los últimos turnos de session_memory (si chat_memory está activo)."""
        max_turns = max(0, int(CURRENT_CONFIG["chat_memory_turns"]))
        if self.charla.activa:      # charlando, BMO recuerda más de la conversación
            max_turns = max(max_turns, int(CURRENT_CONFIG["charla_memoria_turnos"]))
        if not CURRENT_CONFIG["chat_memory"] or max_turns == 0:
            return []
        return contexto_reciente(self.session_memory, max_turns)

    def _responder_con_llm(self, text):
        """Tools nativas con streaming: el LLM o habla (y se dice por frases) o pide un tool."""
        user_msg = {"role": "user", "content": text}
        messages = [self.permanent_memory[0], *TOOL_FEW_SHOT, *self._recent_chat_context(), user_msg]
        tool_calls, final_text = self._llamar_con_tools(messages)

        # Guarda de certeza: un modelo de 3B elige un tool aunque la frase no tenga nada que ver (texto
        # mal transcrito, o una pregunta normal). Si lo que dijiste no menciona nada propio de ese
        # tool, no se ejecuta y se responde como conversación. Los atajos no pasan por aquí.
        if tool_calls:
            nombre, args = tools.leer_llamada(tool_calls[0])
            if not tools.tiene_evidencia(nombre, text):
                print(f"[GUARDA] El LLM eligió '{nombre}' pero '{text}' no menciona nada "
                      f"relacionado; no se ejecuta, se responde como conversación.", flush=True)
                with step_timer(f"LLM chat plano tras guarda ({TEXT_MODEL})"):
                    _, final_text = self._stream_llm_to_tts(TEXT_MODEL, messages, OLLAMA_OPTIONS_CHAT)
                tool_calls = None

        self.thinking_sound_active.clear()
        if tool_calls:
            self._handle_tool_result(nombre, args, text)
            return
        self.session_memory.append(user_msg)
        if final_text:
            self._guardar_respuesta_asistente(final_text)
        self._cerrar_turno()

    def _llamar_con_tools(self, messages):
        """(tool_calls, texto) de la llamada con tools. Si el modelo no soporta tools, lo recuerda y
        desde entonces responde como chat plano (en vez de «¡Se colgó el cerebro!» en cada turno)."""
        if self.tools_supported:
            try:
                with step_timer(f"LLM decisión/tool-routing ({TEXT_MODEL})"):
                    return self._stream_llm_to_tts(TEXT_MODEL, messages, OLLAMA_OPTIONS_ROUTE, tools_arg=TOOLS)
            except ollama.ResponseError as e:
                if "does not support tools" not in str(e).lower():
                    raise
                self.tools_supported = False
                print("=" * 70, flush=True)
                print(f"[TOOLS DISABLED] '{TEXT_MODEL}' no soporta tools nativas: sigo como chat plano "
                      f"(hora, búsqueda, timers... NO funcionarán). Cambia text_model en config.json a "
                      f"un modelo con tools.", flush=True)
                print("=" * 70, flush=True)
        with step_timer(f"LLM chat plano/sin tools ({TEXT_MODEL})"):
            return self._stream_llm_to_tts(TEXT_MODEL, messages, OLLAMA_OPTIONS_CHAT)

    def wait_for_tts(self):
        return fast_tts.wait_for_tts(self)

    def _tts_worker(self):
        while not self.exiting:
            text = None
            with self.tts_queue_lock:
                if self.tts_queue:
                    text = self.tts_queue.pop(0)
                    self.tts_active.set()
            if text:
                try:
                    self.speak(text)
                finally:
                    self.tts_active.clear()
            else:
                time.sleep(0.03)

    def speak(self, text):
        return fast_tts.speak(self, CURRENT_CONFIG, text)

    def _iniciar_sonidos_pensando(self):
        """Arranca el bucle de sonidos de «pensando», salvo que esté apagado o ya haya uno vivo.

        Antes se lanzaba un hilo nuevo en cada turno aunque el anterior siguiera (dormido o
        sonando), y dos bucles a la vez fueron parte del segfault del 2026-12-03.
        """
        if not CURRENT_CONFIG["thinking_sounds"]:
            return
        self.thinking_sound_active.set()
        hilo = getattr(self, "_hilo_pensando", None)
        if hilo is not None and hilo.is_alive():
            return
        self._hilo_pensando = threading.Thread(target=self._run_thinking_sound_loop, daemon=True)
        self._hilo_pensando.start()

    def _run_thinking_sound_loop(self):
        return fast_tts.bucle_sonidos_pensando(self, thinking_sounds_dir)

    def get_random_sound(self, directory):
        return fast_tts.sonido_al_azar(directory)

    def play_sound(self, file_path):
        return fast_tts.play_sound(self, file_path)

    def load_chat_history(self):
        return load_chat_history(MEMORY_FILE, SYSTEM_PROMPT)

    def save_chat_history(self):
        save_chat_history(MEMORY_FILE, self.permanent_memory, self.session_memory)

if __name__ == "__main__":
    print("--- SYSTEM STARTING ---", flush=True)
    preparar()
    root = tk.Tk()
    app = BotGUI(root)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        pass   # Ctrl+C: el apagado ordenado lo hace safe_exit (registrado con atexit)
