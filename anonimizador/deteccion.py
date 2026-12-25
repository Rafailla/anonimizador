"""Detección de datos sensibles. Las reglas de cada país están en config/regiones."""
import json
import re
import threading
from pathlib import Path

from .texto import Sustituidor, clave, plegar

CARPETA_REGIONES = Path(__file__).parent / "config" / "regiones"
PRIORIDAD = {"mi_lista": 0, "regla": 1, "contexto": 2, "modelo": 3, "nombre": 4, "parcial": 5}


def prioridad(origen, menor=False):
    """Las reglas de tipos que no se ocultan por defecto (fecha, importe, empresa) van tras el contexto."""
    return 2.5 if menor and origen == "regla" else PRIORIDAD.get(origen, 0)


# ---------- validadores ----------
def _solo(texto):
    return re.sub(r"[^A-Za-z0-9]", "", texto).upper()


def valida_dni(t):
    t = _solo(t)
    if t[:1] in "XYZ":
        t = str("XYZ".index(t[0])) + t[1:]
    return t[:-1].isdigit() and "TRWAGMYFPDXBNJZSQVHLCKE"[int(t[:-1]) % 23] == t[-1]


def valida_iban(t):
    t = _solo(t)
    if len(t) < 15:
        return False
    return int("".join(str(int(c, 36)) for c in t[4:] + t[:4])) % 97 == 1


def valida_luhn(t):
    n = [int(c) for c in t if c.isdigit()][::-1]
    return sum(n[0::2]) + sum(sum(divmod(2 * d, 10)) for d in n[1::2]) != 0 and (
        sum(n[0::2]) + sum(sum(divmod(2 * d, 10)) for d in n[1::2])) % 10 == 0


def valida_cif(t):
    t = _solo(t)
    n = [int(c) for c in t[1:8]]
    s = sum(n[1::2]) + sum(sum(divmod(2 * d, 10)) for d in n[0::2])
    c = (10 - s % 10) % 10
    return t[-1] in (str(c), "JABCDEFGHI"[c])


VALIDADORES = {"dni": valida_dni, "iban": valida_iban, "luhn": valida_luhn, "cif": valida_cif}


class Region:
    def __init__(self, codigo="es"):
        d = json.loads((CARPETA_REGIONES / f"{codigo}.json").read_text("utf-8"))
        self.codigo = codigo
        self.modelo = d.get("modelo_lenguaje")
        self.categorias = {c["id"]: c for c in d["categorias"]}
        self.reglas = [dict(r, re=re.compile(r["patron"])) for r in d["reglas"]]
        self.contexto = []
        for r in d["contexto"]:
            medio = r"\s*" if r.get("pegado") else r"\s*[:.\-]?\s*(?:n\.?[ºo°]\.?\s*)?"
            self.contexto.append(dict(r, re=re.compile(
                rf"(?<!\w)(?i:{r['antes']})(?!\w){medio}({r['valor']})")))
        self.nombres = {plegar(n) for n in d["nombres_pila"]}
        self.particulas = set(d["particulas"])
        self.no_nombres = {plegar(n) for n in d["no_son_nombres"]}


class Hallazgo:
    __slots__ = ("ini", "fin", "texto", "categoria", "origen", "dudoso", "de")

    def __init__(self, ini, fin, texto, categoria, origen, dudoso=False, de=None):
        self.ini, self.fin, self.texto = ini, fin, texto
        self.categoria, self.origen, self.dudoso, self.de = categoria, origen, dudoso, de


