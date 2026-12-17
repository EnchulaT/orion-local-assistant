"""Gmail y Calendar por HTTPS. Solo cabeceras de entrada y eventos del calendario principal."""
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

CARPETA = Path.home() / ".config" / "orion"
CLIENTE = CARPETA / "google-client.json"
ALCANCES = ("https://www.googleapis.com/auth/gmail.metadata",
            "https://www.googleapis.com/auth/calendar.events.readonly")
TOKEN = "https://oauth2.googleapis.com/token"
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me/messages"
EVENTOS = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
ZONA = ZoneInfo("America/Bogota")


class SinCuenta(Exception):
    pass


def cliente(ruta=CLIENTE):
    try:
        c = json.loads(ruta.read_text())["installed"]
        return {k: c[k] for k in ("client_id", "client_secret")}
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise SinCuenta("Falta el cliente OAuth de escritorio.") from exc


def llavero(client_id, nuevo=None):
    """El token de renovación nunca va en argv, en config ni en el historial de Orión."""
    accion = ["lookup"] if nuevo is None else ["store", "--label=Orión · Google de solo lectura"]
    try:
        r = subprocess.run(["secret-tool", *accion, "aplicacion", "orion", "cliente", client_id],
                           input=nuevo, capture_output=True, text=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        raise SinCuenta("No se pudo acceder al llavero.") from exc
    if nuevo is None and not r.stdout.strip():
        raise SinCuenta("No hay autorización guardada.")
    return r.stdout.strip()


def renovar():
    from core import red
    red.exigir()
    datos = cliente()
    token = llavero(datos["client_id"])
    r = requests.post(TOKEN, data={**datos, "refresh_token": token, "grant_type": "refresh_token"},
                      timeout=6, allow_redirects=False)
    if r.status_code in (400, 401):
        raise SinCuenta("Vuelve a autorizar la cuenta.")
    r.raise_for_status()
    return r.json()["access_token"]


def consultar(url, parametros, token):
    from core import red
    red.exigir()
    respuesta = requests.get(url, params=parametros, headers={"Authorization": "Bearer " + token},
                             timeout=6, allow_redirects=False)
    if respuesta.status_code in (401, 403):
        raise SinCuenta("La cuenta no concedió acceso de lectura.")
    respuesta.raise_for_status()
    return respuesta.json()


def corto(texto):
    return " ".join(str(texto or "").split())[:100]


def correo(token):
    lista = consultar(GMAIL, {"labelIds": ["INBOX", "UNREAD"], "maxResults": 3,
                              "fields": "messages/id"}, token)
    lineas = []
    for msg in lista.get("messages", [])[:3]:
        ident = msg["id"]
        if not isinstance(ident, str) or not ident.isalnum():
            continue
        dato = consultar(GMAIL + "/" + ident,
                         {"format": "metadata", "metadataHeaders": ["From", "Subject"],
                          "fields": "payload/headers"}, token)
        cabeceras = {h["name"].lower(): corto(h.get("value")) for h in dato["payload"]["headers"]}
        de = cabeceras.get("from", "").split("<")[0].strip(' "')
        lineas.append(f"{de or 'Remitente sin nombre'}, {cabeceras.get('subject') or 'sin asunto'}")
    return "Correos sin leer. " + ". ".join(lineas) + "." if lineas else "No hay correos sin leer en la bandeja de entrada."


def calendario(token, manana=False, ahora=None):
    ahora = (ahora or datetime.now(ZONA)).astimezone(ZONA)
    fin_hoy = (ahora + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
    inicio = fin_hoy if manana else ahora
    fin = fin_hoy + timedelta(days=1) if manana else fin_hoy
    lista = consultar(EVENTOS, {"timeMin": inicio.isoformat(), "timeMax": fin.isoformat(),
                                "timeZone": ZONA.key, "singleEvents": "true", "orderBy": "startTime",
                                "maxResults": 5, "fields": "items(summary,start)"}, token)
    eventos = []
    for evento in lista.get("items", []):
        instante = evento.get("start", {}).get("dateTime")
        hora = datetime.fromisoformat(instante).astimezone(ZONA).strftime("%H:%M") if instante else "Todo el día"
        eventos.append(f"{hora}, {corto(evento.get('summary')) or 'evento sin título'}")
    dia = "mañana" if manana else "hoy"
    return (f"Para {dia}. " + ". ".join(eventos) + ".") if eventos else f"No quedan eventos para {dia}."


def leer(tipo, manana=False):
    try:
        token = renovar()
        return correo(token) if tipo == "correo" else calendario(token, manana)
    except SinCuenta:
        return "Necesito que vincules tu cuenta de Google en el portátil, con acceso de lectura."
    except (requests.RequestException, KeyError, ValueError, TypeError, AttributeError):
        return "No pude consultar Google ahora. Puedes seguir usando las funciones locales."
