"""Arranque de la aplicación de escritorio."""
import json
import sys
from pathlib import Path

UI = Path(__file__).parent / "ui"


class Dialogos:
    ventana = None

    def archivos(self, titulo, varios, todos=False):
        import webview
        tipos = ("Todos los archivos (*.*)",) if todos else ("Documentos (*.pdf;*.docx;*.xlsx;*.txt;*.csv;*.md)",)
        r = self.ventana.create_file_dialog(webview.FileDialog.OPEN, allow_multiple=varios, file_types=tipos)
        return list(r) if r else None

    def carpeta(self, titulo, inicio=""):
        import webview
        r = self.ventana.create_file_dialog(webview.FileDialog.FOLDER, directory=inicio or "")
        return (r if isinstance(r, str) else r[0]) if r else None


def autoprueba():
    """Comprueba dentro del programa empaquetado que están todas las piezas."""
    import tempfile

    import pymupdf

    from .boveda import Boveda
    from .deteccion import Detector, Region
    from .formatos import abrir
    from .texto import Sustituidor
    d = Detector(Region())
    assert d.modelo(), "falta el modelo de lenguaje"
    h = {x.texto for x in d.detectar("Trabajadora: María Ejemplo Ruiz, DNI 12345678Z")}
    assert {"María Ejemplo Ruiz", "12345678Z"} <= h, h
    p = pymupdf.open()
    p.new_page().insert_text((50, 50), "DNI 12345678Z")
    s = Sustituidor([("12345678Z", "[DNI_1]")])
    r = abrir(abrir(p.tobytes(), ".pdf").anonimizar(s), ".pdf")
    assert not r.restos(s) and "[DNI_1]" in r.textos()[0][1]
    with tempfile.TemporaryDirectory() as t:
        b, _ = Boveda.crear(Path(t) / "b", "clave de prueba")
        b.escribir("a/b.txt", b"hola")
        assert Boveda.abrir(b.ruta, "clave de prueba").leer("a/b.txt") == b"hola"
    assert (UI / "index.html").exists() and (UI / "app.js").exists()
    import webview  # noqa: F401
    if sys.platform in ("win32", "darwin"):
        import keyring
        assert keyring.get_keyring().priority > 0, "no hay almacén de contraseñas"
    print("AUTOPRUEBA CORRECTA")


def main():
    if "--autoprueba" in sys.argv:
        try:
            return autoprueba()
        except BaseException as e:
            print("AUTOPRUEBA FALLIDA:", repr(e))
            sys.exit(1)
    import threading

    import webview
    from webview.dom import DOMEventHandler

    from .api import Api
    dialogos = Dialogos()
    api = Api(dialogos)
    v = webview.create_window("Anonimizador", str(UI / "index.html"), js_api=api, width=1280, height=860, min_size=(480, 560),
                              text_select=True, zoomable=True)
    dialogos.ventana = v
    saliendo = []

    def salir():
        saliendo.append(1)
        v.destroy()
    api._salir = salir

    def al_cerrar():
        # Con «Nunca», la ventana se minimiza para que la carpeta siga abierta hasta reiniciar o salir
        if not saliendo and api._ajustes["cierre_minutos"] == 0 and api._bovedas.abiertas:
            v.minimize()
            return False
        api._bovedas.parar()
        return True
    v.events.closing += al_cerrar

    def soltar(e):
        rutas = [f.get("pywebviewFullPath") for f in e.get("dataTransfer", {}).get("files", [])]
        rutas = [x for x in rutas if x]
        if not rutas:
            return  # arrastre dentro de la propia app
        destino = v.evaluate_js("window.dondeSoltar()")
        if destino:
            return v.evaluate_js("window.alImportar(" + json.dumps(api._importar_soltados(destino, rutas)) + ")")
        r = api._servicio_soltar(rutas)
        v.evaluate_js("window.alSoltar(" + json.dumps(r) + ")")

    def cargada():
        ev = v.dom.document.events
        ev.dragenter += DOMEventHandler(lambda e: None, True, True)
        ev.dragover += DOMEventHandler(lambda e: None, True, True, debounce=500)
        ev.drop += DOMEventHandler(soltar, True, True)
    v.events.loaded += cargada
    threading.Thread(target=lambda: api._servicio.detector().modelo(), daemon=True).start()
    webview.start(private_mode=True)
    api._bovedas.parar()


if __name__ == "__main__":
    main()
