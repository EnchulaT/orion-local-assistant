"""Construye una vista previa local a partir de las tres interfaces, sin agente, micrófono ni red."""
from html import escape
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def leer(ruta):
    return (RAIZ / ruta).read_text(encoding="utf-8")


def muestra():
    procesos = [{"nombre": nombre, "rss_mib": rss} for nombre, rss in (
        ("Orión · Python", 1651.5), ("Tiny Aya", 611.2), ("Bonsai 2B", 346.5), ("FunctionGemma", 193))]
    ejemplos = [
        ("Prendé la tele y poné salsa en YouTube", "varios", ["tv_encender", "youtube_tv"], "pantalla", 1080),
        ("Recuérdame el viernes comprar leche", "atajo", ["crear_recordatorio"], "voz", 910),
        ("¿Qué tengo pendiente?", "atajo", ["listar_recordatorios"], "lectura", 760),
        ("¿Por qué cambia el color del cielo?", "llm", [], "", 2310),
        ("Borra el recordatorio del mercado", "atajo", ["quitar_recordatorios"], "denegado", 1760)]
    turnos = []
    for i, (texto, ruta, acciones, permiso, ms) in enumerate(ejemplos):
        turnos.append({"fecha": f"2026-12-14T16:{50-i:02d}:21-05:00", "origen": "PTT" if i==1 else "WAKE",
                       "texto": texto, "ruta": ruta, "motor":"Nemotron",
                       "estado": "cancelado" if permiso == "denegado" else "completo",
                       "rss_mib": 2802.2, "procesos": procesos, "despertar": None,
                       "ms": {"fin_habla":0, "stt_cierre":352, "stt_listo":480+i*5, "tts_primer_audio":ms},
                       "acciones":[{"nombre":n, "args": {"consulta":"salsa"} if n == "youtube_tv" else {},
                                    "permiso":permiso, "resultado":"cancelado" if i == 4 else "listo", "ms":21}
                                   for n in acciones]})
    return {"turnos":turnos, "procesos":procesos, "trabajos":[{"tipo":"recordatorio", "texto":"Comprar leche",
            "estado":"hecho","resultado":"Comprar leche","intentos":1}]}


def tablero():
    contenido = leer("ui/tablero.html")
    contenido = contenido.replace('<link rel="stylesheet" href="/tablero.css">', '<style>'+leer("ui/tablero.css")+'</style>')
    contenido = contenido.replace('<script src="/tablero.js" defer></script>', '')
    js = "window.fetch=async()=>({ok:true,json:async()=>" + "(" + json.dumps(muestra(),ensure_ascii=False) + ")});\n"
    return contenido.replace("</body>", "<script>"+js+leer("ui/tablero.js")+"</script></body>")


def movil():
    contenido = leer("remoto/index.html")
    contenido = "\n".join(s for s in contenido.splitlines() if "<link " not in s and "<script " not in s)
    contenido = contenido.replace('</head>','<style>'+leer("remoto/celular.css")+'</style></head>')
    js = """
    window.fetch = async () => ({ok:true,json:async()=>({respuesta:"Me llegó tu ejemplo. En la vista previa no ejecuto órdenes."})});
    """
    js += leer("remoto/celular.js").split("function terminar(")[0]
    js += """
    micro.onclick=()=>actualizar("El micrófono está desactivado en esta demostración.");
    """
    return contenido.replace('src="/orion.svg"', 'src="data:image/svg+xml;base64,'+icono()+'"').replace(
        '</body>', '<script>'+js+'</script></body>')


def icono():
    import base64
    return base64.b64encode(leer("remoto/orion.svg").encode()).decode()


def pagina():
    vistas = {"Tablero":tablero(), "Celular":movil(), "Círculo":leer("ui/orion/index.html").replace(
        'location.search === "?demo"', 'true')}
    html = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Orión · Vista previa local</title>
    <style>
    *{box-sizing:border-box}body{margin:0;background:#0d131d;color:#f1f5fa;font:15px system-ui;display:flex;flex-direction:column;height:100dvh}
    header,nav{display:flex;align-items:center;gap:10px;flex-wrap:wrap;justify-content:center}
    header{padding:14px;background:#182333;border-bottom:1px solid #35435a}
    span{color:#bac8da;text-align:center}button{font:inherit;border:1px solid #35435a;background:transparent;color:#fff;
    padding:7px 14px;border-radius:20px;cursor:pointer}button[aria-selected=true]{color:#0d131d;background:#7ce7c4}
    iframe{border:0;width:100%;flex:1}iframe[title=Celular]{align-self:center;max-width:410px;max-height:830px;margin:auto;border:1px solid #35435a;border-radius:22px}
    iframe[title=Círculo]{margin:auto;flex:none;align-self:center;width:165px;height:98px}
    </style><header><nav>"""
    for titulo in vistas:
        html += '<button>'+titulo+'</button>'
    html += '</nav><span>Demo local · Ejemplos ficticios · Sin micrófono ni acciones reales</span></header>'
    for titulo, fuente in vistas.items():
        html += '<iframe sandbox="allow-scripts allow-forms" hidden title="'+titulo+'" srcdoc="'+escape(fuente,quote=True)+'"></iframe>'
    return html + """<script>
    const tabs=[...document.querySelectorAll("button")], frames=[...document.querySelectorAll("iframe")];
    tabs.forEach((tab,i)=>tab.onclick=()=>{tabs.forEach((t,j)=>{t.setAttribute("aria-selected",i===j);frames[j].hidden=i!==j;});});
    tabs[0].click();</script></html>"""


if __name__ == "__main__":
    destino = RAIZ / "logs/orion/vista-previa.html"
    destino.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    destino.write_text(pagina(), encoding="utf-8")
    print(destino)
