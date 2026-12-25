"""Carpeta segura en formato Cryptomator 8 (SIV_GCM).

El formato es público: https://docs.cryptomator.org/security/architecture/
La carpeta se puede abrir también con la aplicación Cryptomator.
"""
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import struct
import sys
import unicodedata
import uuid
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import cmac, hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.hazmat.primitives.keywrap import InvalidUnwrap, aes_key_unwrap, aes_key_wrap

TROZO = 32 * 1024
CABECERA = 68
LIMITE_NOMBRE = 220
MAESTRA, CONFIG = "masterkey.cryptomator", "vault.cryptomator"
MIN_CLAVE = 8


class ErrorBoveda(Exception):
    pass


class ClaveIncorrecta(ErrorBoveda):
    pass


# ---------- AES-SIV (RFC 5297), que admite texto vacío ----------
def _cmac(k, d):
    c = cmac.CMAC(algorithms.AES(k))
    c.update(d)
    return c.finalize()


def _doble(b):
    n = int.from_bytes(b, "big") << 1
    if n >> 128:
        n = (n & ((1 << 128) - 1)) ^ 0x87
    return n.to_bytes(16, "big")


def _xor(a, b):
    return bytes(x ^ y for x, y in zip(a, b))


def _s2v(k, texto, ads):
    d = _cmac(k, bytes(16))
    for ad in ads:
        d = _xor(_doble(d), _cmac(k, ad))
    if len(texto) >= 16:
        t = texto[:-16] + _xor(texto[-16:], d)
    else:
        t = _xor(_doble(d), (texto + b"\x80").ljust(16, b"\0"))
    return _cmac(k, t)


def _ctr(k, v, datos):
    q = bytearray(v)
    q[8] &= 0x7F
    q[12] &= 0x7F
    c = Cipher(algorithms.AES(k), modes.CTR(bytes(q))).encryptor()
    return c.update(datos) + c.finalize()


def siv_cifrar(enc, mac, texto, *ads):
    v = _s2v(mac, texto, ads)
    return v + _ctr(enc, v, texto)


def siv_descifrar(enc, mac, datos, *ads):
    v, texto = datos[:16], _ctr(enc, datos[:16], datos[16:])
    if not hmac.compare_digest(v, _s2v(mac, texto, ads)):
        raise ErrorBoveda("Un nombre de la carpeta segura está dañado.")
    return texto


