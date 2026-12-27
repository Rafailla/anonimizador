"""Reúne las licencias de todas las piezas instaladas, para que viajen dentro de la app. Uso: python empaquetado/licencias.py destino.txt"""
import importlib.metadata
import sys
from pathlib import Path

NO_VAN = {"pip", "pytest", "iniconfig", "pluggy", "python-docx", "openpyxl", "et_xmlfile"}  # solo para desarrollar


def reunir():
    partes = ["Piezas de otras personas que usa preservatIAs, con sus licencias.\n"
              "El conjunto se distribuye bajo la GNU Affero General Public License 3.0 (archivo LICENSE)."]
    for d in sorted(importlib.metadata.distributions(), key=lambda x: x.metadata["Name"].lower()):
        m = d.metadata
        if m["Name"] in NO_VAN:
            continue
        tipo = m.get("License-Expression") or (m.get("License") or "").split("\n")[0][:80] or ", ".join(
            c.split("::")[-1].strip() for c in m.get_all("Classifier") or [] if c.startswith("License")) or "ver su web"
        web = m.get("Home-page") or next((u.split(",")[-1].strip() for u in m.get_all("Project-URL") or []), "")
        textos = [Path(d.locate_file(f)) for f in d.files or [] if ".dist-info" in str(f) and Path(f).name.upper().startswith(("LICEN", "COPYING", "NOTICE", "AUTHORS"))]
        partes.append("\n".join([f"{m['Name']} {d.version}", f"Licencia: {tipo}", web, ""] +
                                [t.read_text("utf-8", "replace").strip() + "\n" for t in textos if t.is_file()]))
    partes.append(f"Python {sys.version.split()[0]}\nLicencia: PSF-2.0\nhttps://docs.python.org/3/license.html")
    return ("\n\n" + "=" * 78 + "\n\n").join(partes) + "\n"


if __name__ == "__main__":
    Path(sys.argv[1]).write_text(reunir(), "utf-8")
