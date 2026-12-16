#!/usr/bin/env python3
"""Ventana de la culebrita: GTK3 + WebKit2 4.1 con ui/culebrita/index.html.

Corre con el Python del SISTEMA (trae `gi`); el venv del agente no lo necesita. La lanza
ui/vista_culebrita.py y le manda estados en JSON por stdin, una línea por orden
({"estado": "pensando"}); cada una se pasa tal cual a `culebrita.recibir(...)` en la página. Si
stdin se cierra (el agente terminó), la ventana se cierra.

Ventana sin bordes, transparente, siempre encima, sin foco y sin recibir clics (pasan a lo que haya
debajo), abajo a la izquierda. Con gtk-layer-shell (Wayland: Hyprland, Sway…) es una capa
«overlay» anclada a esa esquina; sin él, una ventana normal que se mueve a la esquina (en Hyprland
eso lo deciden las reglas de cara/hyprland.conf, app-id `asistente-culebrita`).

Probar a mano:  /usr/bin/python3 ui/ventana_culebrita.py --demo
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

try:
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell  # noqa: E402
except (ValueError, ImportError):
    GtkLayerShell = None

APP_ID = "asistente-culebrita"
ANCHO, ALTO = 300, 200
MARGEN = 12
PAGINA = Path(__file__).resolve().parent / ("orion" if "--orion" in sys.argv else "culebrita") / "index.html"


class VentanaCulebrita:
    def __init__(self, demo=False):
        self.lista = False
        self.pendientes = []
        self.resto = b""
        self.ventana = Gtk.Window(title="Culebrita")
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
        self._esquina()
        self.ventana.connect("destroy", lambda *_: Gtk.main_quit())
        self.ventana.connect("realize", self._sin_clics)
        self.ventana.connect("map", self._sin_clics)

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
        self._sin_clics(self.ventana)

        if not demo:
            canal = GLib.IOChannel.unix_new(sys.stdin.fileno())
            GLib.io_add_watch(canal, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP,
                              self._leer)

    def _esquina(self):
        """Abajo a la izquierda, encima de todo."""
        if GtkLayerShell is not None and GtkLayerShell.is_supported():
            GtkLayerShell.init_for_window(self.ventana)
            GtkLayerShell.set_namespace(self.ventana, APP_ID)
            GtkLayerShell.set_layer(self.ventana, GtkLayerShell.Layer.OVERLAY)
            GtkLayerShell.set_keyboard_mode(self.ventana, GtkLayerShell.KeyboardMode.NONE)
            for borde in (GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.BOTTOM):
                GtkLayerShell.set_anchor(self.ventana, borde, True)
                GtkLayerShell.set_margin(self.ventana, borde, MARGEN)
            GtkLayerShell.set_exclusive_zone(self.ventana, -1)   # no empuja a las demás ventanas
            return
        pantalla = Gdk.Display.get_default().get_primary_monitor() or \
            Gdk.Display.get_default().get_monitor(0)
        area = pantalla.get_workarea()
        self.ventana.move(area.x + MARGEN, area.y + area.height - ALTO - MARGEN)

    def _sin_clics(self, ventana, *_):
        """Región de entrada vacía: los clics atraviesan la ventana.

        A nivel del widget (GTK la guarda y la vuelve a poner al realizar la ventana) y también en la
        GdkWindow, al crearla, al mostrarla y tras show_all: solo en «realize» no bastaba y la
        culebrita se tragaba los clics.
        """
        vacia = cairo.Region()
        ventana.input_shape_combine_region(vacia)
        gdk = ventana.get_window()
        if gdk is not None:
            gdk.input_shape_combine_region(vacia, 0, 0)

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
            print(f"[CULEBRITA] Orden inválida: {linea!r}", file=sys.stderr, flush=True)
            return
        if not isinstance(orden, dict):
            return
        if self.lista:
            self._ejecutar(orden)
        else:
            self.pendientes.append(orden)

    def _ejecutar(self, orden):
        if "visible" in orden:          # «ocúltate» / «aparece»
            if orden["visible"]:
                self.ventana.show_all()
                self._sin_clics(self.ventana)
            else:
                self.ventana.hide()
            return
        # json.dumps de un dict ya validado: no se puede colar código en el script.
        codigo = f"window.culebrita && culebrita.recibir({json.dumps(orden, ensure_ascii=False)});"
        self.web.evaluate_javascript(codigo, -1, None, None, None, None, None)


def main():
    # Con la cara de antes, WebKit gastaba ~45 % de CPU en reposo con la composición acelerada
    # (docs/superpowers/PENDIENTES.md); sin ella, el canvas se dibuja igual.
    os.environ.setdefault("WEBKIT_DISABLE_COMPOSITING_MODE", "1")
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Culebrita")
    Gdk.set_program_class(APP_ID)
    VentanaCulebrita(demo="--demo" in sys.argv)
    Gtk.main()


if __name__ == "__main__":
    main()
