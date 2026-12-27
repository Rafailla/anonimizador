"""Detección de datos sensibles. Las reglas de cada país están en config/regiones."""
import json
import bisect
import math
import re
import threading
from pathlib import Path

from .texto import Sustituidor, clave, plegar

CARPETA_REGIONES = Path(__file__).parent / "config" / "regiones"
PRIORIDAD = {"mi_lista": 0, "regla": 1, "institucion": 1.5, "contexto": 2, "modelo": 3, "nombre": 4, "parcial": 5}
COMUN = -.1  # por debajo, la palabra es de uso corriente y no un nombre


def prioridad(origen, menor=False, fuerte=False):
    """Los tipos que no se ocultan por defecto (fecha, importe, empresa) nunca tapan a una persona clara."""
    if menor and origen in ("regla", "contexto", "modelo"):
        return 2.5 if origen == "regla" else 3.5
    return min(3, PRIORIDAD.get(origen, 0)) if fuerte else PRIORIDAD.get(origen, 0)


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


def _leer_region(codigo):
    """Un país puede heredar de otro: suma sus listas y cambia los tipos que repite."""
    d = json.loads((CARPETA_REGIONES / f"{codigo}.json").read_text("utf-8"))
    if "hereda" not in d:
        return d
    base = _leer_region(d.pop("hereda"))
    for k, v in d.items():
        if k == "categorias":
            propias = {c["id"]: c for c in v}
            base[k] = [propias.pop(c["id"], c) for c in base[k]]
            corte = next((i for i, c in enumerate(base[k]) if not c["activa"]), len(base[k]))
            base[k][corte:corte] = propias.values()
        else:
            base[k] = v + base.get(k, []) if isinstance(v, list) else v
    return base


def paises():
    return sorted(({"id": p.stem, "nombre": json.loads(p.read_text("utf-8"))["nombre"]} for p in CARPETA_REGIONES.glob("*.json")),
                  key=lambda x: x["nombre"], reverse=True)


class Region:
    def __init__(self, codigo="es"):
        d = _leer_region(codigo)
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
        self.une_nombres = "|".join(map(re.escape, ["de", "del", "la", "las", "los", *d.get("une_nombres", ())]))
        self.no_nombres = {plegar(n) for n in d["no_son_nombres"]}
        self.columnas_nombre = {plegar(n) for n in d.get("columnas_nombre", ())}
        self.apellidos, self.instituciones, self.genericas, self.santos = (
            {plegar(n) for n in d.get(k, ())} for k in ("apellidos", "instituciones", "genericas_institucion", "santos"))


class Hallazgo:
    __slots__ = ("ini", "fin", "texto", "categoria", "origen", "dudoso", "de", "fuerte", "flojo")

    def __init__(self, ini, fin, texto, categoria, origen, dudoso=False, de=None, fuerte=False, flojo=False):
        self.ini, self.fin, self.texto = ini, fin, texto
        self.categoria, self.origen, self.dudoso, self.de = categoria, origen, dudoso, de
        self.fuerte, self.flojo = fuerte, flojo  # persona clara / se enseña sin ocultar


