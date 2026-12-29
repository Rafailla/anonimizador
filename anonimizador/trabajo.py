"""Un trabajo: elegir documentos, detectar, revisar y exportar. También el visor y el buscador."""
import os
import re
import threading
from collections import Counter, OrderedDict
from pathlib import Path, PurePosixPath

from .boveda import _escribir, es_boveda
from .errores import explicar
from .bovedas import SUFIJO_COPIAS, larga, ruta_libre
from .deteccion import Detector, Region, paises, prioridad
from .formatos import EXTENSIONES, ErrorFormato, abrir
from .texto import Sustituidor, clave, etiqueta_segura, patron_valor, plegar

MAX_DOCS = 5000
MAX_BYTES = 200 * 1024 * 1024
MAX_TEXTO = 1_000_000


class ErrorTrabajo(Exception):
    pass


class Servicio:
    def __init__(self, ajustes, secretos, bovedas):
        self.ajustes, self.secretos, self.bovedas = ajustes, secretos, bovedas
        self.region = Region(ajustes["region"] if ajustes["region"] in {p["id"] for p in paises()} else "es")
        self.cerrojo = threading.RLock()
        self.seleccion, self.docs, self.valores = None, OrderedDict(), OrderedDict()
        self.progreso = {"estado": "inactivo", "hechos": 0, "total": 0}
        self.version, self._cache, self._ronda = 0, OrderedDict(), 0
        self._recordadas = set()

    def detector(self):
        return Detector(self.region, self.secretos.datos["mi_lista"])

    def categorias(self):
        propias = self.ajustes["categorias"]
        return [{"id": c["id"], "nombre": c["nombre"], "activa": propias.get(c["id"], c["activa"])} for c in self.region.categorias.values()]

    def _nombre_cat(self, c):
        return {"mi_lista": "Mi lista", "manual": "Añadido por ti"}.get(c) or self.region.categorias.get(c, {}).get("nombre", "Otro")

    def comprobar_libre(self, i, rutas):
        """Un documento de la revisión sin guardar no se puede mover ni borrar. Sin id, son rutas de carpetas normales."""
        def toca(f):
            if i is None:
                return f["tipo"] == "disco" and any(Path(r) in (Path(f["ruta"]), *Path(f["ruta"]).parents) for r in rutas)
            return f.get("id") == i and any(f"{f['ruta']}/".startswith(f"{r}/") for r in rutas)
        for d in self.docs.values():
            if not d["exportado"] and not d["error"] and toca(d["fuente"]):
                raise ErrorTrabajo("Hay un documento de esa selección en revisión. Guárdalo o empieza de nuevo antes de cambiarlo.")

    def cambiar_pais(self, codigo):
        if codigo not in {p["id"] for p in paises()}:
            raise ErrorTrabajo("Ese país no está disponible.")
        with self.cerrojo:
            if self.progreso["estado"] == "analizando" or self.pendientes():
                raise ErrorTrabajo("Guarda o descarta los documentos abiertos antes de cambiar de país.")
            self.region = Region(codigo)
            self._cache.clear()
        self.ajustes.guardar(region=codigo)

    # ---------- selección ----------
    def elegir_disco(self, rutas):
        docs, raiz_unica, saltados = [], None, 0
        rutas = [Path(r) for r in rutas]
        destino = self.ajustes["ultimo_destino"]
        for r in rutas:
            if r.is_dir():
                if es_boveda(r):
                    raise ErrorTrabajo("Esa es una carpeta segura cerrada. Usa el botón «Usar carpeta segura».")
                raiz_unica = r.name
                for d, subs, nombres in os.walk(r):
                    subs[:] = sorted(s for s in subs if not s.startswith(".") and not (Path(d) / s).is_symlink()
                                     and not es_boveda(Path(d) / s) and str(Path(d) / s) != destino and not s.endswith(SUFIJO_COPIAS))
                    for n in sorted(nombres):
                        p = Path(d) / n
                        if self._vale(n) and not p.is_symlink():
                            docs.append({"rel": f"{r.name}/{p.relative_to(r).as_posix()}", "fuente": {"tipo": "disco", "ruta": str(p)}})
                        elif not n.startswith((".", "~$")):
                            saltados += 1
                        if len(docs) > MAX_DOCS:
                            raise ErrorTrabajo(f"Hay más de {MAX_DOCS} documentos. Elige una carpeta más pequeña.")
            elif r.is_file():
                if self._vale(r.name):
                    docs.append({"rel": r.name, "fuente": {"tipo": "disco", "ruta": str(r)}})
                else:
                    saltados += 1
        repetidos = {k for k, n in Counter(d["rel"] for d in docs).items() if n > 1}
        for d in docs:  # dos archivos sueltos con el mismo nombre se distinguen por su carpeta
            if d["rel"] in repetidos:
                d["rel"] = f"{Path(d['fuente']['ruta']).parent.name}/{d['rel']}"
        self._nueva_seleccion(raiz_unica if len(rutas) == 1 and raiz_unica else "Archivos elegidos", docs, saltados)

    def elegir_texto(self, texto):
        """Un texto pegado se revisa como un documento, pero solo vive en memoria."""
        if not texto.strip():
            raise ErrorTrabajo("Escribe o pega un texto.")
        if len(texto) > MAX_TEXTO:
            raise ErrorTrabajo("El texto es demasiado largo. Guárdalo en un archivo y elígelo.")
        self._nueva_seleccion("Texto pegado", [{"rel": "Texto pegado.txt", "fuente": {"tipo": "texto", "ruta": "Texto pegado.txt", "texto": texto}}], 0)

    def elegir_boveda(self, i, rutas=("",)):
        b = self.bovedas.boveda(i)
        nombre = next(x["nombre"] for x in self.bovedas.lista() if x["id"] == i)
        docs, saltados = [], 0
        for r in rutas:
            todos = list(b.recorrer(r)) if r == "" or not self._vale(r) or self._es_carpeta(b, r) else [r]
            for a in todos:
                if self._vale(a.rsplit("/", 1)[-1]):
                    docs.append({"rel": f"{nombre}/{a}", "fuente": {"tipo": "boveda", "id": i, "ruta": a}})
                else:
                    saltados += 1
        self._nueva_seleccion(nombre, docs, saltados, i)

    @staticmethod
    def _es_carpeta(b, r):
        padre, _, n = r.rpartition("/")
        return any(x == n and t == "carpeta" for x, t, _ in b.listar(padre))

    @staticmethod
    def _vale(n):
        return Path(n).suffix.lower() in EXTENSIONES and not n.startswith((".", "~$"))

    def _nueva_seleccion(self, titulo, docs, saltados, boveda=None):
        self.seleccion = {"titulo": titulo, "docs": docs, "saltados": saltados, "boveda": boveda}

    def ver_seleccion(self):
        s = self.seleccion
        return s and {"titulo": s["titulo"], "saltados": s["saltados"],
                      "boveda": s["boveda"], "texto": any(d["fuente"]["tipo"] == "texto" for d in s["docs"]),
                      "docs": [{"rel": d["rel"], "fuente": {k: v for k, v in d["fuente"].items() if k != "texto"}} for d in s["docs"]]}

    # ---------- lectura con memoria corta ----------
    def _bytes(self, f):
        if f["tipo"] == "texto":
            return f["texto"].encode("utf-8", "replace")
        if f["tipo"] == "disco":
            p = Path(f["ruta"])
            if p.stat().st_size > MAX_BYTES:
                raise ErrorFormato("El archivo pesa más de 200 MB.")
            return p.read_bytes()
        if f["tipo"] == "boveda":
            return self.bovedas.boveda(f["id"]).leer(f["ruta"])
        raise ErrorTrabajo("Origen desconocido.")

    def _original(self, f):
        return abrir(self._bytes(f), Path(f["ruta"]).suffix)

    def _abrir(self, f):
        """Documento listo para ver. f: disco, boveda o trabajo (con lado original o resultado)."""
        if f["tipo"] == "trabajo":
            d = self._doc(f["doc"])
            if f["lado"] == "original":
                return self._abrir(d["fuente"])
            if d["exportado"]:
                return self._abrir({"tipo": "disco", "ruta": d["exportado"]})
            k = ("r", f["doc"], self.version, d["quitar_imagenes"])
            hacer = lambda: abrir(self._resultado(d), d["ext"])
        else:
            if f["tipo"] == "boveda":
                self.bovedas.boveda(f["id"])  # falla si está cerrada
            k = ("o", f["tipo"], f.get("id"), f["ruta"])
            hacer = lambda: self._original(f)
        with self.cerrojo:
            if k not in self._cache:
                self._cache[k] = hacer()
                while len(self._cache) > 4:
                    self._cache.popitem(last=False)
            self._cache.move_to_end(k)
            return self._cache[k]

    def olvidar_boveda(self, i):
        with self.cerrojo:
            self._cache.clear()

    # ---------- análisis ----------
    def analizar(self, rels):
        if self.progreso["estado"] == "analizando":
            raise ErrorTrabajo("Ya hay un análisis en marcha.")
        rels = set(rels)
        elegidos = [d for d in self.seleccion["docs"] if d["rel"] in rels]
        if not elegidos:
            raise ErrorTrabajo("Elige al menos un documento.")
        with self.cerrojo:
            self._ronda += 1
            self.version += 1
            self._cache.clear()
            self.valores.clear()
            self._recordadas = set()
            self.docs = OrderedDict((str(n), {
                "id": str(n), "rel": d["rel"], "nombre": d["rel"].rsplit("/", 1)[-1], "ext": Path(d["rel"]).suffix, "fuente": d["fuente"],
                "error": "", "avisos": [], "imagenes": 0, "quitar_imagenes": self.ajustes["quitar_imagenes"], "exportado": "", "copiado": None})
                for n, d in enumerate(elegidos))
            self.progreso = {"estado": "analizando", "hechos": 0, "total": len(elegidos)}
        threading.Thread(target=self._analizar, args=(self._ronda,), daemon=True).start()

    def _analizar(self, ronda):
        det, crudo = self.detector(), {}
        docs = list(self.docs.values())
        for d in docs:
            if ronda != self._ronda:
                return
            try:
                with self.cerrojo:  # la librería de PDF no admite uso simultáneo
                    doc = self._original(d["fuente"])
                    unidades = [] if doc.bloqueo else doc.unidades()
                d["avisos"], d["imagenes"] = list(doc.avisos), doc.imagenes
                if not det.modelo():
                    d["avisos"].insert(0, "El reconocimiento de nombres no funciona en este equipo. Busca tú los nombres y ocúltalos a mano.")
                if doc.bloqueo:
                    d["error"] = doc.bloqueo
                else:
                    hs = [h for u in unidades for h in det.detectar(u)] + det.detectar(_separar(d["rel"]))
                    personas = [h.texto for h in hs if h.categoria == "persona" and h.fuerte]
                    instituciones = [h.texto for h in hs if h.categoria == "institucion"]
                    for h in hs:
                        self._sumar(crudo, h.texto, h.categoria, h.dudoso, h.origen, d["id"], None, h.fuerte, h.flojo)
                    for texto, de in det.parciales(unidades, personas, instituciones):
                        self._sumar(crudo, texto, "persona", True, "parcial", d["id"], de)
            except Exception as e:
                d["error"] = str(e) if type(e).__module__.startswith("anonimizador") else "No se puede leer este archivo."
            self.bovedas.usar()
            self.progreso["hechos"] += 1
        with self.cerrojo:
            if ronda != self._ronda:
                return
            self._etiquetar(crudo)
            self.version += 1
            self.progreso["estado"] = "listo"

    def _sumar(self, crudo, texto, categoria, dudoso, origen, doc, de=None, fuerte=False, flojo=False):
        menores = {c for c, x in self.region.categorias.items() if not x["activa"]}
        k = clave(texto)
        v = crudo.get(k)
        if v is None:
            crudo[k] = {"texto": " ".join(texto.split()), "categoria": categoria, "dudoso": dudoso, "origen": origen, "docs": {doc}, "de": de, "fuerte": fuerte, "flojo": flojo,
                        "lista": origen == "mi_lista", "solo": None}
        elif origen == "mi_lista":  # conserva su tipo y su etiqueta, pero se oculta siempre
            v["docs"].add(doc)
            v["lista"] = True
        else:
            v["docs"].add(doc)
            if v["origen"] == "mi_lista":
                v.update(fuerte=fuerte, flojo=flojo, categoria=categoria, dudoso=dudoso, origen=origen, de=de)
                return
            v["flojo"] = v["flojo"] and flojo
            if prioridad(origen, categoria in menores, fuerte) < prioridad(v["origen"], v["categoria"] in menores, v["fuerte"]):
                v.update(fuerte=fuerte, categoria=categoria, dudoso=dudoso, origen=origen, de=de)

    def _etiquetar(self, crudo):
        activas = {c["id"]: c["activa"] for c in self.categorias()}
        orden = sorted(crudo.items(), key=lambda x: (x[1]["de"] is not None, -len(x[1]["texto"].split())))
        completas = []
        for k, v in orden:
            c, etiqueta = v["categoria"], None
            if c == "persona":
                partes = set(re.findall(r"\w+", k))
                if v["de"]:
                    etiqueta = self._etiqueta(v["de"], "persona")
                else:
                    cabe = {e for p, e in completas if partes < p}
                    if len(cabe) == 1:
                        etiqueta = cabe.pop()
                    if cabe or etiqueta:
                        v["flojo"] = False  # «Rosa» sola, cuando ya consta Rosa Díaz
                etiqueta = etiqueta or self._etiqueta(v["texto"], c)
                completas.append((partes, etiqueta))
            crudo[k]["etiqueta"] = etiqueta or self._etiqueta(v["texto"], c)
            crudo[k]["activo"] = v["lista"] or activas.get(c, True) and not v["flojo"]
            crudo[k]["de_serie"] = crudo[k]["activo"]
        for k, v in crudo.items():
            self.valores[k] = v

    def _etiqueta(self, texto, categoria):
        base = self.region.categorias[categoria]["etiqueta"] if categoria in self.region.categorias else "OCULTO"
        return self.secretos.etiqueta(texto, "mi_lista" if categoria == "manual" else categoria, base)

    # ---------- revisión ----------
    def _doc(self, i):
        if i not in self.docs:
            raise ErrorTrabajo("Ese documento ya no está en el trabajo.")
        return self.docs[i]

    @staticmethod
    def _oculto(v, i):
        return v["activo"] and (v["solo"] is None or i in v["solo"])

    def sustituidor(self, i):
        """Lo que se oculta en un documento."""
        return Sustituidor([(v["texto"], v["etiqueta"]) for v in self.valores.values() if self._oculto(v, i)], self._intactos(i))

    def _intactos(self, i):
        """Instituciones que se dejan como están, salvo que lleven dentro el nombre completo de una persona del trabajo."""
        personas = Sustituidor([(v["texto"], "") for v in self.valores.values() if self._oculto(v, i) and (v.get("fuerte") or v["lista"])])
        return [v["texto"] for v in self.valores.values() if v["categoria"] == "institucion" and not self._oculto(v, i) and not personas.buscar(v["texto"])]

    def _resultado(self, d):
        return self._original(d["fuente"]).anonimizar(self.sustituidor(d["id"]), d["quitar_imagenes"])

    def trabajo(self):
        with self.cerrojo:
            return {"progreso": dict(self.progreso), "version": self.version, "docs": [
                {k: d[k] for k in ("id", "rel", "nombre", "ext", "error", "avisos", "imagenes", "quitar_imagenes", "exportado")} |
                {"boveda": d["fuente"].get("id"), "texto": d["fuente"]["tipo"] == "texto", "pendiente": self._pendiente(d)} for d in self.docs.values()]}

    def datos_doc(self, i):
        self._doc(i)
        with self.cerrojo:
            sal = [{"clave": k, "texto": v["texto"], "categoria": self._nombre_cat(v["categoria"]), "dudoso": v["dudoso"], "activo": self._oculto(v, i),
                    "etiqueta": v["etiqueta"], "otros": len(v["docs"]) - 1} for k, v in self.valores.items() if i in v["docs"]]
        return sorted(sal, key=lambda x: (not x["dudoso"], x["categoria"]))

    def _cambio(self):
        self.version += 1

    def cambiar_dato(self, k, activo):
        with self.cerrojo:
            v = self.valores[k]
            v.update(activo=bool(activo), solo=None)
            self._cambio()
            if not activo:
                return self._olvidar(k)
            return not v["de_serie"] and self._recordar(k, v["texto"])

    def _recordar(self, k, texto):
        """Lo que se oculta a mano pasa a «Mi lista» y vale para los próximos análisis."""
        lista = self.secretos.datos["mi_lista"]
        if len(texto) < 3:
            return False  # dos letras taparían medio documento
        if k not in map(clave, lista):
            lista.append(texto)
            self._recordadas.add(k)
            self.secretos.guardar()
        return True

    def _olvidar(self, k):
        """Al deshacer se olvida lo recordado en esta revisión, nunca lo que ya estaba en «Mi lista»."""
        if k in self._recordadas:
            self._recordadas.discard(k)
            self.secretos.datos["mi_lista"] = [x for x in self.secretos.datos["mi_lista"] if clave(x) != k]
            self.secretos.guardar()
        return False

    def anadir_dato(self, i, texto, solo=False):
        """Oculta un texto en todos los documentos y lo recuerda, o solo en este."""
        self._doc(i)
        texto = " ".join(texto.split())
        if len(texto) < 2:
            raise ErrorTrabajo("Escribe al menos dos caracteres.")
        with self.cerrojo:
            k = clave(texto)
            if k in self.valores:
                v = self.valores[k]
                v["docs"].add(i)
                if not solo:
                    v.update(activo=True, solo=None)
                elif not v["activo"]:
                    v.update(activo=True, solo={i})
                elif v["solo"] is not None:
                    v["solo"].add(i)
            else:
                prueba = Sustituidor([(texto, "")])
                sale = lambda j: any(prueba.buscar(t) for t in self._abrir({"tipo": "trabajo", "doc": j, "lado": "original"}).unidades())
                if not sale(i):
                    raise ErrorTrabajo("Ese texto no aparece en este documento como palabra completa.")
                self.valores[k] = {"texto": texto, "categoria": "manual", "dudoso": False, "origen": "mi_lista", "activo": True, "de_serie": False,
                                   "lista": True, "solo": {i} if solo else None,
                                   "docs": {i} | {j for j, d in self.docs.items() if j != i and not d["error"] and sale(j)}, "etiqueta": self._etiqueta(texto, "manual"), "de": None}
            self._cambio()
            return not solo and self._recordar(k, texto)

    def marcar(self, i, campo, valor):
        with self.cerrojo:
            d = self._doc(i)
            if campo == "quitar_imagenes":
                d["quitar_imagenes"] = bool(valor)
                self._cambio()

    def texto_para_ia(self, i):
        """Texto del resultado en orden de lectura, con cada etiqueta en su sitio."""
        # Una vez guardada, vale la copia: la carpeta segura puede estar ya cerrada
        doc = self._abrir({"tipo": "trabajo", "doc": i, "lado": "resultado" if self._doc(i)["exportado"] else "original"})
        s = self.sustituidor(i)
        self.secretos.guardar()  # el texto sale de la app: sus etiquetas no se pueden volver a repartir
        # Primero se une todo: un dato puede estar partido en dos líneas
        with self.cerrojo:
            texto = s.aplicar(doc.para_ia() if hasattr(doc, "para_ia") else "\n".join(t for _, t in doc.textos()))
        if s.buscar(texto):
            raise ErrorTrabajo("Han quedado datos sin quitar. No se ha copiado el texto.")
        self._doc(i)["copiado"] = self.version
        return texto

    def pendientes(self):
        """Documentos revisados que se perderían al salir."""
        return self.progreso["estado"] == "listo" and any(map(self._pendiente, self.docs.values()))

    def _pendiente(self, d):
        """A un texto pegado le basta con haberse copiado tal como está ahora."""
        return not d["exportado"] and not d["error"] and not (d["fuente"]["tipo"] == "texto" and d["copiado"] == self.version)

    # ---------- exportar ----------
    def exportar(self, destino):
        destino = Path(destino)
        if not destino.is_dir():
            raise ErrorTrabajo("La carpeta de destino no existe. Elige otra.")
        if es_boveda(destino) or any(es_boveda(p) for p in destino.parents):
            raise ErrorTrabajo("El destino está dentro de una carpeta segura. Elige una carpeta normal.")
        hechos, fallos = [], []
        with self.cerrojo:
            self.secretos.guardar()  # antes de escribir, para poder recuperar siempre
            for d in self.docs.values():
                if d["exportado"] or d["error"]:
                    continue
                try:
                    sust = self.sustituidor(d["id"])
                    datos = self._resultado(d)
                    if abrir(datos, d["ext"]).restos(sust):
                        raise ErrorTrabajo("Han quedado datos sin quitar. No se ha guardado la copia.")
                    p = ruta_libre(destino.joinpath(*self._ruta_copia(d, destino, sust)))
                    if any(es_boveda(x) for x in p.parents):
                        raise ErrorTrabajo("La copia quedaría dentro de una carpeta segura. Elige otra carpeta.")
                    corta, p = p, larga(p)
                    p.parent.mkdir(parents=True, exist_ok=True)
                    _escribir(p, datos)
                    if abrir(p.read_bytes(), d["ext"]).restos(sust):
                        p.unlink()
                        raise ErrorTrabajo("La comprobación final ha fallado. Se ha borrado la copia.")
                    d["exportado"] = str(p)
                    hechos.append({"doc": d["id"], "rel": corta.relative_to(destino).as_posix(), "ruta": str(p)})
                except Exception as e:
                    fallos.append({"nombre": d["nombre"], "error": explicar(e, "No se ha podido guardar la copia.")})
            quedan = any(not d["exportado"] and not d["error"] for d in self.docs.values())
        if self.ajustes["recordar_destino"]:
            self.ajustes.guardar(ultimo_destino=str(destino))
        cerradas = []
        if not quedan:
            cerradas = self.bovedas.cerrar_tareas({d["fuente"].get("id") for d in self.docs.values()} - {None}, True)
        return {"hechos": hechos, "fallos": fallos, "quedan": quedan, "cerradas": cerradas, "destino": str(destino)}

    def _ruta_copia(self, d, destino, sust):
        """La copia nunca se llama como el original: así no se mezclan aunque estén en el mismo sitio."""
        ps = [_nombre_limpio(x, sust) for x in PurePosixPath(d["rel"]).parts]
        propia = d["fuente"]["tipo"] == "boveda" and self.bovedas._info(d["fuente"]["id"]).get("copias")
        if propia and Path(propia) == destino:
            return ps[1:]
        if len(ps) > 1:
            return ps if ps[0].endswith(SUFIJO_COPIAS) else [ps[0] + SUFIJO_COPIAS] + ps[1:]
        p = Path(ps[0])
        return [ps[0] if p.stem.endswith(SUFIJO_COPIAS) else p.stem + SUFIJO_COPIAS + p.suffix]

    def descartar(self, conservar=False):
        with self.cerrojo:
            ids = {d["fuente"].get("id") for d in self.docs.values()} | {self.seleccion and self.seleccion["boveda"]}
            guardado = any(d["exportado"] for d in self.docs.values())
            self._ronda += 1
            self.docs = OrderedDict()
            if not conservar:
                self.seleccion = None
            self.valores.clear()
            self._cache.clear()
            self.progreso = {"estado": "inactivo", "hechos": 0, "total": 0}
        return [] if conservar else self.bovedas.cerrar_tareas(ids - {None}, guardado)

    # ---------- visor ----------
    def ver(self, f):
        d = self._abrir(f)
        return d.vista() | {"avisos": d.avisos, "marcas": self._marcas_trabajo(f, d) if f["tipo"] == "trabajo" else []}

    def pagina(self, f, n):
        d = self._abrir(f)
        with self.cerrojo:  # la librería de PDF no admite uso simultáneo
            return d.imagen(int(n))

    def palabras(self, f, n):
        d = self._abrir(f)
        with self.cerrojo:
            return d.palabras(int(n)) if hasattr(d, "palabras") else []

    @staticmethod
    def _marca(d, lugar, ini, fin, clase):
        m = {"en": lugar, "ini": ini, "fin": fin, "clase": clase}
        if hasattr(d, "rects_pct"):
            m["rects"] = d.rects_pct(lugar, ini, fin)
        return m

    def _marcas_trabajo(self, f, d):
        with self.cerrojo:
            if f["lado"] == "original":
                ocultos = Sustituidor([(v["texto"], k) for k, v in self.valores.items() if self._oculto(v, f["doc"])], self._intactos(f["doc"])).buscar
            else:
                ocultos = lambda t: [(m.start(), m.end(), None) for m in self._re_etiquetas().finditer(t)]
            sugeridos = Sustituidor([(v["texto"], k) for k, v in self.valores.items() if not self._oculto(v, f["doc"])])
            sal = []
            for i, t in d.textos():
                hechos = ocultos(t)
                libres = [x for x in sugeridos.buscar(t) if all(x[1] <= a or x[0] >= b for a, b, _ in hechos)]
                sal += [self._marca(d, i, a, b, c) | {"clave": k} for a, b, k, c in
                        sorted([(*x, "dato") for x in hechos] + [(*x, "sugerido") for x in libres])]
            return sal

    def _re_etiquetas(self, cats=None):
        bases = {c["etiqueta"] for c in self.region.categorias.values() if cats is None or c["id"] in cats}
        if cats is None:
            bases.add("OCULTO")
        return re.compile(r"\[(?:" + "|".join(sorted(map(re.escape, bases), key=len, reverse=True)) + r")_\d+\]")

    def buscar(self, f, terminos=(), categorias=()):
        """Busca palabras (sin mayúsculas ni tildes) y tipos de dato a la vez."""
        d = self._abrir(f)
        exp = [re.compile(r"\s+".join(map(re.escape, plegar(t).split()))) for t in terminos if t.strip()]
        valores = []
        if categorias:
            det = self.detector()
            if not hasattr(d, "_hallazgos"):
                d._hallazgos = {(h.texto, h.categoria) for u in d.unidades() for h in det.detectar(u)}
            valores = [re.compile(patron_valor(t)) for t, c in d._hallazgos if c in categorias]
            if f["tipo"] == "trabajo" and f["lado"] == "original":
                valores += [re.compile(patron_valor(v["texto"])) for v in self.valores.values() if v["categoria"] in categorias]
        etiquetas = self._re_etiquetas(set(categorias)) if categorias else None
        sal = []
        with self.cerrojo:
            for lugar, t in d.textos():
                p, tramos = plegar(t), []
                for e in exp + valores:
                    tramos += [(m.start(), m.end()) for m in e.finditer(p) if m.end() > m.start()]
                if etiquetas:
                    tramos += [m.span() for m in etiquetas.finditer(t)]
                fin = -1
                for a, b in sorted(set(tramos), key=lambda x: (x[0], -x[1])):
                    if a >= fin:
                        sal.append(self._marca(d, lugar, a, b, "busca"))
                        fin = b
        return sal


def _separar(nombre):
    """Nombre de archivo como texto: «Nomina_Maria.pdf» → «Nomina Maria pdf», misma longitud."""
    return re.sub(r"[_\-.]", " ", nombre.replace("/", "\n"))


def _nombre_limpio(nombre, sust):
    """Quita datos sensibles también del nombre del archivo o carpeta."""
    salida, pos = [], 0
    base, ext = (nombre[:-len(Path(nombre).suffix)], Path(nombre).suffix) if Path(nombre).suffix else (nombre, "")
    for a, b, e in sust.buscar(_separar(base)):
        salida += [base[pos:a], etiqueta_segura(e)]
        pos = b
    return "".join(salida) + base[pos:] + ext
