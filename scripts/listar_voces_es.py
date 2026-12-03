"""Lista las voces de Piper en español de calidad media (catálogo de rhasspy/piper-voices).

Uso:
    ./venv/bin/python scripts/listar_voces_es.py

Solo lee el catálogo; no descarga los modelos. El catálogo no indica el género de cada voz:
hay que escucharlas (ver el paso 3 del plan, Tarea 20).
"""
import json
import urllib.request

CATALOGO = "https://huggingface.co/rhasspy/piper-voices/resolve/main/voices.json"


def main():
    with urllib.request.urlopen(CATALOGO, timeout=60) as resp:
        voces = json.load(resp)
    print(f"Voces en el catálogo: {len(voces)}\n")
    print("Español, calidad media:")
    for clave, datos in sorted(voces.items()):
        if datos.get("language", {}).get("family") != "es" or datos.get("quality") != "medium":
            continue
        hablantes = datos.get("num_speakers", 1)
        mapa = datos.get("speaker_id_map") or {}
        print(f"  {clave}  hablantes={hablantes}  speaker_id_map={mapa or '-'}")


if __name__ == "__main__":
    main()