def _b64u(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _de_b64u(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def _escribir(ruta: Path, datos: bytes):
    """Escritura atómica: nunca deja un archivo a medias."""
    tmp = ruta.with_name(ruta.name + ".tmp-" + uuid.uuid4().hex[:8])
    try:
        with open(tmp, "wb") as f:
            f.write(datos)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ruta)
    finally:
        tmp.unlink(missing_ok=True)


def _norm(clave):
    return unicodedata.normalize("NFC", clave).encode("utf-8")


def _archivo_maestro(enc, mac, clave):
    sal = os.urandom(8)
    kek = Scrypt(salt=sal, length=32, n=32768, r=8, p=1).derive(_norm(clave))
    e = lambda b: base64.b64encode(b).decode()
    return json.dumps({
        "version": 999, "scryptSalt": e(sal), "scryptCostParam": 32768, "scryptBlockSize": 8,
        "primaryMasterKey": e(aes_key_wrap(kek, enc)), "hmacMasterKey": e(aes_key_wrap(kek, mac)),
        "versionMac": e(hmac.new(mac, struct.pack(">I", 999), hashlib.sha256).digest()),
    }, indent=2).encode()


def clave_recuperacion(enc, mac):
    crudo = enc + mac
    crudo += hashlib.sha256(crudo).digest()[:4]
    t = base64.b32encode(crudo).decode().rstrip("=")
    return "-".join(t[i:i + 5] for i in range(0, len(t), 5))


def leer_recuperacion(texto):
    t = re.sub(r"[^A-Z2-7]", "", texto.upper())
    try:
        crudo = base64.b32decode(t + "=" * (-len(t) % 8))
    except Exception:
        crudo = b""
    if len(crudo) != 68 or hashlib.sha256(crudo[:64]).digest()[:4] != crudo[64:]:
        raise ClaveIncorrecta("La clave de recuperación no es correcta. Revisa que esté completa.")
    return crudo[:32], crudo[32:64]


def es_boveda(ruta):
    return (Path(ruta) / CONFIG).is_file()


class Boveda:
    def __init__(self, ruta, enc, mac, limite=LIMITE_NOMBRE):
        self.ruta, self.enc, self.mac, self.limite = Path(ruta), enc, mac, limite
        self._base = self.ruta
        if sys.platform == "win32" and str(self.ruta.resolve())[1:3] == ":\\":
            self._base = Path("\\\\?\\" + str(self.ruta.resolve()))  # admite rutas de más de 260 caracteres

    # ---------- crear, abrir, contraseñas ----------
    @classmethod
    def crear(cls, ruta, clave):
        ruta = Path(ruta)
        if len(clave) < MIN_CLAVE:
            raise ErrorBoveda(f"La contraseña debe tener al menos {MIN_CLAVE} caracteres.")
        if ruta.exists() and any(ruta.iterdir()):
            raise ErrorBoveda("Ya existe una carpeta con ese nombre y no está vacía.")
        ruta.mkdir(parents=True, exist_ok=True)
        enc, mac = os.urandom(32), os.urandom(32)
        cab = {"kid": "masterkeyfile:" + MAESTRA, "typ": "JWT", "alg": "HS256"}
        cuerpo = {"jti": str(uuid.uuid4()), "format": 8, "cipherCombo": "SIV_GCM", "shorteningThreshold": LIMITE_NOMBRE}
        base = ".".join(_b64u(json.dumps(x, separators=(",", ":")).encode()) for x in (cab, cuerpo))
        firma = _b64u(hmac.new(enc + mac, base.encode(), hashlib.sha256).digest())
        _escribir(ruta / MAESTRA, _archivo_maestro(enc, mac, clave))
        b = cls(ruta, enc, mac)
        b._dir("").mkdir(parents=True)
        b._respaldo_id("")
        _escribir(ruta / CONFIG, (base + "." + firma).encode())
        return b, clave_recuperacion(enc, mac)

    @classmethod
    def abrir(cls, ruta, clave):
        ruta = Path(ruta)
        try:
            m = json.loads((ruta / MAESTRA).read_text("utf-8"))
        except (OSError, ValueError):
            raise ErrorBoveda("No encuentro los archivos de la carpeta segura. ¿Se ha movido o falta sincronizarla?")
        d = base64.b64decode
        kek = Scrypt(salt=d(m["scryptSalt"]), length=32, n=m["scryptCostParam"], r=m["scryptBlockSize"], p=1).derive(_norm(clave))
        try:
            enc, mac = aes_key_unwrap(kek, d(m["primaryMasterKey"])), aes_key_unwrap(kek, d(m["hmacMasterKey"]))
        except InvalidUnwrap:
            raise ClaveIncorrecta("La contraseña no es correcta.")
        return cls(ruta, enc, mac, cls._comprobar_config(ruta, enc, mac))

    @staticmethod
    def _comprobar_config(ruta, enc, mac):
        try:
            token = (Path(ruta) / CONFIG).read_text().strip()
            base, firma = token.rsplit(".", 1)
            cuerpo = json.loads(_de_b64u(base.split(".")[1]))
        except (OSError, ValueError, IndexError):
            raise ErrorBoveda("El archivo de configuración de la carpeta segura falta o está dañado.")
        if not hmac.compare_digest(_de_b64u(firma), hmac.new(enc + mac, base.encode(), hashlib.sha256).digest()):
            raise ClaveIncorrecta("La clave no corresponde a esta carpeta segura.")
        if cuerpo.get("format") != 8 or cuerpo.get("cipherCombo") != "SIV_GCM":
            raise ErrorBoveda("Esta carpeta usa un formato que la app no admite. Ábrela con Cryptomator.")
        return cuerpo.get("shorteningThreshold", LIMITE_NOMBRE)

    @classmethod
    def restablecer(cls, ruta, recuperacion, nueva):
        enc, mac = leer_recuperacion(recuperacion)
        limite = cls._comprobar_config(ruta, enc, mac)
        b = cls(ruta, enc, mac, limite)
        b.cambiar_clave(nueva)
        return b

    def cambiar_clave(self, nueva):
        if len(nueva) < MIN_CLAVE:
            raise ErrorBoveda(f"La contraseña debe tener al menos {MIN_CLAVE} caracteres.")
        _escribir(self.ruta / MAESTRA, _archivo_maestro(self.enc, self.mac, nueva))

    # ---------- nombres y rutas ----------
    def _dir(self, id_dir):
        h = base64.b32encode(hashlib.sha1(siv_cifrar(self.enc, self.mac, id_dir.encode())).digest()).decode()
        return self._base / "d" / h[:2] / h[2:]

    def _nombre(self, nombre, id_dir):
        n = unicodedata.normalize("NFC", nombre).encode()
        return base64.urlsafe_b64encode(siv_cifrar(self.enc, self.mac, n, id_dir.encode())).decode() + ".c9r"

    def _nodo(self, nombre, id_dir):
        """(ruta del nodo cifrado, nombre largo o None)."""
        c = self._nombre(nombre, id_dir)
        if len(c) <= self.limite:
            return self._dir(id_dir) / c, None
        corto = base64.urlsafe_b64encode(hashlib.sha1(c.encode()).digest()).decode() + ".c9s"
        return self._dir(id_dir) / corto, c

    def _hijos(self, id_dir):
        base = self._dir(id_dir)
        if not base.is_dir():
            raise ErrorBoveda("Falta una parte de la carpeta segura. Comprueba que está sincronizada.")
        for p in base.iterdir():
            if p.name == "dirid.c9r" or p.suffix not in (".c9r", ".c9s"):
                continue
            try:
                c = (p / "name.c9s").read_text().strip() if p.suffix == ".c9s" else p.name
                nombre = siv_descifrar(self.enc, self.mac, base64.urlsafe_b64decode(c[:-4]), id_dir.encode()).decode()
            except (ErrorBoveda, ValueError, OSError):
                continue  # copias en conflicto de la nube u otros archivos ajenos
            if p.is_dir() and (p / "dir.c9r").is_file():
                yield nombre, "carpeta", p
            elif p.is_dir() and (p / "contents.c9r").is_file():
                yield nombre, "archivo", p / "contents.c9r"
            elif p.is_file():
                yield nombre, "archivo", p

    def _id_de(self, ruta):
        actual = ""
        for parte in _partes(ruta):
            nodo, _ = self._nodo(parte, actual)
            try:
                actual = (nodo / "dir.c9r").read_text().strip()
            except OSError:
                raise ErrorBoveda("No encuentro esa carpeta.")
        return actual

    # ---------- contenido ----------
    def listar(self, ruta=""):
        """[(nombre, tipo, tamaño)] de una carpeta."""
        r = []
        for nombre, tipo, p in self._hijos(self._id_de(ruta)):
            tam = 0
            if tipo == "archivo":
                n = p.stat().st_size - CABECERA
                tam = max(0, n - 28 * ((n + TROZO + 27) // (TROZO + 28)))
            r.append((nombre, tipo, tam))
        return sorted(r, key=lambda x: (x[1] != "carpeta", x[0].lower()))

    def recorrer(self, ruta=""):
        """Rutas de todos los archivos, con subcarpetas."""
        for nombre, tipo, _ in self.listar(ruta):
            r = f"{ruta}/{nombre}".strip("/")
            if tipo == "carpeta":
                yield from self.recorrer(r)
            else:
                yield r

    def _cifrar(self, datos):
        nonce, k = os.urandom(12), os.urandom(32)
        sal = [nonce + AESGCM(self.enc).encrypt(nonce, b"\xff" * 8 + k, None)]
        g = AESGCM(k)
        for i in range(0, len(datos), TROZO):
            n = os.urandom(12)
            sal.append(n + g.encrypt(n, datos[i:i + TROZO], struct.pack(">Q", i // TROZO) + nonce))
        return b"".join(sal)

    def _descifrar(self, crudo):
        try:
            nonce = crudo[:12]
            g = AESGCM(AESGCM(self.enc).decrypt(nonce, crudo[12:CABECERA], None)[8:])
            sal, paso = [], TROZO + 28
            for i, p in enumerate(range(CABECERA, len(crudo), paso)):
                t = crudo[p:p + paso]
                sal.append(g.decrypt(t[:12], t[12:], struct.pack(">Q", i) + nonce))
            return b"".join(sal)
        except (InvalidTag, ValueError):
            raise ErrorBoveda("El archivo está dañado o no se ha sincronizado del todo.")

    def _archivo(self, ruta):
        partes = _partes(ruta)
        if not partes:
            raise ErrorBoveda("Falta el nombre del archivo.")
        padre = self._id_de("/".join(partes[:-1]))
        nodo, largo = self._nodo(partes[-1], padre)
        return nodo, largo

    def leer(self, ruta):
        nodo, largo = self._archivo(ruta)
        p = nodo / "contents.c9r" if largo else nodo
        if not p.is_file():
            raise ErrorBoveda("No encuentro ese archivo.")
        return self._descifrar(p.read_bytes())

    def existe(self, ruta):
        try:
            nodo, _ = self._archivo(ruta)
        except ErrorBoveda:
            return False
        return nodo.exists()

    def _respaldo_id(self, id_dir):
        _escribir(self._dir(id_dir) / "dirid.c9r", self._cifrar(id_dir.encode()))

    def crear_carpeta(self, ruta):
        actual = ""
        for parte in _partes(ruta):
            nodo, largo = self._nodo(parte, actual)
            marca = nodo / "dir.c9r"
            if marca.is_file():
                actual = marca.read_text().strip()
                continue
            if nodo.exists():
                raise ErrorBoveda("Ya hay un archivo con ese nombre.")
            nuevo = str(uuid.uuid4())
            self._dir(nuevo).mkdir(parents=True)
            self._respaldo_id(nuevo)
            nodo.mkdir()
            if largo:
                _escribir(nodo / "name.c9s", largo.encode())
            _escribir(marca, nuevo.encode())
            actual = nuevo
        return actual

    def escribir(self, ruta, datos):
        partes = _partes(ruta)
        self.crear_carpeta("/".join(partes[:-1]))
        nodo, largo = self._archivo(ruta)
        if nodo.is_dir() and (nodo / "dir.c9r").is_file():
            raise ErrorBoveda("Ya hay una carpeta con ese nombre.")
        if largo:
            nodo.mkdir(exist_ok=True)
            _escribir(nodo / "name.c9s", largo.encode())
            nodo = nodo / "contents.c9r"
        _escribir(nodo, self._cifrar(datos))

    def borrar(self, ruta):
        nodo, _ = self._archivo(ruta)
        marca = nodo / "dir.c9r"
        if marca.is_file():
            id_dir = marca.read_text().strip()
            for nombre, _, _ in self.listar(ruta):
                self.borrar(f"{ruta}/{nombre}")
            shutil.rmtree(nodo)
            shutil.rmtree(self._dir(id_dir))
        elif nodo.is_dir():
            shutil.rmtree(nodo)
        elif nodo.is_file():
            nodo.unlink()
        else:
            raise ErrorBoveda("No encuentro ese archivo.")


def _partes(ruta):
    partes = [p for p in str(ruta).replace("\\", "/").split("/") if p]
    if any(p in (".", "..") for p in partes):
        raise ErrorBoveda("Ruta no válida.")
    return partes
