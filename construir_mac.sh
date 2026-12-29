#!/bin/bash
# Crea el instalador de Mac (.dmg) en la carpeta "salida". Sirve para el tipo de procesador en el que se ejecuta.
# Uso, desde esta carpeta:  bash construir_mac.sh
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3.12}"
command -v "$PY" >/dev/null || { echo "Falta Python 3.12. Instálalo desde python.org o con: brew install python@3.12"; exit 1; }
[ -d .venv ] || "$PY" -m venv .venv
P=.venv/bin/python
echo "== Instalar librerías"; $P -m pip install --disable-pip-version-check -q -r requisitos-dev.txt
echo "== Pruebas"; $P -m pytest -q pruebas
echo "== Crear programa"; $P -m PyInstaller --noconfirm --log-level WARN empaquetado/anonimizador.spec
echo "== Comprobar programa"; dist/preservatIAs.app/Contents/MacOS/preservatIAs --autoprueba
echo "== macOS mínimo y firma"
{ find dist/preservatIAs.app -type f \( -name '*.so' -o -name '*.dylib' -o -path '*/MacOS/*' \) -exec otool -l {} + 2>/dev/null | awk '/LC_BUILD_VERSION/{b=1} b&&/minos/{print $2;b=0}' | sort -V | uniq -c; } || true
codesign --verify --deep --strict dist/preservatIAs.app && echo "Firma local correcta"
V=$($P -c "import anonimizador; print(anonimizador.VERSION)"); ARQ=$([ "$(uname -m)" = arm64 ] && echo apple-silicon || echo intel)
echo "== Crear instalador"
rm -rf salida/dmg; mkdir -p salida/dmg; cp -R dist/preservatIAs.app salida/dmg/; ln -s /Applications salida/dmg/Aplicaciones
hdiutil create -quiet -ov -volname preservatIAs -srcfolder salida/dmg -format UDZO "salida/preservatIAs-$V-mac-$ARQ.dmg"
rm -rf salida/dmg; echo "Listo: salida/preservatIAs-$V-mac-$ARQ.dmg"
