"""Moverse por las carpetas normales del equipo, y copiar y mover entre ellas y las seguras.

En las carpetas normales nada se borra para siempre: lo que se quita va a la papelera, y al mover,
solo después de comprobar la copia."""
import errno
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

from . import papelera
from .almacen import carpeta_datos
from .boveda import ErrorBoveda, es_boveda
from .bovedas import _libre, _nombre_valido, larga, ruta_libre
from .formatos import EXTENSIONES

MAX_ELEMENTOS = 5000
OCULTO = getattr(stat, "FILE_ATTRIBUTE_HIDDEN", 2) | getattr(stat, "FILE_ATTRIBUTE_SYSTEM", 4)
# Identificadores de Windows: el escritorio o los documentos pueden estar en OneDrive o en otro disco
WINDOWS = {"escritorio": "B4BFCC3A-DB2C-424C-B029-7FE99A87C641", "documentos": "FDD39AD0-238F-46AF-ADB4-6C85480369C7", "descargas": "374DE290-123F-4565-9164-39C4925E467B"}
CARPETAS = [("escritorio", "Escritorio", "Desktop"), ("documentos", "Documentos", "Documents"), ("descargas", "Descargas", "Downloads")]


def _conocida(clave, ingles):
    if sys.platform == "win32":
        import ctypes
        import uuid
        g, p = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(WINDOWS[clave]).bytes_le), ctypes.c_wchar_p()
        r = ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p))
        valor = p.value
        ctypes.windll.ole32.CoTaskMemFree(p)
        if r == 0 and valor:
            return Path(valor)
    return Path.home() / ingles


def _discos():
    if sys.platform == "win32":
        return [(f"Disco {d[0]}:", d) for d in os.listdrives()]
    if sys.platform == "darwin":
        return [(p.name, str(p)) for p in sorted(Path("/Volumes").iterdir()) if p.is_dir()]
    return [("Equipo", "/")]


def accesos():
    r = [{"icono": k, "nombre": n, "ruta": str(p)} for k, n, i in CARPETAS if (p := _conocida(k, i)).is_dir()]
    nube = os.environ.get("OneDrive")
    if nube and Path(nube).is_dir():
        r.append({"icono": "nube", "nombre": "OneDrive", "ruta": nube})
    return r + [{"icono": "disco", "nombre": n, "ruta": d} for n, d in _discos()]


def _dentro_de_segura(p):
    return es_boveda(p) or any(es_boveda(x) for x in p.parents)


def _normal(ruta):
    p = Path(ruta)
    if not p.is_absolute() or not p.is_dir():
        raise ErrorBoveda("No encuentro esa carpeta. Puede que se haya movido o borrado.")
    if _dentro_de_segura(p):
        raise ErrorBoveda("Eso es una carpeta segura cifrada. Ábrela desde la lista de carpetas seguras.")
    return p


def listar(ruta, gestor):
    p = _normal(ruta)
    seguras = {os.path.normcase(b["ruta"]): b["id"] for b in gestor.ajustes["bovedas"]}
    xs, cortada = [], False
    try:
        with os.scandir(p) as it:
            for e in it:
                try:
                    s = e.stat()
                    if e.name.startswith((".", "~$")) or getattr(e.stat(follow_symlinks=False), "st_file_attributes", 0) & OCULTO:
                        continue
                    carpeta = e.is_dir()
                    x = {"nombre": e.name, "ruta": e.path, "tipo": "carpeta" if carpeta else "archivo", "tam": 0 if carpeta else s.st_size,
                         "fecha": int(s.st_mtime), "visible": not carpeta and Path(e.name).suffix.lower() in EXTENSIONES}
                    if carpeta and es_boveda(e.path):
                        x |= {"tipo": "segura", "id": seguras.get(os.path.normcase(str(Path(e.path).resolve())))}
                except OSError:
                    continue  # enlace roto o sin permiso
                if len(xs) >= MAX_ELEMENTOS:
                    cortada = True
                    break
                xs.append(x)
    except PermissionError:
        raise ErrorBoveda("El sistema no deja abrir esa carpeta.") from None
    partes = [{"nombre": x.name or str(x).rstrip("\\") or "Equipo", "ruta": str(x)} for x in [*reversed(p.parents), p]]
    return {"xs": xs, "partes": partes, "cortada": cortada, "general": p.parent == p or p == Path.home(), "copias": gestor.en_copias(p)}


def crear_carpeta(ruta, nombre):
    p = _normal(ruta) / _nombre_valido(nombre)
    if p.exists():
        raise ErrorBoveda(f"Ya existe «{p.name}» en esta carpeta.")
    p.mkdir()
    return p.name


