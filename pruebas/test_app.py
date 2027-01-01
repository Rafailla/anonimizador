import hashlib
import io
import json
import os
import re
import time
import zipfile
from pathlib import Path

import muestras as m
import pytest

from anonimizador.boveda import Boveda, ClaveIncorrecta, ErrorBoveda
from anonimizador.deteccion import Detector, Region, valida_dni, valida_iban
from anonimizador.formatos import ErrorFormato, abrir
from anonimizador.texto import Sustituidor

CRUDOS = ["Ejemplo", "EJEMPLO", "12345678Z", "612345678", "612 345 678", "1234567 40", "Inventada", "2100 0418", "maria@"]


def ok(r):
    assert "error" not in r, r
    return r["ok"]


def analizar(api, rels=None):
    rels = rels or [d["rel"] for d in api._servicio.seleccion["docs"]]
    ok(api.llamar("analizar", {"rels": rels}))
    for _ in range(300):
        t = ok(api.llamar("trabajo"))
        if t["progreso"]["estado"] == "listo":
            return t
        time.sleep(.1)
    raise AssertionError("no termina")


def contenido(p):
    d = Path(p).read_bytes()
    if p.endswith(".pdf"):
        doc = abrir(d, ".pdf")
        return "\n".join(t for _, t in doc.textos()) + "\n" + "\n".join(doc.doc.xref_object(x) for x in range(1, doc.doc.xref_length()))
    z = zipfile.ZipFile(io.BytesIO(d))
    return "\n".join(re.sub(r"</?[^>]*:?(?:t|r|rPr|b|i)(?: [^>]*)?/?>", "", z.read(n).decode("utf-8", "ignore")) + z.read(n).decode("utf-8", "ignore") for n in z.namelist())


def test_validadores():
    assert valida_dni("12.345.678-Z") and valida_dni("X1234567L") and not valida_dni("12345678A")
    assert valida_iban("ES91 2100 0418 4502 0005 1332") and not valida_iban("ES92 2100 0418 4502 0005 1332")


@pytest.mark.parametrize("texto,categoria,valor", [
    ("NIF: 12345678-Z", "dni", "12345678-Z"), ("CUPS ES0021000000000001AB1F fin", "cups", "ES0021000000000001AB1F"),
    ("Ref. catastral 9872023VH5797S0001WX.", "catastro", "9872023VH5797S0001WX"), ("Tel. 91 234 56 78", "telefono", "91 234 56 78"),
    ("Vive en C/ Mayor 5, 2º A, 28013 Madrid.", "direccion", "C/ Mayor 5, 2º A, 28013 Madrid"), ("Nacida el 03/04/1990", "nacimiento", "03/04/1990"),
    ("N.º de contrato: AB-123456", "referencia", "AB-123456"), ("D. Pedro Inventado García firma", "persona", "Pedro Inventado García"),
    ("coche 1234 BCD", "matricula", "1234 BCD"), ("Total 1.250,50 €", "importe", "1.250,50 €"), ("el 3 de marzo de 2026", "fecha", "3 de marzo de 2026"),
])
def test_deteccion(texto, categoria, valor):
    assert (valor, categoria) in {(h.texto, h.categoria) for h in Detector(Region()).detectar(texto)}


def test_importes_no_son_telefonos():
    hs = Detector(Region()).detectar("Base 612.345,67 y total 912.345,00 €. Líquido a percibir")
    assert not {"telefono", "persona"} & {h.categoria for h in hs}


def test_flujo_completo(api, papeles, tmp_path):
    originales = {p: p.read_bytes() for p in papeles.rglob("*") if p.is_file()}
    api._dialogos.sig = [str(papeles)]
    s = ok(api.llamar("elegir_carpeta"))
    assert len(s["docs"]) == 4 and s["saltados"] == 1
    t = analizar(api)
    por = {d["nombre"]: d for d in t["docs"]}
    assert "escaneado" in por["Escaneo.pdf"]["error"]
    pdf = por["Nomina_Maria_Ejemplo_Ruiz.pdf"]["id"]
    # la misma persona tiene la misma etiqueta en todos los documentos
    etiquetas = {v["etiqueta"] for d in t["docs"] for v in ok(api.llamar("datos_doc", {"doc": d["id"]})) if "jemplo" in v["texto"].lower() and v["categoria"] == "Nombre"}
    assert etiquetas == {"[PERSONA_1]"}
    destino = tmp_path / "Para la IA"
    destino.mkdir()
    ok(api.llamar("anadir_dato", {"doc": pdf, "texto": "noviembre de 2026"}))
    assert "error" in api.llamar("anadir_dato", {"doc": pdf, "texto": "no aparece"})
    r = ok(api.llamar("exportar", {"destino": str(destino)}))
    assert not r["fallos"] and not r["quedan"]
    assert {x["rel"] for x in r["hechos"]} == {"Papeles - preservatIAzado/" + x for x in ("Nóminas/2026/Nomina_PERSONA_1.pdf", "Contratos/Contrato.docx", "Gastos.xlsx")}
    for x in r["hechos"]:
        c = contenido(x["ruta"])
        for crudo in CRUDOS:
            assert crudo not in c, (x["rel"], crudo)
        if x["rel"].endswith(".pdf"):
            assert "Noviembre" not in c and not abrir(Path(x["ruta"]).read_bytes(), ".pdf").imagenes
    assert originales == {p: p.read_bytes() for p in papeles.rglob("*") if p.is_file()}
    # recuperar, también con el formato que añade una IA
    r = ok(api.llamar("restaurar", {"texto": r"Hola, **\[PERSONA\_1\]**: tu [DNI_1] y [ dni_1 ] y [PERSONA_99]"}))
    assert r["texto"].upper().startswith("HOLA, **MARÍA EJEMPLO RUIZ**: TU 12345678Z Y 12345678Z") and r["faltan"] == ["[PERSONA_99]"]
    crudo = (tmp_path / "datos" / "equivalencias.bin").read_bytes()
    assert b"12345678Z" not in crudo and "Ejemplo".encode() not in crudo
    # segunda exportación: no sobrescribe
    api._dialogos.sig = [str(papeles)]
    ok(api.llamar("elegir_carpeta"))
    t = analizar(api, ["Papeles/Gastos.xlsx"])
    assert ok(api.llamar("exportar", {"destino": str(destino)}))["hechos"][0]["rel"] == "Papeles - preservatIAzado/Gastos (2).xlsx"


def test_buscador(api, papeles):
    api._dialogos.sig = [str(papeles)]
    ok(api.llamar("elegir_carpeta"))
    t = analizar(api)
    i = next(d["id"] for d in t["docs"] if d["ext"] == ".pdf" and not d["error"])
    o, r = ({"tipo": "trabajo", "doc": i, "lado": x} for x in ("original", "resultado"))
    b = lambda f, t=(), c=(): ok(api.llamar("buscar", {"fuente": f, "terminos": list(t), "categorias": list(c)}))
    assert len(b(o, ["LIQUIDO"])) == 1 and b(o, ["líquido"])[0]["rects"]      # sin mayúsculas ni tildes
    assert len(b(o, c=["dni"])) == 1 and len(b(o, c=["dni", "iban"])) == 2
    assert len(b(o, ["periodo"], ["dni"])) == 2                               # palabra y tipo a la vez
    assert b(r, ["12345678Z"]) == [] and len(b(r, c=["dni"])) == 1            # en el resultado, la etiqueta
    assert ok(api.llamar("pagina", {"fuente": r, "n": 0})).startswith("data:image/png")
    suelto = {"tipo": "disco", "ruta": str(papeles / "Contratos" / "Contrato.docx")}
    assert len(b(suelto, c=["persona"])) >= 2 and ok(api.llamar("ver", {"fuente": suelto}))["secciones"]
    assert "[DNI_1]" in ok(api.llamar("texto_para_ia", {"doc": i}))


