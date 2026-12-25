import base64
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).parent.parent), str(Path(__file__).parent)]


class DialogosFalsos:
    def __init__(self):
        self.sig = []

    def archivos(self, *a):
        return self.sig.pop(0)

    carpeta = archivos


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("ANONIMIZADOR_DATOS", str(tmp_path / "datos"))
    monkeypatch.setenv("ANONIMIZADOR_CLAVE_PRUEBAS", base64.b64encode(b"k" * 32).decode())
    from anonimizador.api import Api
    a = Api(DialogosFalsos())
    yield a
    a._bovedas.parar()


@pytest.fixture
def papeles(tmp_path):
    import muestras as m
    r = tmp_path / "Papeles"
    (r / "Nóminas" / "2026").mkdir(parents=True)
    (r / "Contratos").mkdir()
    (r / "Nóminas" / "2026" / "Nomina_Maria_Ejemplo_Ruiz.pdf").write_bytes(m.nomina())
    (r / "Contratos" / "Contrato.docx").write_bytes(m.contrato())
    (r / "Gastos.xlsx").write_bytes(m.gastos())
    (r / "Escaneo.pdf").write_bytes(m.escaneo())
    (r / "foto.jpg").write_bytes(b"x")
    return r
