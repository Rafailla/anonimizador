"""PDF con texto. El texto sensible se elimina del archivo, no se tapa."""
import base64
import re

import pymupdf

from ..texto import inequivoco
from . import ErrorFormato

pymupdf.TOOLS.mupdf_display_errors(False)
pymupdf.TOOLS.mupdf_display_warnings(False)
SOBRANTES = ("StructTreeRoot", "MarkInfo", "AcroForm", "Perms", "DSS", "OpenAction", "AA",
             "PieceInfo", "Metadata", "Collection", "Threads", "SpiderInfo", "AF")


class DocPDF:
    def __init__(self, datos):
        self.avisos, self.bloqueo = [], None
        self.doc = pymupdf.open(stream=datos, filetype="pdf")
        if self.doc.needs_pass:
            raise ErrorFormato("Está protegido con contraseña. Quítasela y vuelve a intentarlo.")
        capas = self.doc.get_ocgs()
        if capas:  # las capas ocultas también se leen
            self.doc.set_layer(-1, on=list(capas))
            self.avisos.append("Tiene capas que podrían estar ocultas. También se analizan.")
        if any(p.first_annot or p.first_widget for p in self.doc):
            self.doc.bake()  # formularios y notas pasan a ser texto normal
        for p in self.doc:
            if p.rotation:
                p.remove_rotation()
        self._letras = {}
        self.imagenes = sum(len(p.get_image_info()) for p in self.doc)
        self.escaneadas = [p.number + 1 for p in self.doc if self._escaneada(p)]
        if self.escaneadas and len(self.escaneadas) == len(self.doc):
            self.bloqueo = "Es un documento escaneado, sin texto que se pueda leer. Todavía no se puede anonimizar."
        elif self.escaneadas:
            self.avisos.append("Páginas escaneadas sin texto: " + ", ".join(map(str, self.escaneadas)) + ". No se pueden analizar.")
        if any(t.count("\ufffd") > 5 for _, t in self.textos()):
            self.avisos.append("Parte del texto usa una fuente que no se puede leer bien. Revísalo con más cuidado.")

    def _escaneada(self, p):
        if len(self._pagina(p.number)[0].strip()) > 20:
            return False
        area = sum(abs(pymupdf.Rect(i["bbox"]) & p.rect) for i in p.get_image_info())
        return area > .4 * abs(p.rect)

    # ---------- texto con posición ----------
    def _pagina(self, n):
        """(texto, posiciones): cada carácter con su rectángulo, o None en los separadores."""
        if n not in self._letras:
            texto, cajas, orden = [], [], []
            for b in self.doc[n].get_text("rawdict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)["blocks"]:
                for linea in b.get("lines", ()):
                    ini = len(texto)
                    for s in linea["spans"]:
                        for c in s["chars"]:
                            for x in c["c"]:
                                texto.append(x)
                                cajas.append(c["bbox"])
                    orden.append((round((linea["bbox"][1] + linea["bbox"][3]) / 8), linea["bbox"][0], "".join(texto[ini:])))
                    texto.append("\n")
                    cajas.append(None)
            filas, previa = [], None
            for y, _, t in sorted(orden):
                filas.append(("\t" if y == previa else "\n") + t)
                previa = y
            self._letras[n] = ("".join(texto), cajas, "".join(filas))
        return self._letras[n]

    def textos(self):
        return [(i, self._pagina(i)[0]) for i in range(len(self.doc))]

    def unidades(self):
        # En orden de lectura y también por filas, para unir «DNI» con el valor de su derecha
        sal = [t for i in range(len(self.doc)) for t in (self._pagina(i)[0], self._pagina(i)[2])]
        return sal + [t for _, t, *_ in self.doc.get_toc()]

    def rects(self, n, ini, fin):
        """Un rectángulo por línea del fragmento."""
        sal = []
        for c in self._pagina(n)[1][ini:fin]:
            if c is None:
                continue
            r = pymupdf.Rect(c)
            if sal and abs(sal[-1].y0 - r.y0) < r.height * .5 and -1 <= r.x0 - sal[-1].x1 < r.height * 2:
                sal[-1] |= r
            else:
                sal.append(r)
        return sal

    def rects_pct(self, n, ini, fin):
        p = self.doc[n].rect
        return [[round(100 * v, 3) for v in ((r.x0 - p.x0) / p.width, (r.y0 - p.y0) / p.height, r.width / p.width, r.height / p.height)]
                for r in self.rects(n, ini, fin)]

    def palabras(self, n):
        """[texto, x, y, ancho, alto] en porcentaje, para poder seleccionar texto sobre la imagen de la página."""
        texto = self._pagina(n)[0]
        return [[texto[m.start():m.end()], *r] for m in re.finditer(r"\S+", texto) for r in self.rects_pct(n, m.start(), m.end())[:1]]

    def vista(self):
        return {"tipo": "pdf", "paginas": [{"w": p.rect.width, "h": p.rect.height} for p in self.doc]}

    def imagen(self, n, escala=2.0):
        p = self.doc[n]
        escala = min(escala, 2400 / max(p.rect.width, p.rect.height))
        png = p.get_pixmap(matrix=pymupdf.Matrix(escala, escala), alpha=False).tobytes("png")
        return "data:image/png;base64," + base64.b64encode(png).decode()

    # ---------- anonimizar ----------
    def anonimizar(self, sust, quitar_imagenes=True):
        for p in self.doc:
            texto = self._pagina(p.number)[0]
            etiquetas = []
            if quitar_imagenes:
                infos = p.get_image_info()
                for i in infos:
                    p.add_redact_annot(pymupdf.Rect(i["bbox"]), fill=False, cross_out=False)
                if infos:
                    p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_REMOVE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                       text=pymupdf.PDF_REDACT_TEXT_NONE)
            for ini, fin, etiqueta in sust.buscar(texto):
                rs = self.rects(p.number, ini, fin)
                for r in rs:
                    # más estrecho en vertical para no tocar las líneas vecinas
                    q = pymupdf.Rect(r.x0 + .3, r.y0 + r.height * .3, r.x1 - .3, r.y1 - r.height * .3)
                    p.add_redact_annot(q, fill=False, cross_out=False)
                if rs:
                    etiquetas.append((rs, etiqueta))
            if etiquetas:
                p.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_PIXELS, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
                                   text=pymupdf.PDF_REDACT_TEXT_REMOVE)
            for rs, etiqueta in etiquetas:
                for k, r in enumerate(rs):
                    p.draw_rect(r, color=None, fill=(.88, .92, .98), overlay=True)
                    if k == 0:
                        tam = min(r.height * .72, 11)
                        ancho = pymupdf.get_text_length(etiqueta, "hebo", tam)
                        if ancho > r.width:
                            tam = max(4.5, tam * r.width / ancho)
                        p.insert_text((r.x0, r.y0 + r.height / 2 + tam * .35), etiqueta, fontname="hebo", fontsize=tam, color=(0, .2, .45))
            for enlace in p.get_links():
                if enlace.get("uri") or enlace.get("file"):
                    p.delete_link(enlace)
        self.doc.set_toc([[n, sust.aplicar(t), pg] for n, t, pg, *_ in self.doc.get_toc()])
        for nombre in list(self.doc.embfile_names()):
            self.doc.embfile_del(nombre)
        cat = self.doc.pdf_catalog()
        self.doc.xref_set_key(cat, "Names", "null")
        for k in SOBRANTES:
            self.doc.xref_set_key(cat, k, "null")
        for p in self.doc:
            for k in ("Metadata", "PieceInfo", "AA", "Annots" if not p.get_links() else "Metadata"):
                self.doc.xref_set_key(p.xref, k, "null")
        self.doc.set_metadata({})
        self.doc.del_xml_metadata()
        self._letras = {}
        return self.doc.tobytes(garbage=4, deflate=True, clean=True, encryption=pymupdf.PDF_ENCRYPT_NONE)

    def restos(self, sust):
        hallados = []
        for i in range(len(self.doc)):
            t = self._pagina(i)[0]
            hallados += [t[a:b] for a, b, _ in sust.buscar(t)]
        # Dentro del archivo hay medidas y códigos: un «12» solo cuenta si está en un texto
        internos = [self.doc.xref_object(x, compressed=True) for x in range(1, self.doc.xref_length())]
        for crudo in internos + [p.read_contents().decode("latin-1") for p in self.doc]:
            hallados += [crudo[a:b] for a, b, _ in sust.buscar(crudo) if inequivoco(crudo[a:b])]
            escrito = _cadenas(crudo)
            hallados += [escrito[a:b] for a, b, _ in sust.buscar(escrito)]
        return hallados


def _cadenas(crudo):
    """Textos entre paréntesis o en hexadecimal. Los trozos de una misma línea, «[(Lau)-20(ra)]», se unen."""
    una = r"\((?:\\.|[^\\()])*\)|(?<!<)<(?:[0-9A-Fa-f]{2})+>(?!>)"
    sal = []
    for m in re.finditer(rf"\[(?:[^\[\]()<>]|{una})*\]|{una}", crudo, re.S):
        sal.append("".join(re.sub(r"\\(.)", r"\1", x[1:-1]) if x[0] == "(" else _hex(x[1:-1]) for x in re.findall(una, m.group(), re.S)))
    return "\n".join(sal)


def _hex(h):
    d = bytes.fromhex(h)
    return d[2:].decode("utf-16-be", "ignore") if d[:2] == b"\xfe\xff" else d.decode("latin-1")
