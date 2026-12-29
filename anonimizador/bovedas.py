"""Gestión de varias carpetas seguras: abrir, cerrar, convertir y cierre automático."""
import hashlib
import os
import stat
import re
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

from .boveda import CONFIG, Boveda, ErrorBoveda, es_boveda
from .errores import explicar

SUFIJO_COPIAS = " - preservatIAzado"
NUBES = ("onedrive", "dropbox", "google drive", "googledrive", "icloud", "mobile documents", "cloudstorage")


def en_la_nube(ruta):
    return any(n in str(ruta).lower() for n in NUBES)


def _huella(datos):
    return hashlib.sha256(datos).digest()


class GestorBovedas:
    def __init__(self, ajustes, al_cerrar=lambda i: None):
        self.ajustes, self.al_cerrar = ajustes, al_cerrar
        self.abiertas, self.cerrojo = {}, threading.RLock()  # id -> {boveda, uso, tarea}
        self.conversiones, self._fallos = {}, {}
        self._fin = threading.Event()

    # ---------- lista ----------
    def lista(self):
        with self.cerrojo:
            return [{"id": b["id"], "nombre": b["nombre"], "ruta": b["ruta"], "abierta": b["id"] in self.abiertas,
                     "existe": es_boveda(b["ruta"]), "nube": en_la_nube(b["ruta"]),
                     "copias": b.get("copias", ""), "copias_existe": Path(b["copias"]).is_dir() if b.get("copias") else False} for b in self.ajustes["bovedas"]]

    def _info(self, i):
        for b in self.ajustes["bovedas"]:
            if b["id"] == i:
                return b
        raise ErrorBoveda("Esa carpeta segura ya no está en la lista.")

    def _registrar(self, ruta, nombre=None):
        ruta = str(Path(ruta).resolve())
        for b in self.ajustes["bovedas"]:
            if b["ruta"] == ruta:
                return b["id"]
        i = uuid.uuid4().hex[:12]
        self.ajustes.guardar(bovedas=self.ajustes["bovedas"] + [{"id": i, "nombre": nombre or Path(ruta).name, "ruta": ruta}])
        return i

    def anadir(self, ruta):
        if not es_boveda(ruta):
            raise ErrorBoveda("Esa carpeta no es una carpeta segura.")
        return self._registrar(ruta)

    def poner_copias(self, i, carpeta):
        """Carpeta normal donde se guardan las copias anónimas de esta carpeta segura. Vacío = preguntar."""
        self._info(i)
        if carpeta and (es_boveda(carpeta) or any(es_boveda(p) for p in Path(carpeta).parents)):
            raise ErrorBoveda("Esa carpeta es segura o está dentro de una. Elige una carpeta normal: la IA no puede leer las cifradas.")
        self.ajustes.guardar(bovedas=[b | {"copias": carpeta} if b["id"] == i else b for b in self.ajustes["bovedas"]])

    def en_copias(self, ruta):
        p = Path(ruta).resolve()
        bases = [Path(b["copias"]).resolve() for b in self.ajustes["bovedas"] if b.get("copias")]
        return any(p == c or c in p.parents for c in bases)

    def comprobar_copias(self, destino, rutas=None):
        """La carpeta de copias es la que ve la IA: ahí no entra un original."""
        if self.en_copias(destino) and not (rutas and all(self.en_copias(r) for r in rutas)):
            raise ErrorBoveda("Esta carpeta es la de las copias anónimas, la que puede ver la IA. Aquí no se pegan originales. Usa «Anonimizar».")

    def propuesta_copias(self, i):
        b = self._info(i)
        return {"donde": str(Path(b["ruta"]).parent), "nombre": b["nombre"] + SUFIJO_COPIAS}

    def crear_copias(self, i, donde, nombre):
        """Crea la carpeta normal de copias. Si el nombre está ocupado no la mezcla con otra: avisa."""
        self._info(i)
        p = Path(donde) / _nombre_valido(nombre)
        if es_boveda(donde) or any(es_boveda(x) for x in p.parents):
            raise ErrorBoveda("Ese sitio es una carpeta segura o está dentro de una. Elige otro: la IA no puede leer las cifradas.")
        if p.exists():
            raise ErrorBoveda(f"Ya hay algo con el nombre «{p.name}» en ese sitio. Escribe otro nombre o elige la carpeta que ya existe.")
        p.mkdir()
        self.poner_copias(i, str(p))
        return str(p)

    def quitar(self, i):
        self.cerrar(i)
        self.ajustes.guardar(bovedas=[b for b in self.ajustes["bovedas"] if b["id"] != i])

    # ---------- abrir y cerrar ----------
    def _guardar_abierta(self, i, b, tarea=False):
        with self.cerrojo:
            self.abiertas[i] = {"boveda": b, "uso": time.monotonic(), "tarea": tarea}

    def crear(self, donde, nombre, clave):
        nombre = _nombre_valido(nombre)
        if es_boveda(donde):
            raise ErrorBoveda("No se puede crear una carpeta segura dentro de otra.")
        b, rec = Boveda.crear(Path(donde) / nombre, clave)
        i = self._registrar(b.ruta, nombre)
        self._guardar_abierta(i, b)
        return i, rec

    def abrir(self, i, clave, tarea=False):
        espera = self._fallos.get(i, (0, 0))
        if time.monotonic() < espera[1]:
            raise ErrorBoveda("Demasiados intentos. Espera unos segundos.")
        try:
            b = Boveda.abrir(self._info(i)["ruta"], clave)
        except ErrorBoveda:
            n = espera[0] + 1
            self._fallos[i] = (n, time.monotonic() + (min(60, 2 ** (n - 3)) if n >= 4 else 0))
            raise
        self._fallos.pop(i, None)
        self._guardar_abierta(i, b, tarea)

    def recuperar(self, i, recuperacion, nueva):
        self._guardar_abierta(i, Boveda.restablecer(self._info(i)["ruta"], recuperacion, nueva))

    def boveda(self, i):
        with self.cerrojo:
            if i not in self.abiertas:
                raise ErrorBoveda("La carpeta segura está cerrada. Ábrela para continuar.")
            self.abiertas[i]["uso"] = time.monotonic()
            return self.abiertas[i]["boveda"]

    def usar(self):
        with self.cerrojo:
            for a in self.abiertas.values():
                a["uso"] = time.monotonic()

    def cerrar(self, i):
        with self.cerrojo:
            if self.abiertas.pop(i, None) is None:
                return
        self.al_cerrar(i)

    def cerrar_todas(self):
        for i in list(self.abiertas):
            self.cerrar(i)

    def cerrar_tareas(self, ids, guardado=False):
        """Al terminar un trabajo se cierran sus carpetas. Si no se guardó nada, solo las que la app abrió para él."""
        cerradas = []
        if self.ajustes["cerrar_al_terminar"]:
            for i in ids:
                if i in self.abiertas and (guardado or self.abiertas[i]["tarea"]):
                    self.cerrar(i)
                    cerradas.append(self._info(i)["nombre"])
        return cerradas

    # ---------- cierre automático ----------
    def vigilar(self):
        def bucle():
            previo = time.time()
            while not self._fin.wait(3):
                ahora = time.time()
                dormido, previo = ahora - previo > 60, ahora
                self.revisar(dormido or pantalla_bloqueada())
        threading.Thread(target=bucle, daemon=True).start()

    def revisar(self, bloqueado=False):
        minutos = self.ajustes["cierre_minutos"]
        if not minutos or any(c["estado"] == "en curso" for c in self.conversiones.values()):
            return
        for i, a in list(self.abiertas.items()):
            if time.monotonic() - a["uso"] > minutos * 60 or bloqueado and self.ajustes["cerrar_al_bloquear"]:
                self.cerrar(i)

    def parar(self):
        self._fin.set()
        self.cerrar_todas()

    # ---------- importar y extraer ----------
    def importar(self, i, rutas, destino=""):
        b, n, fallos = self.boveda(i), 0, []
        if any(es_boveda(r) or any(es_boveda(p) for p in Path(r).parents) for r in rutas):
            raise ErrorBoveda("Eso es una carpeta segura o está dentro de una: ya está cifrado. Ábrela en la app y saca una copia.")
        for r in map(Path, rutas):
            if r.is_dir():  # también las carpetas vacías
                for d, subs, _ in os.walk(r):
                    subs[:] = [s for s in subs if not (Path(d) / s).is_symlink() and not es_boveda(Path(d) / s)]
                    b.crear_carpeta(f"{destino}/{r.name}/{Path(d).relative_to(r).as_posix()}".removesuffix("/."))
            lista = [(p, f"{r.name}/{p.relative_to(r).as_posix()}") for p in _archivos(r) if not any(es_boveda(x) for x in p.parents)] if r.is_dir() else [(r, r.name)]
            for p, rel in lista:
                try:
                    datos = larga(p).read_bytes()
                except OSError:
                    fallos.append(p.name)
                    continue
                rel = _libre(b, f"{destino}/{rel}".strip("/"))
                b.escribir(rel, datos)
                if _huella(b.leer(rel)) != _huella(datos):
                    raise ErrorBoveda(f"No se ha podido comprobar la copia de {p.name}.")
                n += 1
        if fallos:
            raise ErrorBoveda(f"Añadidos: {n}. No se han podido leer {len(fallos)}: {_algunos(fallos)}. Ciérralos en otros programas y añádelos otra vez.")
        return n

    def extraer(self, i, rutas, destino):
        b, n = self.boveda(i), 0
        if es_boveda(destino) or any(es_boveda(p) for p in Path(destino).parents):
            raise ErrorBoveda("Ese sitio está dentro de una carpeta segura. Elige una carpeta normal para la copia sin cifrar.")
        self.comprobar_copias(destino)
        for r in rutas:
            base = r.rsplit("/", 1)[0] + "/" if "/" in r else ""
            es_carpeta = any(t == "carpeta" and f"{base}{x}" == r for x, t, _ in b.listar(base.strip("/")))
            for a in (list(b.recorrer(r)) if es_carpeta else [r]):
                p = ruta_libre(larga(Path(destino).joinpath(*map(_nombre_de_disco, a[len(base):].split("/")))))
                if any(es_boveda(x) for x in p.parents):
                    raise ErrorBoveda("Ese sitio está dentro de una carpeta segura. Elige una carpeta normal para la copia sin cifrar.")
                datos = b.leer(a)
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(datos)
                if p.read_bytes() != datos:
                    raise ErrorBoveda(f"No se ha podido comprobar la copia de {a.rsplit('/', 1)[-1]}.")
                n += 1
        return n

    # ---------- explorador ----------
    def carpetas(self, i):
        """Rutas de todas las carpetas, con subcarpetas."""
        b = self.boveda(i)

        def bajar(ruta):
            for nombre, tipo, _ in b.listar(ruta):
                if tipo == "carpeta":
                    r = f"{ruta}/{nombre}".strip("/")
                    yield r
                    yield from bajar(r)
        return list(bajar(""))

    def crear_carpeta(self, i, ruta, nombre):
        b, nombre = self.boveda(i), _nombre_valido(nombre)
        destino = f"{ruta}/{nombre}".strip("/")
        if b.existe(destino):
            raise ErrorBoveda(f"Ya existe «{nombre}» en esta carpeta.")
        b.crear_carpeta(destino)
        return nombre

    def renombrar(self, i, ruta, nombre):
        nombre = _nombre_valido(nombre)
        padre, _, actual = ruta.rpartition("/")
        if nombre != actual:
            self._trasladar(self.boveda(i), ruta, self.boveda(i), f"{padre}/{nombre}".strip("/"))
        return nombre

    def mover(self, i, rutas, destino, j=None):
        """j: otra carpeta segura de destino. Sin ella, dentro de la misma."""
        a, b = self.boveda(i), self.boveda(j or i)
        pares = [(r, f"{destino}/{r.rsplit('/', 1)[-1]}".strip("/")) for r in rutas]
        for r, d in pares:  # se comprueba todo antes de mover nada
            self._comprobar_traslado(a, r, b, d)
        for r, d in pares:
            self._trasladar(a, r, b, d)
        return len(pares)

    @staticmethod
    def _comprobar_traslado(a, origen, b, destino):
        if not origen or not a.existe(origen):
            raise ErrorBoveda("No encuentro ese elemento. Vuelve a abrir la carpeta.")
        if a is b and f"{destino}/".startswith(f"{origen}/"):
            raise ErrorBoveda("Una carpeta no se puede mover dentro de sí misma.")
        if b.existe(destino):
            raise ErrorBoveda(f"Ya existe «{destino.rsplit('/', 1)[-1]}» en esa carpeta. No se ha movido nada.")

    def _trasladar(self, a, origen, b, destino):
        """Copia, comprueba y solo entonces borra. Si algo falla, el original sigue en su sitio."""
        self._comprobar_traslado(a, origen, b, destino)
        padre, _, nombre = origen.rpartition("/")
        es_carpeta = any(n == nombre and t == "carpeta" for n, t, _ in a.listar(padre))
        try:
            if es_carpeta:
                self._copiar_carpeta(a, origen, b, destino)
            else:
                _copiar(a, origen, b, destino)
        except Exception:
            if b.existe(destino):
                b.borrar(destino)
            raise
        a.borrar(origen)

    def _copiar_carpeta(self, a, origen, b, destino):
        hijos = a.listar(origen)
        if len({n for n, _, _ in hijos}) != sum(p.name != "dirid.c9r" for p in a._dir(a._id_de(origen)).iterdir()):
            raise ErrorBoveda("Dentro hay copias repetidas por la nube, o archivos sin sincronizar. No se ha movido nada.")
        b.crear_carpeta(destino)
        for nombre, tipo, _ in hijos:
            (self._copiar_carpeta if tipo == "carpeta" else _copiar)(a, f"{origen}/{nombre}", b, f"{destino}/{nombre}")

    # ---------- convertir una carpeta normal ----------
    def convertir(self, origen, clave):
        origen = Path(origen).resolve()
        if not origen.is_dir() or es_boveda(origen) or any(es_boveda(p) for p in origen.parents):
            raise ErrorBoveda("Elige una carpeta normal que no sea ya segura.")
        if origen == Path.home() or origen.parent == origen:
            raise ErrorBoveda("Esa carpeta es demasiado general. Elige una más concreta.")
        if any((p / CONFIG).exists() for p in origen.rglob("*") if p.is_dir()):
            raise ErrorBoveda("Dentro ya hay una carpeta segura. Muévela fuera antes de convertir.")
        nombre, k = origen.name + " (segura)", 2
        while (origen.parent / nombre).exists():
            nombre, k = f"{origen.name} (segura {k})", k + 1
        i, rec = self.crear(origen.parent, nombre, clave)
        self.conversiones[i] = c = {"estado": "en curso", "hechos": 0, "total": 0, "origen": str(origen), "error": "", "huellas": {}, "omitidos": 0}

        def trabajo():
            try:
                b = self.boveda(i)
                archivos = list(_archivos(origen))
                c["total"] = len(archivos)
                c["omitidos"] = sum(1 for p in origen.rglob("*") if p.is_symlink())
                for d, subs, _ in os.walk(origen):
                    for s in subs:
                        if not (Path(d) / s).is_symlink():
                            b.crear_carpeta((Path(d) / s).relative_to(origen).as_posix())
                for p in archivos:
                    rel, datos = p.relative_to(origen).as_posix(), p.read_bytes()
                    b.escribir(rel, datos)
                    h = _huella(datos)
                    if _huella(b.leer(rel)) != h:
                        raise ErrorBoveda(f"La copia de {p.name} no coincide con el original.")
                    c["huellas"][rel] = h
                    c["hechos"] += 1
                c["estado"] = "lista"
            except Exception as e:
                c["estado"], c["error"] = "error", explicar(e, "No se ha podido leer algún archivo.")
        threading.Thread(target=trabajo, daemon=True).start()
        return i, rec

    def estado_conversion(self, i):
        c = self.conversiones[i]
        return {k: c[k] for k in ("estado", "hechos", "total", "origen", "error", "omitidos")} | {"nube": en_la_nube(c["origen"])}

    def borrar_original(self, i):
        """Solo borra si cada archivo sigue igual que su copia cifrada."""
        c = self.conversiones.get(i)
        if not c or c["estado"] != "lista":
            raise ErrorBoveda("La conversión no ha terminado bien. No se borra nada.")
        if c["omitidos"]:
            raise ErrorBoveda("Hay accesos directos que no se han copiado. Revisa la carpeta y bórrala tú.")
        b, origen = self.boveda(i), Path(c["origen"])
        actuales = {p.relative_to(origen).as_posix(): p for p in _archivos(origen)}
        if set(actuales) != set(c["huellas"]) and not (c.get("a_medias") and set(actuales) <= set(c["huellas"])):
            raise ErrorBoveda("La carpeta original ha cambiado desde la copia. No se ha borrado nada.")
        for rel, p in actuales.items():
            if not _huella(p.read_bytes()) == c["huellas"][rel] == _huella(b.leer(rel)):
                raise ErrorBoveda(f"{p.name} ha cambiado desde la copia. No se ha borrado nada.")
        quedan = []
        for p in actuales.values():
            try:
                larga(p).chmod(stat.S_IWRITE | stat.S_IREAD)  # los de solo lectura no se dejan borrar
                larga(p).unlink()
            except OSError:
                quedan.append(p.name)
        if quedan:
            c["a_medias"] = True
            raise ErrorBoveda(f"Se han borrado todos menos {len(quedan)}: {_algunos(quedan)}. Ciérralos en otros programas y pulsa otra vez. La copia cifrada está completa.")
        shutil.rmtree(origen)
        c["estado"] = "original borrado"