def test_varias_carpetas_seguras(api, papeles, tmp_path):
    ids = [ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": n, "clave": "una clave larga"})) for n in ("Casa", "Trabajo")]
    casa, trabajo = ids[0]["id"], ids[1]["id"]
    api._bovedas.importar(casa, [str(papeles)])
    assert [x["abierta"] for x in ok(api.llamar("estado"))["bovedas"]] == [True, True]
    f = {"tipo": "boveda", "id": casa, "ruta": "Papeles/Gastos.xlsx"}
    ok(api.llamar("ver", {"fuente": f}))
    ok(api.llamar("boveda_cerrar_todas"))
    assert "cerrada" in api.llamar("ver", {"fuente": f})["error"]  # tampoco queda en memoria
    assert "error" in api.llamar("elegir_boveda", {"id": casa})
    assert "no es correcta" in api.llamar("boveda_abrir", {"id": casa, "clave": "mala"})["error"]
    ok(api.llamar("boveda_abrir", {"id": casa, "clave": "una clave larga", "tarea": True}))
    s = ok(api.llamar("elegir_boveda", {"id": casa, "rutas": ["Papeles/Contratos"]}))
    assert [d["rel"] for d in s["docs"]] == ["Casa/Papeles/Contratos/Contrato.docx"]
    analizar(api)
    assert "error" in api.llamar("exportar", {"destino": str(tmp_path / "Casa")})  # nunca dentro de una segura
    d = tmp_path / "salida"
    d.mkdir()
    ok(api.llamar("exportar", {"destino": str(d)}))
    assert (d / "Casa - preservatIAzado/Papeles/Contratos/Contrato.docx").exists()
    assert not ok(api.llamar("estado"))["bovedas"][0]["abierta"]  # se cierra al terminar
    ok(api.llamar("boveda_recuperar", {"id": casa, "recuperacion": ids[0]["recuperacion"].lower(), "nueva": "clave nueva 123"}))
    with pytest.raises(ClaveIncorrecta):
        Boveda.abrir(tmp_path / "Casa", "una clave larga")
    assert "error" in api.llamar("boveda_recuperar", {"id": trabajo, "recuperacion": ids[0]["recuperacion"], "nueva": "clave nueva 123"})


def test_cierre_automatico(api, tmp_path):
    i = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "X", "clave": "una clave larga"}))["id"]
    g = api._bovedas
    g.revisar()
    assert i in g.abiertas
    g.abiertas[i]["uso"] -= 16 * 60
    g.ajustes["cierre_minutos"] = 0
    g.revisar(bloqueado=True)
    assert i in g.abiertas  # «Nunca»
    g.ajustes["cierre_minutos"] = 15
    g.revisar()
    assert i not in g.abiertas


def test_convertir(api, papeles):
    antes = {p.relative_to(papeles).as_posix(): p.read_bytes() for p in papeles.rglob("*") if p.is_file()}
    i = ok(api.llamar("convertir", {"origen": str(papeles), "clave": "una clave larga"}))["id"]
    while ok(api.llamar("conversion", {"id": i}))["estado"] == "en curso":
        time.sleep(.05)
    assert ok(api.llamar("conversion", {"id": i}))["estado"] == "lista"
    b = Boveda.abrir(papeles.parent / "Papeles (segura)", "una clave larga")
    assert {r: b.leer(r) for r in b.recorrer()} == antes
    (papeles / "nuevo.txt").write_text("x")
    assert "ha cambiado" in api.llamar("borrar_original", {"id": i})["error"] and papeles.exists()
    (papeles / "nuevo.txt").unlink()
    ok(api.llamar("borrar_original", {"id": i}))
    assert not papeles.exists()


def test_boveda_danada(tmp_path):
    b, _ = Boveda.crear(tmp_path / "b", "una clave larga")
    b.escribir("a.txt", b"x" * 70000)
    nodo, _ = b._archivo("a.txt")
    d = bytearray(nodo.read_bytes())
    d[40000] ^= 1
    nodo.write_bytes(d)
    with pytest.raises(ErrorBoveda):
        b.leer("a.txt")
    with pytest.raises(ErrorBoveda):
        b.leer("../a.txt")


def test_errores_claros():
    for datos, ext in [(b"nada", ".pdf"), (b"nada", ".docx"), (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"0" * 99, ".xlsx")]:
        with pytest.raises(Exception) as e:
            abrir(datos, ext)
        assert type(e.value).__name__ == "ErrorFormato"


def test_pdf_girado():
    import pymupdf
    d = pymupdf.open(stream=m.nomina())
    d[0].set_rotation(90)
    s = Sustituidor([("12345678Z", "[DNI_1]")])
    r = abrir(abrir(d.tobytes(), ".pdf").anonimizar(s), ".pdf")
    assert not r.restos(s) and "[DNI_1]" in r.textos()[0][1] and "Periodo" in r.textos()[0][1]


def test_empresa_no_es_persona():
    hs = Detector(Region()).detectar("Empresa\nTalleres Ficticios, S. L.\nDNI")
    assert [(h.texto, h.categoria) for h in hs] == [("Talleres Ficticios, S. L.", "empresa")]


def test_proteger_de_la_ia(api, tmp_path, monkeypatch):
    import json

    from anonimizador import aviso_ia
    f = tmp_path / ".claude" / "settings.json"
    monkeypatch.setattr(aviso_ia, "ruta_ajustes", lambda: f)
    assert "error" in api.llamar("bloquear_claude_code")
    ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "Casa (vieja)", "clave": "una clave larga"}))
    f.parent.mkdir()
    f.write_text(json.dumps({"model": "x", "permissions": {"allow": ["Bash(ls)"], "deny": ["Read(./.env)"]}}))
    x = ok(api.llamar("aviso_ia"))
    assert str((tmp_path / "Casa (vieja)").resolve()) in x["instrucciones"] and len(x["faltan"]) == 2
    assert ok(api.llamar("bloquear_claude_code")) == 2 and ok(api.llamar("bloquear_claude_code")) == 0
    d = json.loads(f.read_text())
    assert d["model"] == "x" and d["permissions"]["allow"] == ["Bash(ls)"] and d["permissions"]["deny"][0] == "Read(./.env)"
    assert d["permissions"]["deny"][1].startswith("Read(//") and d["permissions"]["deny"][1].endswith("/Casa ?vieja?/**)")
    ok(api.llamar("desbloquear_claude_code"))
    assert json.loads(f.read_text())["permissions"]["deny"] == ["Read(./.env)"]
    f.write_text("{ roto")
    assert "error" in api.llamar("bloquear_claude_code") and f.read_text() == "{ roto"
    assert aviso_ia.reglas([{"ruta": "C:\\Users\\ana\\Casa"}])[0] == "Read(//c/Users/ana/Casa/**)"


@pytest.mark.parametrize("texto", ["Colegio San José", "Hospital Virgen del Rocío", "Consejería de Educación", "Titular: Banco Santander", "Certificado de Retenciones",
                                   "Horario de Atención", "Santiago de Compostela", "El Hospital Clínico San Carlos", "Colegio Miguel Hernández"])
def test_instituciones_y_palabras_no_son_personas(texto):
    assert "persona" not in {h.categoria for h in Detector(Region()).detectar(texto)}


@pytest.mark.parametrize("texto,nombre", [
    ("La empresa Telefónica comunicó a Pedro Sánchez Lara la baja.", "Pedro Sánchez Lara"), ("Banco Santander Laura Gómez Prieto", "Laura Gómez Prieto"),
    ("Colegio San José Nerea Olmo Prado", "Nerea Olmo Prado"), ("Firmado por Wei Zhang", "Wei Zhang"), ("Nombre: Popescu Ionescu", "Popescu Ionescu")])
