"""Gestión de varias carpetas seguras: abrir, cerrar, convertir y cierre automático."""
import hashlib
import os
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path

from .boveda import CONFIG, Boveda, ErrorBoveda, es_boveda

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
                     "existe": es_boveda(b["ruta"]), "nube": en_la_nube(b["ruta"])} for b in self.ajustes["bovedas"]]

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

    def quitar(self, i):
        self.cerrar(i)
        self.ajustes.guardar(bovedas=[b for b in self.ajustes["bovedas"] if b["id"] != i])

    # ---------- abrir y cerrar ----------
    def _guardar_abierta(self, i, b, tarea=False):
        with self.cerrojo:
            self.abiertas[i] = {"boveda": b, "uso": time.monotonic(), "tarea": tarea}

    def crear(self, donde, nombre, clave):
        nombre = nombre.strip()
        if not nombre or any(c in '<>:"/\\|?*' for c in nombre) or nombre.strip(".") == "":
            raise ErrorBoveda("Escribe un nombre sin los símbolos < > : \" / \\ | ? *")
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
        b, n = self.boveda(i), 0
        for r in map(Path, rutas):
            lista = [(p, f"{r.name}/{p.relative_to(r).as_posix()}") for p in _archivos(r)] if r.is_dir() else [(r, r.name)]
            for p, rel in lista:
                datos = p.read_bytes()
                rel = _libre(b, f"{destino}/{rel}".strip("/"))
                b.escribir(rel, datos)
                if _huella(b.leer(rel)) != _huella(datos):
                    raise ErrorBoveda(f"No se ha podido comprobar la copia de {p.name}.")
                n += 1
        return n

    def extraer(self, i, rutas, destino):
        b, n = self.boveda(i), 0
        for r in rutas:
            base = r.rsplit("/", 1)[0] + "/" if "/" in r else ""
            es_carpeta = any(t == "carpeta" and f"{base}{x}" == r for x, t, _ in b.listar(base.strip("/")))
            for a in (list(b.recorrer(r)) if es_carpeta else [r]):
                p = ruta_libre(Path(destino) / a[len(base):])
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b.leer(a))
                n += 1
        return n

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
                c["estado"], c["error"] = "error", str(e) or "No se ha podido leer algún archivo."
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
        if set(actuales) != set(c["huellas"]):
            raise ErrorBoveda("La carpeta original ha cambiado desde la copia. No se ha borrado nada.")
        for rel, p in actuales.items():
            if not _huella(p.read_bytes()) == c["huellas"][rel] == _huella(b.leer(rel)):
                raise ErrorBoveda(f"{p.name} ha cambiado desde la copia. No se ha borrado nada.")
        shutil.rmtree(origen)
        c["estado"] = "original borrado"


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
