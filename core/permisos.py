"""Autorización local por acción. Nunca se interpreta una respuesta del modelo como permiso."""
import json
import math
import subprocess

LECTURA = frozenset({
    "get_time", "battery_status", "calculate", "contar_chiste", "estado_pc", "tv_volumen_actual", "tv_app_activa",
    "listar_recordatorios", "que_sabes_de_mi", "check_whatsapp", "terminar_charla", "estado_trabajos",
    "consultar_jellyfin", "consultar_errores_jellyfin", "consultar_arr",
})
WEB = frozenset({"search_web", "deep_research", "clima", "buscar_youtube_tv"})
SISTEMA = frozenset({"system_shutdown", "system_reboot", "system_suspend", "reiniciar_jellyfin"})
REVERSIBLES = frozenset({
    "abrir_app", "abrir_spotify", "abrir_univalle", "abrir_roblox", "abrir_whatsapp",
    "activar_charla", "activar_silencio", "terminar_silencio", "confirmar_rutina", "rechazar_rutina", "mis_rutinas", "mostrar_culebrita", "esconder_culebrita", "set_timer", "crear_recordatorio",
    "recordar", "tv_apagar", "tv_encender", "tv_subir_volumen", "tv_bajar_volumen",
    "tv_fijar_volumen", "tv_abrir_app", "tv_control", "open_youtube", "spotify_musica", "spotify_control",
    "youtube_tv", "reproducir_youtube", "encargar", "cancelar_encargo", "descartar_encargo", "consultar_correo", "consultar_calendario",
    # R05: reversibles (el recordatorio queda en el histórico); sin esto pedirían pantalla cada vez
    "completar_contexto", "posponer_recordatorio", "reprogramar_recordatorio", "completar_recordatorio",
})
TITULOS = {
    "system_shutdown": "Apagar el computador",
    "system_reboot": "Reiniciar el computador",
    "system_suspend": "Suspender el computador",
    "reiniciar_jellyfin": "Reiniciar únicamente Jellyfin en el servidor de casa",
    "borrar_historial": "Borrar el historial de conversación",
    "olvidar": "Borrar recuerdos que contengan este texto",
    "quitar_recordatorios": "Quitar estos recordatorios",
    "completar_recordatorio": "Marcar este recordatorio como hecho",
    "consultar_correo": "Leer asuntos y remitentes de Gmail",
    "consultar_calendario": "Leer eventos de Google Calendar",
}


def confirmar_pantalla(nombre, args, origen):
    """Un único permiso explícito, con cancelar por defecto y cierre por tiempo."""
    detalles = json.dumps(args, ensure_ascii=False, sort_keys=True, default=str)
    if len(detalles) > 1600:
        return False
    mensaje = f"{TITULOS.get(nombre, nombre)}\nOrigen: {origen}"
    if args:
        mensaje += f"\n\n{detalles}"
    try:
        r = subprocess.run(["zenity", "--question", "--no-markup", "--default-cancel", "--timeout=30",
                            "--title=Orión · Confirmar acción", "--ok-label=Permitir una vez",
                            "--cancel-label=Cancelar", "--text=" + mensaje], timeout=35, check=False)
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


class Permisos:
    """El audio solo vive en este turno. La cola y el teléfono nunca heredan una voz verificada."""

    def __init__(self, config, pantalla=confirmar_pantalla):
        self.config = config
        self.pantalla = pantalla
        self.verificador = None
        self.iniciar("sin identificar")

    def iniciar(self, origen, audio=None):
        self.origen = origen
        self.audio = audio
        self.verificada = None

    def verificar(self):
        if self.verificada is not None:
            return self.verificada
        self.verificada = False
        umbral = self.config.get("voz_orden_min")
        if not self.audio or umbral is None or self.origen in ("REMOTO", "COLA"):
            return False
        try:
            from audio.hablante import VerificadorVoz, leer_wav
            if self.verificador is None:
                self.verificador = VerificadorVoz(self.config["charla_modelo_voz"], self.config["charla_perfil_voz"])
            muestras, sr = leer_wav(self.audio)
            if len(muestras) < sr * 0.6:
                return False
            valor = self.verificador.parecido(muestras, sr)
            self.verificada = valor is not None and math.isfinite(valor) and 0 < float(umbral) <= valor <= 1.00001
        except Exception as e:
            print(f"[VOZ] Verificación no disponible ({type(e).__name__}).", flush=True)
        return self.verificada

    def autorizar(self, nombre, args, esquemas, nombre_canonico):
        """R08: la ÚNICA puerta antes de un efecto. Valida herramienta y argumentos (esquema y alcance) contra el
        catálogo del turno y decide el permiso según origen, voz, internet y gravedad. Nada se ejecuta aquí.
        → (permiso, Validacion). `permiso` = voz | pantalla | consulta | lectura | denegado | sin internet |
        inválida; solo cambia `args` por los ya normalizados (`validacion.args`)."""
        from core.validacion import validar_llamada
        v = validar_llamada(nombre, args, esquemas, nombre_canonico, None, requieren=())
        if not v.ok:
            return "inválida", v
        return self.decidir(v.nombre, v.args), v

    def decidir(self, nombre, args):
        if not self.config.get("internet", True):
            if nombre in WEB | {"youtube_tv", "reproducir_youtube", "open_youtube", "consultar_correo",
                                 "consultar_calendario", "abrir_whatsapp", "abrir_univalle", "spotify_musica"}:
                return "sin internet"
            if nombre == "abrir_app":
                from tools.apps import SITIOS, limpiar_pedido
                if limpiar_pedido(str(args.get("app", ""))).lower() in SITIOS:
                    return "sin internet"
        if nombre in LECTURA:
            return "lectura"
        if nombre in WEB:
            return "consulta" if self.config.get("internet", True) else "sin internet"
        if nombre in SISTEMA or nombre in ("quitar_recordatorios", "completar_recordatorio"):
            return "pendiente"  # solo emite la pregunta. La ejecución usa confirmar_sistema.
        if nombre in REVERSIBLES and self.verificar():
            return "voz"
        return self.pedir(nombre, args)

    def pedir(self, nombre, args):
        return "pantalla" if self.pantalla(nombre, args, self.origen) else "denegado"

    def confirmar_sistema(self, nombre):
        if nombre not in SISTEMA:
            return "denegado"
        return "voz confirmada" if self.verificar() else self.pedir(nombre, {})


class PuertaPermisos:
    """R10: lo que `core.planes.ejecutar_plan` pregunta antes de cada paso («¿hay autorización vigente?») se
    contesta con el único control del agente. Un plan NO concede nada por su cuenta: la decisión (voz, pantalla,
    confirmación de apagar…) se toma AL ACTUAR, paso por paso, en `BotGUI.execute_action_and_get_result`
    (`Permisos.autorizar`); lo que se pidió hace un minuto no autoriza lo de ahora."""
    def estado(self, nombre):
        return "vigente"

    def consumir(self, nombre):
        return True