def test_nombres_junto_a_instituciones(texto, nombre):
    assert nombre in {h.texto for h in Detector(Region()).detectar(texto) if h.categoria == "persona" and not h.flojo}


def test_institucion_se_queda_y_la_carpeta_se_cierra(api, tmp_path):
    (tmp_path / "Notas").mkdir()
    (tmp_path / "Notas" / "a.txt").write_text("Laura Gómez Prieto estudió en el Colegio San José.\nLa tutora habló con José.\nFirmado: Miguel Hernández Gil, del Colegio Miguel Hernández Gil", "utf-8")
    i = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "S", "clave": "una clave larga"}))["id"]  # abierta a mano
    api._bovedas.importar(i, [str(tmp_path / "Notas")])
    ok(api.llamar("elegir_boveda", {"id": i}))
    analizar(api)
    (tmp_path / "salida").mkdir()
    r = ok(api.llamar("exportar", {"destino": str(tmp_path / "salida")}))
    copia = Path(r["hechos"][0]["ruta"]).read_text("utf-8")
    assert "Colegio San José" in copia and "habló con José" not in copia and "Laura" not in copia
    assert "Hernández" not in copia  # el nombre completo de una persona se oculta también dentro de una institución
    assert r["cerradas"] == ["S"] and not ok(api.llamar("estado"))["bovedas"][0]["abierta"]


@pytest.mark.parametrize("texto,categoria,valor", [
    ("NRT: L-123456-X", "nrt", "L-123456-X"), ("Número CASS: 123456A", "seg_social", "123456A"), ("Telèfon: 812 345", "telefono", "812 345"),
    ("+376 345 678", "telefono", "+376 345 678"), ("Matrícula: L1234", "matricula", "L1234"), ("Data de naixement: 12 de març de 1988", "nacimiento", "12 de març de 1988"),
    ("Carrer Prat de la Creu, 59-65, 3r 2a, AD500 Andorra la Vella", "direccion", "Carrer Prat de la Creu, 59-65, 3r 2a, AD500 Andorra la Vella"),
    ("Compte: AD12 0001 2030 2003 5910 0100", "iban", "AD12 0001 2030 2003 5910 0100"), ("Passaport núm.: AAB123456", "pasaporte", "AAB123456"),
    ("Treballador: Meritxell Riba i Font", "persona", "Meritxell Riba i Font"), ("D'una part, Marc Vilarrubla Escalé, major d'edat", "persona", "Marc Vilarrubla Escalé"),
    ("Comú d'Escaldes-Engordany", "institucion", "Comú d'Escaldes-Engordany"), ("DNI 12345678Z", "dni", "12345678Z")])
def test_andorra(texto, categoria, valor):
    assert (valor, categoria) in {(h.texto, h.categoria) for h in Detector(Region("ad")).detectar(texto)}


@pytest.mark.parametrize("texto", ["REBUT DE SALARI", "Total meritacions", "Sant Julià de Lòria", "Caixa Andorrana de Seguretat Social", "Titular: Crèdit Andorrà", "Pla de Pensions"])
def test_andorra_no_son_personas(texto):
    assert "persona" not in {h.categoria for h in Detector(Region("ad")).detectar(texto)}


def test_cambiar_pais_y_marcas(api, tmp_path):
    f = tmp_path / "carta.txt"
    f.write_text("NRT F-123456-Z. Escriu Laia Farràs, del Comú d'Ordino.\nTorna a sortir Ordino i també xoriguer i Xoriguer.", "utf-8")
    assert "error" in api.llamar("cambiar_pais", {"pais": "../es"})
    r = ok(api.llamar("cambiar_pais", {"pais": "ad"}))
    assert r["ajustes"]["region"] == "ad" and "nrt" in {c["id"] for c in r["categorias"]}
    api._dialogos.sig = [[str(f)]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    assert "Guarda o descarta" in api.llamar("cambiar_pais", {"pais": "es"})["error"]
    ver = lambda lado: ok(api.llamar("ver", {"fuente": {"tipo": "trabajo", "doc": "0", "lado": lado}}))["marcas"]
    clases = lambda lado: [m["clase"] for m in ver(lado)]
    assert clases("original") == clases("resultado") == ["dato", "dato", "sugerido"]
    ok(api.llamar("anadir_dato", {"doc": "0", "texto": "xoriguer"}))  # todas las repeticiones
    assert clases("original") == clases("resultado") == ["dato", "dato", "sugerido", "dato", "dato"]
    assert next(x for x in ok(api.llamar("datos_doc", {"doc": "0"})) if x["texto"] == "xoriguer")["otros"] == 0
    ok(api.llamar("cambiar_dato", {"clave": ver("original")[2]["clave"], "activo": True}))
    assert clases("original")[2] == "dato"


def test_palabras_del_pdf(api, papeles):
    api._dialogos.sig = [[str(papeles / "Nóminas" / "2026" / "Nomina_Maria_Ejemplo_Ruiz.pdf")]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    ps = ok(api.llamar("palabras", {"fuente": {"tipo": "trabajo", "doc": "0", "lado": "original"}, "n": 0}))
    assert "12345678Z" in [p[0] for p in ps] and all(0 <= x <= 100 for p in ps for x in p[1:])


def test_explorador(api, tmp_path):
    i = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "S", "clave": "una clave larga"}))["id"]
    g, b = api._bovedas, api._bovedas.boveda(i)
    nueva = lambda ruta, nombre: api.llamar("boveda_crear_carpeta", {"id": i, "ruta": ruta, "nombre": nombre})
    mover = lambda rutas, destino: api.llamar("boveda_mover", {"id": i, "rutas": rutas, "destino": destino})
    assert ok(nueva("", " Médico ")) == "Médico"
    ok(nueva("Médico", "2026"))
    ok(nueva("", "Largo " + "x" * 110))  # nombre cifrado que pasa del límite
    assert "Ya existe" in nueva("", "Médico")["error"]
    for malo in ("", "a/b", "..", "fin."):
        assert "error" in nueva("", malo)
    b.escribir("Médico/2026/a.txt", b"uno" * 20000)
    b.escribir("suelto.txt", b"dos")
    # mover varios, con subcarpetas vacías
    ok(nueva("Médico/2026", "Vacía"))
    largo = "Largo " + "x" * 110
    assert ok(mover(["Médico", "suelto.txt"], largo)) == 2
    assert b.leer(f"{largo}/Médico/2026/a.txt") == b"uno" * 20000 and b.leer(f"{largo}/suelto.txt") == b"dos"
    assert sorted(ok(api.llamar("boveda_carpetas", {"id": i}))) == sorted([largo, f"{largo}/Médico", f"{largo}/Médico/2026", f"{largo}/Médico/2026/Vacía"])
    assert "sí misma" in mover([largo], f"{largo}/Médico")["error"]
    b.escribir("suelto.txt", b"tres")
    assert "Ya existe" in mover(["suelto.txt"], largo)["error"] and b.leer("suelto.txt") == b"tres"
    # cambiar nombre, también solo mayúsculas
    ren = lambda ruta, nombre: api.llamar("boveda_renombrar", {"id": i, "ruta": ruta, "nombre": nombre})
    assert ok(ren("suelto.txt", "Suelto.txt")) == "Suelto.txt" and not b.existe("suelto.txt")
    ok(ren(largo, "Corto"))
    assert b.leer("Corto/Médico/2026/a.txt") == b"uno" * 20000
    # se vuelve a abrir desde cero y no quedan restos cifrados sueltos
    b2 = Boveda.abrir(tmp_path / "S", "una clave larga")
    assert sorted(b2.recorrer()) == ["Corto/Médico/2026/a.txt", "Corto/suelto.txt", "Suelto.txt"]
    assert sum(1 for _ in (tmp_path / "S" / "d").glob("*/*")) == 5
    ok(api.llamar("boveda_borrar", {"id": i, "rutas": ["Corto", "Suelto.txt"]}))
    assert b.listar() == []


