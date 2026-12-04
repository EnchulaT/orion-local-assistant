"""Ventana tkinter clásica de BMO (con "interfaz": "tk", o si la cara no arranca).

Es una «vista»: el agente le avisa del estado y del texto, y ella solo dibuja (caras animadas de
faces/<estado>/, foto de la cámara encima y un HUD con el texto y el estado que se muestra con un
clic). Todo se dibuja en el hilo de tkinter (`master.after`), porque las llamadas llegan desde los
hilos del agente. La otra vista es `cara.cliente.CaraBMO`; ambas tienen los mismos métodos.
"""
import os
import random
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageTk

from core.state import BotStates

ESTADOS = ("idle", "listening", "thinking", "speaking", "error", "capturing", "warmup")


class VistaTk:
    ANCHO, ALTO = 800, 480
    FOTO_ANCHO, FOTO_ALTO = 400, 300

    def __init__(self, master, fullscreen=False, al_salir=None, carpeta_caras="faces"):
        self.master = master
        if fullscreen:
            master.attributes('-fullscreen', True)
        else:
            # Al tamaño nativo de las imágenes: en un gestor de ventanas en mosaico es una ventana más.
            master.geometry(f"{self.ANCHO}x{self.ALTO}")
            master.resizable(False, False)

        self.estado_actual = BotStates.WARMUP
        self.cuadro = 0
        self.foto = None
        self.animaciones = self._cargar_animaciones(carpeta_caras)

        self.fondo = tk.Label(master)
        self.fondo.place(x=0, y=0, width=self.ANCHO, height=self.ALTO)
        self.fondo.bind('<Button-1>', self.alternar_hud)
        self.foto_label = tk.Label(master, bg='black')
        self.foto_label.bind('<Button-1>', self.alternar_hud)
        self.texto_hud = tk.Text(master, height=6, width=60, wrap=tk.WORD, state=tk.DISABLED,
                                 bg="#ffffff", fg="#000000", font=('Arial', 12))
        self.estado_var = tk.StringVar(value="Initializing...")
        self.estado_label = ttk.Label(master, textvariable=self.estado_var, background="#2e2e2e",
                                      foreground="white")
        self.boton_salir = ttk.Button(master, text="Exit & Save", command=al_salir)
        self._animar()

    # --- lo que llama el agente (desde cualquier hilo) ---

    def estado(self, estado, msg="", cam_path=None):
        def _dibujar():
            if self.estado_actual != estado:
                self.estado_actual = estado
                self.cuadro = 0
            if msg:
                self.estado_var.set(msg)
            if cam_path and os.path.exists(cam_path) and estado in (BotStates.THINKING, BotStates.SPEAKING):
                try:
                    img = Image.open(cam_path).resize((self.FOTO_ANCHO, self.FOTO_ALTO))
                    self.foto = ImageTk.PhotoImage(img)
                    self.foto_label.config(image=self.foto)
                    self.foto_label.place(x=200, y=90)
                except Exception:
                    pass
            else:
                self.foto_label.place_forget()
        self.master.after(0, _dibujar)

    def texto_usuario(self, texto):
        self._escribir(f"YOU: {texto}\n")

    def inicio_respuesta(self):
        self._escribir("BOT: ")

    def respuesta(self, fragmento):
        self._escribir(fragmento)

    def fin_respuesta(self):
        self._escribir("\n")

    def buscar(self, consulta):
        pass

    def fin_busqueda(self):
        pass

    def timer(self, segundos):
        pass

    def cerrar(self):
        pass

    # --- interno ---

    def _escribir(self, texto):
        def _dibujar():
            self.texto_hud.config(state=tk.NORMAL)
            self.texto_hud.insert(tk.END, texto)
            self.texto_hud.see(tk.END)
            self.texto_hud.config(state=tk.DISABLED)
        self.master.after(0, _dibujar)

    def esconder(self, si=True):
        self.master.after(0, self.master.withdraw if si else self.master.deiconify)

    def alternar_hud(self, event=None):
        try:
            if self.texto_hud.winfo_ismapped():
                self.texto_hud.place_forget()
                self.estado_label.place_forget()
                self.boton_salir.place_forget()
            else:
                self.texto_hud.place(relx=0.5, rely=0.82, anchor=tk.S)
                self.estado_label.place(relx=0.5, rely=1.0, anchor=tk.S, relwidth=1)
                self.boton_salir.place(x=10, y=10)
        except tk.TclError:
            pass

    def _cargar_animaciones(self, carpeta):
        animaciones = {}
        for estado in ESTADOS:
            ruta = os.path.join(carpeta, estado)
            cuadros = []
            if os.path.isdir(ruta):
                for f in sorted(f for f in os.listdir(ruta) if f.lower().endswith('.png')):
                    img = Image.open(os.path.join(ruta, f)).resize((self.ANCHO, self.ALTO))
                    cuadros.append(ImageTk.PhotoImage(img))
            if not cuadros:   # pantalla azul si faltan las imágenes de ese estado
                cuadros = [ImageTk.PhotoImage(Image.new('RGB', (self.ANCHO, self.ALTO), color='#0000FF'))]
            animaciones[estado] = cuadros
        return animaciones

    def _animar(self):
        cuadros = self.animaciones.get(self.estado_actual) or self.animaciones[BotStates.IDLE]
        hablando = self.estado_actual == BotStates.SPEAKING
        if hablando:
            # Hablando: un cuadro al azar que no sea el 0 (boca cerrada), rápido.
            self.cuadro = random.randint(1, len(cuadros) - 1) if len(cuadros) > 1 else 0
        else:
            self.cuadro = (self.cuadro + 1) % len(cuadros)
        self.fondo.config(image=cuadros[self.cuadro])
        self.master.after(50 if hablando else 500, self._animar)
