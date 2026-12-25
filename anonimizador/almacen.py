"""Ajustes y tabla cifrada de equivalencias."""
import base64
import json
import os
import re
import sys
import threading
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from .boveda import _escribir
from .texto import clave

SERVICIO = "Anonimizador de documentos"
AJUSTES = {
    "tema": "sistema", "region": "es", "recordar_destino": True, "ultimo_destino": "", "subcarpetas": True,
    "cierre_minutos": 15, "cerrar_al_terminar": True, "cerrar_al_bloquear": True,
    "bovedas": [], "categorias": {}, "quitar_imagenes": True,
}
TIEMPOS = (1, 5, 15, 30, 60, 0)  # 0 = nunca


def carpeta_datos():
    if os.environ.get("ANONIMIZADOR_DATOS"):
        p = Path(os.environ["ANONIMIZADOR_DATOS"])
    elif sys.platform == "win32":
        p = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "Anonimizador"
    elif sys.platform == "darwin":
        p = Path.home() / "Library" / "Application Support" / "Anonimizador"
    else:
        p = Path.home() / ".config" / "anonimizador"
    p.mkdir(parents=True, exist_ok=True)
    return p


class Ajustes(dict):
    def __init__(self):
        super().__init__(json.loads(json.dumps(AJUSTES)))
        self.ruta = carpeta_datos() / "ajustes.json"
        try:
            self.update({k: v for k, v in json.loads(self.ruta.read_text("utf-8")).items() if k in AJUSTES})
        except (OSError, ValueError):
            pass

    def guardar(self, **cambios):
        self.update({k: v for k, v in cambios.items() if k in AJUSTES})
        _escribir(self.ruta, json.dumps(self, ensure_ascii=False, indent=2).encode())


def _clave_sistema():
    """Clave guardada en el llavero de macOS o en el Administrador de credenciales de Windows."""
    if os.environ.get("ANONIMIZADOR_CLAVE_PRUEBAS"):
        return base64.b64decode(os.environ["ANONIMIZADOR_CLAVE_PRUEBAS"])
    import keyring
    k = keyring.get_password(SERVICIO, "equivalencias")
    if not k:
        k = base64.b64encode(os.urandom(32)).decode()
        keyring.set_password(SERVICIO, "equivalencias", k)
        if keyring.get_password(SERVICIO, "equivalencias") != k:
            raise RuntimeError("llavero")
    return base64.b64decode(k)


class Secretos:
    """Equivalencias etiqueta → dato real y «mi lista». Siempre cifrados en disco."""

    def __init__(self):
        self.ruta, self.cerrojo = carpeta_datos() / "equivalencias.bin", threading.RLock()
        self.datos, self.disponible, self.error = {"etiquetas": {}, "claves": {}, "contadores": {}, "mi_lista": []}, True, ""
        try:
            self._k = _clave_sistema()
        except Exception:
            self.disponible, self.error = False, "No se puede usar el almacén de contraseñas del sistema. Las equivalencias se perderán al salir."
            return
        if self.ruta.exists():
            try:
                b = self.ruta.read_bytes()
                self.datos.update(json.loads(AESGCM(self._k).decrypt(b[:12], b[12:], b"v1")))
            except (InvalidTag, ValueError, OSError):
                os.replace(self.ruta, self.ruta.with_suffix(".ilegible"))
                self.error = "No se ha podido leer la tabla de equivalencias anterior. Se ha apartado y se empieza una nueva."

    def guardar(self):
        with self.cerrojo:
            if self.disponible:
                n = os.urandom(12)
                _escribir(self.ruta, n + AESGCM(self._k).encrypt(n, json.dumps(self.datos, ensure_ascii=False).encode(), b"v1"))

    @staticmethod
    def _id(valor, categoria):
        c = clave(valor)
        if categoria == "persona":
            c = " ".join(sorted(re.findall(r"\w+", c)))
        elif any(x.isdigit() for x in c) and categoria not in ("direccion", "fecha", "importe", "empresa"):
            c = re.sub(r"[\s.\-/]", "", c)
        return categoria + "|" + c

    def etiqueta(self, valor, categoria, base):
        """Misma etiqueta para el mismo dato, en todos los documentos."""
        with self.cerrojo:
            i = self._id(valor, categoria)
            if i not in self.datos["claves"]:
                n = self.datos["contadores"].get(base, 0) + 1
                self.datos["contadores"][base] = n
                self.datos["claves"][i] = f"[{base}_{n}]"
                self.datos["etiquetas"][f"[{base}_{n}]"] = valor
            return self.datos["claves"][i]

    def restaurar(self, texto):
        """Cambia las etiquetas por los datos. Tolera \\[ y \\_ de Markdown y mayúsculas."""
        indice = {clave(k.strip("[]")): v for k, v in self.datos["etiquetas"].items()}
        faltan = set()

        def cambia(m):
            k = clave(m.group(1).replace("\\", ""))
            if k in indice:
                return indice[k]
            faltan.add("[" + m.group(1).replace("\\", "") + "]")
            return m.group()
        nuevo = re.sub(r"\\?\[\s*([^\W\d][\w\\]*?\\?_\d+)\s*\\?\]", cambia, texto)
        return nuevo, sorted(faltan)

    def borrar_equivalencias(self):
        with self.cerrojo:
            self.datos.update(etiquetas={}, claves={}, contadores={})
            self.guardar()