def _nombre_valido(nombre):
    nombre = nombre.strip()
    if not nombre.strip(".") or any(c in '<>:"/\\|?*' or ord(c) < 32 for c in nombre):
        raise ErrorBoveda("Escribe un nombre sin los símbolos < > : \" / \\ | ? *")
    if nombre.endswith("."):
        raise ErrorBoveda("El nombre no puede acabar en punto.")
    return nombre


def _copiar(a, origen, b, destino):
    datos = a.leer(origen)
    b.escribir(destino, datos)
    if _huella(b.leer(destino)) != _huella(datos):
        raise ErrorBoveda("No se ha podido comprobar la copia. El original sigue en su sitio.")


def _archivos(carpeta):
    for d, subs, nombres in os.walk(carpeta):
        subs[:] = sorted(s for s in subs if not (Path(d) / s).is_symlink())
        for n in sorted(nombres):
            p = Path(d) / n
            if not p.is_symlink():
                yield p


def _libre(b, ruta):
    base, punto, ext = ruta.rpartition(".") if "." in ruta.rsplit("/", 1)[-1] else (ruta, "", "")
    k, r = 2, ruta
    while b.existe(r):
        r, k = f"{base} ({k}){punto}{ext}", k + 1
    return r


def larga(p):
    """Windows no guarda rutas de más de 260 letras sin este prefijo."""
    p = Path(p)
    if sys.platform != "win32" or len(str(p)) < 240 or str(p).startswith("\\\\"):
        return p
    return Path("\\\\?\\" + os.path.abspath(p))