def pegar(origen, destino, gestor):
    """Copia, nunca mueve. Lo que entra en una carpeta segura se cifra; lo que sale queda sin cifrar."""
    de, a, rutas = origen["tipo"], destino["tipo"], origen["rutas"]
    if a == "disco":
        p = _normal(destino["ruta"])
        gestor.comprobar_copias(p, rutas if de == "disco" else None)
        return gestor.extraer(origen["id"], rutas, str(p)) if de == "boveda" else sum(_copiar_disco(Path(r), p) for r in rutas)
    if de == "disco":
        return gestor.importar(destino["id"], rutas, destino["ruta"])
    return _entre_seguras(gestor.boveda(origen["id"]), rutas, gestor.boveda(destino["id"]), destino["ruta"])


def _copiar_disco(origen, carpeta):
    if not origen.exists():
        raise ErrorBoveda(f"No encuentro «{origen.name}». Puede que se haya movido o borrado.")
    real, sitio = origen.resolve(), carpeta.resolve()
    if origen.is_dir() and (sitio == real or real in sitio.parents):
        raise ErrorBoveda("Una carpeta no se puede copiar dentro de sí misma.")
    destino = ruta_libre(carpeta / origen.name)
    if origen.is_file():
        _copiar_archivo(origen, destino)
        return 1
    n = 0
    for d, subs, nombres in os.walk(origen):
        subs[:] = [s for s in subs if not (Path(d) / s).is_symlink()]
        aqui = destino / Path(d).relative_to(origen)
        larga(aqui).mkdir()
        for x in nombres:
            if not (Path(d) / x).is_symlink():
                _copiar_archivo(Path(d) / x, aqui / x)
                n += 1
    return n


def _copiar_archivo(origen, destino):
    origen, destino = larga(origen), larga(destino)
    with open(origen, "rb") as f, open(destino, "xb") as g:  # «x»: si ya existe, falla en vez de pisarlo
        try:
            shutil.copyfileobj(f, g, 1 << 20)
        except BaseException:
            g.close()
            destino.unlink()
            raise
    if not _iguales(origen, destino):
        destino.unlink()
        raise ErrorBoveda(f"No se ha podido comprobar la copia de {origen.name}.")
    shutil.copystat(origen, destino)


def _iguales(a, b):
    with open(a, "rb") as f, open(b, "rb") as g:
        while True:
            x, y = f.read(1 << 20), g.read(1 << 20)
            if x != y:
                return False
            if not x:
                return True


def _entre_seguras(a, rutas, b, destino):
    if a is b and any(f"{destino}/".startswith(f"{r}/") for r in rutas):
        raise ErrorBoveda("Una carpeta no se puede copiar dentro de sí misma.")
    n = 0

    def copiar(r, d):
        padre, _, nombre = r.rpartition("/")
        tipo = next((t for x, t, _ in a.listar(padre) if x == nombre), None)
        if tipo is None:
            raise ErrorBoveda("No encuentro ese elemento. Vuelve a abrir la carpeta.")
        if tipo == "carpeta":
            b.crear_carpeta(d)
            return sum([copiar(f"{r}/{x}", f"{d}/{x}") for x, _, _ in a.listar(r)])
        datos = a.leer(r)
        b.escribir(d, datos)
        if b.leer(d) != datos:
            raise ErrorBoveda(f"No se ha podido comprobar la copia de {nombre}.")
        return 1
    for r in rutas:
        n += copiar(r, _libre(b, f"{destino}/{r.rsplit('/', 1)[-1]}".strip("/")))
    return n


