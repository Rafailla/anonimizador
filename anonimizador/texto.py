"""Utilidades de texto: comparar sin mayúsculas ni tildes y sustituir valores."""
import re
import unicodedata


def plegar(texto: str) -> str:
    """Minúsculas y sin tildes, conservando la longitud (un carácter por carácter)."""
    salida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c)[0].lower()
        salida.append(base if len(base) == 1 else c)
    return "".join(salida)


def clave(texto: str) -> str:
    """Forma normalizada para saber si dos textos son el mismo dato."""
    return " ".join(plegar(texto).split())


def patron_valor(valor: str) -> str:
    """Expresión que encuentra el valor (ya plegado) aunque cambien los espacios."""
    partes = [re.escape(p) for p in plegar(valor).split()]
    cuerpo = r"\s+".join(partes)
    ini = r"(?<!\w)" if re.match(r"\w", plegar(valor).strip()[:1]) else ""
    fin = r"(?!\w)" if re.match(r"\w", plegar(valor).strip()[-1:]) else ""
    return ini + cuerpo + fin


class Sustituidor:
    """Encuentra y sustituye un conjunto de valores en cualquier texto."""

    def __init__(self, pares, intactos=()):
        # pares: iterable de (valor, etiqueta). Los más largos ganan.
        # intactos: textos que se dejan enteros aunque contengan un valor («Colegio San José»).
        unicos = {}
        for valor, etiqueta in pares:
            if clave(valor):
                unicos.setdefault(clave(valor), (valor, etiqueta))
        for valor in intactos:
            if clave(valor):
                unicos.setdefault(clave(valor), (valor, None))
        self.pares = sorted(unicos.values(), key=lambda p: -len(p[0]))
        self.etiquetas = {clave(v): e for v, e in self.pares}
        self._re = re.compile("|".join(patron_valor(v) for v, _ in self.pares)) if self.pares else None

    def buscar(self, texto):
        """Lista de (inicio, fin, etiqueta)."""
        if not self._re or not texto:
            return []
        hallados = []
        for m in self._re.finditer(plegar(texto)):
            etiqueta = self.etiquetas.get(clave(m.group()), "[OCULTO]")
            if etiqueta is not None:
                hallados.append((m.start(), m.end(), etiqueta))
        return hallados

    def aplicar(self, texto, transformar=lambda e: e):
        salida, pos = [], 0
        for ini, fin, etiqueta in self.buscar(texto):
            salida += [texto[pos:ini], transformar(etiqueta)]
            pos = fin
        return "".join(salida) + texto[pos:]


def inequivoco(texto: str) -> bool:
    """¿Es un dato aunque aparezca entre medidas y códigos internos? «12» o «auto» no; un nombre completo o un teléfono sí."""
    t = texto.strip()
    return "@" in t or bool(re.search(r"[^\W\d_]\W+[^\W\d_]", t)) or sum(c.isdigit() for c in t) >= 8


def etiqueta_segura(etiqueta: str) -> str:
    """Etiqueta sin corchetes, para nombres de archivo, hojas y atributos."""
    return etiqueta.strip("[]")
