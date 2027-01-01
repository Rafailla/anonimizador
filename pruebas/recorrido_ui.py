"""Recorre la interfaz en Chrome con el programa real detrás. Uso: python pruebas/recorrido_ui.py [carpeta_capturas]"""
import base64
import functools
import http.server
import os
import sys
import tempfile
import threading
from pathlib import Path

RAIZ = Path(__file__).parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "pruebas")]
T = Path(tempfile.mkdtemp())
os.environ["HOME"] = str(T)
os.environ["ANONIMIZADOR_DATOS"] = str(T / "datos")
os.environ["ANONIMIZADOR_CLAVE_PRUEBAS"] = base64.b64encode(b"k" * 32).decode()
import muestras as m  # noqa: E402
from conftest import DialogosFalsos  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from anonimizador.api import Api  # noqa: E402

CAP = Path(sys.argv[1] if len(sys.argv) > 1 else T / "capturas")
CAP.mkdir(parents=True, exist_ok=True)
P = T / "Papeles"
(P / "Nóminas" / "2026").mkdir(parents=True)
(P / "Contratos").mkdir()
(P / "Nóminas" / "2026" / "Nómina noviembre.pdf").write_bytes(m.nomina())
(P / "Contratos" / "Contrato.docx").write_bytes(m.contrato())
(P / "Gastos.xlsx").write_bytes(m.gastos())
(T / "Para la IA").mkdir()

manejador = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(RAIZ / "anonimizador" / "ui"))
manejador.func.log_message = lambda *a: None
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), manejador)
threading.Thread(target=srv.serve_forever, daemon=True).start()
dlg = DialogosFalsos()
api = Api(dlg)
errores = []