def test_mover_no_pierde_nada(api, tmp_path):
    i = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "S", "clave": "una clave larga"}))["id"]
    b = api._bovedas.boveda(i)
    b.escribir("A/bien.txt", b"1")
    b.escribir("A/mal.txt", b"x" * 5000)
    nodo, _ = b._archivo("A/mal.txt")
    sano = nodo.read_bytes()
    nodo.write_bytes(sano[:-3] + b"abc")
    ren = lambda: api.llamar("boveda_renombrar", {"id": i, "ruta": "A", "nombre": "B"})
    assert "dañado" in ren()["error"] and [x[0] for x in b.listar()] == ["A"] and b.leer("A/bien.txt") == b"1"
    nodo.write_bytes(sano)
    ajeno = nodo.with_name(nodo.stem + " (copia de OneDrive).c9r")
    ajeno.write_bytes(sano)
    assert "sincronizar" in ren()["error"] and ajeno.exists() and [x[0] for x in b.listar()] == ["A"]
    ajeno.unlink()
    ok(ren())
    # un documento en revisión no se mueve ni se borra
    b.escribir("B/carta.txt", "Escribe Laura Gómez Prieto.".encode())
    ok(api.llamar("elegir_boveda", {"id": i, "rutas": ["B/carta.txt"]}))
    analizar(api)
    assert "en revisión" in ren_b(api, i)["error"] and "en revisión" in api.llamar("boveda_borrar", {"id": i, "rutas": ["B"]})["error"]
    # añadir una carpeta vacía también la crea
    (tmp_path / "Vacía" / "Dentro").mkdir(parents=True)
    api._bovedas.importar(i, [str(tmp_path / "Vacía")], "B")
    assert "B/Vacía/Dentro" in api._bovedas.carpetas(i)


@pytest.mark.parametrize("texto", ["es91 2100 0418 4502 0005 1332", "ES91  2100  0418  4502  0005  1332", "ES91 2100 0418 4502 0005\n1332", "IBAN\nES91 2100\n0418 4502 0005 1332",
                                   "ES12 3456 7890 1234 5678 9012", "es91 2100 0418 4502 0005 1333", "ad12 0001 2030 2003 5910 0100"])
def test_iban_escrito_de_otras_formas(texto):
    hs = [h for h in Detector(Region("es")).detectar(texto) if h.categoria == "iban"]
    assert len(hs) == 1 and len(re.sub(r"\s", "", hs[0].texto)) == 24


def test_iban_partido_no_queda_a_la_vista(api, tmp_path):
    f = tmp_path / "recibo.txt"
    f.write_text("Cuenta ES91 2100 0418 4502 0005 1332 de cargo.\nOtra vez: es9121000418450200051332", "utf-8")
    api._dialogos.sig = [[str(f)]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    assert all(x["activo"] for x in ok(api.llamar("datos_doc", {"doc": "0"})) if "IBAN" in x["categoria"])
    t = ok(api.llamar("texto_para_ia", {"doc": "0"}))
    assert "2100" not in t and t.count("[IBAN_") == 2


def test_guia(api, monkeypatch):
    g = ok(api.llamar("guia"))
    for s in g["secciones"]:
        assert s["que"] and s["filas"] and all(f in g["fuentes"] for f in s["fuentes"])
        assert all(f["nombre"] and f["atencion"] and (f["riesgo"] or f["partido"]) for f in s["filas"])
    assert all(u.startswith("https://") for _, u in g["fuentes"].values())
    abiertas = []
    monkeypatch.setattr("webbrowser.open", abiertas.append)
    ok(api.llamar("abrir_fuente", {"id": "aepd_agentes"}))
    assert "error" in api.llamar("abrir_fuente", {"id": "https://otra.web"}) and len(abiertas) == 1


def test_carpeta_de_copias(api, tmp_path, monkeypatch):
    i = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "S", "clave": "una clave larga"}))["id"]
    (tmp_path / "Copias").mkdir()
    (tmp_path / "S" / "dentro").mkdir()
    api._dialogos.sig = [str(tmp_path / "S" / "dentro"), str(tmp_path / "Copias")]
    assert "carpeta normal" in api.llamar("boveda_copias", {"id": i})["error"]
    assert ok(api.llamar("boveda_copias", {"id": i}))
    b = ok(api.llamar("estado"))["bovedas"][0]
    assert b["copias"] == str(tmp_path / "Copias") and b["copias_existe"]
    abiertas = []
    monkeypatch.setattr("subprocess.Popen", lambda x: abiertas.append(str(x).replace("\\\\", "\\")))
    ok(api.llamar("mostrar", {"ruta": b["copias"]}))
    assert str(tmp_path / "Copias") in abiertas[0]
    ok(api.llamar("boveda_copias", {"id": i, "quitar": True}))
    assert "No lo encuentro" in api.llamar("mostrar", {"ruta": b["copias"] + " no"})["error"]
    assert ok(api.llamar("estado"))["bovedas"][0]["copias"] == ""


def test_copias_con_nombre_propio(api, tmp_path):
    r = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "Casa", "clave": "una clave larga", "copias": "Casa - preservatIAzado"}))
    p = tmp_path / "Casa - preservatIAzado"
    assert p.is_dir() and not r["aviso"] and ok(api.llamar("estado"))["bovedas"][0]["copias"] == str(p)
    r = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "Otra", "clave": "una clave larga", "copias": "Casa"}))
    assert r["recuperacion"] and "Ya hay algo" in r["aviso"]
    i = r["id"]
    s = ok(api.llamar("boveda_propuesta_copias", {"id": i}))
    assert s == {"donde": str(tmp_path), "nombre": "Otra - preservatIAzado"}
    assert "Ya hay algo" in api.llamar("boveda_crear_copias", {"id": i, "donde": str(tmp_path), "nombre": p.name})["error"]
    assert "carpeta segura" in api.llamar("boveda_crear_copias", {"id": i, "donde": str(tmp_path / "Casa"), "nombre": "x"})["error"]
    assert ok(api.llamar("boveda_crear_copias", {"id": i, "donde": str(tmp_path), "nombre": "Para mi IA"})) == str(tmp_path / "Para mi IA")