class Detector:
    _modelos, _centros, _cerrojo = {}, {}, threading.Lock()

    def __init__(self, region: Region, mi_lista=()):
        self.region, self.mi_lista = region, [x for x in mi_lista if x.strip()]

    # ---------- modelo de lenguaje local ----------
    def modelo(self):
        nombre = self.region.modelo
        with self._cerrojo:
            if nombre not in self._modelos:
                try:
                    import importlib

                    import pymupdf  # noqa: F401  trae la pieza de Windows (MSVCP140) que el modelo necesita y puede faltar
                    self._modelos[nombre] = importlib.import_module(nombre).load(
                        exclude=["parser", "lemmatizer", "attribute_ruler", "morphologizer"])
                except Exception:  # sin modelo, siguen funcionando las reglas
                    self._modelos[nombre] = None
            return self._modelos[nombre]

    # ---------- ¿parece un nombre? ----------
    def _vector(self, palabra):
        vocab = self.modelo().vocab
        for p in (palabra.lower(), palabra.title()):
            if vocab.has_vector(p):
                v = [float(x) for x in vocab.get_vector(p)]
                n = math.sqrt(sum(x * x for x in v))
                if n:
                    return [x / n for x in v]
        return None

    def _parecido(self, palabra):
        """Positivo si la palabra se usa como nombre o apellido; negativo si es de uso corriente."""
        nombre = self.region.modelo, self.region.codigo
        if not self.modelo():
            return 0
        if nombre not in self._centros:
            def centro(palabras):
                vs = [v for v in map(self._vector, sorted(palabras)) if v]
                return [sum(x) / len(vs) for x in zip(*vs)]
            a, b = centro(self.region.nombres | self.region.apellidos), centro(self.region.no_nombres)
            na, nb = (math.sqrt(sum(x * x for x in c)) for c in (a, b))
            self._centros[nombre] = ([x / na - y / nb for x, y in zip(a, b)], {})
        eje, memoria = self._centros[nombre]
        k = palabra.lower()
        if k not in memoria:
            v = self._vector(palabra)
            memoria[k] = sum(x * y for x, y in zip(v, eje)) if v else 0
        return memoria[k]

    def _conocida(self, palabra):
        return plegar(palabra) in self.region.nombres | self.region.apellidos

    def _puntos(self, palabra):
        p = plegar(palabra)
        return 1 if self._conocida(p) else -1 if p in self.region.no_nombres | self.region.instituciones else self._parecido(palabra)

    def _evidencia(self, texto):
        """(mejor puntuación, si es una persona clara: nombre o apellido conocido más otra palabra que lo parece)."""
        ps = [w for w in re.findall(r"[^\W\d_]{2,}", texto) if plegar(w) not in self.region.particulas | self.region.santos]
        puntos = [self._puntos(w) for w in ps]
        return max(puntos, default=-1), 1 in puntos and sum(x > 0 for x in puntos) > 1

    def _limpia_nombre(self, texto):
        """Recorta palabras que no forman parte de un nombre. Devuelve (desplazamiento, texto)."""
        trozos = list(re.finditer(r"[^\s,]+", texto))
        while trozos and plegar(trozos[0].group().strip(".:")) in self.region.no_nombres | self.region.particulas:
            trozos.pop(0)
        for i, t in enumerate(trozos):
            if plegar(t.group().strip(".:")) in self.region.no_nombres and not (i and self._conocida(t.group().strip(".:"))):
                trozos = trozos[:i]
                break
        while trozos and plegar(trozos[-1].group()) in self.region.particulas:
            trozos.pop()
        if not trozos:
            return 0, ""
        return trozos[0].start(), texto[trozos[0].start():trozos[-1].end()].rstrip(".:,;")

    def _nombre(self, salida, ini, texto, origen, dudoso=False, seguro=False, solo_persona=False):
        """seguro: hay un tratamiento (D., Sra.) o un campo («Titular:») delante."""
        d, limpio = self._limpia_nombre(texto)
        if not re.search(r"[^\W\d_]{3}", limpio) or any(c.isdigit() for c in limpio):
            return
        ini, fin = ini + d, ini + d + len(limpio)
        mejor, fuerte = self._evidencia(limpio)
        if not seguro and plegar(limpio.split()[0]) in self.region.santos:
            return
        if not fuerte:
            if not solo_persona and any(x.categoria == "empresa" and x.origen in ("modelo", "regla") and x.ini <= ini and fin <= x.fin for x in salida):
                return
            if not seguro and mejor < COMUN:
                return
        flojo = not seguro and mejor <= 0 and origen != "modelo" or not seguro and mejor < 0
        salida.append(Hallazgo(ini, fin, limpio, "persona", origen, dudoso or not fuerte and not seguro or mejor < 0, None, fuerte, flojo))

    def _por_columnas(self, texto, h):
        """En una tabla, la cabecera «Apellidos» dice qué hay debajo aunque cada celda, sola, no parezca un nombre."""
        columnas, ancho, sep, vistos = [], 0, "", {}

        def cierra():
            # Si casi todo lo de debajo son palabras corrientes («DNI», «Domicilio»), es una ficha y no una columna de nombres
            for xs in vistos.values():
                if sum(x.dudoso for x in xs) * 2 <= len(xs):
                    h.extend(xs)
            vistos.clear()
        for linea in re.finditer(r"[^\n]+", texto):
            t = linea.group()
            if columnas and t.count(sep) + 1 == ancho:
                pos = linea.start()
                for k, celda in enumerate(t.split(sep)):
                    valor = celda.strip(' "\r')
                    if k in columnas and re.search(r"[^\W\d_]{2}", valor) and len(valor.split()) <= 6 and not any(c.isdigit() for c in valor):
                        a = pos + celda.index(valor)
                        vistos.setdefault(k, []).append(Hallazgo(a, a + len(valor), valor, "persona", "contexto", self._evidencia(valor)[0] < COMUN, None, True))
                    pos += len(celda) + 1
                continue
            cierra()
            for s in ("\t", ";", ","):
                celdas = [plegar(c.strip(' "\r')) for c in t.split(s)]
                hay = [k for k, c in enumerate(celdas) if c in self.region.columnas_nombre]
                ficha = any(self._evidencia(c)[1] for k, c in enumerate(t.split(s)) if k not in hay)  # «Trabajadora | María Ejemplo»
                if len(celdas) > 1 and hay and not ficha and not any(c.isdigit() for c in t):
                    columnas, ancho, sep = hay, len(celdas), s
                    break
            else:
                columnas = []
        cierra()

    def _por_institucion(self, texto, h):
        """«Hospital Universitario La Paz», «Colegio Miguel Hernández». Se para si después empieza el nombre de una persona."""
        reg = self.region
        for linea in re.finditer(r"[^\n\t]+", texto):
            ts = list(re.finditer(r"[^\W\d_][\w'’·\-]*", linea.group()))
            i = 0
            while i < len(ts):
                if plegar(ts[i].group()) not in reg.instituciones or not ts[i].group()[0].isupper():
                    i += 1
                    continue
                ultimo, primero, santo, j = i, None, False, i + 1
                persona = None
                while j < len(ts) and linea.group()[ts[j - 1].end():ts[j].start()] == " ":
                    w = re.sub(r"^[dl]['’]", "", ts[j].group())
                    p = plegar(w)
                    if p in reg.particulas or p == "e":
                        j += 1
                        continue
                    if not w[0].isupper() or p in reg.no_nombres and p not in reg.genericas and primero is not None:
                        break
                    if primero is not None and p not in reg.genericas:
                        # «Colegio Miguel Hernández Gil» sigue; «Banco Santander María López» se para en María
                        lleva_nombre = primero[1] and j - primero[0] < 3
                        sigue = ts[j + 1].group() if j + 1 < len(ts) else ""
                        if not lleva_nombre and (p in reg.nombres or self._puntos(w) >= 0 and sigue[:1].isupper() and self._puntos(sigue) >= 0):
                            persona = j
                            break
                    if primero is None and p not in reg.genericas and p not in reg.santos:
                        primero = j, not santo and p in reg.nombres
                    ultimo, santo = j, p in reg.santos
                    j += 1
                if ultimo > i:
                    a, b = linea.start() + ts[i].start(), linea.start() + ts[ultimo].end()
                    h.append(Hallazgo(a, b, texto[a:b], "institucion", "institucion", self._evidencia(texto[a:b])[1]))
                if persona is not None:
                    m = re.match(r"[^\W\d_][\w'’\-]*(?: (?:(?:de|del|la|las|los) )*[A-ZÁÉÍÓÚÑÜ][\w'’\-]*){0,4}", linea.group()[ts[persona].start():])
                    self._nombre(h, linea.start() + ts[persona].start(), m.group(), "nombre", True)
                i = ultimo + 1

    def detectar(self, texto):
        """Hallazgos sin solapes en un texto. Los de «Mi lista» van aparte: no pueden partir un dato más largo."""
        h, lista = [], []
        plano = plegar(texto)
        for palabra in self.mi_lista:
            for m in re.finditer(r"(?<!\w)" + r"\s+".join(map(re.escape, plegar(palabra).split())) + r"(?!\w)", plano):
                lista.append(Hallazgo(m.start(), m.end(), texto[m.start():m.end()], "mi_lista", "mi_lista"))
        for r in self.region.reglas:
            for m in r["re"].finditer(texto):
                ok = VALIDADORES[r["validador"]](m.group()) if "validador" in r else True
                if ok or not r.get("exige_validez"):
                    h.append(Hallazgo(m.start(), m.end(), m.group(), r["categoria"], "regla", not ok))
        self._por_institucion(texto, h)
        lugares = self._por_modelo(texto, h)
        for r in self.region.contexto:
            for m in r["re"].finditer(texto):
                if r.get("nombre_propio"):
                    campo = re.search(r"[:\n\t]", texto[m.start():m.start(1)])
                    self._nombre(h, m.start(1), m.group(1), "contexto", seguro=bool(r.get("pegado") or campo),
                                 solo_persona=bool(campo or r.get("pegado")) and not r.get("puede_ser_empresa"))
                else:
                    v = m.group(1).rstrip()
                    h.append(Hallazgo(m.start(1), m.start(1) + len(v), v, r["categoria"], "contexto"))
        self._por_columnas(texto, h)
        self._por_nombre_pila(texto, h, lugares)
        return lista + self._sin_solapes(h, {c for c, d in self.region.categorias.items() if not d["activa"]})

    def _por_modelo(self, texto, h):
        """Devuelve los tramos que el modelo ve como lugares."""
        nlp, lugares = self.modelo(), []
        if not nlp:
            return lugares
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
                    elif e.label_ == "ORG" and len(orig) > 3 and self._evidencia(orig)[0] >= COMUN:
                        h.append(Hallazgo(pos + e.start_char, pos + e.end_char, orig, "empresa", "modelo", True))
                    elif e.label_ == "LOC":
                        lugares.append((pos + e.start_char, pos + e.end_char))
            pos += len(linea)
        return lugares

    def _por_nombre_pila(self, texto, h, lugares=()):
        pal = r"[A-ZÁÉÍÓÚÑÜ][\wÁÉÍÓÚÑÜáéíóúñü'\-]+"
        for m in re.finditer(rf"\b{pal}(?:[ ]+(?:(?:{self.region.une_nombres})[ ]+)*{pal}){{0,4}}", texto):
            trozos = list(re.finditer(r"\S+", m.group()))
            for i, t in enumerate(trozos):
                if plegar(t.group()) in self.region.nombres:
                    if i and plegar(trozos[i - 1].group()) in self.region.santos:
                        continue
                    fin = next((x.start() for x in trozos[i + 1:] if plegar(x.group()) not in self.region.particulas and self._puntos(x.group()) < 2 * COMUN), None)
                    resto, a = m.group()[t.start():fin].rstrip(), m.start() + t.start()
                    if not self._evidencia(resto)[1] and any(x <= a and a + len(resto) <= y for x, y in lugares):
                        break
                    antes = len(h)
                    self._nombre(h, a, resto, "nombre", len(resto.split()) == 1)
                    if len(h) > antes and len(resto.split()) == 1 and self._parecido(resto) < 0:
                        h[-1].flojo = True  # «Rosa», «Mercedes»: también son palabras corrientes
                    break

    @staticmethod
    def _sin_solapes(h, menores=()):
        h.sort(key=lambda x: (prioridad(x.origen, x.categoria in menores, x.fuerte), -(x.fin - x.ini), x.ini))
        elegidos, inicios = [], []  # siempre en orden: basta mirar los dos vecinos
        for x in h:
            k = bisect.bisect_left(inicios, x.ini)
            if x.fin > x.ini and (k == 0 or elegidos[k - 1].fin <= x.ini) and (k == len(inicios) or x.fin <= inicios[k]):
                elegidos.insert(k, x)
                inicios.insert(k, x.ini)
        return elegidos

    def parciales(self, textos, personas, intactos=()):
        """Apellidos sueltos de personas ya detectadas («Sra. Ejemplo»)."""
        sueltas = {}
        for p in personas:
            for t in re.findall(r"[^\W\d_]{4,}", p):
                if plegar(t) not in self.region.no_nombres | self.region.nombres:
                    sueltas.setdefault(plegar(t), p)
        salida = {}
        if sueltas:
            exp = re.compile(r"(?<!\w)(" + "|".join(map(re.escape, sueltas)) + r")(?!\w)")
            enteras = Sustituidor([(p, "") for p in (*personas, *intactos)])
            for texto in textos:
                for a, b, _ in enteras.buscar(texto):  # solo cuentan fuera del nombre completo
                    texto = texto[:a] + " " * (b - a) + texto[b:]
                for m in exp.finditer(plegar(texto)):
                    orig = texto[m.start():m.end()]
                    if orig[0].isupper():
                        salida.setdefault(clave(orig), (orig, sueltas[m.group()]))
        return list(salida.values())
