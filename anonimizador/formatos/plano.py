"""Texto sin formato: txt, csv y md."""
from . import ErrorFormato


class DocTexto:
    imagenes, bloqueo = 0, None

    def __init__(self, datos):
        self.avisos = []
        if datos.startswith((b"PK\x03\x04", b"%PDF", b"\xd0\xcf\x11\xe0")):
            raise ErrorFormato("No es un archivo de texto, aunque su nombre lo diga. Cámbiale la extensión por la suya.")
        if datos.startswith((b"\xff\xfe", b"\xfe\xff")):
            self.cod, self.texto = "utf-16", datos.decode("utf-16")
            return
        for self.cod in ("utf-8-sig" if datos.startswith(b"\xef\xbb\xbf") else "utf-8", "cp1252", "latin-1"):
            try:
                self.texto = datos.decode(self.cod)
                break
            except UnicodeDecodeError:
                continue
        if "\0" in self.texto:  # UTF-16 sin marca u otro tipo de archivo: no se podría buscar nada dentro
            self.bloqueo = "No es un archivo de texto que se pueda leer. Ábrelo y guárdalo como texto en UTF-8."

    def textos(self):
        return [(f"0.{i}", linea) for i, linea in enumerate(self.texto.split("\n"))]

    def unidades(self):
        return [self.texto]

    def vista(self):
        return {"tipo": "texto", "secciones": [{"titulo": "", "bloques": [
            {"k": "p", "id": i, "t": t} for i, t in self.textos()]}]}

    def anonimizar(self, sust, quitar_imagenes=True):
        return sust.aplicar(self.texto).encode(self.cod, "replace")

    def restos(self, sust):
        return [self.texto[a:b] for a, b, _ in sust.buscar(self.texto)]