# ---------- mover y borrar ----------
def _del_sistema():
    if sys.platform == "win32":
        r = [os.environ.get(x) for x in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
    else:
        r = ["/System", "/Library", "/Applications", "/usr", "/bin", "/sbin", "/etc", "/private/etc", "/opt"]
    if getattr(sys, "frozen", False):
        r.append(Path(sys.executable).parent)
    return [Path(x).resolve() for x in [*r, carpeta_datos()] if x]


def _enlace(p):
    return p.is_symlink() or p.is_junction()


def _quitable(ruta, gestor):
    """Comprueba que un elemento se puede quitar de su sitio sin romper el sistema, una carpeta segura o sus copias."""
    p = Path(ruta)
    if not p.is_absolute() or not p.exists():
        raise ErrorBoveda(f"No encuentro «{p.name}». Puede que se haya movido o borrado.")
    if _enlace(p):
        raise ErrorBoveda(f"«{p.name}» es un enlace a otro sitio. Cámbialo desde tu sistema.")
    real = p.resolve()
    if _dentro_de_segura(real):
        raise ErrorBoveda("Una carpeta segura no se puede mover ni borrar desde aquí. Hazlo desde tu sistema.")
    # ni estas carpetas ni ninguna que las contenga
    fijas = [Path.home(), *(_conocida(k, i) for k, _, i in CARPETAS), os.environ.get("OneDrive")]
    if real.parent == real or any(real == s or s in real.parents for s in _del_sistema()) or any(
            f == real or real in f.parents for f in [Path(x).resolve() for x in fijas if x] + _del_sistema()):
        raise ErrorBoveda(f"«{p.name or p}» es una carpeta importante del equipo. No se puede mover ni borrar.")
    for b in gestor.ajustes["bovedas"]:
        for x, que in ((b["ruta"], "una carpeta segura"), (b.get("copias"), "la carpeta de copias de una carpeta segura")):
            if x and ((x := Path(x).resolve()) == real or real in x.parents):
                raise ErrorBoveda(f"«{p.name}» es o contiene {que} de tu lista. No se puede mover ni borrar desde aquí.")
    return p


def _contenido(p, enlaces=True):
    """Tamaño y fecha de cada archivo de dentro. Falla si algo no se puede leer o es una carpeta segura."""
    if p.is_file():
        s = larga(p).stat()
        return {"": (s.st_size, s.st_mtime_ns)}
    r, faltan = {}, [p]
    while faltan:
        d = faltan.pop()
        if es_boveda(d):
            raise ErrorBoveda(f"Dentro de «{p.name}» hay una carpeta segura. No se puede mover ni borrar desde aquí.")
        with os.scandir(larga(d)) as it:
            for e in it:
                x = d / e.name
                if e.is_symlink() or e.is_junction():
                    if not enlaces:
                        raise ErrorBoveda(f"Dentro de «{p.name}» hay enlaces a otros sitios, que no se pueden copiar. Muévela desde tu sistema.")
                elif e.is_dir():
                    faltan.append(x)
                    r[f"{x.relative_to(p)}{os.sep}"] = None
                else:
                    s = e.stat()
                    r[str(x.relative_to(p))] = (s.st_size, s.st_mtime_ns)
    return r


def _archivos_de(c):
    return sum(x is not None for x in c.values())


def borrar(rutas, gestor):
    """A la papelera del sistema. Si no se puede, no se borra."""
    ps = [_quitable(r, gestor) for r in rutas]
    for p in ps:
        _contenido(p)
    for p in ps:
        papelera.enviar(p)
    return len(ps)


def mover(origen, destino, gestor):
    """Todo se comprueba antes de empezar. El original no se quita hasta que su copia está comprobada."""
    de, a, rutas = origen["tipo"], destino["tipo"], origen["rutas"]
    if de == "boveda":
        if a == "disco":
            raise ErrorBoveda("De una carpeta segura a una normal solo se puede copiar. Así no pierdes el original cifrado. Usa «Copiar».")
        return gestor.mover(origen["id"], rutas, destino["ruta"], destino["id"])
    ps = [_quitable(r, gestor) for r in rutas]
    if a == "boveda":
        b = gestor.boveda(destino["id"])
        ocupado = lambda n: b.existe(f"{destino['ruta']}/{n}".strip("/"))
    else:
        sitio = _normal(destino["ruta"])
        gestor.comprobar_copias(sitio, rutas)
        ocupado = lambda n: (sitio / n).exists()
        if any(p.resolve() == sitio.resolve() or p.resolve() in sitio.resolve().parents for p in ps):
            raise ErrorBoveda("Una carpeta no se puede mover dentro de sí misma.")
    for p in ps:
        if ocupado(p.name):
            raise ErrorBoveda(f"Ya existe «{p.name}» en esa carpeta. No se ha movido nada.")
        _contenido(p)
    for p in ps:
        if a == "boveda" or not _cambiar_de_sitio(p, sitio / p.name):
            antes = _contenido(p, enlaces=False)
            n = gestor.importar(destino["id"], [str(p)], destino["ruta"]) if a == "boveda" else _copiar_disco(p, sitio)
            if n != _archivos_de(antes) or _contenido(p, enlaces=False) != antes:
                raise ErrorBoveda(f"«{p.name}» ha cambiado mientras se copiaba. El original sigue en su sitio. Revisa la copia.")
            try:
                papelera.enviar(p)
            except ErrorBoveda as e:
                raise ErrorBoveda(f"La copia está hecha y comprobada, pero el original sigue en su sitio: {e}") from None
    return len(ps)


def _cambiar_de_sitio(p, destino):
    """En el mismo disco basta con cambiarlo de carpeta. Si es otro disco, devuelve False."""
    try:
        os.rename(larga(p), larga(destino))
        return True
    except OSError as e:
        if e.errno == errno.EXDEV or getattr(e, "winerror", 0) == 17:
            return False
        raise


def mostrar(p):
    """Enseña un archivo o una carpeta en el explorador del sistema."""
    p = Path(p)
    if not p.is_absolute() or not p.exists():
        raise ErrorBoveda("No lo encuentro. Puede que se haya movido o borrado.")
    if sys.platform == "win32":
        subprocess.Popen(f'explorer "{p}"' if p.is_dir() else f'explorer /select,"{p}"')
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(p)] if p.is_dir() else ["open", "-R", str(p)])
    else:
        subprocess.Popen(["xdg-open", str(p if p.is_dir() else p.parent)])
