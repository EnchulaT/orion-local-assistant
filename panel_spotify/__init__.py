"""Panel manual de Spotify (H14). Solo lo usa el usuario con clics; ningún módulo de voz ni de herramientas lo importa.

Developer Policy III.03 prohíbe controlar Spotify por voz con la Web API, así que este paquete está aislado a
propósito: no importa nada de `core`, `tools`, `llm` ni `audio`, y la credencial vive fuera del repositorio
(`~/.config/orion-spotify/`, permisos 0600), en una carpeta que el agente tiene bloqueada. Lanzar:
`./venv/bin/python -m panel_spotify` y abrir la dirección que imprime.
"""
