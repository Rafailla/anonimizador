"""Mensajes de error para la persona. Nunca llevan rutas ni datos de los documentos."""


def explicar(e, defecto="Algo ha fallado. Prueba otra vez."):
    if type(e).__module__.split(".")[0] == "anonimizador":
        return str(e)
    if isinstance(e, PermissionError):
        return "El sistema no permite acceder a ese archivo o carpeta. Puede que otro programa lo esté usando."
    if isinstance(e, FileNotFoundError):
        return "Ese archivo o carpeta ya no está ahí."
    if isinstance(e, OSError):
        return "No se ha podido leer o guardar. Comprueba el espacio libre y los permisos."
    return defecto
