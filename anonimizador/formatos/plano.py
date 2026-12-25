"""Texto sin formato: txt, csv y md."""


class DocTexto:
    imagenes, bloqueo = 0, None

    def __init__(self, datos):
        self.avisos = []
        for self.cod in ("utf-8-sig" if datos.startswith(b"\xef\xbb\xbf") else "utf-8", "cp1252", "latin-1"):
            try:
                self.texto = datos.decode(self.cod)
                break
            except UnicodeDecodeError:
                continue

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
