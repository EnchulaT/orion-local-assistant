"""Vista sin interfaz gráfica: el agente ya escribe su estado y lo que oye/dice en la consola (y en
logs/), así que aquí no se hace nada. Tiene los mismos métodos que tendrá la interfaz nueva."""


class VistaConsola:
    def estado(self, estado, msg="", cam_path=None):
        pass

    def texto_usuario(self, texto):
        pass

    def inicio_respuesta(self):
        pass

    def respuesta(self, fragmento):
        pass

    def fin_respuesta(self):
        pass

    def buscar(self, consulta):
        pass

    def fin_busqueda(self):
        pass

    def timer(self, segundos):
        pass

    def cerrar(self):
        pass
