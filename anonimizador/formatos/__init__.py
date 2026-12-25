"""Lectura y anonimizado de cada formato.

Todas las clases ofrecen lo mismo:
  textos()      -> [(id, texto)]   lo que se ve y se puede buscar
  unidades()    -> [texto]         lo que se analiza para detectar datos
  vista()       -> dict            estructura para el visor
  anonimizar(sustituidor, quitar_imagenes) -> bytes
  restos(sustituidor) -> [texto]   datos que siguen dentro, también en partes ocultas
  avisos, imagenes, bloqueo
"""


class ErrorFormato(Exception):
    pass


EXTENSIONES = {".pdf", ".docx", ".xlsx", ".txt", ".csv", ".md"}


def abrir(datos: bytes, extension: str):
    ext = extension.lower()
    try:
        if ext == ".pdf":
            from .pdf import DocPDF
            return DocPDF(datos)
        if ext == ".docx":
            from .ooxml import DocWord
            return DocWord(datos)
        if ext == ".xlsx":
            from .ooxml import DocExcel
            return DocExcel(datos)
        if ext in (".txt", ".csv", ".md"):
            from .plano import DocTexto
            return DocTexto(datos)
    except ErrorFormato:
        raise
    except Exception as e:
        raise ErrorFormato("No se puede leer: el archivo está dañado o no es del tipo que indica su nombre.") from e
    raise ErrorFormato("Formato no compatible.")
