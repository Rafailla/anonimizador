# Genera la aplicación: pyinstaller --noconfirm empaquetado/anonimizador.spec
import re
import sys
from pathlib import Path

sys.path.insert(0, SPECPATH)
from licencias import reunir
from PyInstaller.utils.hooks import collect_all, collect_submodules

raiz = Path(SPECPATH).parent
version = re.search(r'VERSION = "([^"]+)"', (raiz / "anonimizador" / "__init__.py").read_text("utf-8")).group(1)
datos = [(str(raiz / "anonimizador" / "ui"), "anonimizador/ui"), (str(raiz / "anonimizador" / "config"), "anonimizador/config"),
         (str(raiz / "empaquetado" / "icono.ico"), "anonimizador")]
terceros = raiz / "build" / "LICENCIAS-DE-TERCEROS.txt"
terceros.parent.mkdir(exist_ok=True)
terceros.write_text(reunir(), "utf-8")
datos += [(str(raiz / "LICENSE"), "."), (str(terceros), ".")]
binarios, ocultos = [], collect_submodules("anonimizador") + ["keyring.backends.Windows", "keyring.backends.macOS"]
for paquete in ("es_core_news_md", "spacy", "thinc", "blis", "cymem", "preshed", "murmurhash", "srsly", "catalogue", "confection"):
    d, b, o = collect_all(paquete, filter_submodules=lambda n: ".tests" not in n)
    datos += [x for x in d if "/tests/" not in x[0].replace("\\", "/")]
    binarios += b
    ocultos += o

a = Analysis([str(raiz / "iniciar.py")], pathex=[str(raiz)], datas=datos, binaries=binarios, hiddenimports=ocultos,
             excludes=["tkinter", "matplotlib", "torch", "cupy", "IPython", "pytest", "PIL"])
pyz = PYZ(a.pure)
icono = str(raiz / "empaquetado" / ("icono.icns" if sys.platform == "darwin" else "icono.ico"))
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="preservatIAs", console=False, icon=icono)
coll = COLLECT(exe, a.binaries, a.datas, name="preservatIAs")
if sys.platform == "darwin":
    app = BUNDLE(coll, name="preservatIAs.app", icon=icono, bundle_identifier="app.anonimizador.documentos", version=version,
                 info_plist={"CFBundleDisplayName": "preservatIAs", "CFBundleDevelopmentRegion": "es", "NSHighResolutionCapable": True,
                             "NSRequiresAquaSystemAppearance": False})
