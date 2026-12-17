# =========================================================================
#  BMO: asistente de voz local (wake word -> STT -> LLM con tools -> TTS).
#  Fork personal de brenpoly/be-more-agent (MIT), adaptado a Linux x86_64.
# =========================================================================

import faulthandler
faulthandler.enable()  # si el proceso muere por una señal (segfault), deja la traza de cada hilo en el log
import atexit
import datetime as dt
import math
import os
import re
import threading
import time
import tkinter as tk
import traceback
import warnings

import ollama
import audio  # noqa: F401  (antes que sounddevice: apaga el cliente JACK de PortAudio, audio/__init__.py)
import sounddevice as sd

warnings.filterwarnings("ignore", category=RuntimeWarning, module="ddgs")

import tools
import tools.rutinas as rutinas
from tools.web_search import dijo_no_encontre, extract_deep_research_query, extract_youtube_query, titulares
from audio.transcripcion import Transcriptor
from core.corpus_turnos import guardar_turno
import audio.fast_wakeword as wakeword
from audio.fast_wakeword import WakeWordFeeder
from audio.wakeword_head import cargar_detector
from audio.bus import AudioBus
from audio.endpointing import EnergyEndpointer, cargar_endpointer_vad, FRAME_MS
from audio.vad import SileroVAD
from audio.barge_in import BargeInWatcher
from core.turnos import (MSG_CONFIRMACION_VENCIDA, MSG_ORDEN_NO_ENTENDIDA, BargeInDecider, BuzonAvisos, Confirmacion,
                         PreguntaAbierta, elegir_disparador, elegir_frase_puente, parece_orden, preroll_para,
                         texto_para_memoria)
from core.charla import ModoCharla
from core.estilo import FiltroFrases
from audio.frases_cache import FRASES_BUSQUEDA, FRASES_PUENTE
import audio.fast_recorder as recorder
import audio.fast_tts as fast_tts
from core import recordatorios as recordatorios_fechas
from core import aclaracion, bitacora, comprension, deepseek, fallos, llavero, memoria_auto, sincronizacion, memoria_larga, planes, transcripciones
from core.permisos import Permisos, PuertaPermisos, SISTEMA
from core.config import aplicar_aec, load_config

from core.alucinaciones import es_basura
from core.latency import TurnLatency, marcar
from core.state import BotStates
from core.timing import step_timer
from audio.device_utils import resolve_input_device
from cara.control import ServidorControl
from gui.vista_consola import VistaConsola
from llm import llamacpp
from llm.client import configurar as configurar_llm, ollama_chat_safe
from llm.router_fg import RouterFG
from llm.contexto import preparar_llm
from llm.modelos import aviso_modelo_ausente, es_modelo_ausente
from llm.opciones import OLLAMA_OPTIONS_CHAT, OLLAMA_OPTIONS_DEEP_RESEARCH, OLLAMA_OPTIONS_ROUTE
from llm.prompts import PROMPT_CHARLA, mensajes_resumen
from llm.stream_hablado import PuenteHablado, consumir_stream, encolar_frase
from llm.memory import load_chat_history, save_chat_history, contexto_reciente
from tools.resultados import interpretar as interpretar_resultado

# =========================================================================
# 1. CONFIGURACIÓN
# =========================================================================

MEMORY_FILE = "memory.json"
WAKE_WORD_MODEL = "./wakeword.onnx"     # modelo original (inglés, «hey bmo»): respaldo
WAKE_WORD_THRESHOLD = 0.5

ack_sounds_dir = "sounds/ack_sounds"
thinking_sounds_dir = "sounds/thinking_sounds"

# Leer config.json no tiene efectos. Lo demás (avisos que consultan a Ollama, el micrófono, los tools
# del usuario y el system prompt) lo hace preparar() al arrancar, no al importar este módulo.
CURRENT_CONFIG = load_config()
from core import red
red.vincular(CURRENT_CONFIG)      # el interruptor de internet de los módulos de red lee ESTE diccionario
TEXT_MODEL = CURRENT_CONFIG["text_model"]
# Resúmenes de búsqueda: otro GGUF en su propio llama-server (llm/llamacpp.servidor_resumen), o el de siempre.
RESUMEN_MODEL = CURRENT_CONFIG["resumen_modelo"] or TEXT_MODEL
# La charla (router: «sin tool») la contesta otro modelo si hay uno y está el archivo (core/config.py).
CHARLA_MODEL = (CURRENT_CONFIG["charla_modelo"]
                if CURRENT_CONFIG["charla_modelo"] and CURRENT_CONFIG["llm_backend"] == "llamacpp"
                and os.path.isfile(CURRENT_CONFIG["charla_modelo"]) else TEXT_MODEL)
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


def avisar_claves_en_config(config):
    """J09: una credencial escrita en la configuración se avisa al arrancar (solo la RUTA, nunca el valor):
    debe vivir en el llavero y la configuración llevar `llavero:servicio`. → las rutas sospechosas."""
    rutas = llavero.sin_claves_en_config(config)
    for ruta in rutas:
        print(f"[SEGURIDAD] «{ruta}» parece una credencial en la configuración; guárdala en el llavero "
              f"(`llavero:servicio`).", flush=True)
    return rutas


def preparar():
    """Arranque: cancelación de eco, avisos de modelos, micrófono, tools y system prompt."""
    global INPUT_DEVICE_NAME, TOOLS, TOOL_FEW_SHOT, SYSTEM_PROMPT
    aplicar_aec(CURRENT_CONFIG)   # antes de abrir cualquier stream de audio
    fallos.ACTIVO = bool(CURRENT_CONFIG["fallos_registro"])
    avisar_claves_en_config(CURRENT_CONFIG)
    try:                                              # J05: sin el modelo de embeddings o si falla, la memoria sigue con FTS5
        from core import memoria_semantica
        indice = memoria_semantica.crear(CURRENT_CONFIG)
        if indice is not None:
            memoria_larga.usar_semantica(indice)
            indice.notificar()
    except Exception as e:
        print(f"[MEMORIA] Sin búsqueda semántica ({type(e).__name__}).", flush=True)
    if CURRENT_CONFIG["llm_backend"] == "ollama":
        avisar_si_no_hay_tools(TEXT_MODEL)
    INPUT_DEVICE_NAME = resolve_input_device(CURRENT_CONFIG)
    if INPUT_DEVICE_NAME is not None:
        try:
            nombre = sd.query_devices(INPUT_DEVICE_NAME).get('name', INPUT_DEVICE_NAME)
            print(f"[AUDIO] Using input device: {nombre}", flush=True)
        except Exception:
            print(f"[AUDIO] Using input device index: {INPUT_DEVICE_NAME}", flush=True)
    TOOLS, TOOL_FEW_SHOT, SYSTEM_PROMPT = preparar_llm(CURRENT_CONFIG)
    configurar_llm(CURRENT_CONFIG)


# =========================================================================
# 2. GUI CLASS
# =========================================================================

class _CtxCola:
    """El agente visto por la grabación de la cola: sin latencia del turno y sin el tono de «te oí»
    (sonaría con cada eco del parlante; el tono va solo si la frase se anota)."""
    turn_latency = None

    def __init__(self, agente):
        self._agente = agente

    def __getattr__(self, nombre):
        return getattr(self._agente, nombre)

    def get_random_sound(self, directorio):
        return None


