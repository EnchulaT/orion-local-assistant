"""«¿Está funcionando Jellyfin?»: estado de un servicio de la lista permitida (G15, `core/servicios_http.py`)."""
from core import servicios_http
from tools.registry import register_tool


def handle_estado_servicio(args=None, context=None):
    pedido = ((args or {}).get("servicio") or "").strip()
    if not pedido:
        return "SAY::¿De qué servicio?"
    config = getattr(context, "config", None) or {}
    nombre, estado = servicios_http.estado_servicio(pedido, config)
    if estado.estado == "no_permitido":
        return f"SAY::No tengo {nombre} en mi lista de servicios permitidos, así que no lo consulto."
    return "SAY::" + servicios_http.decir(nombre, estado)


register_tool(
    "estado_servicio",
    {"type": "function", "function": {
        "name": "estado_servicio",
        "description": "Checks whether a home service from the allowed list (e.g. Jellyfin) is running. Read-only.",
        "parameters": {"type": "object", "properties": {
            "servicio": {"type": "string", "description": "Name of the home service."}},
            "required": ["servicio"]}}},
    handle_estado_servicio,
    aliases=["service_status", "estado_jellyfin", "comprobar_servicio"],
    # Solo nombres conocidos de servicios caseros: «¿está prendida la tele?» no es de aquí. El resto lo
    # decide el modelo con el esquema.
    patterns=[r"^\W*(?:(?:oye|hey|bmo|ori[oó]n|oriel)\W+)*(?:¿\s*)?(?:est[aá]|funciona|anda|responde)\s+"
              r"(?:funcionando\s+|bien\s+)?(?:el\s+|la\s+)?(?P<servicio>jellyfin|plex|emby|pi[\s-]?hole|sonarr|radarr|"
              r"prowlarr|qbittorrent|home\s*assistant)(?:\s+(?:funcionando|bien|arriba|encendido|ca[ií]do))?\s*\??\W*$"],
)