with sync_playwright() as pw:
    nav = pw.chromium.launch(executable_path=os.environ.get("CHROME", "/usr/bin/google-chrome"))
    pg = nav.new_page(viewport={"width": 1280, "height": 860})
    pg.on("pageerror", lambda e: errores.append(str(e)))
    pg.on("console", lambda c: errores.append(c.text) if c.type == "error" else None)
    pg.expose_function("puentePruebas", lambda n, a: api.llamar(n, a))
    pg.goto(f"http://127.0.0.1:{srv.server_port}/index.html")
    b = lambda n, exact=True: pg.get_by_role("button", name=n, exact=exact)
    foto = lambda n: (pg.wait_for_timeout(500), pg.screenshot(path=str(CAP / f"{n}.png")))
    menu = lambda n: pg.locator("#lateral").get_by_role("button", name=n, exact=True).click()

    def axe(donde):
        if os.environ.get("AXE"):
            for tema in ("oscuro", "claro"):
                pg.evaluate("t => document.documentElement.dataset.tema = t", tema)
                pg.wait_for_timeout(250)
                pg.evaluate(Path(os.environ["AXE"]).read_text())
                r = pg.evaluate("axe.run({runOnly:['wcag2a','wcag2aa','wcag21a','wcag21aa','wcag22aa']}).then(r => r.violations.map(v => v.id + ': ' + v.nodes.map(n => n.target + ' ' + n.failureSummary).join(' | ')))")
                print("axe", tema, donde, r or "sin fallos")

    # dos carpetas seguras
    for nombre in ("Casa", "Coche"):
        menu("Mis archivos")
        b("Crear y gestionar").click()
        b("Crear…").click()
        dlg.sig = [str(T)]
        b("Elegir…").click()
        pg.get_by_label("Nombre", exact=True).fill(nombre)
        assert pg.get_by_label("Carpeta para las copias anónimas").input_value() == nombre + " - preservatIAzado"
        pg.get_by_label("Contraseña", exact=True).fill("una clave larga")
        pg.get_by_label("Repite la contraseña").fill("otra")
        pg.get_by_role("dialog").get_by_role("button", name="Crear", exact=True).click()
        pg.get_by_text("no coinciden").wait_for()
        pg.get_by_label("Repite la contraseña").fill("una clave larga")
        pg.get_by_role("dialog").get_by_role("button", name="Crear", exact=True).click()
        pg.get_by_label("La he guardado").check()
        b("Continuar").click()
        pg.get_by_text("Está vacía").wait_for()
    b("Crear y gestionar").click()
    foto("1_carpetas")
    b("Entrar en Casa").click()
    dlg.sig = [str(P)]
    b("Añadir").click()
    b("Una carpeta entera…").click()
    b("Abrir Papeles").click()
    b("Abrir Gastos.xlsx").wait_for()
    b("Añadir").click()
    b("Nueva carpeta…").click()
    pg.get_by_label("Nombre", exact=True).fill("Archivo")
    pg.get_by_role("dialog").get_by_role("button", name="Crear", exact=True).click()
    b("Abrir Archivo").wait_for()
    foto("2_contenido")
    axe("contenido")
    b("Cerrar ahora Casa").click()
    pg.get_by_role("heading", name="Está cerrada").wait_for()
    menu("Anonimizar")
    b("Cerrar ahora Coche").click()

    # usar carpeta segura: lista, contraseña, árbol
    menu("Anonimizar")
    b("Usar carpeta segura…").click()
    foto("3_elegir_segura")
    axe("diálogo")
    b("Continuar").click()
    pg.get_by_label("Contraseña").fill("mala")
    b("Abrir").click()
    pg.get_by_text("no es correcta").wait_for()
    pg.get_by_label("Contraseña").fill("una clave larga")
    pg.keyboard.press("Enter")
    pg.locator("#arbol").wait_for()
    assert b("Buscar datos sensibles").is_disabled()
    pg.get_by_role("checkbox", name="Nóminas").check()
    assert "1 documento" in pg.locator("#cuantos").inner_text()
    foto("4_arbol")
    axe("árbol")
    pg.get_by_role("checkbox", name="Casa").check()
    b("Buscar datos sensibles").click()
    pg.get_by_role("heading", name="Revisa y guarda").wait_for(timeout=30000)
    pg.get_by_label("Documento", exact=True).select_option(label="Sin ver · Casa/Papeles/Nóminas/2026/Nómina noviembre.pdf")
    pg.wait_for_selector(".pag img")
    foto("5_revision")

    # buscador: Ctrl+F, palabra + varios tipos
    pg.keyboard.press("Control+f")
    assert pg.evaluate("document.activeElement.id") == "buscar"
    pg.keyboard.type("LIQUIDO")
    pg.keyboard.press("Enter")
    pg.locator(".filtros summary").click()
    b("Seleccionar todos").click()
    assert pg.locator(".filtros input:checked").count() == pg.locator(".filtros input").count()
    b("Quitar todos").click()
    pg.get_by_label("DNI o NIE").check()
    pg.get_by_label("Cuenta bancaria").check()
    foto("6_filtros")
    axe("filtros")
    pg.keyboard.press("Escape")
    pg.get_by_text("Original: 3 · Resultado: 3").wait_for()
    b("Resultado siguiente").click()
    foto("6_buscador")
    axe("revisión")
    b("Limpiar").click()

    # ocultar algo a mano y quitar una casilla
    pg.get_by_label("Ocultar otro texto").fill("Noviembre de 2026")
    b("Ocultar en todos los documentos").click()
    pg.locator("#datos").get_by_text("Añadido por ti").wait_for()
    b("Cambio siguiente").click()
    assert pg.locator(".hoja .aqui").count() >= 2
    b("Siguiente").click()
    pg.wait_for_timeout(700)
    foto("7_word")
    dlg.sig = [str(T / "Para la IA")]
    b("Guardar los 3 documentos").click()
    if pg.get_by_role("dialog").count():
        b("Guardar de todos modos").click()
    pg.get_by_role("heading", name="3 copias guardadas").wait_for(timeout=30000)
    assert "cerradas" in pg.locator("#lateral section").inner_text(), "la carpeta debía cerrarse al terminar"
    foto("8_hecho")
    axe("hecho")
    pg.locator("main").get_by_role("button", name="Ver ").first.click()
    pg.get_by_role("heading", name="Ver documento").wait_for()
    pg.locator(".filtros summary").click()
    pg.get_by_label("Nombre").check()
    pg.get_by_text("1 de ").wait_for()
    foto("9_visor")
    axe("visor")

    menu("Volver a poner los datos")
    pg.locator("#resp").fill("Hola, [PERSONA_1]: tu DNI es [DNI_1] y [IBAN_7].")
    pg.get_by_text("12345678Z").wait_for()
    pg.get_by_text("No sé a qué dato corresponde").wait_for()
    foto("10_recuperar")
    menu("Proteger de la IA")
    assert str(T / "Casa") in pg.locator(".codigo").first.inner_text() and str(T / "Casa - preservatIAzado") in pg.locator(".codigo").first.inner_text()
    b("Activar bloqueo…").click()
    b("Activar").click()
    pg.get_by_text("Bloqueo activado").first.wait_for()
    assert f"Read(/{T}/Casa/**)" in (T / ".claude" / "settings.json").read_text()
    pg.locator("#lateral").hover()
    pg.evaluate("document.querySelector('#aviso').replaceChildren()")
    pg.screenshot(path=str(CAP / "13_ia.png"), full_page=True)
    menu("Ajustes")
    pg.get_by_label("Apariencia").select_option("oscuro")
    pg.get_by_label("Cierre automático").select_option("0")
    pg.get_by_text("Menos seguro").wait_for()
    foto("11_ajustes_oscuro")
    for v in ("Anonimizar", "Ver documentos", "Mis archivos", "Volver a poner los datos", "Proteger de la IA", "Riesgos de la IA", "Ajustes", "Actualizaciones"):
        menu(v)
        pg.wait_for_timeout(300)
        axe(v)
    pg.set_viewport_size({"width": 500, "height": 800})
    foto("12_estrecha")
    assert pg.evaluate("document.documentElement.scrollWidth") <= 500
    nav.close()
api._bovedas.parar()
assert not errores, errores
print("RECORRIDO CORRECTO", CAP)