class BotGUI:
    vista = None     # a dónde va el estado y el texto (por ahora VistaConsola, sin interfaz)
    control = None   # ServidorControl de los atajos de teclado
    recordatorios = None   # tools.recordatorios.Vigilante (dice los recordatorios cuando tocan)

    def __init__(self, master):
        self.master = master
        master.title("Orión")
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
        self.contexto_agenda = None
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
        self.cola_tts = None   # audio/cola_tts.ColaTTS, se arranca tras el warmup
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

        self.config = CURRENT_CONFIG
        self.permisos = Permisos(self.config)
        self.acciones = []
        self.tablero = None
        self.trabajos = None
        self._lock_remoto = threading.RLock()
        # Nemotron (o Parakeet) según stt_engine; se carga en warm_up_logic, fuera del hilo de la GUI.
        self.transcriptor = Transcriptor(CURRENT_CONFIG)
        self.router = None      # router de tools afinado (llm/router_fg.py), si "router_tools"
        # Bus de audio compartido: lo abre warm_up_logic() (_iniciar_bus_audio).
        self.audio_bus = None
        self.wake_feeder = None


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
        """La culebrita (ui/, "interfaz": "culebrita") o solo la consola. La raíz de tkinter queda
        oculta (su bucle sigue: todo el agente usa master.after) y los atajos de teclado van por socket."""
        self.vista = VistaConsola()
        if CURRENT_CONFIG["interfaz"] in ("orion", "culebrita"):
            from ui.vista_culebrita import VistaCulebrita
            culebrita = VistaCulebrita(orion=CURRENT_CONFIG["interfaz"] == "orion")
            if culebrita.iniciar():
                self.vista = culebrita
            else:
                print("[VISTA] No arrancó la ventana. Sigo en la consola.", flush=True)
        self.master.withdraw()
        try:
            self.control = ServidorControl({
                "ptt": lambda: self.master.after(0, self.handle_ptt_toggle),
                "interrumpir": lambda: self.master.after(0, self.handle_speaking_interrupt),
            }).iniciar()
        except OSError as e:
            print(f"[CONTROL] Sin atajos de teclado: {e}", flush=True)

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
        if self.tablero is not None:
            self.tablero.detener()
        if self.trabajos is not None:
            self.trabajos.parar()
        if self.recordatorios is not None:
            self.recordatorios.parar()
        if self.barge_watcher is not None:
            self.barge_watcher.stop()
        if self.audio_bus is not None:
            self.audio_bus.stop()
        if self.cola_tts is not None:
            self.interrupted.set()   # corta la frase en curso en vez de esperar a que termine
            self.cola_tts.detener()
        time.sleep(0.2)

        if self.current_audio_process:
            try:
                self.current_audio_process.terminate()
                self.current_audio_process.wait(timeout=1)
            except Exception:
                pass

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
            if CURRENT_CONFIG["llm_backend"] == "ollama":
                ollama.generate(model=TEXT_MODEL, prompt="", keep_alive=0)
        except Exception:
            pass
        llamacpp.detener()
        if self.remoto is not None:
            self.remoto.detener()
        if getattr(self, "router", None) is not None:
            self.router.detener()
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
    
    def _registrar_accion(self, nombre, args, permiso, resultado):
        accion = {"nombre": nombre, "args": args, "permiso": permiso, "resultado": resultado}
        self.acciones.append(accion)
        if permiso in ("denegado", "sin internet"):
            self._cancelada = True
        return accion

    def confirmar_en_pantalla(self, nombre, args):
        permiso = self.permisos.pedir(nombre, args)
        self._registrar_accion(nombre, args, permiso, "autorizado" if permiso == "pantalla" else "cancelado")
        return permiso == "pantalla"

    def execute_action_and_get_result(self, tool_name, args=None):
        """La misma autorización para atajos, router, modelo y teléfono."""
        nombre = tools.nombre_canonico(tool_name)
        args = args or {}
        # R08: validación de herramienta, argumentos y alcance + permiso en un solo punto
        permiso, valida = self.permisos.autorizar(nombre, args, tools.get_tools(), tools.nombre_canonico)
        if permiso == "inválida":
            print(f"[SEGURIDAD] Rechazada {nombre}: {valida.motivo} ({valida.detalle})", flush=True)
            accion = self._registrar_accion(nombre, args if isinstance(args, dict) else {}, permiso, "rechazada")
            self._fallo = True
            return "INVALID_ACTION"
        nombre, args = valida.nombre, valida.args
        accion = self._registrar_accion(nombre, args, permiso, "pendiente")
        if permiso in ("denegado", "sin internet"):
            accion["resultado"] = "cancelado"
            return ("SAY::Las consultas de internet están desactivadas." if permiso == "sin internet"
                    else "SAY::No recibí confirmación en pantalla. Cancelé la acción.")
        inicio = time.monotonic()
        try:
            resultado = self._ejecutar(nombre, args)
            # No duplicar correos, eventos ni contenido web en el historial de acciones.
            codigo = str(resultado).partition("::")[0]
            accion["resultado"] = codigo if codigo.isupper() and len(codigo) < 40 else "respuesta"
            if (codigo.endswith("_ERROR") or codigo == "INVALID_ACTION" or
                    str(resultado).startswith(("SAY::No pude", "SAY::No entendí", "SAY::No sé dónde",
                                                "SAY::Algo falló", "SAY::Mandé la señal de encendido",
                                                "SAY::La tele está apagada", "SAY::La tele no confirmó"))):
                self._fallo = True
                accion["resultado"] = "error"
            if accion["resultado"] != "error" and self.permisos.origen not in ("COLA", "REMOTO"):
                self._observar_rutina(nombre, args)
            return resultado
        except Exception:
            accion["resultado"] = "error"
            raise
        finally:
            accion["ms"] = round((time.monotonic() - inicio) * 1000)

    def _observar_rutina(self, nombre, args):
        """J06: una acción tuya repetida a la misma hora en varios días se propone como rutina (al terminar el turno);
        nada se anota como rutina hasta que lo confirmes."""
        try:
            texto = rutinas.proponer_rutina(nombre, args)
            if texto:
                self.avisos.avisar(texto)
        except Exception as exc:
            print(f"[RUTINAS] No pude observar ({type(exc).__name__}).", flush=True)
            fallos.registrar_seguro("rutinas", exc)

    def _ejecutar(self, nombre, args):
        busca = nombre in ("search_web", "deep_research")
        if busca:
            self.vista.buscar((args or {}).get("query") or "")
            if nombre == "search_web" and CURRENT_CONFIG["aviso_busqueda"]:
                self._avisar_busqueda()
        try:
            resultado = tools.execute_tool(nombre, args=args, context=self)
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
            self.cola_tts = fast_tts.nueva_cola(self, CURRENT_CONFIG)
            self.cola_tts.iniciar()
            
            while True:
                # Fin del turno anterior: los avisos que llegaron mientras tanto (timer) se dicen ya.
                with self._lock_remoto:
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
                    self._say("Me quedo callado. Llámame cuando me necesites.", log_as_assistant=False)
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
                    trigger_source = self.detect_wake_word_or_ptt()
                    if trigger_source == "EXIT" or self.exiting:
                        break
                    if self.interrupted.is_set():
                        self.interrupted.clear()
                        self.set_state(BotStates.IDLE, "Reiniciando...")
                        continue

                with self._lock_remoto:
                    self._procesar_disparo(trigger_source, motivo_barge)
        except Exception as e:
            traceback.print_exc()
            fallos.registrar_seguro("agente.bucle", e)
            self.set_state(BotStates.ERROR, f"Error fatal: {str(e)[:40]}")

    def _iniciar_medicion(self, origen):
        self.permisos.iniciar(origen)
        self._disparo_turno = None
        if origen == "WAKE" and self.wake_feeder:
            self._disparo_turno = self.wake_feeder.disparo
        elif origen == "BARGE" and self.barge_watcher and self.barge_watcher.motivo == "wakeword":
            # El detector asigna un diccionario nuevo en cada activación.
            self._disparo_turno = self.barge_watcher.wake_feeder.disparo
        self.acciones = []
        self._cancelada = self._fallo = False
        self.turn_latency = TurnLatency()
        marcar(self, "inicio")

    def _cerrar_medicion(self, estado, texto=None):
        lat = self.turn_latency
        origen = self.permisos.origen
        self.permisos.iniciar("sin identificar")
        self.turn_latency = None
        if lat is None:
            return
        lat.mark("fin")
        if self._fallo or self._cancelada:
            estado = "error" if self._fallo else "cancelado"
        print(lat.linea_log(), flush=True)
        if CURRENT_CONFIG["turnos_jsonl"]:
            disparo = self._disparo_turno
            motor = self.transcriptor.ultimo_motor if origen != "REMOTO" and "stt_listo" in lat.deltas_ms() else None
            dato = bitacora.registro(lat, origen, texto, motor, estado, self.acciones, disparo)
            bitacora.guardar(CURRENT_CONFIG["turnos_jsonl"], dato)

    def _procesar_disparo(self, trigger_source, motivo_barge):
        self.avisos.empezar_turno()
        if trigger_source == "CONFIRM":
            self.set_state(BotStates.LISTENING, f"¡Confirma! (~{self.confirmacion.segundos_restantes()}s)")
        elif trigger_source == "CHARLA":
            self.set_state(BotStates.LISTENING, "Charlando...")
        elif trigger_source in ("FOLLOW", "PREGUNTA"):
            self.set_state(BotStates.LISTENING, "Te sigo escuchando...")
        else:
            self.set_state(BotStates.LISTENING, "¡Te escucho!")

        self._iniciar_medicion(trigger_source)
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
            self._cerrar_medicion("silencio")
            return            # nadie habló: se sigue escuchando hasta charla_inactividad_s
        if not audio_file and trigger_source == "PREGUNTA":
            self.pregunta.descartar()
        if not audio_file:
            self.set_state(BotStates.IDLE, "No escuché nada.")
            self._hubo_respuesta = False
            self._cerrar_medicion("sin voz")
            return

        if trigger_source in ("WAKE", "BARGE") and CURRENT_CONFIG["voz_puerta_min"] is not None:
            if not self._aceptar_voz_puerta(audio_file):
                self.transcriptor.descartar_oyente()
                self.set_state(BotStates.IDLE, "")
                self._cerrar_medicion("voz rechazada")
                return
        marcar(self, "stt_cierre")
        user_text = self.transcriptor.transcribir(audio_file)
        marcar(self, "stt_listo")
        if trigger_source == "CHARLA" and not self._aceptar_en_charla(audio_file, user_text):
            self._cerrar_medicion("charla ignorada")
            return
        if not user_text or es_basura(user_text):
            self.set_state(BotStates.IDLE, "No entendí eso.")
            self._hubo_respuesta = False
            self._cerrar_medicion("sin transcripción útil")
            return
        if self.recordatorios:
            # «La próxima vez que hable contigo» espera a una voz aceptada, no al wake word ni a
            # un turno vacío, rechazado por la puerta de voz o descartado por el filtro de charla.
            self.recordatorios.usuario_hablo()
        if trigger_source != "CONFIRM" and CURRENT_CONFIG["guardar_turnos_dir"]:
            guardar_turno(CURRENT_CONFIG["guardar_turnos_dir"], audio_file, user_text,
                          self.transcriptor.ultimo_motor or "desconocido")

        # En modo charla, lo que digas mientras piensa, busca o habla se anota en una cola y se
        # hace al terminar, en orden (audio/oyente_cola.py).
        self.permisos.iniciar(trigger_source, audio_file)
        pendientes = [user_text]
        while pendientes:
            texto_turno = pendientes.pop(0)
            if self.turn_latency is None:
                self._iniciar_medicion("COLA")
                print(f"[COLA] Ahora: «{texto_turno}»", flush=True)
                self.dicho_en_turno = []
            self.vista.texto_usuario(texto_turno)
            self.interrupted.clear()
            oyente = self._iniciar_oyente_cola()
            self.chat_and_respond(texto_turno)
            self._hubo_respuesta = True
            self.wait_for_tts()
            if oyente is not None:
                pendientes += oyente.parar()
            if self.interrupted.is_set() or (
                self.barge_watcher is not None and self.barge_watcher.evento.is_set()
            ):
                self._ajustar_memoria_por_interrupcion()
            self._cerrar_medicion("interrumpido" if self.interrupted.is_set() else "completo", texto_turno)

    def warm_up_logic(self):
        self.set_state(BotStates.WARMUP, "Calentando el cerebro...")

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
            # llamadas siguientes.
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
            if CURRENT_CONFIG["llm_backend"] == "llamacpp":
                # llama-server: restaura del disco el prompt ya procesado (o lo procesa y lo guarda).
                with step_timer(f"Warmup LLM, llama-server ({TEXT_MODEL})"):
                    r = llamacpp.servidor(CURRENT_CONFIG).calentar(SYSTEM_PROMPT, TOOL_FEW_SHOT, TOOLS)
                print(f"[LLM] Caché del prompt {'restaurada' if r['restaurado'] else 'creada'} "
                      f"en {r['segundos']:.1f} s ({r['archivo']})", flush=True)
            else:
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

        if RESUMEN_MODEL != TEXT_MODEL and CURRENT_CONFIG["llm_backend"] == "llamacpp":
            # El modelo de los resúmenes se carga en segundo plano: la primera búsqueda no lo espera.
            def _cargar_resumen():
                try:
                    with step_timer(f"Warmup LLM de resúmenes ({os.path.basename(RESUMEN_MODEL)})"):
                        llamacpp.servidor_resumen(CURRENT_CONFIG).chat(
                            messages=[{"role": "user", "content": "Hola"}], options={"num_predict": 1})
                except Exception as e:
                    print(f"[LLM] No pude cargar el modelo de resúmenes ({e}); resumirá {TEXT_MODEL}.", flush=True)
            threading.Thread(target=_cargar_resumen, daemon=True).start()

        if CHARLA_MODEL != TEXT_MODEL:
            # El modelo de la charla carga su system prompt en segundo plano (el de siempre ya está listo).
            def _cargar_charla():
                try:
                    with step_timer(f"Warmup LLM de charla ({os.path.basename(CHARLA_MODEL)})"):
                        llamacpp.servidor_charla(CURRENT_CONFIG).chat(
                            messages=[{"role": "system", "content": PROMPT_CHARLA},
                                      {"role": "user", "content": "Hola"}], options={"num_predict": 1})
                except Exception as e:
                    print(f"[LLM] No pude cargar el modelo de charla ({e}); conversa {TEXT_MODEL}.", flush=True)
            threading.Thread(target=_cargar_charla, daemon=True).start()
        elif CURRENT_CONFIG["charla_modelo"]:
            print(f"[LLM] No encuentro charla_modelo {CURRENT_CONFIG['charla_modelo']!r}; conversa {TEXT_MODEL}.",
                  flush=True)

        if CURRENT_CONFIG["router_tools"]:
            try:
                with step_timer("Warmup router de tools"):
                    self.router = RouterFG(CURRENT_CONFIG, CURRENT_CONFIG["router_gguf"],
                                           CURRENT_CONFIG["router_metricas"])
                    self.router.elegir("hola")
            except Exception as e:
                print(f"[ROUTER] No arrancó ({e}); las tools las elige el LLM.", flush=True)
                self.router = None

        piper_thread.join()
        self._iniciar_bus_audio()
        self._iniciar_barge_in()
        self.transcriptor.cargar()          # sin STT no puede oír: SinSTT detiene el agente con el motivo
        # Precarga Smart Turn y deja el aviso de fallback (si falta un modelo) al arrancar.
        self._crear_endpointer(float(CURRENT_CONFIG["no_speech_timeout"]))
        self._iniciar_servicios_locales()
        if CURRENT_CONFIG["remoto_activo"]:
            self._iniciar_remoto()
        print("Models loaded.", flush=True)

    def _iniciar_servicios_locales(self):
        from core.trabajos import ColaTrabajos, Procesador
        from ui.tablero import Tablero
        cfg = self.config
        if cfg["trabajos_db"]:
            try:
                procesar = Procesador(cfg, tools.recordatorios._almacen(self))
                self.trabajos = ColaTrabajos(cfg["trabajos_db"], procesar, self.avisos.avisar,
                                              ocupado=lambda: self.turn_latency is not None,
                                              disponible=getattr(self, "voz_disponible", None)).iniciar()
            except Exception as exc:
                print(f"[TRABAJOS] Cola no disponible ({exc}).", flush=True)
        try:                                              # G18: monitores y centro de avisos (opt-in)
            from core import centro_avisos
            self.centro_avisos = centro_avisos.crear(cfg, tools.recordatorios._almacen(self), self.avisos.avisar,
                                                     getattr(self, "voz_disponible", None) or (lambda: True),
                                                     trabajos=self.trabajos)
            if self.centro_avisos:
                self.centro_avisos.iniciar()
        except Exception as exc:
            print(f"[AVISOS] Centro de avisos no disponible ({exc}).", flush=True)
        if cfg["tablero_puerto"]:
            try:
                self.tablero = Tablero(int(cfg["tablero_puerto"]), cfg["turnos_jsonl"], self.trabajos, memoria_larga.ARCHIVO, transcripciones.ARCHIVO,
                                       tools.recordatorios._almacen(self)).iniciar()
            except OSError as exc:
                print(f"[TABLERO] No se pudo iniciar ({exc}).", flush=True)

    # --- Celular (remoto/) ---
    remoto = None
    salida_remota = None      # lista: mientras atiende al celular, lo que diría va aquí (fast_tts)
    _lock_remoto = threading.Lock()

    def _iniciar_remoto(self):
        from remoto.servidor import Servidor
        try:
            servidor = Servidor(CURRENT_CONFIG["remoto_puerto"], self.atender_remoto,
                                self._transcribir_remoto,
                                lambda texto: fast_tts._sintetizar(CURRENT_CONFIG, fast_tts.normalize_for_speech(texto)),
                                autorizados=CURRENT_CONFIG["remoto_pares"])
            servidor.sincronizacion = sincronizacion.Servidor(CURRENT_CONFIG["sincronizacion_db"], self._crear_desde_celular)
            self.remoto = servidor.iniciar()
        except Exception as e:
            print(f"[REMOTO] No arrancó: {e}", flush=True)
            self.remoto = None

    def _crear_desde_celular(self, item):
        """J18: lo que el celular creó sin red llega una sola vez (la sincronización no repite `al_crear`):
        un pendiente va a la agenda y un encargo a la cola de trabajos. Cambiar o borrar no tiene efecto aquí."""
        texto = str((item.get("datos") or {}).get("texto") or "").strip()[:500]
        if not texto:
            return
        try:
            if item["tipo"] == "pendiente":
                ahora = dt.datetime.now()
                tools.recordatorios._almacen(self).agregar(recordatorios_fechas.interpretar(texto, ahora), ahora, literal=texto)
            elif item["tipo"] == "encargo" and self.trabajos is not None:
                self.trabajos.agregar("encargo", texto)
        except Exception as exc:
            print(f"[REMOTO] No pude crear lo sincronizado ({type(exc).__name__}).", flush=True)
            fallos.registrar_seguro("remoto.sincronizar", exc)

    def _transcribir_remoto(self, audio):
        # No consumir ni descartar el stream del micrófono.
        with self._lock_remoto:
            remoto = Transcriptor(CURRENT_CONFIG)
            remoto.nemotron, remoto.parakeet = self.transcriptor.nemotron, self.transcriptor.parakeet
            return remoto.transcribir(audio)

    def atender_remoto(self, texto):
        with self._lock_remoto:
            if self.confirmacion.accion or self.pregunta.pendiente() or self.exiting:
                return "Tengo un turno pendiente en el portátil."
            self.wait_for_tts()
            self._iniciar_medicion("REMOTO")
            self.dicho_en_turno = []
            self.interrupted.clear()
            self.salida_remota = []
            self.avisos.empezar_turno()
            try:
                self.chat_and_respond(texto)
                self.wait_for_tts()
                if self.confirmacion.accion or self.pregunta.pendiente():
                    self._cancelada = True
                    self.confirmacion.descartar()
                    self.pregunta.descartar()
                    return "Esta acción necesita una respuesta en el portátil. Pedímela allí."
                return " ".join(self.salida_remota)
            finally:
                self.salida_remota = None
                self._cerrar_medicion("completo", texto)
                self.avisos.terminar_turno()
                self.set_state(BotStates.IDLE, "Esperando...")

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
            umbral_hablando=CURRENT_CONFIG["barge_in_umbral_hablando"],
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

    def record_voice_adaptive(self, filename=None, no_speech_timeout=None, preroll_s=0.3):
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

    def _iniciar_oyente_cola(self):
        """En modo charla (y con charla_cola), un OyenteCola que escucha mientras dura el turno."""
        if not (self.charla.activa and CURRENT_CONFIG["charla_cola"]):
            return None
        from audio.oyente_cola import OyenteCola
        if self.filtro_charla is None:
            from audio.hablante import cargar_filtro
            self.filtro_charla = cargar_filtro(CURRENT_CONFIG)

        def dicho():
            with self.tts_queue_lock:
                return list(self.dicho_en_turno) + list(self.tts_queue)
        return OyenteCola(self._grabar_para_cola, self.transcriptor.transcribir, self.filtro_charla.aceptar,
                          dicho, al_encolar=lambda texto: self.play_sound(self.get_random_sound(ack_sounds_dir))
                          ).iniciar()

    def _grabar_para_cola(self, parar):
        """Una frase para la cola del modo charla (sin tocar la latencia del turno ni sonar el tono)."""
        oyente = self.transcriptor.nuevo_oyente()
        ruta = recorder.record_from_bus(_CtxCola(self), self.audio_bus, self._crear_endpointer(5.0),
                                        CURRENT_CONFIG, None, preroll_s=0.3, oyente=oyente,
                                        oyente_margen_frames=round(float(CURRENT_CONFIG["nemotron_margen_ms"]) / 32),
                                        parar=parar)
        self.transcriptor.guardar_oyente(oyente, bool(ruta))
        return ruta

    def record_voice_ptt(self, filename=None):
        return recorder.record_voice_ptt_bus(self, self.audio_bus, filename)

    def _decir_aviso(self, msg):
        """Dice un aviso fuera de turno (timer, recordatorios): primero el timbre y luego el texto.

        El timbre termina antes de encolar el texto; antes el tono sonaba encima de la voz.
        """
        if CURRENT_CONFIG["aviso_ding_dong"]:
            fast_tts.tocar_ding_dong(self)
        else:
            self.play_sound(self.get_random_sound(ack_sounds_dir))
        with self.tts_queue_lock:
            self.tts_queue.append(msg)

    # =========================================================================
    # 5. CHAT & RESPOND
    # =========================================================================

    def _say(self, text, log_as_assistant=True):
        """Speak `text` right now: pushes it to the on-screen log + TTS
        queue. Small helper so every response branch below doesn't repeat
        the same four lines."""
        self.thinking_sound_active.clear()
        self.set_state(BotStates.SPEAKING, "Hablando...")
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

    def _stream_llm_to_tts(self, model_name, messages, options, tools_arg=None, estricto=False):
        """Ejecuta ollama_chat_safe(..., stream=True) enviando oraciones completas al TTS en tiempo real.

        Si `tools_arg` se pasa y el modelo emite `tool_calls`, devuelve `(tool_calls, None)` sin hablar.
        En caso contrario, devuelve `(None, full_text)`. Lo dicho pasa por core/estilo.FiltroFrases (con
        `filtro_preguntas`): sin ofertas genéricas y como mucho una pregunta; con `estricto` (resúmenes,
        recordatorios), ninguna pregunta ni muletilla inicial.
        """
        marcar(self, "llm_inicio")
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
            return consumir_stream(self, stream, tools_arg=tools_arg, tools_conocidas=TOOLS,
                                   puente=puente, primeras_palabras=int(CURRENT_CONFIG["tts_first_chunk_words"] or 0),
                                   filtro=(FiltroFrases(0, sin_relleno=True) if estricto else FiltroFrases(1))
                                   if CURRENT_CONFIG["filtro_preguntas"] else None)
        finally:
            if puente is not None:
                puente.cancelar()

    def _handle_tool_result(self, tool_name, args, text):
        """Ejecuta un tool call (por atajo o por LLM) y responde según lo que devuelva
        (ver tools/resultados.py)."""
        tool_name, args = tools.registry.accion_final(tool_name, args, text)
        self.session_memory.append({"role": "user", "content": text})
        with step_timer(f"Tool call ({tool_name})"):
            crudo = self.execute_action_and_get_result(tool_name, args)
            self._ultimo_crudo = crudo                      # lo que verifica un paso de plan
            resultado = interpretar_resultado(crudo)

        if resultado.tipo == "confirmar":
            if resultado.valor not in SISTEMA or tools.nombre_canonico(tool_name) != resultado.valor:
                self._cancelada = True
                self._say("La respuesta de la herramienta no corresponde a esa acción.", log_as_assistant=False)
                self._cerrar_turno()
                return
            friendly = {
                "system_shutdown": "apague el computador",
                "system_reboot": "reinicie el computador",
                "system_suspend": "ponga el computador a dormir",
                "reiniciar_jellyfin": "reinicie Jellyfin en el servidor de casa",
            }.get(resultado.valor, resultado.valor)
            self._say(
                f"¿Seguro que quieres que {friendly}? Di 'sí' dentro de "
                f"{self.confirmacion.ventana_s} segundos para confirmar.", log_as_assistant=False,
            )
            self.wait_for_tts()
            self.confirmacion.pedir(resultado.valor)   # la ventana corre desde que terminó la pregunta
            self.set_state(BotStates.IDLE, "Listo")
            return
        elif resultado.tipo == "decir":
            self._say(resultado.valor, log_as_assistant=False)
        elif resultado.tipo == "reformular":
            self._decir_con_sus_palabras(resultado.valor)
        elif resultado.tipo in ("resumir", "resumir_profundo"):
            profundo = resultado.tipo == "resumir_profundo"
            self.set_state(BotStates.THINKING, "Investigando a fondo..." if profundo else "Leyendo...")
            self.thinking_sound_active.set()
            mensajes = mensajes_resumen(resultado.valor, text, profundo)
            opciones = OLLAMA_OPTIONS_DEEP_RESEARCH if profundo else OLLAMA_OPTIONS_CHAT
            try:
                with step_timer(f"LLM resumen de resultados ({os.path.basename(RESUMEN_MODEL)})"):
                    _, final_text = self._stream_llm_to_tts(RESUMEN_MODEL, mensajes, opciones,
                                                            estricto=not profundo)
            except Exception as e:
                if RESUMEN_MODEL == TEXT_MODEL:
                    raise
                print(f"[LLM] Falló el modelo de resúmenes ({e}); resume {TEXT_MODEL}.", flush=True)
                with step_timer(f"LLM resumen de resultados ({TEXT_MODEL})"):
                    _, final_text = self._stream_llm_to_tts(TEXT_MODEL, mensajes, opciones,
                                                            estricto=not profundo)
            if not profundo and dijo_no_encontre(final_text):
                # Con resultados delante, el modelo chico decía «No encontré información» (logs del
                # 11-12 dic.): al menos se leen los dos titulares principales.
                principales = titulares(resultado.valor)
                if principales:
                    extra = "Aunque los titulares principales dicen: " + ". ".join(principales) + "."
                    self.speak(extra)
                    final_text = f"{final_text} {extra}".strip()
            if final_text:
                self._guardar_respuesta_asistente(final_text)

        self._cerrar_turno()

    def _decir_con_sus_palabras(self, texto):
        """Dice `texto` (p. ej. la lista de recordatorios) con las palabras del LLM, en streaming,
        detrás del system prompt de siempre (su caché sirve). Si el LLM falla, lo dice literal."""
        from llm.prompts import PROMPT_DECIR_RECORDATORIO
        mensajes = [self.permanent_memory[0],
                    {"role": "user", "content": PROMPT_DECIR_RECORDATORIO.format(texto=texto)}]
        try:
            with step_timer(f"LLM con sus palabras ({TEXT_MODEL})"):
                _, dicho = self._stream_llm_to_tts(TEXT_MODEL, mensajes,
                                                   {**OLLAMA_OPTIONS_CHAT, "temperature": 0.4}, estricto=True)
        except Exception as e:
            print(f"[LLM] No pude reformular ({e}); lo digo literal.", flush=True)
            dicho = None
        if not dicho:
            self._say(texto, log_as_assistant=False)

    # --- Un turno: chat_and_respond prueba los manejadores en orden; el primero que se encarga gana ---

    _FRASES_BORRAR_MEMORIA = ("forget everything", "reset memory", "olvida todo", "olvida la memoria",
                              "borra la memoria", "borra todo", "reinicia la memoria")

    def _conservar_contexto_agenda(self, text):
        """Solo un seguimiento de agenda o una interjección conservan tema y periodo."""
        if not getattr(self, "contexto_agenda", None):
            return False
        if self.confirmacion.pendiente() or self.pregunta.pendiente():
            return False
        return bool(tools.recordatorios.periodo_de_seguimiento(text)
                    or tools.recordatorios.es_reconocimiento(text))

    def chat_and_respond(self, text):
        if getattr(self, "trabajos", None):
            self.trabajos.hay_conversacion()              # G04: el trabajo pesado espera a que termine la charla
        if not self._conservar_contexto_agenda(text):
            self.contexto_agenda = None
        manejadores = (
            ("confirmacion", self._turno_confirmacion),   # antes que nada (ni despierta al LLM)
            ("pregunta", self._turno_pregunta),
            ("deepseek", self._turno_deepseek),           # J10: solo con «consulta esto con DeepSeek» y apagado por defecto
            ("agenda", self._turno_agenda_seguimiento),
            ("comprension", self._turno_comprension),     # R09: F01–F07 y F14 antes de elegir herramienta
            ("mencion", self._turno_mencion),
            ("historial", self._turno_borrar_memoria),
            ("personalidad", self._turno_personalidad),
            ("aprendizaje", self._turno_aprendizaje),
            ("plan", self._turno_plan),                   # R10: varias peticiones con pasos, verificación y resumen
            ("atajo", self._turno_atajo),
            ("varios", self._turno_varios),               # solo con "router_tools"
            ("router", self._turno_router),               # solo con "router_tools"
            ("llm", self._turno_llm),                     # siempre se encarga
        )
        try:
            for ruta, manejar in manejadores:
                resultado = manejar(text)
                if ruta == "comprension" and isinstance(resultado, str):
                    text = resultado                      # la frase ya corregida o con la referencia resuelta
                    continue
                if resultado:
                    if ruta and self.turn_latency:
                        self.turn_latency.set_ruta(ruta)
                    if ruta == "llm":
                        self._memoria_en_segundo_plano(text)
                    return
        except Exception as e:
            # Un fallo de un turno (Ollama caído, un tool roto...) no puede cortar el bucle principal:
            # BMO se queda en ERROR y vuelve a escuchar. Antes solo lo atrapaba el camino del LLM, y un
            # resumen de búsqueda fallido por atajo dejaba al agente sordo hasta reiniciar (issue #1).
            self._fallo = True
            traceback.print_exc()
            fallos.registrar_seguro("agente.turno", e)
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
        from audio.hablante import cargar_puerta
        if self.puerta_voz is None:
            self.puerta_voz = cargar_puerta(CURRENT_CONFIG)
        ok, motivo = self.puerta_voz.aceptar_wav(audio_file)
        print(f"[VOZ] {'Acepto' if ok else 'Ignoro'}: {motivo}", flush=True)
        return ok

    def _turno_pregunta(self, text):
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

    def _turno_deepseek(self, text):
        """J10/J11/J12: consulta explícita a DeepSeek del turno actual, con vista previa y permiso. Apagado = no envía nada."""
        pregunta = deepseek.detectar(text)
        if pregunta is None:
            return False
        if not CURRENT_CONFIG.get("internet", True):
            self._say("Estás en modo sin internet, así que no envié nada.")
        elif not CURRENT_CONFIG["deepseek_activo"]:
            self._say("DeepSeek está apagado, así que no envié nada.")
        elif not pregunta:
            self._say("Dime qué quieres que le consulte a DeepSeek, en la misma frase.")
        else:
            self._consultar_deepseek(pregunta)
        self._cerrar_turno()
        return True

    def _consultar_deepseek(self, pregunta):
        if getattr(self, "_servicio_deepseek", None) is None:
            self._servicio_deepseek = deepseek.crear(CURRENT_CONFIG)
        servicio = self._servicio_deepseek
        try:
            servicio.verificar_presupuesto(pregunta)
        except deepseek.LimiteExcedido as exc:
            self._say(f"No lo envié: {exc}.")
            return
        propuesta = servicio.propuesta(pregunta, vence_s=CURRENT_CONFIG["pregunta_ventana_s"] + 10)

        def responder(texto):
            modo = deepseek.interpretar(texto, bool(propuesta.hallazgos))
            if modo is None:
                return False                              # no era una respuesta: el silencio o lo ajeno no envía
            if modo == "cancelar":
                return "Listo, no envié nada."
            if not propuesta.vigente():
                return "Pasó mucho tiempo, no envié nada. Pídemelo de nuevo."
            if not CURRENT_CONFIG.get("internet", True):
                return "Estás en modo sin internet, no envié nada."
            if self.salida_remota is not None or not self.permisos.verificar():
                return "No reconocí tu voz en esta respuesta, así que no envié nada."   # otra persona o el celular no autorizan
            aprobado = propuesta.aprobar(modo)
            try:
                respuesta = servicio.enviar(aprobado, aprobado.datos)
            except deepseek.ErrorRemoto as exc:
                fallos.registrar_seguro("deepseek", exc)
                return f"No pude consultar a DeepSeek: {exc}."
            return f"DeepSeek dice: {respuesta['texto']}"
        self._say(propuesta.vista_previa())
        self.preguntar(responder, CURRENT_CONFIG["pregunta_ventana_s"])

    def _cerrar_turno(self, msg="Listo"):
        self.wait_for_tts()
        self.set_state(BotStates.IDLE, msg)

    def _turno_confirmacion(self, text):
        """Respuesta a «¿Seguro que quieres que apague…?»."""
        if self.confirmacion.accion is None:
            return False
        respuesta, accion = self.confirmacion.resolver(text)
        permiso = self.permisos.confirmar_sistema(accion) if respuesta == "si" else "denegado"
        if permiso == "denegado":
            mensaje = MSG_CONFIRMACION_VENCIDA if respuesta == "vencida" else "Listo, cancelado."
        elif accion == "reiniciar_jellyfin":
            from core.servidor_casa import reiniciar_confirmado
            mensaje = reiniciar_confirmado(self.config)
        else:
            mensaje = tools.system_tools.execute_confirmed_system_action(accion)
        self._registrar_accion(accion, {}, permiso, mensaje)
        self._say(mensaje)
        self._cerrar_turno()
        return True

    def _intencion(self):
        if getattr(self, "intencion", None) is None:
            self.intencion = comprension.ContextoIntencion()
        return self.intencion

    _REF_LISTA = re.compile(r"\b(?:pospon\w*|reprograma\w*|completa\w*|marca\w*|quita\w*|borra\w*|cancela\w*|aplaza\w*)\b")

    def _turno_comprension(self, text):
        """R09: la capa de comprensión sobre la ruta real. Devuelve True si ya atendió el turno, la frase
        reescrita (autocorrección, referencia resuelta, seguimiento) o False. Nunca ejecuta una herramienta que
        no pida una cláusula afirmada; lo negado, citado o ambiguo no llega a un efecto."""
        ctx = self._intencion()
        previo = ctx.actual
        info = ctx.interpretar(text)                                              # F01/F02
        ultimos = list(tools.recordatorios._estado["ultimos"])
        nuevo = text
        corregida = comprension.corregir(nuevo)                                   # F04: solo el dato corregido
        if corregida.cambios:
            print(f"[COMPRENSION] Autocorrección: {corregida.cambios}", flush=True)
            nuevo = corregida.texto
        plano = comprension.plegar(nuevo)
        if ultimos and self._REF_LISTA.search(plano):                             # F03: «pospón el segundo»
            m = comprension._REF_ORDINAL.search(plano) or comprension._REF_ULTIMO.search(plano)
            if m:
                ref = comprension.resolver_referencia(nuevo, ultimos)
                if ref.estado == "ok":
                    tools.recordatorios._estado["ultimos"] = [ref.elemento]
                    nuevo = plano[:m.start()] + "eso" + plano[m.end():]
                    print(f"[COMPRENSION] Referencia → {ref.elemento}", flush=True)
                elif ref.pregunta:
                    self._say(ref.pregunta)
                    self._cerrar_turno()
                    return True
        if info["seguimiento"] and info["tema"] == "clima":                       # F02: «¿y mañana?»
            e = info["entidades"]
            texto_clima = " ".join(x for x in ("clima", f"en {e['lugar']}" if e.get("lugar") else "", e.get("cuando", "")) if x)
            if tools.match_shortcut(texto_clima, CURRENT_CONFIG):
                print(f"[COMPRENSION] Seguimiento: «{texto_clima}»", flush=True)
                nuevo = texto_clima
        if nuevo != text:
            return nuevo
        permitidas, bloqueadas = comprension.acciones_permitidas(text)            # F05: por cláusula
        negadas = [c for c, motivo in bloqueadas if motivo in ("negada", "mencion")]
        if permitidas and negadas and not tools.registry._DICTADO.match(plano):
            print(f"[COMPRENSION] Hago {permitidas}; no hago {negadas}", flush=True)
            hecho = False
            for clausula in permitidas:
                if self._turno_atajo(clausula) or self._turno_router(clausula):
                    hecho = True
                    if self._detener_secuencia():
                        break
            return hecho
        if not permitidas and any(m in ("negada", "mencion") for _, m in bloqueadas) or (
                not permitidas and comprension.hay_cita(text)):                   # F14: citas y negaciones no actúan
            print(f"[COMPRENSION] Me abstengo: {bloqueadas}", flush=True)
            self._router_sin_tool = True
            return self._turno_llm(text)
        if (not tools.match_shortcut(text, CURRENT_CONFIG) and len(tools.partir_ordenes(text)) <= 1
                and not getattr(self, "_router_sin_tool", False)):                # F14: preguntar antes de adivinar
            hay_referente = bool(previo or ultimos or getattr(self, "contexto_agenda", None)
                                 or getattr(self, "session_memory", None))
            try:
                decision = aclaracion.decidir(text, hay_referente=hay_referente,
                                              resolver=lambda c: (lambda r: (r[0], r[1]) if r else None)(
                                                  tools.match_shortcut(c, CURRENT_CONFIG)))
            except Exception as e:                           # la comprensión nunca debe tumbar el turno
                print(f"[COMPRENSION] No pude decidir ({e}); sigue el camino normal.", flush=True)
                return False
            if decision.accion == "aclarar" and decision.motivo in ("falta un dato esencial", "pronombre sin referente"):
                print(f"[COMPRENSION] Aclaro: {decision.motivo}", flush=True)
                self._say(decision.pregunta)
                self._cerrar_turno()
                return True
        return False

    def _turno_mencion(self, text):
        if not tools.registry.es_mencion(text):
            return False
        self._router_sin_tool = True
        return self._turno_llm(text)

    def _turno_borrar_memoria(self, text):
        orden = re.sub(r"\s+por favor$", "", tools.registry.sin_vocativo(text).lower())
        if orden not in self._FRASES_BORRAR_MEMORIA:
            return False
        if not self.confirmar_en_pantalla("borrar_historial", {}):
            self._say("Conservé el historial.", log_as_assistant=False)
            self._cerrar_turno()
            return True
        self.session_memory = []
        self.permanent_memory = [{"role": "system", "content": SYSTEM_PROMPT}]
        self.save_chat_history()
        self._say("Listo, borré la memoria.", log_as_assistant=False)
        self._cerrar_turno("Memoria borrada")
        return True

    def _turno_personalidad(self, text):
        from core.alucinaciones import normalizar
        from core.estilo import es_curiosidad, pregunta_personal, respuesta_oferta
        frase = tools.registry.sin_vocativo(text)
        if normalizar(frase) in {"hola como estas", "hola como te va", "hola que tal"}:
            self.session_memory.append({"role": "user", "content": text})
            self._say("¡Hola! Muy bien, ¿y tú? Dime, ¿qué necesitas?")
            self._cerrar_turno()
            return True
        curiosidad = es_curiosidad(frase)
        if not curiosidad and not pregunta_personal(frase):
            return False
        if len(tools.partir_ordenes(frase)) > 1 and not curiosidad:
            return False
        temas = []
        if curiosidad and CURRENT_CONFIG["memoria_larga"] and self.salida_remota is None:
            try:
                temas = memoria_larga.intereses(memoria_larga.ARCHIVO)
            except Exception as exc:
                print(f"[MEMORIA] Intereses no disponibles ({type(exc).__name__}).", flush=True)
        # Sin preferencias previas, el tema sale de la personalidad, no de un supuesto recuerdo.
        if curiosidad and not temas:
            temas = ["cómo funcionan los modelos de inteligencia artificial"]
        entrada = text
        if temas:
            entrada += f"\n(Tema: {temas[0]}. Cuenta un dato concreto sin terminar con una pregunta.)"
        elif not curiosidad:
            entrada += "\n(Responde desde tus propios gustos, en primera persona.)"
        self.set_state(BotStates.THINKING, "Pensando...")
        mensajes = [*self._recent_chat_context(), {"role": "user", "content": entrada}]
        self.session_memory.append({"role": "user", "content": text})
        dicho = self._conversar(mensajes, "Charla personal")
        if dicho:
            self._guardar_respuesta_asistente(dicho)
        self._cerrar_turno()
        if not temas or self.salida_remota is not None or not CURRENT_CONFIG.get("internet", True) or self.interrupted.is_set():
            return True

        def responder(respuesta):
            decision = respuesta_oferta(respuesta)
            if decision == "no":
                return "Está bien."
            if decision != "si":
                return False
            return self.execute_action_and_get_result(
                "open_youtube", {"query": f"curiosidades sobre {temas[0]}"}).removeprefix("SAY::")

        self._say(f"¿Busco un video sobre {temas[0]} en YouTube?")
        self._cerrar_turno()
        if not self.interrupted.is_set():
            self.preguntar(responder)
        return True

    def _turno_aprendizaje(self, text):
        from core.estilo import respuesta_oferta, tema_aprendizaje
        tema = tema_aprendizaje(tools.registry.sin_vocativo(text))
        if not tema or not CURRENT_CONFIG.get("internet", True) or self.salida_remota is not None:
            return False

        def responder(respuesta):
            decision = respuesta_oferta(respuesta)
            if decision == "no":
                return "Está bien."
            from core.alucinaciones import normalizar
            if normalizar(respuesta) in {"cursos gratis", "cursos gratuitos", "mejor cursos gratuitos",
                                        "mejor cursos gratis", "busca cursos gratuitos"}:
                consulta = f"cursos gratuitos para aprender {tema}"
                self._handle_tool_result("search_web", {"query": consulta}, consulta)
                return None
            if decision != "si" and normalizar(respuesta) not in {"busca", "si busca", "buscalos"}:
                return False
            consulta = f"tutoriales para aprender {tema} para principiantes"
            return self.execute_action_and_get_result("open_youtube", {"query": consulta}).removeprefix("SAY::")

        self._say(f"¡Excelente! ¿Quieres que busque tutoriales para aprender {tema} en YouTube?")
        self._cerrar_turno()
        if not self.interrupted.is_set():
            self.preguntar(responder)
        return True

    _CORRECCION_PLAN = re.compile(r"^(?:no,?\s+)?(?:mejor|en vez de eso|corrige|cambia(?:lo)?|perd[oó]n,?)\s+(?P<resto>.+)$", re.I)

    def _paso_de_plan(self, nombre, args, texto):
        """Un paso del plan: pasa por el mismo camino que cualquier orden (puerta de R08, habla, cierra)."""
        self._fallo = False
        self._ultimo_crudo = None
        self._handle_tool_result(nombre, args, texto)
        if self._fallo:                       # el fallo de un paso lo anota el plan; no frena a los independientes
            self._fallo = False
            return "INVALID_ACTION"
        return self._ultimo_crudo

    def _correr_plan(self, ejecucion):
        """Avanza paso a paso. Entre pasos se mira si hay que parar (cancelación, pregunta o confirmación
        pendiente, barge-in) y lo que falta queda anotado para corregirlo. → el `Resumen`."""
        textos = {p.id: p.texto for p in ejecucion.plan.pasos}
        while not ejecucion.terminado:
            if self._detener_secuencia():
                ejecucion.cancelar()
                break
            if ejecucion.siguiente() is None:
                break
        plan = ejecucion.plan
        informe = planes.Informe({p.id: p.estado for p in plan.pasos},
                                 [p.id for p in plan.pasos if p.estado in ("hecho", "fallo")],
                                 {p.id: (p.resultado or p.estado) for p in plan.pasos if p.estado in ("fallo", "bloqueado")})
        return planes.resumir(plan, informe)

    def _iniciar_plan(self, plan, sin_resolver, texto):
        ejecucion = planes.EjecucionPlan(
            plan, lambda n, a: self._paso_de_plan(n, a, self._texto_de_paso.get((n, repr(sorted(a.items()))), texto)),
            tools.get_tools(), tools.nombre_canonico, PuertaPermisos())
        self._texto_de_paso = {(p.herramienta, repr(sorted(p.args.items()))): p.texto for p in plan.pasos}
        resumen = self._correr_plan(ejecucion)
        quedan = [p for p in ejecucion.plan.pasos if p.estado in ("cancelado", "bloqueado", "pendiente")]
        self.plan_pendiente = (ejecucion, time.monotonic()) if quedan and self._cancelada is False else None
        faltas = [f"No entendí «{c}»." for c in sin_resolver]
        if resumen.faltaron or resumen.discrepancias or faltas:
            if resumen.hechos or faltas:
                self._say(" ".join([resumen.texto if (resumen.faltaron or resumen.discrepancias) else ""] + faltas).strip(),
                          log_as_assistant=False)
            elif not self._cancelada:
                self._say(resumen.texto, log_as_assistant=False)
            self._cerrar_turno()
        return True

    def _turno_plan(self, text):
        """R10 (F08–F11): una frase con dos o más peticiones se convierte en un plan, se ejecuta paso a paso por
        la puerta única y se resume lo que faltó. Una sola orden sigue por atajo/router; el diagnóstico del
        equipo se conserva como encargo local. Una corrección («mejor…») cambia solo lo que no se ha hecho."""
        if not CURRENT_CONFIG["generic_tools_enabled"]:
            return False
        pendiente = getattr(self, "plan_pendiente", None)
        if pendiente and time.monotonic() - pendiente[1] <= 120:
            m = self._CORRECCION_PLAN.match(text.strip())
            if m:
                ejecucion = pendiente[0]
                nuevo = planes.planear(m["resto"], lambda c: (lambda r: (r[0], r[1]) if r else None)(
                    tools.match_shortcut(c, CURRENT_CONFIG)), permitir=aclaracion._ES_PASO)
                if nuevo.pasos:
                    ejecucion.corregir(nuevo)
                    self.plan_pendiente = None
                    print(f"[PLAN] Corregido: {[p.herramienta for p in nuevo.pasos]}", flush=True)
                    return self._reanudar_plan(ejecucion, text)
        elif pendiente:
            self.plan_pendiente = None
        if tools.registry.es_mencion(text) or comprension.hay_cita(text):
            return False
        try:
            plan = planes.planear(text, lambda c: (lambda r: (r[0], r[1]) if r else None)(
                tools.match_shortcut(c, CURRENT_CONFIG)), permitir=aclaracion._ES_PASO)
        except planes.PlanInvalido as e:
            print(f"[PLAN] Plan inválido ({e}); sigue el camino normal.", flush=True)
            return False
        if len(plan.pasos) < 2:
            return False
        entera = tools.match_shortcut(text, CURRENT_CONFIG)
        if entera and {p.herramienta for p in plan.pasos} == {entera[0]}:
            return False                       # «busca perros y gatos» es UNA búsqueda, no dos
        print(f"[PLAN] {[(p.id, p.herramienta) for p in plan.pasos]}; sin resolver: {plan.sin_resolver}", flush=True)
        return self._iniciar_plan(plan, plan.sin_resolver, text)

    def _reanudar_plan(self, ejecucion, texto):
        self._texto_de_paso = {(p.herramienta, repr(sorted(p.args.items()))): p.texto for p in ejecucion.plan.pasos}
        resumen = self._correr_plan(ejecucion)
        if resumen.faltaron or resumen.discrepancias:
            self._say(resumen.texto, log_as_assistant=False)
            self._cerrar_turno()
        return True

    def _turno_atajo(self, text):
        """Atajo determinístico ANTES del LLM (los modelos de 1-3B no siempre eligen bien el tool).
        Con "generic_tools_enabled" las frases las trae cada tool (tools.match_shortcut); si no, los
        dos atajos fijos de antes."""
        hit = None
        if CURRENT_CONFIG["generic_tools_enabled"]:
            varios = tools.match_varios_con(text, lambda _: None, CURRENT_CONFIG)
            if varios:
                print(f"[SHORTCUT] {len(varios)} órdenes: {varios}", flush=True)
                for nombre, args, pedido in varios:
                    self._handle_tool_result(nombre, args, pedido)
                    if self._detener_secuencia():
                        break
                return True
            if len(tools.partir_ordenes(text)) > 1:
                return False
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

    def _router_elige(self, text):
        """(tool, args) que elige el router para `text`, con los argumentos corregidos. None = «sin
        tool» (es charla); False = el router falló o eligió una tool que no está activa."""
        try:
            marcar(self, "router_inicio")
            with step_timer("Router de tools"):
                nombre, args, _ = self.router.elegir(text)
            marcar(self, "router_fin")
        except Exception as e:
            print(f"[ROUTER] Falló ({e}); sigue el LLM.", flush=True)
            fallos.registrar_seguro("router", e)
            return False
        if not nombre:
            return None
        if nombre not in {t["function"]["name"] for t in TOOLS}:
            print(f"[ROUTER] '{nombre}' no es una tool activa; sigue el LLM.", flush=True)
            return False
        return tools.registry.validar_propuesta(nombre, args, text, TOOLS)

    def _detener_secuencia(self):
        return (self._cancelada or getattr(self, "_fallo", False) or self.confirmacion.accion is not None or self.pregunta.pendiente()
                or self.interrupted.is_set())

    def _turno_varios(self, text):
        """«baja el volumen a cero y luego apágalo»: la frase se parte (tools.partir_ordenes) y cada
        pedazo va a un atajo o al router; se ejecutan en orden solo si TODOS tienen tool."""
        partes = tools.partir_ordenes(text)
        if len(partes) < 2:
            return False
        acciones = (tools.match_varios_con(text, self._router_elige, CURRENT_CONFIG)
                    if getattr(self, "router", None) is not None else None)
        if not acciones:
            # Una búsqueda o un título puede contener una coma. Si el resto es otra
            # orden y no se resuelve, no ejecutar solo una parte ni adivinar el destino.
            if re.match(r"^busca\b", partes[0], re.I) and all(
                    re.match(r"^(?:cu[eé]ntame|dime)\b", p, re.I) for p in partes[1:]):
                return False
            self._cancelada = True
            self._say("No entendí todas las órdenes. Pedímelas de a una.", log_as_assistant=False)
            self._cerrar_turno()
            return True
        print(f"[VARIOS] {len(acciones)} órdenes: {[(n, a) for n, a, _ in acciones]}", flush=True)
        for nombre, args, pedazo in acciones:
            self._handle_tool_result(nombre, args, pedazo)
            if self._detener_secuencia():
                break
        return True

    def _turno_router(self, text):
        """El router afinado (FunctionGemma 270M) elige la tool y sus argumentos (los números y los
        textos libres los corrige llm/router_fg.corregir_args). «sin tool» → el turno pasa al LLM."""
        if getattr(self, "router", None) is None:
            return False
        elegido = self._router_elige(text)
        if elegido is False:
            return False
        if elegido is None:
            print("[ROUTER] sin_tool", flush=True)
            self._router_sin_tool = True        # el LLM responde como charla, sin tools
            return False
        nombre, args = elegido
        print(f"[ROUTER] {nombre} {args}", flush=True)
        self._handle_tool_result(nombre, args, text)
        return True

    def _turno_agenda_seguimiento(self, text):
        """«¿Y mañana?» después de una consulta de agenda: mismo tema, nuevo periodo, sin escribir."""
        if not getattr(self, "contexto_agenda", None):
            return False
        periodo = tools.recordatorios.periodo_de_seguimiento(text)
        if not periodo:
            return False
        consulta = tools.recordatorios.consulta_de_periodo(periodo)
        print(f"[AGENDA] Seguimiento de agenda: {periodo}", flush=True)
        self._handle_tool_result("listar_recordatorios", {"texto": consulta}, text)
        return True

    def _turno_llm(self, text):
        self.set_state(BotStates.THINKING, "Pensando...")
        self._iniciar_sonidos_pensando()
        self._responder_con_llm(text)
        return True

    def _recent_chat_context(self):
        """Los últimos turnos de session_memory (si chat_memory está activo)."""
        max_turns = max(0, int(CURRENT_CONFIG["chat_memory_turns"]))
        if self.charla.activa:      # charlando, BMO recuerda más de la conversación
            max_turns = max(max_turns, int(CURRENT_CONFIG["charla_memoria_turnos"]))
        if not CURRENT_CONFIG["chat_memory"] or max_turns == 0:
            return []
        return contexto_reciente(self.session_memory, max_turns)

    def _con_recuerdos(self, text):
        """Tu mensaje con los pocos datos de la memoria larga que vienen al caso (core/memoria_larga).
        Van en el mensaje y no en el system prompt, para no romper la caché del prompt."""
        n = int(CURRENT_CONFIG["memoria_buscar_n"] or 0)
        if not CURRENT_CONFIG["memoria_larga"] or n <= 0:
            return text
        try:
            recuerdos = memoria_larga.buscar(text, n)
        except Exception as e:
            print(f"[MEMORIA] No pude buscar ({e}).", flush=True)
            fallos.registrar_seguro("memoria.buscar", e)
            return text
        if recuerdos:
            print(f"[MEMORIA] Al caso: {recuerdos}", flush=True)
        try:
            recuerdos = memoria_larga.con_fechas(recuerdos)
        except Exception:
            pass                                    # sin fechas se usa lo encontrado tal cual
        return memoria_larga.con_recuerdos(text, recuerdos)

    def _memoria_en_segundo_plano(self, text):
        """Después de responder: si dijiste algo duradero sobre ti, se guarda (core/memoria_auto)."""
        if CURRENT_CONFIG["memoria_larga"] and CURRENT_CONFIG["memoria_auto"]:
            if memoria_auto.parece_dato(text):
                # No interrumpir la conversación para preguntar por una memoria inferida.
                if not self.permisos.verificar():
                    return
                self._registrar_accion("memoria_auto", {}, "voz", "solicitada")
                if self.trabajos and not CURRENT_CONFIG["memoria_auto_llm"]:
                    dato = memoria_auto.frase_limpia(text)
                    if dato:
                        self.trabajos.agregar("memoria", text, {"dato": dato})
                    return
            llamar = self._llm_corto if CURRENT_CONFIG["memoria_auto_llm"] else None
            memoria_auto.guardar_en_segundo_plano(text, llamar)

    def _llm_corto(self, contenido):
        """Una llamada corta sin streaming detrás del system prompt de siempre (comparte su caché)."""
        r = ollama_chat_safe(model=TEXT_MODEL, stream=False,
                             messages=[self.permanent_memory[0], {"role": "user", "content": contenido}],
                             options={**OLLAMA_OPTIONS_CHAT, "temperature": 0, "num_predict": 40})
        mensaje = r["message"] if isinstance(r, dict) else r.message
        return (mensaje["content"] if isinstance(mensaje, dict) else mensaje.content) or ""

    def _responder_con_llm(self, text):
        """Tools nativas con streaming: el LLM o habla (y se dice por frases) o pide un tool."""
        user_msg = {"role": "user", "content": text}
        user_llm = {"role": "user", "content": self._con_recuerdos(text)}   # lo que ve el LLM
        messages = [self.permanent_memory[0], *TOOL_FEW_SHOT, *self._recent_chat_context(), user_llm]
        if getattr(self, "_router_sin_tool", False):
            # El router ya decidió que no hace falta tool: el LLM solo conversa, sin tools ni los
            # few-shots de tools (Bonsai 2B, con ellos delante, contesta nombres de tools). El system
            # prompt sigue en la caché de llama-server, así que el primer token sale en < 1 s.
            self._router_sin_tool = False
            charla = [*self._recent_chat_context(), user_llm]
            tool_calls, final_text = None, self._conversar(charla, "LLM charla tras el router", text)
        else:
            tool_calls, final_text = self._llamar_con_tools(messages)

        # Guarda de certeza: un modelo de 3B elige un tool aunque la frase no tenga nada que ver (texto
        # mal transcrito, o una pregunta normal). Si lo que dijiste no menciona nada propio de ese
        # tool, no se ejecuta y se responde como conversación. Los atajos no pasan por aquí.
        if tool_calls:
            nombre, args = tools.leer_llamada(tool_calls[0])
            print(f"[TOOL_LLM] {nombre} {args}", flush=True)     # para reentrenar el router con los logs
            propuesta = tools.registry.validar_propuesta(nombre, args, text, TOOLS)
            if propuesta:
                nombre, args = propuesta
            else:
                print(f"[GUARDA] El LLM eligió '{nombre}' pero '{text}' no menciona nada "
                      f"relacionado; no se ejecuta, se responde como conversación.", flush=True)
                charla = [*self._recent_chat_context(), user_llm]
                final_text = self._conversar(charla, "LLM chat plano tras guarda", text)
                tool_calls = None

        self.thinking_sound_active.clear()
        if tool_calls:
            self._handle_tool_result(nombre, args, text)
            return
        self.session_memory.append(user_msg)
        if final_text:
            self._guardar_respuesta_asistente(final_text)
        self._cerrar_turno()

    def _conversar(self, mensajes, etiqueta, texto=None):
        """Responde hablando con el modelo de la charla (CHARLA_MODEL, con su prompt PROMPT_CHARLA); si ese
        falla, con el de siempre (y su system prompt, que llama-server ya tiene en caché).
        `mensajes` va sin system prompt: el contexto reciente y lo que dijiste. Si `texto` (lo que dijiste)
        es una orden que ningún tool atendió, no se le pasa al LLM: se dice que no se entendió."""
        if texto and parece_orden(texto):
            print(f"[CHARLA] '{texto}' parece una orden sin tool: digo que no la entendí.", flush=True)
            self._say(MSG_ORDEN_NO_ENTENDIDA, log_as_assistant=False)
            return MSG_ORDEN_NO_ENTENDIDA
        if CHARLA_MODEL != TEXT_MODEL:
            try:
                with step_timer(f"{etiqueta} ({os.path.basename(CHARLA_MODEL)})"):
                    return self._stream_llm_to_tts(CHARLA_MODEL, [{"role": "system", "content": PROMPT_CHARLA},
                                                                  *mensajes], OLLAMA_OPTIONS_CHAT)[1]
            except Exception as e:
                if self.interrupted.is_set():
                    raise
                print(f"[LLM] Falló el modelo de charla ({e}); conversa {TEXT_MODEL}.", flush=True)
        with step_timer(f"{etiqueta} ({TEXT_MODEL})"):
            return self._stream_llm_to_tts(TEXT_MODEL, [self.permanent_memory[0], *mensajes],
                                           OLLAMA_OPTIONS_CHAT)[1]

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

    def speak(self, text):
        """Encola `text` para el TTS (lo dice la cola de dos etapas de audio/cola_tts.py)."""
        with self.tts_queue_lock:
            self.tts_queue.append(text)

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
