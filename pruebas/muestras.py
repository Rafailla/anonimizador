"""Documentos de prueba con datos inventados."""
import io
import docx
import openpyxl
import pymupdf
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

SECRETOS = ["María Ejemplo Ruiz", "12345678Z", "ES91 2100 0418 4502 0005 1332", "28 1234567 40",
            "Calle Inventada, 12, 3.º B", "612 345 678", "maria@ejemplo.es"]


def png(color=(200, 30, 30)):
    p = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 30), False)
    p.set_rect(p.irect, color)
    return p.tobytes("png")


def nomina():
    d = pymupdf.open()
    p = d.new_page()
    filas = [("Empresa", "Talleres Ficticios, S. L."), ("Trabajadora", "MARÍA EJEMPLO RUIZ"), ("DNI", "12345678Z"),
             ("N.º afiliación", "28 1234567 40"), ("Domicilio", "Calle Inventada, 12, 3.º B, 28013 Madrid"),
             ("Periodo", "Noviembre de 2026"), ("Total devengado", "2.000,00 €"), ("Líquido a percibir", "1.600,00 €"),
             ("Ingreso en", "ES91 2100 0418 4502 0005 1332")]
    for i, (a, b) in enumerate(filas):
        p.insert_text((60, 80 + i * 14), a, fontsize=10)
        p.insert_text((200, 80 + i * 14), b, fontsize=10)
    p.insert_text((60, 300), "Hola, Sra. Ejemplo: puede llamar al 612 345 678 o escribir a maria@ejemplo.es.", fontsize=10)
    p.insert_image(pymupdf.Rect(60, 400, 180, 460), stream=png())
    p.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(60, 290, 300, 305), "uri": "mailto:maria@ejemplo.es"})
    w = pymupdf.Widget()
    w.field_name, w.field_type, w.rect, w.field_value = "firma", pymupdf.PDF_WIDGET_TYPE_TEXT, pymupdf.Rect(60, 500, 300, 520), "María Ejemplo Ruiz"
    p.add_widget(w)
    d.set_metadata({"author": "María Ejemplo Ruiz", "title": "Nómina de María Ejemplo Ruiz"})
    d.set_toc([[1, "María Ejemplo Ruiz", 1]])
    d.embfile_add("dni.txt", b"12345678Z")
    return d.tobytes()


def escaneo():
    d = pymupdf.open()
    p = d.new_page()
    p.insert_image(p.rect, stream=png(), keep_proportion=False)
    return d.tobytes()


def contrato():
    d = docx.Document()
    d.core_properties.author = "María Ejemplo Ruiz"
    d.add_heading("Contrato de alquiler", 1)
    p = d.add_paragraph("De una parte, D.ª ")
    p.add_run("María ").bold = True
    p.add_run("Ejem")
    p.add_run("plo Ruiz").italic = True
    p.add_run(", con DNI 12345678Z y domicilio en Calle Inventada, 12, 3.º B.")
    d.add_paragraph("La renta mensual es de 800,00 € y se paga en ES91 2100 0418 4502 0005 1332.")
    t = d.add_table(1, 2)
    t.cell(0, 0).text, t.cell(0, 1).text = "Teléfono", "612 345 678"
    d.sections[0].header.paragraphs[0].text = "Expediente de María Ejemplo Ruiz"
    q = d.add_paragraph("Texto final. ")
    b = OxmlElement("w:del")
    b.set(qn("w:author"), "María Ejemplo Ruiz")
    b.set(qn("w:id"), "9")
    r = OxmlElement("w:r")
    x = OxmlElement("w:delText")
    x.text = "borrado 28 1234567 40"
    r.append(x)
    b.append(r)
    q._p.append(b)
    d.add_picture(io.BytesIO(png()))
    d.add_comment(d.paragraphs[1].runs, text="Llamar a María Ejemplo Ruiz", author="María Ejemplo Ruiz", initials="ME")
    s = io.BytesIO()
    d.save(s)
    return s.getvalue()


def gastos():
    b = openpyxl.Workbook()
    h = b.active
    h.title = "Gastos"
    h.append(["Titular", "Teléfono", "Importe", "Fecha"])
    import datetime
    h.append(["María Ejemplo Ruiz", 612345678, 100.5, datetime.date(2026, 11, 3)])
    h.append(["Luz", None, 45, None])
    h["C4"] = "=SUM(C2:C3)"
    h["A5"] = '=A2&" (612 345 678)"'
    o = b.create_sheet("María Ejemplo Ruiz")
    o.append(["DNI", "12345678Z"])
    o.sheet_state = "hidden"
    h["D4"] = "='María Ejemplo Ruiz'!A1"
    from openpyxl.comments import Comment
    h["A3"].comment = Comment("De María Ejemplo Ruiz", "María Ejemplo Ruiz")
    b.properties.creator = "María Ejemplo Ruiz"
    s = io.BytesIO()
    b.save(s)
    return s.getvalue()