def test_etiqueta_copiada_no_pasa_a_otra_persona(api, tmp_path):
    from anonimizador.almacen import Secretos
    f = tmp_path / "a.txt"
    f.write_text("NIF: 12345678-Z", "utf-8")
    api._dialogos.sig = [[str(f)]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    t = ok(api.llamar("texto_para_ia", {"doc": "0"}))
    otro = Secretos()
    assert "12345678-Z" in otro.restaurar(t)[0]
    otro.borrar_equivalencias()
    assert otro.etiqueta("87654321X", "dni", "DNI") not in t and otro.restaurar(t)[1]


def test_importar_salta_carpetas_seguras(api, tmp_path):
    p = tmp_path / "Papeles"
    p.mkdir()
    (p / "a.txt").write_text("hola", "utf-8")
    i = ok(api.llamar("boveda_crear", {"donde": str(p), "nombre": "S", "clave": "una clave larga"}))["id"]
    assert api._bovedas.importar(i, [str(p)]) == 1
    assert [x["nombre"] for x in ok(api.llamar("boveda_listar", {"id": i, "ruta": "Papeles"}))] == ["a.txt"]


def test_copia_no_se_mezcla_con_lo_original(api, tmp_path):
    f = tmp_path / "carta.txt"
    f.write_text("NIF: 12345678-Z", "utf-8")
    r = ok(api.llamar("boveda_crear", {"donde": str(tmp_path), "nombre": "Casa", "clave": "una clave larga", "copias": "Mis copias"}))
    api._bovedas.importar(r["id"], [str(f)])
    api._dialogos.sig = [[str(f)]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    assert ok(api.llamar("exportar", {"destino": str(tmp_path)}))["hechos"][0]["rel"] == "carta - preservatIAzado.txt"
    for destino, sale in ((tmp_path, "Casa - preservatIAzado/carta.txt"), (tmp_path / "Mis copias", "carta.txt")):
        ok(api.llamar("boveda_abrir", {"id": r["id"], "clave": "una clave larga"}))
        ok(api.llamar("elegir_boveda", {"id": r["id"]}))
        analizar(api)
        x = ok(api.llamar("exportar", {"destino": str(destino)}))
        assert x["hechos"][0]["rel"] == sale and not x["fallos"]
        assert "[DNI_1]" in ok(api.llamar("texto_para_ia", {"doc": "0"}))  # con la carpeta ya cerrada
    assert not [p for p in (tmp_path / "Casa").rglob("*.txt")]


@pytest.mark.parametrize("cod", ["utf-16", "utf-16-le"])
def test_texto_utf16(cod):
    datos = "NIF: 12345678-Z".encode(cod)
    d = abrir(datos, ".txt")
    s = Sustituidor([("12345678-Z", "[DNI_1]")])
    assert d.bloqueo if cod == "utf-16-le" else (d.restos(s) and not abrir(d.anonimizar(s), ".txt").restos(s))


def test_texto_para_ia_con_dato_partido(api, tmp_path):
    f = tmp_path / "a.txt"
    f.write_text("Cuenta ES91 2100 0418 4502\n0005 1332 fin", "utf-8")
    api._dialogos.sig = [[str(f)]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)
    assert "2100" not in ok(api.llamar("texto_para_ia", {"doc": "0"}))
    assert "sin guardar" in api.llamar("borrar_equivalencias")["error"]


def test_arranca_con_ajustes_rotos(tmp_path, monkeypatch):
    from anonimizador.api import Api
    monkeypatch.setenv("ANONIMIZADOR_DATOS", str(tmp_path))
    monkeypatch.setenv("ANONIMIZADOR_CLAVE_PRUEBAS", "a" * 43 + "=")
    for malo in ("[]", '{"region": "zz", "cierre_minutos": "x", "bovedas": [1]}', "{"):
        (tmp_path / "ajustes.json").write_text(malo, "utf-8")
        a = Api()
        assert ok(a.llamar("inicio"))["ajustes"]["cierre_minutos"] == 15
        a._bovedas.parar()


def _libro(tmp_path, nombre, hacer):
    openpyxl = pytest.importorskip("openpyxl")
    w = openpyxl.Workbook()
    hacer(w)
    w.save(tmp_path / nombre)
    return openpyxl, (tmp_path / nombre).read_bytes()


def test_excel_sigue_sano_al_ocultar_un_numero_corto(tmp_path):
    def hacer(w):
        for i in range(1, 20):
            w.active.append([i, "texto", f"=A{i}+12"])
        w.active["B12"] = "piso 12"
    openpyxl, datos = _libro(tmp_path, "a.xlsx", hacer)
    s = Sustituidor([("12", "[OCULTO_1]")])
    copia = abrir(datos, ".xlsx").anonimizar(s)
    assert not abrir(copia, ".xlsx").restos(s)
    h = openpyxl.load_workbook(io.BytesIO(copia)).active
    assert h["B12"].value == "piso [OCULTO_1]" and h["A12"].value == "[OCULTO_1]" and h["C3"].value == "=A3+12" and h["A13"].value == 13


def test_excel_partes_poco_visibles(tmp_path):
    def hacer(w):
        w.active.title = "Ana Ruiz Gil"
        w.create_sheet("Ruiz")["A1"] = 5
        w.active["A1"] = 4539578763621486
        w.active["A1"].number_format = "0"
        w.active.cell(2, 70, "DNI 12345678Z")
        w.active["A2"] = "='Ana Ruiz Gil'!A1+Ruiz!A1"
        w.active.oddHeader.center.text = "Ana Ruiz Gil"
    openpyxl, datos = _libro(tmp_path, "b.xlsx", hacer)
    d = abrir(datos, ".xlsx")
    todo = "\n".join(d.unidades())
    assert "4539578763621486" in todo and "12345678Z" in todo and todo.count("Ana Ruiz Gil") >= 2
    s = Sustituidor([("Ana Ruiz Gil", "[PERSONA_1]"), ("Ruiz", "[PERSONA_1]"), ("12345678Z", "[DNI_1]")])
    copia = d.anonimizar(s)
    assert not abrir(copia, ".xlsx").restos(s)
    w = openpyxl.load_workbook(io.BytesIO(copia))
    assert w.sheetnames == ["PERSONA_1", "PERSONA_1 (2)"] and w.worksheets[0]["A2"].value == "='PERSONA_1'!A1+'PERSONA_1 (2)'!A1"
    assert w.worksheets[0].oddHeader.center.text == "[PERSONA_1]"


def test_pdf_con_un_numero_corto():
    import pymupdf
    p = pymupdf.open()
    p.new_page(width=595, height=842).insert_text((50, 50), "Sala 595 y sala 10")
    s = Sustituidor([("595", "[OCULTO_1]"), ("10", "[OCULTO_2]")])
    antes = abrir(p.tobytes(), ".pdf")
    assert antes.restos(s)
    assert not abrir(antes.anonimizar(s), ".pdf").restos(s)


def test_texto_disfrazado_y_columnas():
    with pytest.raises(ErrorFormato):
        abrir(b"%PDF-1.7", ".txt")
    h = {x.texto for x in Detector(Region()).detectar("id;nombre;apellidos\n1;Iker;Delgado Pinto\n2;Ana;zubiaurre etxeandia") if x.categoria == "persona"}
    assert {"Delgado Pinto", "zubiaurre etxeandia"} <= h


def test_el_modelo_carga_sin_abrir_antes_un_pdf():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-c", "from anonimizador.deteccion import *; assert Detector(Region()).modelo()"], cwd=Path(__file__).parent.parent)
    assert r.returncode == 0


def test_borrar_original_a_medias_y_extraer(api, tmp_path, monkeypatch):
    c = tmp_path / "Mis cosas"
    c.mkdir()
    (c / "a.txt").write_text("a")
    (c / "b.txt").write_text("b")
    i = ok(api.llamar("convertir", {"origen": str(c), "clave": "una clave larga"}))["id"]
    while ok(api.llamar("conversion", {"id": i}))["estado"] == "en curso":
        time.sleep(.05)
    (c / "a.txt").chmod(0o444)
    real = Path.unlink
    monkeypatch.setattr(Path, "unlink", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError()) if p.name == "b.txt" else real(p, *a, **k))
    assert "b.txt" in api.llamar("borrar_original", {"id": i})["error"] and [x.name for x in c.iterdir()] == ["b.txt"]
    monkeypatch.undo()
    monkeypatch.setenv("ANONIMIZADOR_DATOS", str(tmp_path / "datos"))
    ok(api.llamar("borrar_original", {"id": i}))
    assert not c.exists()
    api._dialogos.sig = [str(tmp_path / "Mis cosas (segura)")]
    assert "carpeta segura" in api.llamar("boveda_extraer", {"id": i, "rutas": ["a.txt"]})["error"]


def ren_b(api, i):
    return api.llamar("boveda_mover", {"id": i, "rutas": ["B/carta.txt"], "destino": ""})


def _tres_cartas(api, tmp_path, textos):
    fs = []
    for n, t in enumerate(textos):
        fs.append(tmp_path / f"carta{n}.txt")
        fs[-1].write_text(t, "utf-8")
    api._dialogos.sig = [[str(f) for f in fs]]
    ok(api.llamar("elegir_archivos"))
    analizar(api)


def _claro(api, i):
    return api._servicio.texto_para_ia(i)


def test_lo_ocultado_a_mano_se_recuerda(api, tmp_path):
    _tres_cartas(api, tmp_path, ["El proyecto Xoriguer sigue.", "Hablamos de xoriguer ayer."])
    assert ok(api.llamar("anadir_dato", {"doc": "0", "texto": "Xoriguer"}))["recordado"]
    assert "origuer" not in _claro(api, "0") + _claro(api, "1")
    etiqueta = next(x for x in ok(api.llamar("datos_doc", {"doc": "1"})) if x["texto"] == "Xoriguer")["etiqueta"]
    ok(api.llamar("descartar"))
    _tres_cartas(api, tmp_path, ["Otra vez Xoriguer aquí."])
    assert etiqueta in _claro(api, "0")
    # Lo que ya estaba en la lista no se olvida al dejarlo visible una vez
    d = next(x for x in ok(api.llamar("datos_doc", {"doc": "0"})) if x["texto"] == "Xoriguer")
    assert ok(api.llamar("cambiar_dato", {"clave": d["clave"], "activo": False}))["mi_lista"] == ["Xoriguer"]


def test_ocultar_solo_en_un_documento(api, tmp_path):
    _tres_cartas(api, tmp_path, ["El proyecto Xoriguer sigue.", "Hablamos de Xoriguer ayer."])
    r = ok(api.llamar("anadir_dato", {"doc": "0", "texto": "Xoriguer", "solo": True}))
    assert not r["recordado"] and r["mi_lista"] == []
    assert "Xoriguer" not in _claro(api, "0") and "Xoriguer" in _claro(api, "1")
    destino = tmp_path / "copias"
    destino.mkdir()
    assert len(ok(api.llamar("exportar", {"destino": str(destino)}))["hechos"]) == 2
    t = {p.name[:6]: p.read_text("utf-8") for p in destino.rglob("*.txt")}
    assert "Xoriguer" not in t["carta0"] and "Xoriguer" in t["carta1"]


def test_deshacer_olvida_lo_recordado(api, tmp_path):
    _tres_cartas(api, tmp_path, ["El proyecto Xoriguer sigue."])
    ok(api.llamar("anadir_dato", {"doc": "0", "texto": "Xoriguer"}))
    d = next(x for x in ok(api.llamar("datos_doc", {"doc": "0"})) if x["texto"] == "Xoriguer")
    assert ok(api.llamar("cambiar_dato", {"clave": d["clave"], "activo": False}))["mi_lista"] == []
    assert not ok(api.llamar("anadir_dato", {"doc": "0", "texto": "El"}))["recordado"]


def test_mi_lista_no_parte_datos_largos(api, tmp_path):
    ok(api.llamar("guardar_mi_lista", {"palabras": ["López"]}))
    _tres_cartas(api, tmp_path, ["Firma Ana López García en Madrid. Vive en Calle López, 12. Correo ana.lopez@x.es. Vino López."])
    s = _claro(api, "0")
    assert not any(x in s for x in ("Ana", "García", "López", "Calle", "ana.", "@x.es")), s


@pytest.mark.parametrize("quien", ["MARÍA EJEMPLO RUIZ", "Koldo Zubiaurre"])
def test_una_ficha_vertical_no_es_una_columna(quien):
    t = f"Empresa\tTalleres Ficticios\nTrabajadora\t{quien}\nDNI\t12345678Z\nDomicilio\tCalle Inventada, 12\nPeriodo\tNoviembre de 2026\nTotal devengado\t2.000,00"
    h = {x.texto for x in Detector(Region()).detectar(t) if x.categoria == "persona"}
    assert quien in h and not h & {"DNI", "Domicilio", "Periodo", "Total devengado"}, h


def test_el_qr_lleva_a_la_web_oficial():
    import pymupdf
    from anonimizador.api import WEB_CRYPTOMATOR
    svg = (Path(__file__).parent.parent / "anonimizador" / "ui" / "qr-cryptomator.svg").read_bytes()
    with pymupdf.open(stream=svg, filetype="svg") as d:
        pix = d[0].get_pixmap(matrix=pymupdf.Matrix(8, 8), colorspace=pymupdf.csGRAY)
    leido = pymupdf.mupdf.fz_decode_barcode_from_pixmap2(pix.this, 0)
    assert WEB_CRYPTOMATOR in str(leido)


def test_anonimizar_texto_sin_documento(api, tmp_path):
    assert "error" in api.llamar("elegir_texto", {"texto": "  \n "})
    original = "Hola:\n\nSoy María Ejemplo Ruiz,  DNI 12345678Z.\n\tUn saludo\n"
    antes = {p for p in tmp_path.rglob("*") if p.is_file() and p.name != "equivalencias.bin"}
    s = ok(api.llamar("elegir_texto", {"texto": original}))
    assert s["texto"] and "María" not in str(s)
    analizar(api)
    assert api._servicio.pendientes()
    r = ok(api.llamar("texto_para_ia", {"doc": "0"}))
    assert "María" not in r and "12345678Z" not in r
    assert api._secretos.restaurar(r)[0] == original
    assert not api._servicio.pendientes()  # ya copiado
    ok(api.llamar("anadir_dato", {"doc": "0", "texto": "saludo"}))
    assert api._servicio.pendientes()  # ha cambiado desde la copia
    ok(api.llamar("descartar"))
    assert ok(api.llamar("seleccion")) is None
    assert {p for p in tmp_path.rglob("*") if p.is_file() and p.name != "equivalencias.bin"} == antes


def _explorable(api, tmp_path):
    casa, papeles, otra = (tmp_path / x for x in ("sitio", "Papeles", "Otra"))
    for c in (casa, papeles, otra, papeles / "Dentro" / "Vacía"):
        c.mkdir(parents=True, exist_ok=True)
    (papeles / "Dentro" / "carta.txt").write_text("Hola", "utf-8")
    (papeles / "nota.txt").write_text("original", "utf-8")
    (papeles / ".oculto").write_text("x", "utf-8")
    i = api._bovedas.crear(casa, "Casa", "una clave larga")[0]
    copias = api._bovedas.crear_copias(i, str(tmp_path), "Para la IA")
    return i, casa, papeles, otra, Path(copias)


def test_explorador_lista_carpetas_normales_y_reconoce_las_seguras(api, tmp_path):
    i, casa, papeles, _, copias = _explorable(api, tmp_path)
    r = api.llamar("listar", {"ruta": str(papeles)})["ok"]
    assert {(x["nombre"], x["tipo"], x["visible"]) for x in r["xs"]} == {("Dentro", "carpeta", False), ("nota.txt", "archivo", True)}
    assert r["partes"][-1] == {"nombre": "Papeles", "ruta": str(papeles)} and not r["copias"]
    segura = api.llamar("listar", {"ruta": str(casa)})["ok"]["xs"][0]
    assert segura["tipo"] == "segura" and segura["id"] == i
    assert api.llamar("listar", {"ruta": str(copias)})["ok"]["copias"]
    assert "cifrada" in api.llamar("listar", {"ruta": segura["ruta"]})["error"]
    assert "error" in api.llamar("listar", {"ruta": str(tmp_path / "no")}) and "error" in api.llamar("listar", {"ruta": "."})
    assert api.llamar("crear_carpeta", {"ruta": str(papeles), "nombre": "Nueva"}) == {"ok": "Nueva"}
    assert "Ya existe" in api.llamar("crear_carpeta", {"ruta": str(papeles), "nombre": "Nueva"})["error"]
    assert "error" in api.llamar("crear_carpeta", {"ruta": segura["ruta"], "nombre": "x"})


def test_pegar_copia_sin_mover_ni_sobrescribir(api, tmp_path):
    i, _, papeles, otra, _ = _explorable(api, tmp_path)
    b = api._bovedas.boveda(i)
    pegar = lambda o, d: api.llamar("pegar", {"origen": o, "destino": d})
    disco, segura, a_otra, a_casa = {"tipo": "disco", "rutas": [str(papeles / "nota.txt"), str(papeles / "Dentro")]}, {"tipo": "boveda", "id": i}, {"tipo": "disco", "ruta": str(otra)}, {"tipo": "boveda", "id": i, "ruta": ""}
    assert pegar(disco, a_otra) == {"ok": 2} and pegar(disco, a_otra) == {"ok": 2}
    assert (otra / "nota (2).txt").read_text("utf-8") == "original" and (otra / "Dentro" / "Vacía").is_dir() and (otra / "Dentro (2)" / "carta.txt").exists()
    assert (papeles / "nota.txt").exists() and (papeles / "Dentro" / "carta.txt").exists()
    assert "sí misma" in pegar({"tipo": "disco", "rutas": [str(papeles)]}, {"tipo": "disco", "ruta": str(papeles / "Dentro")})["error"]
    assert pegar(disco, a_casa) == {"ok": 2} and b.leer("Dentro/carta.txt") == b"Hola"
    assert pegar(segura | {"rutas": ["Dentro", "nota.txt"]}, a_casa) == {"ok": 2} and b.leer("Dentro (2)/carta.txt") == b"Hola" and b.leer("nota (2).txt") == b"original"
    assert "sí misma" in pegar(segura | {"rutas": ["Dentro"]}, a_casa | {"ruta": "Dentro/Vacía"})["error"]
    assert pegar(segura | {"rutas": ["nota.txt"]}, a_otra) == {"ok": 1} and (otra / "nota (3).txt").exists()
    api._bovedas.cerrar(i)
    assert "cerrada" in pegar(segura | {"rutas": ["nota.txt"]}, a_otra)["error"]


def test_en_la_carpeta_de_copias_no_entran_originales(api, tmp_path):
    i, _, papeles, otra, copias = _explorable(api, tmp_path)
    api._bovedas.importar(i, [str(papeles / "nota.txt")])
    (copias / "hecha.txt").write_text("[PERSONA_1]", "utf-8")
    pegar = lambda o, d: api.llamar("pegar", {"origen": o, "destino": {"tipo": "disco", "ruta": str(d)}})
    for o in ({"tipo": "disco", "rutas": [str(papeles / "nota.txt")]}, {"tipo": "boveda", "id": i, "rutas": ["nota.txt"]}, {"tipo": "disco", "rutas": [str(copias / "hecha.txt"), str(papeles / "nota.txt")]}):
        assert "copias anónimas" in pegar(o, copias)["error"]
    assert [p.name for p in copias.iterdir()] == ["hecha.txt"]
    assert "error" in api._importar_soltados({"tipo": "disco", "ruta": str(copias)}, [str(papeles / "nota.txt")])
    assert pegar({"tipo": "disco", "rutas": [str(copias / "hecha.txt")]}, copias) == {"ok": 1}
    assert pegar({"tipo": "disco", "rutas": [str(copias / "hecha.txt")]}, otra) == {"ok": 1}


def test_accesos_directos_existen(api):
    r = api.llamar("accesos")["ok"]
    assert r and all(Path(x["ruta"]).is_absolute() and x["nombre"] for x in r)


@pytest.fixture
def cubo(tmp_path, monkeypatch):
    """Papelera de mentira: las pruebas no ensucian la del equipo."""
    from anonimizador import papelera
    c = tmp_path / "cubo"
    c.mkdir()
    monkeypatch.setattr(papelera, "enviar", lambda p: Path(p).rename(c / Path(p).name))
    return c


def test_borrar_en_carpeta_normal_va_a_la_papelera(api, tmp_path, cubo, monkeypatch):
    from anonimizador import explorador, papelera
    i, casa, papeles, otra, copias = _explorable(api, tmp_path)
    borrar = lambda *r: api.llamar("borrar", {"rutas": [str(x) for x in r]})
    assert borrar(papeles / "nota.txt", papeles / "Dentro") == {"ok": 2}
    assert (cubo / "nota.txt").read_text("utf-8") == "original" and (cubo / "Dentro" / "carta.txt").exists()
    # lo que no se toca: segura, lo que la contiene, su interior, las copias, el sistema y la carpeta personal
    segura = Path(api._bovedas._info(i)["ruta"])
    for x in (segura, casa, segura / "d", copias, tmp_path, Path.home(), Path(Path.home().anchor), tmp_path / "datos", tmp_path / "no-existe", "suelto"):
        assert "error" in borrar(x), x
    with pytest.raises(ErrorBoveda):  # una segura que no está en la lista
        api._bovedas.ajustes["bovedas"] = []
        explorador.borrar([str(casa)], api._bovedas)
    assert segura.is_dir() and copias.is_dir()
    # si no hay papelera, no se borra
    def falla(p):
        raise ErrorBoveda("sin papelera")
    monkeypatch.setattr(papelera, "enviar", falla)
    assert "error" in borrar(otra) and otra.is_dir()


@pytest.mark.parametrize("mismo_disco", [True, False])
def test_mover_entre_normales(api, tmp_path, cubo, monkeypatch, mismo_disco):
    from anonimizador import explorador
    i, _, papeles, otra, copias = _explorable(api, tmp_path)
    if not mismo_disco:
        monkeypatch.setattr(explorador, "_cambiar_de_sitio", lambda *a: False)
    mover = lambda rs, d: api.llamar("mover", {"origen": {"tipo": "disco", "rutas": [str(r) for r in rs]}, "destino": {"tipo": "disco", "ruta": str(d)}})
    assert "sí misma" in mover([papeles], papeles / "Dentro")["error"]
    assert "copias anónimas" in mover([papeles / "nota.txt"], copias)["error"]
    (otra / "nota.txt").write_text("otra", "utf-8")
    assert "Ya existe" in mover([papeles / "Dentro", papeles / "nota.txt"], otra)["error"]
    assert (papeles / "Dentro").is_dir() and (otra / "nota.txt").read_text("utf-8") == "otra"  # todo o nada
    (otra / "nota.txt").unlink()
    assert mover([papeles / "Dentro", papeles / "nota.txt"], otra) == {"ok": 2}
    assert (otra / "Dentro" / "Vacía").is_dir() and (otra / "nota.txt").read_text("utf-8") == "original"
    assert not (papeles / "nota.txt").exists() and not (papeles / "Dentro").exists()
    assert len(list(cubo.iterdir())) == (0 if mismo_disco else 2)


def test_mover_a_una_segura(api, tmp_path, cubo, monkeypatch):
    from anonimizador import explorador, papelera
    i, _, papeles, otra, _ = _explorable(api, tmp_path)
    b = api._bovedas.boveda(i)
    mover = lambda rs, d=i: api.llamar("mover", {"origen": {"tipo": "disco", "rutas": [str(r) for r in rs]}, "destino": {"tipo": "boveda", "id": d, "ruta": ""}})
    assert mover([papeles / "Dentro"]) == {"ok": 1} and b.leer("Dentro/carta.txt") == b"Hola" and b.existe("Dentro/Vacía")
    assert (cubo / "Dentro" / "carta.txt").exists() and not (papeles / "Dentro").exists()
    # si falta un archivo en la copia, el original no se toca
    (papeles / "Dos").mkdir()
    (papeles / "Dos" / "a.txt").write_text("a", "utf-8")
    bueno = api._bovedas.importar
    monkeypatch.setattr(api._bovedas, "importar", lambda *a: bueno(*a) - 1)
    assert "sigue en su sitio" in mover([papeles / "Dos"])["error"] and (papeles / "Dos" / "a.txt").exists()
    monkeypatch.setattr(api._bovedas, "importar", bueno)
    # sin papelera: queda la copia y también el original
    def falla(p):
        raise ErrorBoveda("sin papelera")
    monkeypatch.setattr(papelera, "enviar", falla)
    assert "sigue en su sitio" in mover([papeles / "nota.txt"])["error"]
    assert (papeles / "nota.txt").exists() and b.leer("nota.txt") == b"original"
    # de segura a normal, solo copiar
    r = api.llamar("mover", {"origen": {"tipo": "boveda", "id": i, "rutas": ["nota.txt"]}, "destino": {"tipo": "disco", "ruta": str(otra)}})
    assert "solo se puede copiar" in r["error"] and b.existe("nota.txt") and not list(otra.iterdir())


def test_mover_entre_dos_seguras(api, tmp_path):
    i, _, papeles, otra, _ = _explorable(api, tmp_path)
    j = api._bovedas.crear(otra, "Dos", "otra clave larga")[0]
    a, b = api._bovedas.boveda(i), api._bovedas.boveda(j)
    api._bovedas.importar(i, [str(papeles / "Dentro"), str(papeles / "nota.txt")])
    mover = lambda rs: api.llamar("mover", {"origen": {"tipo": "boveda", "id": i, "rutas": rs}, "destino": {"tipo": "boveda", "id": j, "ruta": ""}})
    assert mover(["Dentro"]) == {"ok": 1} and b.leer("Dentro/carta.txt") == b"Hola" and b.existe("Dentro/Vacía") and not a.existe("Dentro")
    b.escribir("nota.txt", b"otra")
    assert "Ya existe" in mover(["nota.txt"])["error"] and a.leer("nota.txt") == b"original" and b.leer("nota.txt") == b"otra"


def test_no_se_quita_un_documento_en_revision(api, tmp_path, cubo):
    _, _, papeles, otra, _ = _explorable(api, tmp_path)
    (papeles / "Dentro" / "carta.txt").write_text("DNI 12345678Z", "utf-8")
    ok(api.llamar("elegir_rutas", {"rutas": [str(papeles / "Dentro")]}))
    analizar(api)
    assert "revisión" in api.llamar("borrar", {"rutas": [str(papeles)]})["error"]
    assert "revisión" in api.llamar("mover", {"origen": {"tipo": "disco", "rutas": [str(papeles / "Dentro")]}, "destino": {"tipo": "disco", "ruta": str(otra)}})["error"]
    assert api.llamar("borrar", {"rutas": [str(papeles / "nota.txt")]}) == {"ok": 1}


@pytest.mark.skipif(not os.environ.get("CI"), reason="usa la papelera de verdad: solo en los equipos de GitHub")
def test_papelera_de_verdad(tmp_path):
    from anonimizador import papelera
    c = Path.home() / "prueba-papelera-preservatias"
    (c / "x").mkdir(parents=True)
    (c / "x" / "a.txt").write_text("prueba", "utf-8")
    papelera.enviar(c)
    assert not c.exists()


def test_la_interfaz_no_repite_nombres():
    """Dos funciones con el mismo nombre: la segunda anula a la primera sin avisar."""
    js = (Path(__file__).parent.parent / "anonimizador" / "ui" / "app.js").read_text("utf-8")
    nombres = re.findall(r"^(?:async )?(?:function|const|let|class) +(\w+)", js, re.M)
    assert len(nombres) > 50 and sorted(nombres) == sorted(set(nombres))


def _publicacion(monkeypatch, version="99.0.0", datos=b"instalador", huella=None, url=None):
    """GitHub de mentira. Las pruebas nunca se conectan."""
    from anonimizador import actualizar
    monkeypatch.setattr(actualizar, "_sufijo", lambda: "-windows.exe")
    monkeypatch.setattr(actualizar, "instalable", lambda: True)
    nombre = f"preservatIAs-{version}-windows.exe"
    url = url or actualizar.DESCARGAS + f"v{version}/{nombre}"
    d = {"tag_name": "v" + version, "body": "**Novedades**\n- Algo [nuevo](https://x.y)\n\n**Descarga el archivo de tu sistema**\n- otro",
         "assets": [{"name": nombre, "size": len(datos), "browser_download_url": url, "digest": "sha256:" + (huella or hashlib.sha256(datos).hexdigest())}]}
    monkeypatch.setattr(actualizar, "_abrir", lambda u: io.BytesIO(json.dumps(d).encode() if u == actualizar.API else datos))
    return actualizar


def _descargar(api):
    ok(api.llamar("actualizacion_descargar"))
    for _ in range(100):
        p = ok(api.llamar("actualizacion_progreso"))
        if p["estado"] != "descargando":
            return p
        time.sleep(.05)
    raise AssertionError("no termina")


def test_actualizacion(api, monkeypatch):
    _publicacion(monkeypatch)
    i = ok(api.llamar("actualizacion_buscar"))
    assert i["hay"] and i["instalable"] and i["version"] == "99.0.0" and i["novedades"] == "Novedades\n- Algo nuevo"
    assert "Primero" in api.llamar("actualizacion_instalar")["error"]
    assert _descargar(api)["estado"] == "lista"
    abiertos, salidas = [], []
    monkeypatch.setattr("subprocess.Popen", lambda x, **k: abiertos.append(x))
    monkeypatch.setattr(api._servicio, "pendientes", lambda: True)
    assert "sin guardar" in api.llamar("actualizacion_instalar")["error"] and not abiertos
    monkeypatch.setattr(api._servicio, "pendientes", lambda: False)
    api._salir = lambda: salidas.append(1)
    ok(api.llamar("actualizacion_instalar"))
    assert len(abiertos) == 1 and "preservatIAs-99.0.0" in str(abiertos[0])
    time.sleep(1.5)
    assert salidas


@pytest.mark.parametrize("version", ["0.1.0", "actual"])
def test_sin_version_nueva(api, monkeypatch, version):
    from anonimizador import VERSION
    _publicacion(monkeypatch, VERSION if version == "actual" else version)
    assert not ok(api.llamar("actualizacion_buscar"))["hay"]
    assert "error" in api.llamar("actualizacion_descargar")


def test_actualizacion_que_no_es_la_publicada(api, monkeypatch):
    _publicacion(monkeypatch, huella="0" * 64)
    ok(api.llamar("actualizacion_buscar"))
    p = _descargar(api)
    assert p["estado"] == "error" and "no es igual" in p["error"] and api._actualizador.archivo is None
    assert "error" in api.llamar("actualizacion_instalar")


def test_actualizacion_solo_de_github(api, monkeypatch):
    a = _publicacion(monkeypatch, url="https://otra.web/preservatIAs.exe")
    i = ok(api.llamar("actualizacion_buscar"))
    assert i["hay"] and not i["instalable"]
    assert a._permitida("https://release-assets.githubusercontent.com/x")
    assert not any(map(a._permitida, ["http://github.com/x", "https://github.com.otra.web/x", "https://otragithubusercontent.com/x", "file:///c:/x"]))
