#!/usr/bin/env python3
"""Ventana de la cara de BMO: GTK3 + WebKit2 4.1 que muestra cara/web/index.html.

Corre con el Python del SISTEMA (trae `gi`); el venv de BMO no lo necesita. La lanza
cara/cliente.py (desde agent.py) y le manda órdenes JSON por stdin, una por línea; cada una se
pasa tal cual a `bmo.recibir(...)` en la página. Si stdin se cierra (el agente terminó), la
ventana se cierra.

Ventana sin bordes, fondo transparente, siempre encima, sin foco y sin recibir clics (los clics
pasan a lo que haya debajo). En Hyprland, el lugar y el «fija en todos los escritorios» los ponen
las reglas de cara/hyprland.conf (app-id `bmo-cara`).

Probar a mano:  /usr/bin/python3 cara/ventana.py --demo
"""
import json
import os
import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
import cairo  # noqa: E402
from gi.repository import Gdk, GLib, Gtk, WebKit2  # noqa: E402

APP_ID = "bmo-cara"
ANCHO, ALTO = 312, 224
PAGINA = Path(__file__).resolve().parent / "web" / "index.html"


class VentanaCara:
    def __init__(self, demo=False):
        self.lista = False
        self.pendientes = []
        self.resto = b""
        self.ventana = Gtk.Window(title="BMO")
        self.ventana.set_default_size(ANCHO, ALTO)
        self.ventana.set_size_request(ANCHO, ALTO)
        self.ventana.set_resizable(False)
        self.ventana.set_decorated(False)
        self.ventana.set_keep_above(True)
        self.ventana.set_accept_focus(False)
        self.ventana.set_focus_on_map(False)
        self.ventana.set_skip_taskbar_hint(True)
        self.ventana.set_skip_pager_hint(True)
        self.ventana.set_app_paintable(True)
        visual = self.ventana.get_screen().get_rgba_visual()
        if visual is not None:
            self.ventana.set_visual(visual)
        self.ventana.connect("destroy", lambda *_: Gtk.main_quit())
        self.ventana.connect("realize", self._sin_clics)

        self.web = WebKit2.WebView()
        self.web.set_background_color(Gdk.RGBA(0, 0, 0, 0))
        ajustes = self.web.get_settings()
        ajustes.set_allow_file_access_from_file_urls(True)
        ajustes.set_enable_developer_extras(False)
        self.web.connect("load-changed", self._cargo)
        self.web.connect("context-menu", lambda *_: True)  # sin menú contextual
        self.ventana.add(self.web)
        self.web.load_uri(PAGINA.as_uri() + ("?demo" if demo else ""))
        self.ventana.show_all()

        if not demo:
            canal = GLib.IOChannel.unix_new(sys.stdin.fileno())
            GLib.io_add_watch(canal, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP,
                              self._leer)

    def _sin_clics(self, ventana):
        # Región de entrada vacía: los clics atraviesan la ventana.
        ventana.get_window().input_shape_combine_region(cairo.Region(), 0, 0)

    def _cargo(self, _web, evento):
        if evento == WebKit2.LoadEvent.FINISHED:
            self.lista = True
            for orden in self.pendientes:
                self._ejecutar(orden)
            self.pendientes.clear()

    def _leer(self, canal, condicion):
        # Lectura cruda del descriptor: con sys.stdin.readline(), si llegan dos órdenes juntas la
        # segunda se queda en el búfer de Python hasta que llegue otra (el aviso de GLib es del fd).
        datos = os.read(sys.stdin.fileno(), 65536) if condicion & GLib.IOCondition.IN else b""
        if not datos:
            Gtk.main_quit()  # stdin cerrado: el agente terminó
            return False
        *lineas, self.resto = (self.resto + datos).split(b"\n")
        for linea in lineas:
            if linea.strip():
                self._recibir(linea.decode("utf-8", "replace"))
        return True

    def _recibir(self, linea):
        try:
            orden = json.loads(linea)
        except json.JSONDecodeError:
            print(f"[CARA] Orden inválida: {linea!r}", file=sys.stderr, flush=True)
            return
        if not isinstance(orden, dict):
            return
        if self.lista:
            self._ejecutar(orden)
        else:
            self.pendientes.append(orden)

    def _ejecutar(self, orden):
        # json.dumps de un dict ya validado: no se puede colar código en el script.
        codigo = f"window.bmo && bmo.recibir({json.dumps(orden, ensure_ascii=False)});"
        self.web.evaluate_javascript(codigo, -1, None, None, None, None, None)


def main():
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("BMO")
    Gdk.set_program_class(APP_ID)
    VentanaCara(demo="--demo" in sys.argv)
    Gtk.main()


if __name__ == "__main__":
    main()