class Detector:
    _modelos, _cerrojo = {}, threading.Lock()

    def __init__(self, region: Region, mi_lista=()):
        self.region, self.mi_lista = region, [x for x in mi_lista if x.strip()]

    # ---------- modelo de lenguaje local ----------
    def modelo(self):
        nombre = self.region.modelo
        with self._cerrojo:
            if nombre not in self._modelos:
                try:
                    import importlib
                    self._modelos[nombre] = importlib.import_module(nombre).load(
                        exclude=["parser", "lemmatizer", "attribute_ruler", "morphologizer"])
                except Exception:  # sin modelo, siguen funcionando las reglas
                    self._modelos[nombre] = None
            return self._modelos[nombre]

    def _limpia_nombre(self, texto):
        """Recorta palabras que no forman parte de un nombre. Devuelve (desplazamiento, texto)."""
        trozos = list(re.finditer(r"[^\s,]+", texto))
        while trozos and plegar(trozos[0].group().strip(".:")) in self.region.no_nombres | self.region.particulas:
            trozos.pop(0)
        for i, t in enumerate(trozos):
            if plegar(t.group().strip(".:")) in self.region.no_nombres:
                trozos = trozos[:i]
                break
        while trozos and plegar(trozos[-1].group()) in self.region.particulas:
            trozos.pop()
        if not trozos:
            return 0, ""
        return trozos[0].start(), texto[trozos[0].start():trozos[-1].end()].rstrip(".:,;")

    def _nombre(self, salida, ini, texto, origen, dudoso=False):
        d, limpio = self._limpia_nombre(texto)
        if re.search(r"[^\W\d_]{3}", limpio) and not any(c.isdigit() for c in limpio):
            salida.append(Hallazgo(ini + d, ini + d + len(limpio), limpio, "persona", origen, dudoso))

    def detectar(self, texto):
        """Hallazgos sin solapes en un texto."""
        h = []
        plano = plegar(texto)
        for palabra in self.mi_lista:
            for m in re.finditer(r"(?<!\w)" + r"\s+".join(map(re.escape, plegar(palabra).split())) + r"(?!\w)", plano):
                h.append(Hallazgo(m.start(), m.end(), texto[m.start():m.end()], "mi_lista", "mi_lista"))
        for r in self.region.reglas:
            for m in r["re"].finditer(texto):
                ok = VALIDADORES[r["validador"]](m.group()) if "validador" in r else True
                if ok or not r.get("exige_validez"):
                    h.append(Hallazgo(m.start(), m.end(), m.group(), r["categoria"], "regla", not ok))
        for r in self.region.contexto:
            for m in r["re"].finditer(texto):
                if r.get("nombre_propio"):
                    self._nombre(h, m.start(1), m.group(1), "contexto")
                else:
                    v = m.group(1).rstrip()
                    h.append(Hallazgo(m.start(1), m.start(1) + len(v), v, r["categoria"], "contexto"))
        self._por_modelo(texto, h)
        self._por_nombre_pila(texto, h)
        return self._sin_solapes(h, {c for c, d in self.region.categorias.items() if not d["activa"]})

    def _por_modelo(self, texto, h):
        nlp = self.modelo()
        if not nlp:
            return
        pos = 0
        for linea in re.split(r"([\n\t]+)", texto):
            if len(linea.split()) > 1:  # una palabra suelta (cabeceras, carpetas) confunde al modelo
                letras = [c for c in linea if c.isalpha()]
                gritos = letras and sum(c.isupper() for c in letras) / len(letras) > .7
                analiza = linea.title() if gritos and len(linea.title()) == len(linea) else linea
                for e in nlp(analiza[:20000]).ents:
                    orig = linea[e.start_char:e.end_char]
                    if e.label_ == "PER":
                        self._nombre(h, pos + e.start_char, orig, "modelo", len(orig.split()) == 1)
                    elif e.label_ == "ORG" and len(orig) > 3:
                        h.append(Hallazgo(pos + e.start_char, pos + e.end_char, orig, "empresa", "modelo", True))
            pos += len(linea)

    def _por_nombre_pila(self, texto, h):
        pal = r"[A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'\-]+"
        for m in re.finditer(rf"\b{pal}(?:[ ]+(?:(?:de|del|la|las|los)[ ]+)*{pal}){{0,4}}", texto):
            trozos = list(re.finditer(r"\S+", m.group()))
            for i, t in enumerate(trozos):
                if plegar(t.group()) in self.region.nombres:
                    resto = m.group()[t.start():]
                    self._nombre(h, m.start() + t.start(), resto, "nombre", len(resto.split()) == 1)
                    break

    @staticmethod
    def _sin_solapes(h, menores=()):
        h.sort(key=lambda x: (prioridad(x.origen, x.categoria in menores), -(x.fin - x.ini), x.ini))
        elegidos = []
        for x in h:
            if x.fin > x.ini and all(x.fin <= y.ini or x.ini >= y.fin for y in elegidos):
                elegidos.append(x)
        return sorted(elegidos, key=lambda x: x.ini)

    def parciales(self, textos, personas):
        """Apellidos sueltos de personas ya detectadas («Sra. Ejemplo»)."""
        sueltas = {}
        for p in personas:
            for t in re.findall(r"[^\W\d_]{4,}", p):
                if plegar(t) not in self.region.no_nombres | self.region.nombres:
                    sueltas.setdefault(plegar(t), p)
        salida = {}
        if sueltas:
            exp = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sueltas)) + r")(?!\w)")
            enteras = Sustituidor([(p, "") for p in personas])
            for texto in textos:
                for a, b, _ in enteras.buscar(texto):  # solo cuentan fuera del nombre completo
                    texto = texto[:a] + " " * (b - a) + texto[b:]
                for m in exp.finditer(plegar(texto)):
                    orig = texto[m.start():m.end()]
                    if orig[0].isupper():
                        salida.setdefault(clave(orig), (orig, sueltas[m.group()]))
        return list(salida.values())
