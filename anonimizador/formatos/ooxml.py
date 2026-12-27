"""Word y Excel. Se edita el XML interno para no perder el formato del documento."""
import datetime
import decimal
import io
import re
import zipfile

from lxml import etree

from ..texto import etiqueta_segura, inequivoco
from . import ErrorFormato

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MC = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
XML_ESPACIO = "{http://www.w3.org/XML/1998/namespace}space"
MAXIMO = 600 * 1024 * 1024
FILAS_VISOR = 2000
COLUMNAS_VISOR = 60
# Atributos con texto escrito por personas. En los demás hay medidas, posiciones y códigos: si se tocan, el archivo se rompe.
CON_TEXTO = {"name", "displayname", "prompt", "prompttitle", "error", "errortitle", "string", "alt", "title", "descr", "displaytext", "value", "tooltip",
             "location", "display", "anchor", "instr", "sheet", "caption", "uniquename", "alttext", "alttextsummary", "v", "text", "tag", "target", "href", "src"}
CON_VAL = {"alias", "tag", "docvar", "name", "description", "statustext", "helptext", "default", "title", "subject", "listitem"}
MEDIDAS = {"posoffset", "align", "pctwidth", "pctheight", "pctposhoffset", "pctposvoffset", "row", "col", "column", "rowoff", "coloff", "anchor", "sqref", "ref", "formatcode", "idx", "order"}
PIES = {S + x + y for x in ("odd", "even", "first") for y in ("Header", "Footer")}
CODIGO_PIE = r'&"[^"]*"|&K[0-9A-Fa-f]{6}|&K\d\d[+\-]\d{3}|&\d+|&[A-Za-z&]'


def _corto(k):
    return k.rsplit("}", 1)[-1].lower()


def _lleva_texto(e, k):
    k = _corto(k)
    return k in CON_TEXTO or k == "val" and _corto(e.tag) in CON_VAL


def _es_numero(e):
    """<v> de una celda con número, casilla o posición en la tabla de textos."""
    c = e.getparent()
    return e.tag == S + "v" and c is not None and c.tag == S + "c" and c.get("t", "n") in ("n", "s", "b")


def _aplicar(texto, sust, transformar, vale):
    sal, pos = [], 0
    for a, b, etiqueta in sust.buscar(texto):
        if vale(texto[a:b]):
            sal += [texto[pos:a], transformar(etiqueta)]
            pos = b
    return "".join(sal) + texto[pos:]


def _en_formula(t):
    return inequivoco(t) or any(c.isalpha() for c in t)
ANALIZADOR = dict(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=True)


def _imagen_vacia(datos, nombre):
    """Imagen lisa con el mismo tamaño, para no descolocar el documento."""
    if nombre.lower().endswith(".svg"):
        return b'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'
    import pymupdf
    try:
        o = pymupdf.Pixmap(datos)
        ancho, alto = max(1, min(o.width, 4000)), max(1, min(o.height, 4000))
    except Exception:
        ancho = alto = 10
    p = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, ancho, alto), False)
    p.clear_with(238)
    return p.tobytes("jpeg" if nombre.lower().endswith((".jpg", ".jpeg")) else "png")