def _nombre_de_disco(nombre):
    """Un nombre creado en Mac puede llevar símbolos que Windows no admite."""
    if sys.platform != "win32":
        return nombre
    return re.sub(r'[<>:"|?*\\\x00-\x1f]|[. ]+$', "_", nombre)


def _algunos(nombres):
    return ", ".join(nombres[:5]) + ("…" if len(nombres) > 5 else "")


def ruta_libre(p: Path):
    k, r = 2, p
    while r.exists():
        r, k = p.with_name(f"{p.stem} ({k}){p.suffix}"), k + 1
    return r


def pantalla_bloqueada():
    try:
        if sys.platform == "win32":
            import ctypes
            u = ctypes.windll.user32
            u.OpenInputDesktop.restype = ctypes.c_void_p
            u.SwitchDesktop.argtypes = u.CloseDesktop.argtypes = [ctypes.c_void_p]
            h = u.OpenInputDesktop(0, False, 0x0100)
            if not h:
                return False  # sin permiso (p. ej., aviso de administrador): no es un bloqueo seguro
            libre = u.SwitchDesktop(h)
            u.CloseDesktop(h)
            return not libre
        if sys.platform == "darwin":
            import Quartz
            d = Quartz.CGSessionCopyCurrentDictionary()
            return bool(d and d.get("CGSSessionScreenIsLocked"))
    except Exception:
        pass
    return False


def buscar_cryptomator():
    if sys.platform == "win32":
        r = [Path(os.environ.get(v, "C:/")) / "Cryptomator" / "Cryptomator.exe" for v in ("ProgramFiles", "ProgramW6432", "LOCALAPPDATA")]
    elif sys.platform == "darwin":
        r = [Path("/Applications/Cryptomator.app"), Path.home() / "Applications" / "Cryptomator.app"]
    else:
        r = []
    return next((p for p in r if p.exists()), None)
