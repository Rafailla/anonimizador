"""Enviar a la papelera del sistema. Si no se puede, no se borra nada: aquí nunca se borra para siempre."""
import sys
import threading
from pathlib import Path

from .boveda import ErrorBoveda

SIN_PAPELERA = "no se ha podido enviar a la papelera. Puede que ese disco no tenga, o que otro programa lo esté usando. No se ha borrado."


def enviar(ruta):
    p = Path(ruta)
    if not p.is_absolute() or not p.exists():
        raise ErrorBoveda(f"No encuentro «{p.name}». Puede que se haya movido o borrado.")
    try:
        hecho = _windows(p) if sys.platform == "win32" else _mac(p) if sys.platform == "darwin" else False
    except OSError:
        hecho = False
    if not hecho or p.exists():
        raise ErrorBoveda(f"«{p.name}» {SIN_PAPELERA}")


def _mac(p):
    from Foundation import NSURL, NSFileManager
    return bool(NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(NSURL.fileURLWithPath_(str(p)), None, None)[0])


def comprobar():
    """Para la autoprueba: la pieza del sistema se puede cargar. No borra nada."""
    if sys.platform == "win32":
        return _en_hilo(lambda: _operar(None))
    if sys.platform == "darwin":
        from Foundation import NSFileManager
        return NSFileManager.defaultManager() is not None
    return True


# ---------- Windows ----------
RECICLA = 0x80  # Windows avisa con esta marca de que irá a la papelera y no se borrará para siempre
ABORTAR = -2147467260
# deshacer, sin preguntas ni ventanas, sin arrastrar archivos asociados, parar al primer fallo, reciclar
OPCIONES = 0x40 | 0x10 | 0x4 | 0x400 | 0x2000 | 0x100000 | 0x80000


def _windows(p):
    return _en_hilo(lambda: _operar(str(p)))


def _en_hilo(f):
    """Esta pieza de Windows pide un hilo propio."""
    r = []

    def trabajo():
        import ctypes
        ole = ctypes.windll.ole32
        if ole.CoInitializeEx(None, 2) < 0:
            return
        try:
            r.append(f())
        except OSError:
            pass
        finally:
            ole.CoUninitialize()
    h = threading.Thread(target=trabajo)
    h.start()
    h.join()
    return bool(r and r[0])


def _operar(ruta, opciones=OPCIONES):
    import ctypes
    import uuid
    from ctypes import POINTER, WINFUNCTYPE, byref, c_int, c_long, c_uint32, c_void_p, c_wchar_p

    def guid(t):
        return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(t).bytes_le)

    def llamar(objeto, n, tipos=(), *args):
        tabla = ctypes.cast(objeto, POINTER(POINTER(c_void_p))).contents
        r = WINFUNCTYPE(c_long, c_void_p, *tipos)(tabla[n])(objeto, *args)
        if r < 0:
            raise OSError("papelera")
        return r

    # Un vigilante que Windows consulta antes de borrar: si no va a reciclar, se cancela
    visto = {"reciclado": False}
    P, D, L = c_void_p, c_uint32, c_long

    def antes_de_borrar(_, marcas, elemento):
        return 0 if marcas & RECICLA else ABORTAR

    def tras_borrar(_, marcas, elemento, resultado, nuevo):
        visto["reciclado"] = resultado >= 0 and bool(nuevo)
        return 0

    def pedir(yo, tipo, salida):
        ctypes.cast(salida, POINTER(P))[0] = yo
        return 0
    formas = [(P, P), (), (), (), (L,), (D, P, P), (D, P, P, L, P), (D, P, P, P), (D, P, P, P, L, P), (D, P, P, P), (D, P, P, P, L, P),
              (D, P), (D, P, L, P), (D, P, P), (D, P, P, P, D, L, P), (D, D), (), (), ()]
    propias = {0: pedir, 1: lambda _: 1, 2: lambda _: 1, 11: antes_de_borrar, 12: tras_borrar}
    metodos = [WINFUNCTYPE(L, P, *f)(propias.get(i, lambda *a: 0)) for i, f in enumerate(formas)]
    tabla = (P * len(metodos))(*[ctypes.cast(m, P) for m in metodos])
    vigilante = P(ctypes.addressof(tabla))

    ole, shell = ctypes.windll.ole32, ctypes.windll.shell32
    op, elemento = P(), P()
    if ole.CoCreateInstance(guid("3AD05575-8857-4850-9277-11B85BDB8E09"), None, 1, guid("947AAB5F-0A5C-4C13-B4D6-4BF7836FC9F8"), byref(op)) < 0:
        return False
    try:
        llamar(op, 5, (D,), opciones)
        if ruta is None:
            return True
        if shell.SHCreateItemFromParsingName(c_wchar_p(ruta), None, guid("43826D1E-E718-42EE-BC55-A1E261C37BFE"), byref(elemento)) < 0:
            return False
        llamar(op, 18, (P, P), elemento, byref(vigilante))
        llamar(op, 21)
        cancelado = c_int()
        llamar(op, 22, (P,), byref(cancelado))
        return visto["reciclado"] and not cancelado.value
    finally:
        for x in (elemento, op):
            if x:
                WINFUNCTYPE(D, P)(ctypes.cast(x, POINTER(POINTER(P))).contents[2])(x)