class _Paquete:
    parrafos = ()      # etiquetas (párrafo, texto) cuyos fragmentos se tratan juntos
    bloqueo = None

    def __init__(self, datos):
        if datos[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
            raise ErrorFormato("Está protegido con contraseña. Quítasela en Office y vuelve a intentarlo.")
        self.avisos, self.partes, self.xml = [], {}, {}
        with zipfile.ZipFile(io.BytesIO(datos)) as z:
            if sum(i.file_size for i in z.infolist()) > MAXIMO:
                raise ErrorFormato("El documento es demasiado grande.")
            for i in z.infolist():
                self.partes[i.filename] = z.read(i)
        for n, d in self.partes.items():
            if n.lower().endswith((".xml", ".rels")):
                self.xml[n] = etree.fromstring(d, etree.XMLParser(**ANALIZADOR))
            elif n.lower().endswith(".vml"):  # formas antiguas: a veces no es XML correcto
                self.xml[n] = etree.fromstring(d, etree.XMLParser(**ANALIZADOR, recover=True))
        trozos = [e for r in self.xml.values() for e in r.iter(W + "altChunk", W + "subDoc")]
        for e in trozos:
            e.getparent().remove(e)
        if trozos:
            self.avisos.append("Tiene contenido insertado desde otro archivo. No se puede analizar y no irá en la copia.")
        self.medios = [n for n in self.partes if "/media/" in n]
        self.imagenes = len(self.medios)
        if any("/embeddings/" in n for n in self.partes):
            self.avisos.append("Tiene archivos incrustados. Se vaciarán en la copia.")
        self._cargar()

    def _cargar(self):
        pass

    # ---------- texto repartido en varios fragmentos ----------
    def _fragmentos(self, p, tp, tt):
        """[(elemento o None, texto)] de un párrafo, sin entrar en párrafos anidados."""
        sal = []

        def baja(e):
            for h in e:
                if not isinstance(h.tag, str) or h.tag == tp or h.tag == S + "rPh":
                    continue
                if h.tag == tt:
                    sal.append((h, h.text or ""))
                elif h.tag in (W + "tab", W + "ptab"):
                    sal.append((None, "\t"))
                elif h.tag in (W + "br", W + "cr", A + "br"):
                    sal.append((None, "\n"))
                elif h.tag == W + "noBreakHyphen":
                    sal.append((None, "-"))
                else:
                    baja(h)
        baja(p)
        return sal

    def _texto(self, p, tp, tt):
        return "".join(t for _, t in self._fragmentos(p, tp, tt))

    def _sustituir_parrafo(self, p, tp, tt, sust):
        frag = self._fragmentos(p, tp, tt)
        entero = "".join(t for _, t in frag)
        for ini, fin, etiqueta in reversed(sust.buscar(entero)):
            pos, puesta = 0, False
            for k, (e, t) in enumerate(frag):
                a, b = max(ini - pos, 0), min(fin - pos, len(t))
                pos += len(t)
                if e is None or a >= b:
                    continue
                actual = e.text or ""
                e.text = actual[:a] + ("" if puesta else etiqueta) + actual[b:]
                e.set(XML_ESPACIO, "preserve")
                puesta = True

    # ---------- anonimizar ----------
    def _generico(self, nombre, raiz, sust):
        """Resto de textos y atributos: propiedades, gráficos, campos, enlaces…"""
        tratados = {t for _, t in self.parrafos}
        for e in raiz.iter():
            if not isinstance(e.tag, str):
                continue
            if e.text and e.tag not in tratados and sust.buscar(e.text):
                if e.tag.rsplit("}", 1)[-1] in ("f", "definedName", "instrText"):
                    e.text = re.sub(r'"[^"]*"|[^"]+', lambda m: sust.aplicar(m.group()) if m.group()[0] == '"'
                                    else _aplicar(m.group(), sust, etiqueta_segura, _en_formula), e.text)
                elif e.tag not in PIES and not _es_numero(e):
                    e.text = _aplicar(e.text, sust, lambda x: x, inequivoco if _corto(e.tag) in MEDIDAS else bool)
            if e.text and e.tag in PIES:  # «&CLaura Gómez»: el código va pegado al nombre
                e.text = "".join(t if i % 2 else sust.aplicar(t) for i, t in enumerate(re.split(f"({CODIGO_PIE})", e.text)))
            for k, v in list(e.attrib.items()):
                if k.startswith(R) or not sust.buscar(v.replace("%20", " ")):
                    continue
                if nombre.endswith(".rels"):
                    if e.get("TargetMode") == "External":
                        e.set(k, "https://anonimizado.invalid/")
                else:
                    nuevo = _aplicar(v, sust, etiqueta_segura, bool if _lleva_texto(e, k) else inequivoco)
                    if nuevo == v:
                        continue
                    e.set(k, nuevo)
                    if e.tag == S + "n":
                        e.tag = S + "s"

    def _limpiar_propiedades(self, nombre, raiz):
        if nombre == "docProps/app.xml":
            for e in list(raiz):
                if e.tag.rsplit("}", 1)[-1] in ("Company", "Manager", "HyperlinkBase", "Template", "TitlesOfParts", "HeadingPairs"):
                    raiz.remove(e)
        elif nombre.startswith("docProps/"):
            for e in list(raiz):
                raiz.remove(e)
        for e in raiz.iter():
            if isinstance(e.tag, str):
                if e.tag.rsplit("}", 1)[-1] in ("docPr", "cNvPr"):  # texto alternativo de las imágenes
                    for k in ("descr", "title"):
                        e.attrib.pop(k, None)
                for k in list(e.attrib):
                    corto = k.rsplit("}", 1)[-1]
                    if corto in ("author", "initials", "displayName", "userId", "lastModifiedBy") and "}" in k or corto in ("displayName", "userId", "userName"):
                        e.set(k, "Anónimo")

    def _vaciar_comentarios(self, nombre, raiz):
        n = nombre.lower()
        if "comment" in n.rsplit("/", 1)[-1] or "/threadedcomments/" in n:
            for e in raiz.iter(W + "t", S + "t", S + "author", A + "t", "{*}text"):
                e.text = ""

    def _propio(self, sust):
        pass

    def _ocultos(self):
        """Textos que no se ven en el documento, pero viajan dentro del archivo."""
        sal = []
        for n, r in self.xml.items():
            if n.startswith("docProps/"):
                continue
            for e in r.iter():
                if not isinstance(e.tag, str) or n.endswith(".rels"):
                    continue
                if e.tag in PIES and e.text:
                    sal.append(re.sub(CODIGO_PIE, "\n", e.text))
                for k, v in e.attrib.items():
                    if _corto(k) in ("prompt", "prompttitle", "error", "errortitle", "string", "alt", "displaytext", "tooltip") or _corto(k) in ("val", "value") and _corto(e.tag) in ("alias", "docvar", "listitem", "statustext", "helptext"):
                        sal.append(v)
            if n.endswith(".rels"):
                sal += [e.get("Target", "") for e in r if e.get("TargetMode") == "External"]
            elif n.startswith("customXml/"):
                sal += [t for t in r.itertext() if t.strip()]
            elif "pivotCache" in n:
                sal += [e.get("v") for e in r.iter(S + "s", S + "n") if e.get("v")]
            else:
                sal += [t for t in (self._texto(p, A + "p", A + "t") for p in r.iter(A + "p")) if t.strip()]
                sal += [e.text for e in r.iter(W + "instrText", S + "definedName", S + "formula1", S + "formula2") if e.text]
                sal += [x for e in r.iter(S + "f") for x in re.findall(r'"([^"]{3,})"', e.text or "")]
                sal += [e.text for e in r.iter("{*}v") if e.text and "/charts/" in n]
        return sal

    def anonimizar(self, sust, quitar_imagenes=True):
        self._propio(sust)
        for n, raiz in self.xml.items():
            self._vaciar_comentarios(n, raiz)
            for tp, tt in self.parrafos:
                for p in raiz.iter(tp):
                    self._sustituir_parrafo(p, tp, tt, sust)
            self._generico(n, raiz, sust)
            self._limpiar_propiedades(n, raiz)
        sal = io.BytesIO()
        with zipfile.ZipFile(sal, "w", zipfile.ZIP_DEFLATED) as z:
            for n, d in self.partes.items():
                if n in self.xml:
                    d = etree.tostring(self.xml[n], xml_declaration=True, encoding="UTF-8", standalone=True)
                elif n.lower().endswith((".html", ".htm", ".xhtml", ".mht", ".mhtml")):
                    d = b"<html></html>"
                elif n not in self.medios and not n.startswith("docProps/") and not n.lower().endswith((".odttf", ".ttf", ".fntdata")):
                    d = b""  # incrustados, impresora y cualquier parte que no se puede analizar
                elif n.startswith("docProps/") or quitar_imagenes and n in self.medios:
                    d = _imagen_vacia(d, n)
                info = zipfile.ZipInfo(n, (1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                z.writestr(info, d)
        return sal.getvalue()

    @staticmethod
    def _examen(e):
        """[(texto, qué coincidencias cuentan)] de un elemento. Las mismas reglas que al sustituir."""
        t, tipo = e.text or "", e.tag.rsplit("}", 1)[-1]
        if e.tag in PIES:
            yield re.sub(CODIGO_PIE, "\n", t), bool
        elif tipo in ("f", "definedName", "instrText"):
            for x in re.findall(r'"[^"]*"|[^"]+', t):
                yield x, bool if x[0] == '"' else _en_formula
        elif t and not _es_numero(e):
            yield t, inequivoco if _corto(e.tag) in MEDIDAS else bool
        for k, v in e.attrib.items():
            yield v, bool if _lleva_texto(e, k) else inequivoco

    def restos(self, sust):
        hallados = []
        for n, raiz in self.xml.items():
            for tp, tt in self.parrafos:
                for p in raiz.iter(tp):
                    t = self._texto(p, tp, tt)
                    hallados += [t[a:b] for a, b, _ in sust.buscar(t)]
            for e in raiz.iter():
                if isinstance(e.tag, str):
                    for t, vale in self._examen(e):
                        t = t.replace("%20", " ")
                        hallados += [t[a:b] for a, b, _ in sust.buscar(t) if vale(t[a:b])]
        return hallados


class DocWord(_Paquete):
    parrafos = ((W + "p", W + "t"), (A + "p", A + "t"))

    def _cargar(self):
        borrados = 0
        for raiz in self.xml.values():
            for tag in ("del", "moveFrom"):
                for e in list(raiz.iter(W + tag)):
                    padre = e.getparent()
                    if padre is not None and padre.tag not in (W + "rPr", W + "trPr"):
                        padre.remove(e)
                        borrados += 1
        if borrados:
            self.avisos.append("Tenía texto borrado en el control de cambios. No irá en la copia.")
        if any("comments" in n for n in self.xml):
            self.avisos.append("Tiene comentarios. Se vaciarán en la copia.")
        if any(e.getparent() is not None for r in self.xml.values() for e in r.iter(W + "vanish")):
            self.avisos.append("Tiene texto oculto. También se analiza y se muestra aquí.")
        if "word/document.xml" not in self.xml:
            raise ErrorFormato("No parece un documento de Word.")

    def _bloques(self, cont, pre, bloques):
        for e in cont:
            if not isinstance(e.tag, str):
                continue
            if e.tag == W + "p":
                estilo = e.find(f"{W}pPr/{W}pStyle")
                titulo = re.match(r"(?i)(heading|t[ií]tulo|title)", estilo.get(W + "val", "") if estilo is not None else "")
                bloques.append({"k": "h" if titulo else "p", "id": f"{pre}.{len(bloques)}", "t": self._texto(e, W + "p", W + "t")})
                for caja in e.iter(W + "txbxContent"):
                    if not any(a.tag == MC + "Fallback" for a in caja.iterancestors()):
                        self._bloques(caja, pre, bloques)
            elif e.tag == W + "tbl":
                filas, b = [], len(bloques)
                for i, tr in enumerate(e.iter(W + "tr")):
                    filas.append([{"id": f"{pre}.{b}.{i}.{j}", "t": "\n".join(
                        self._texto(p, W + "p", W + "t") for p in tc.iter(W + "p"))}
                        for j, tc in enumerate(tr.iter(W + "tc"))])
                bloques.append({"k": "tabla", "filas": filas})
            elif e.tag in (W + "sdt", W + "sdtContent", W + "ins", W + "moveTo", W + "customXml", W + "body", W + "footnote", W + "endnote"):
                self._bloques(e, pre, bloques)

    def vista(self):
        secciones = []
        orden = ["word/document.xml"] + sorted(n for n in self.xml if re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", n))
        for i, n in enumerate(orden):
            bloques = []
            self._bloques(self.xml[n], str(i), bloques)
            if any(b["k"] == "tabla" or b["t"].strip() for b in bloques):
                titulo = "" if i == 0 else "Encabezado" if "header" in n else "Pie de página" if "footer" in n else "Notas"
                secciones.append({"titulo": titulo, "bloques": bloques})
        return {"tipo": "texto", "secciones": secciones}

    def textos(self):
        sal = []
        for s in self.vista()["secciones"]:
            for b in s["bloques"]:
                sal += [(c["id"], c["t"]) for f in b["filas"] for c in f] if b["k"] == "tabla" else [(b["id"], b["t"])]
        return sal

    def unidades(self):
        sal = []
        for s in self.vista()["secciones"]:
            sal.append("\n".join("\n".join("\t".join(c["t"] for c in f) for f in b["filas"]) if b["k"] == "tabla" else b["t"] for b in s["bloques"]))
        return sal + self._ocultos()


class DocExcel(_Paquete):
    parrafos = ((S + "si", S + "t"), (S + "is", S + "t"), (A + "p", A + "t"))

    def _cargar(self):
        libro = self.xml.get("xl/workbook.xml")
        if libro is None:
            raise ErrorFormato("No parece un libro de Excel.")
        rels = {r.get("Id"): r.get("Target") for r in self.xml.get("xl/_rels/workbook.xml.rels", ())}
        self.hojas = []
        for h in libro.iter(S + "sheet"):
            destino = (rels.get(h.get(R + "id")) or "").lstrip("/")
            ruta = destino if destino.startswith("xl/") else "xl/" + destino
            if ruta in self.xml:
                self.hojas.append((h, ruta))
        self.cadenas = [self._texto(si, S + "si", S + "t") for si in self.xml.get("xl/sharedStrings.xml", ())]
        self.fechas = self._estilos_fecha()
        pr = libro.find(S + "workbookPr")
        self.base1904 = pr is not None and pr.get("date1904") in ("1", "true")
        ocultas = [h.get("name") for h, _ in self.hojas if h.get("state") in ("hidden", "veryHidden")]
        if ocultas:
            self.avisos.append("Tiene hojas ocultas. También se analizan y se muestran aquí.")
        if any("comment" in n.lower() for n in self.xml):
            self.avisos.append("Tiene comentarios. Se vaciarán en la copia.")
        if any("externalLinks/" in n for n in self.xml):
            self.avisos.append("Tiene enlaces a otros libros.")

    def _estilos_fecha(self):
        e = self.xml.get("xl/styles.xml")
        if e is None:
            return set()
        propios = {int(f.get("numFmtId")): f.get("formatCode", "") for f in e.iter(S + "numFmt")}
        es = lambda i: 14 <= i <= 17 or i == 22 or bool(re.search(r"[dy]", re.sub(r'"[^"]*"|\[[^\]]*\]', "", propios.get(i, "").lower())))
        x = e.find(S + "cellXfs")
        return {k for k, xf in enumerate(x if x is not None else ()) if es(int(xf.get("numFmtId", 0)))}

    def _celda(self, c):
        t, v = c.get("t", "n"), c.find(S + "v")
        if t == "inlineStr":
            i = c.find(S + "is")
            return self._texto(i, S + "is", S + "t") if i is not None else ""
        crudo = (v.text or "") if v is not None else ""
        if t == "s":
            return self.cadenas[int(crudo)] if crudo.isdigit() and int(crudo) < len(self.cadenas) else ""
        if t == "b":
            return "VERDADERO" if crudo == "1" else "FALSO"
        if t == "n" and crudo:
            try:
                n = float(crudo)
                if int(c.get("s", 0)) in self.fechas:
                    base = datetime.datetime(1904, 1, 1) if self.base1904 else datetime.datetime(1899, 12, 30)
                    return (base + datetime.timedelta(days=n)).strftime("%d/%m/%Y")
                d = decimal.Decimal(crudo)  # una tarjeta tiene 16 cifras: con decimales de máquina se vería 4,5E+15
                return str(int(d)) if abs(d) < 10 ** 21 and d == int(d) else f"{n:.10g}".replace(".", ",")
            except (ValueError, OverflowError, decimal.InvalidOperation):
                return crudo
        return crudo

    def _filas(self, ruta, todo=True):
        for fila in self.xml[ruta].iter(S + "row"):
            valores, siguiente = {}, 0
            for c in fila.iter(S + "c"):
                m = re.match(r"[A-Z]+", c.get("r", ""))
                col = siguiente
                if m:
                    col = 0
                    for x in m.group():
                        col = col * 26 + ord(x) - 64
                    col -= 1
                siguiente = col + 1
                valores[col] = self._celda(c)
            if any(valores.values()):
                cerca = [valores.get(i, "") for i in range(min(max(valores) + 1, COLUMNAS_VISOR))]
                yield fila.get("r", ""), cerca + ([valores[i] for i in sorted(valores) if i >= COLUMNAS_VISOR and valores[i]] if todo else [])

    def vista(self):
        secciones = []
        for i, (h, ruta) in enumerate(self.hojas):
            filas, recorte = [], False
            for j, (_, celdas) in enumerate(self._filas(ruta, False)):
                if j >= FILAS_VISOR:
                    recorte = True
                    break
                filas.append([{"id": f"{i}.0.{j}.{k}", "t": t} for k, t in enumerate(celdas)])
            titulo = h.get("name", "") + (" (hoja oculta)" if h.get("state") in ("hidden", "veryHidden") else "")
            bloques = [{"k": "tabla", "filas": filas}]
            if any(len(f) > COLUMNAS_VISOR for _, f in self._filas(ruta)):
                bloques.append({"k": "p", "id": f"{i}.2", "t": f"Aquí se muestran las primeras {COLUMNAS_VISOR} columnas. Se analizan todas."})
            if recorte:
                bloques.append({"k": "p", "id": f"{i}.1", "t": f"Aquí se muestran las primeras {FILAS_VISOR} filas. Se analizan todas."})
            secciones.append({"titulo": titulo, "bloques": bloques})
        return {"tipo": "texto", "secciones": secciones}

    def textos(self):
        return [(c["id"], c["t"]) for s in self.vista()["secciones"] for c in
                (c for f in s["bloques"][0]["filas"] for c in f) if c["t"]]

    def unidades(self):
        sal = [h.get("name", "") + "\n" + "\n".join("\t".join(f) for _, f in self._filas(r)) for h, r in self.hojas]
        vistas = {c for _, r in self.hojas for _, f in self._filas(r) for c in f}
        return sal + [c for c in self.cadenas if c and c not in vistas] + self._ocultos()

    def para_ia(self):
        """Todas las filas, sin el límite del visor."""
        return "\n\n".join(h.get("name", "") + "\n" + "\n".join("\t".join(f) for _, f in self._filas(r)) for h, r in self.hojas)

    def _nombres_hojas(self, sust):
        """Excel no admite dos hojas con el mismo nombre ni más de 31 letras. Las fórmulas siguen al nombre nuevo."""
        usados = {h.get("name", "").lower() for h, _ in self.hojas if not sust.buscar(h.get("name", ""))}
        cambios = {}
        for h, _ in self.hojas:
            viejo = h.get("name", "")
            if not sust.buscar(viejo):
                continue
            base = nuevo = sust.aplicar(viejo, etiqueta_segura)[:31]
            n = 2
            while nuevo.lower() in usados:
                nuevo, n = f"{base[:26]} ({n})", n + 1
            usados.add(nuevo.lower())
            cambios[viejo] = nuevo
            h.set("name", nuevo)
        if not cambios:
            return
        exp = re.compile("|".join(f"'{re.escape(v.replace(chr(39), chr(39) * 2))}'(?=!)|(?<![\\w'.]){re.escape(v)}(?=!)" for v in sorted(cambios, key=len, reverse=True)))
        pon = lambda t: exp.sub(lambda m: "'" + cambios[m.group().strip("'").replace("''", "'")] + "'", t)
        for raiz in self.xml.values():
            for e in raiz.iter():
                if isinstance(e.tag, str):
                    if e.text and "!" in e.text and _corto(e.tag) in ("f", "definedname", "formula1", "formula2", "formula", "sqref"):
                        e.text = pon(e.text)
                    if "!" in e.get("location", ""):
                        e.set("location", pon(e.get("location")))
                    if e.get("sheet") in cambios:
                        e.set("sheet", cambios[e.get("sheet")])

    def _propio(self, sust):
        self._nombres_hojas(sust)
        for _, ruta in self.hojas:
            for c in self.xml[ruta].iter(S + "c"):
                if c.get("t", "n") != "n":
                    continue
                visible = self._celda(c)
                if visible and sust.buscar(visible):  # número que es un dato: pasa a texto
                    for h in list(c):
                        c.remove(h)
                    c.set("t", "inlineStr")
                    etree.SubElement(etree.SubElement(c, S + "is"), S + "t").text = sust.aplicar(visible)
