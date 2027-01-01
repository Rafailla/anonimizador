"""Buscar, descargar e instalar versiones nuevas.

Es el único sitio de la app que se conecta a internet, y solo cuando la persona pulsa un botón.
Solo habla con GitHub y no envía nada sobre la persona ni sus documentos.
"""
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import VERSION

REPO = "Rafailla/anonimizador"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
DESCARGAS = f"https://github.com/{REPO}/releases/download/"
PAGINA = f"https://github.com/{REPO}/releases/latest"
PREFIJO = "preservatIAs-actualizacion-"
MAXIMO = 600 * 1024 * 1024


class ErrorActualizacion(Exception):
    pass


def _permitida(url):
    u = urlsplit(url)
    h = u.hostname or ""
    return u.scheme == "https" and (h in ("api.github.com", "github.com") or h.endswith(".githubusercontent.com"))


class _SoloGitHub(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _permitida(newurl):
            raise ErrorActualizacion("La descarga lleva a un sitio que no es GitHub. No se ha descargado nada.")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def contexto():
    """Certificados del sistema. En Mac, el programa empaquetado no los encuentra solo: se añaden los de certifi."""
    c = ssl.create_default_context()
    if sys.platform == "darwin":
        import certifi
        c.load_verify_locations(certifi.where())
    return c


def _abrir(url):
    if not _permitida(url):
        raise ErrorActualizacion("La dirección de la descarga no es de GitHub. No se ha descargado nada.")
    abridor = urllib.request.build_opener(urllib.request.HTTPSHandler(context=contexto()), _SoloGitHub())
    return abridor.open(urllib.request.Request(url, headers={"User-Agent": "preservatIAs"}), timeout=20)


def _numeros(v):
    m = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", str(v))
    return tuple(map(int, m.groups())) if m else None


def _sufijo():
    if sys.platform == "win32":
        return "-windows.exe"
    if sys.platform == "darwin":
        import platform
        return "-mac-apple-silicon.dmg" if platform.machine() == "arm64" else "-mac-intel.dmg"
    return None


def instalable():
    """Solo se instala encima de una app instalada. Desde el código o una copia suelta, se descarga a mano."""
    if not getattr(sys, "frozen", False):
        return False
    return sys.platform == "darwin" or (sys.platform == "win32" and (Path(sys.executable).parent / "unins000.exe").exists())


def _novedades(texto):
    """Las notas de la versión como texto llano, sin las instrucciones de descarga."""
    t = re.split(r"(?m)^\W*Descarga el archivo", str(texto or "").replace("\r", ""))[0]
    t = re.sub(r"\[!\w+\]|\*\*|`|(?m:^\s*>[ \t]?)|(?m:^#+[ \t]*)", "", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()[:4000]


class Actualizador:
    def __init__(self):
        self.nueva, self.archivo, self.cerrojo = None, None, threading.Lock()
        self.progreso = {"estado": "nada", "hechos": 0, "total": 0, "error": ""}

    def buscar(self):
        try:
            with _abrir(API) as r:
                d = json.loads(r.read(2 * 1024 * 1024))
            version = _numeros(d["tag_name"])
            if not version:
                raise ValueError
        except ErrorActualizacion:
            raise
        except urllib.error.HTTPError as e:
            raise ErrorActualizacion("GitHub no responde ahora. Prueba dentro de un rato.") from e
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise ErrorActualizacion("No se ha podido comprobar. Revisa tu conexión a internet y prueba otra vez.") from e
        texto = ".".join(map(str, version))
        if version <= _numeros(VERSION):
            self.nueva = None
            return {"hay": False, "version": VERSION}
        nombre = f"preservatIAs-{texto}{_sufijo()}"
        a = next((x for x in d.get("assets") or [] if x.get("name") == nombre), None)
        huella = re.fullmatch(r"sha256:([0-9a-f]{64})", str((a or {}).get("digest")))
        # Sin instalador para este sistema, o sin su huella, no se instala solo
        bien = huella and str(a.get("browser_download_url", "")).startswith(DESCARGAS) and 0 < int(a.get("size") or 0) <= MAXIMO
        self.nueva = {"nombre": nombre, "url": a["browser_download_url"], "tam": int(a["size"]), "huella": huella[1]} if bien else None
        return {"hay": True, "version": texto, "novedades": _novedades(d.get("body")), "tam": self.nueva["tam"] if bien else 0,
                "instalable": bool(bien) and instalable()}

    # ---------- descargar ----------
    def descargar(self):
        with self.cerrojo:
            if self.progreso["estado"] == "descargando":
                return
            if not self.nueva or not instalable():
                raise ErrorActualizacion("No se puede instalar desde aquí. Descárgala desde la página de descargas.")
            self.archivo = None
            self.progreso = {"estado": "descargando", "hechos": 0, "total": self.nueva["tam"], "error": ""}
        threading.Thread(target=self._descargar, args=(dict(self.nueva),), daemon=True).start()

    def _descargar(self, n):
        carpeta = None
        try:
            for vieja in Path(tempfile.gettempdir()).glob(PREFIJO + "*"):  # restos de otras veces
                shutil.rmtree(vieja, ignore_errors=True)
            carpeta = Path(tempfile.mkdtemp(prefix=PREFIJO))
            destino, suma, hechos = carpeta / n["nombre"], hashlib.sha256(), 0
            with _abrir(n["url"]) as r, open(destino, "xb") as f:
                while trozo := r.read(256 * 1024):
                    hechos += len(trozo)
                    if hechos > n["tam"]:
                        break
                    f.write(trozo)
                    suma.update(trozo)
                    self.progreso["hechos"] = hechos
            if hechos != n["tam"] or suma.hexdigest() != n["huella"]:
                raise ErrorActualizacion("La descarga no es igual al archivo publicado. No se ha instalado nada. Prueba otra vez.")
            self.archivo = destino
            self.progreso["estado"] = "lista"
        except Exception as e:
            if carpeta:
                shutil.rmtree(carpeta, ignore_errors=True)
            msg = str(e) if isinstance(e, ErrorActualizacion) else "No se ha podido descargar. Comprueba tu conexión y el espacio libre."
            self.progreso.update(estado="error", error=msg)

    # ---------- instalar ----------
    def instalar(self):
        """Abre el instalador descargado. Después, la app tiene que cerrarse."""
        if self.progreso["estado"] != "lista" or not self.archivo or not self.archivo.is_file():
            raise ErrorActualizacion("Primero hay que descargar la actualización.")
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", str(self.archivo)])
                return
            if getattr(sys, "frozen", False):  # que el instalador no herede las piezas de este programa
                import ctypes
                ctypes.windll.kernel32.SetDllDirectoryW(None)
            subprocess.Popen([str(self.archivo), "/SP-", "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/RELANZAR=1"],
                             env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        except OSError as e:
            raise ErrorActualizacion("El sistema no ha dejado abrir el instalador. Descárgalo desde la página de descargas.") from e
