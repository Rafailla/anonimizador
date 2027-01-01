"""Puente entre la interfaz y el programa. Solo se puede llamar a los métodos m_*."""
import json
import logging
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

from . import VERSION, aviso_ia, explorador
from .actualizar import PAGINA, Actualizador, ErrorActualizacion
from .almacen import TIEMPOS, Ajustes, Secretos
from .boveda import CONFIG, ErrorBoveda
from .bovedas import GestorBovedas, buscar_cryptomator
from .deteccion import paises
from .errores import explicar
from .formatos import EXTENSIONES
from .trabajo import ErrorTrabajo, Servicio

GUIA = Path(__file__).parent / "config" / "guia.json"
WEB_CODIGO = "https://github.com/Rafailla/anonimizador"
WEB_CRYPTOMATOR = "https://cryptomator.org/downloads/"


class Api:
    def __init__(self, dialogos=None):
        self._ajustes, self._secretos = Ajustes(), Secretos()
        self._bovedas = GestorBovedas(self._ajustes)
        self._servicio = Servicio(self._ajustes, self._secretos, self._bovedas)
        self._bovedas.al_cerrar = self._servicio.olvidar_boveda
        self._dialogos, self._salir = dialogos, lambda: None
        self._actualizador = Actualizador()
        self._bovedas.vigilar()

    def llamar(self, nombre, args=None):
        f = getattr(self, "m_" + str(nombre), None)
        if f is None:
            return {"error": "Acción desconocida."}
        try:
            return {"ok": f(**(args or {}))}
        except Exception as e:
            if not type(e).__module__.startswith("anonimizador"):
                logging.getLogger("anonimizador").error("Fallo en %s: %s", nombre, type(e).__name__)  # sin datos personales
            return {"error": explicar(e)}

    # ---------- general ----------
    def m_inicio(self):
        return {"version": VERSION, "mac": sys.platform == "darwin", "ajustes": self._ver_ajustes(), "bovedas": self._bovedas.lista(),
                "categorias": self._servicio.categorias(), "mi_lista": self._secretos.datos["mi_lista"], "aviso": " ".join(x for x in (self._ajustes.error, self._secretos.error) if x),
                "tiempos": TIEMPOS, "paises": paises(), "extensiones": sorted(EXTENSIONES)}

    def _ver_ajustes(self):
        return {k: v for k, v in self._ajustes.items() if k != "bovedas"}

    def m_estado(self):
        return {"bovedas": self._bovedas.lista()}

    def m_actividad(self):
        self._bovedas.usar()

    def m_guardar_ajustes(self, cambios):
        cambios = {k: v for k, v in cambios.items() if k in ("tema", "recordar_destino", "cierre_minutos", "cerrar_al_terminar", "cerrar_al_bloquear", "quitar_imagenes", "subcarpetas", "categorias")}
        if cambios.get("cierre_minutos", 15) not in TIEMPOS or cambios.get("tema", "sistema") not in ("sistema", "claro", "oscuro"):
            return self._ver_ajustes()
        if cambios.get("recordar_destino") is False:
            self._ajustes["ultimo_destino"] = ""
        self._ajustes.guardar(**cambios)
        return self._ver_ajustes()

    def m_cambiar_pais(self, pais):
        self._servicio.cambiar_pais(pais)
        return {"ajustes": self._ver_ajustes(), "categorias": self._servicio.categorias()}

    def m_guardar_mi_lista(self, palabras):
        vistas = list(dict.fromkeys(" ".join(p.split()) for p in palabras if len(p.strip()) > 1))
        self._secretos.datos["mi_lista"] = vistas
        self._secretos.guardar()
        return vistas

    def m_borrar_equivalencias(self):
        if self._servicio.pendientes() or self._servicio.progreso["estado"] == "analizando":
            raise ErrorTrabajo("Tienes una revisión sin guardar que usa esta tabla. Guárdala o empieza de nuevo antes de borrar.")
        self._secretos.borrar_equivalencias()

    def m_restaurar(self, texto):
        nuevo, faltan = self._secretos.restaurar(texto)
        return {"texto": nuevo, "faltan": faltan}

    def m_salir(self):
        self._bovedas.cerrar_todas()
        self._salir()

    # ---------- actualizaciones ----------
    def m_actualizacion_buscar(self):
        return self._actualizador.buscar()

    def m_actualizacion_descargar(self):
        self._actualizador.descargar()

    def m_actualizacion_progreso(self):
        return self._actualizador.progreso

    def m_actualizacion_instalar(self):
        """Instalar cierra la app: antes se comprueba que no se pierde nada."""
        if self._servicio.pendientes():
            raise ErrorActualizacion("Tienes una revisión sin guardar. Guárdala o empieza de nuevo antes de actualizar.")
        if self._servicio.progreso["estado"] == "analizando" or any(c["estado"] == "en curso" for c in self._bovedas.conversiones.values()):
            raise ErrorActualizacion("Hay una tarea en marcha. Espera a que termine antes de actualizar.")
        self._actualizador.instalar()
        threading.Timer(1, self.m_salir).start()  # deja responder a la interfaz antes de cerrar

    def m_web_descargas(self):
        webbrowser.open(PAGINA)

    # ---------- elegir ----------
    def m_elegir_archivos(self):
        r = self._dialogos.archivos("Elegir documentos", True)
        return self._elegido(r) if r else None

    def m_elegir_carpeta(self):
        r = self._dialogos.carpeta("Elegir carpeta")
        return self._elegido([r]) if r else None

    def _elegido(self, rutas):
        self._servicio.elegir_disco(rutas)
        return self._servicio.ver_seleccion()

    def _servicio_soltar(self, rutas):
        if not rutas:
            return {"error": "No se ha podido leer lo que has soltado. Usa los botones para elegirlo."}
        try:
            return {"ok": self._elegido(rutas)}
        except Exception as e:
            return {"error": explicar(e, "No se ha podido leer lo que has soltado.")}

    def _importar_soltados(self, destino, rutas):
        try:
            return {"n": explorador.pegar({"tipo": "disco", "rutas": rutas}, destino, self._bovedas)}
        except Exception as e:
            return {"error": explicar(e, "No se han podido añadir todos los archivos.")}

    def m_seleccion(self):
        return self._servicio.ver_seleccion()

    def m_elegir_texto(self, texto):
        self._servicio.elegir_texto(texto)
        return self._servicio.ver_seleccion()

    def m_elegir_boveda(self, id, rutas=("",)):
        self._servicio.elegir_boveda(id, rutas)
        return self._servicio.ver_seleccion()

    def m_elegir_destino(self):
        r = self._dialogos.carpeta("Guardar las copias en", self._ajustes["ultimo_destino"])
        if r and self._ajustes["recordar_destino"]:
            self._ajustes.guardar(ultimo_destino=r)
        return r

    def m_abrir_para_ver(self):
        r = self._dialogos.archivos("Ver un documento", False)
        return {"fuente": {"tipo": "disco", "ruta": r[0]}, "nombre": Path(r[0]).name} if r else None

    # ---------- trabajo ----------
    def m_analizar(self, rels):
        self._servicio.analizar(rels)

    def m_trabajo(self):
        return self._servicio.trabajo()

    def m_datos_doc(self, doc):
        return self._servicio.datos_doc(doc)

    def m_cambiar_dato(self, clave, activo):
        return {"recordado": self._servicio.cambiar_dato(clave, activo), "mi_lista": self._secretos.datos["mi_lista"]}

    def m_anadir_dato(self, doc, texto, solo=False):
        return {"recordado": self._servicio.anadir_dato(doc, texto, bool(solo)), "mi_lista": self._secretos.datos["mi_lista"]}

    def m_marcar(self, doc, campo, valor):
        self._servicio.marcar(doc, campo, valor)

    def m_texto_para_ia(self, doc):
        return self._servicio.texto_para_ia(doc)

    def m_exportar(self, destino):
        return self._servicio.exportar(destino)

    def m_descartar(self, conservar=False):
        return self._servicio.descartar(conservar)

    # ---------- visor ----------
    def m_ver(self, fuente):
        return self._servicio.ver(fuente)

    def m_pagina(self, fuente, n):
        return self._servicio.pagina(fuente, n)

    def m_palabras(self, fuente, n):
        return self._servicio.palabras(fuente, n)

    def m_buscar(self, fuente, terminos, categorias):
        return self._servicio.buscar(fuente, terminos, categorias)

    def m_mostrar(self, ruta):
        explorador.mostrar(ruta)

    # ---------- carpetas normales ----------
    def m_accesos(self):
        return explorador.accesos()

    def m_listar(self, ruta):
        return explorador.listar(ruta, self._bovedas)

    def m_crear_carpeta(self, ruta, nombre):
        return explorador.crear_carpeta(ruta, nombre)

    def m_pegar(self, origen, destino):
        return explorador.pegar(origen, destino, self._bovedas)

    def m_mover(self, origen, destino):
        self._servicio.comprobar_libre(origen.get("id"), origen["rutas"])
        return explorador.mover(origen, destino, self._bovedas)

    def m_borrar(self, rutas):
        self._servicio.comprobar_libre(None, rutas)
        return explorador.borrar(rutas, self._bovedas)

    def m_elegir_rutas(self, rutas):
        return self._elegido(rutas)

    # ---------- carpetas seguras ----------
    def m_donde(self, titulo="Elegir carpeta"):
        return self._dialogos.carpeta(titulo)

    def m_boveda_crear(self, donde, nombre, clave, copias=""):
        """La carpeta segura manda: si falla la de copias, se avisa, pero la clave de recuperación se entrega igual."""
        i, rec = self._bovedas.crear(donde, nombre, clave)
        return {"id": i, "recuperacion": rec, "aviso": self._crear_copias(i, donde, copias)}

    def _crear_copias(self, i, donde, nombre):
        if not nombre.strip():
            return ""
        try:
            self._bovedas.crear_copias(i, donde, nombre)
            return ""
        except ErrorBoveda as e:
            return "No se ha creado la carpeta de copias. " + str(e)
        except OSError:
            return "No se ha podido crear la carpeta de copias. Elígela dentro de la carpeta segura."

    def m_boveda_propuesta_copias(self, id):
        return self._bovedas.propuesta_copias(id)

    def m_boveda_crear_copias(self, id, donde, nombre):
        return self._bovedas.crear_copias(id, donde, nombre)

    def m_boveda_anadir(self, ruta=""):
        r = ruta or self._dialogos.carpeta("Elegir una carpeta segura que ya existe")
        return self._bovedas.anadir(r) if r else None

    def m_boveda_quitar(self, id):
        self._bovedas.quitar(id)

    def m_boveda_abrir(self, id, clave, tarea=False):
        self._bovedas.abrir(id, clave, tarea)

    def m_boveda_cerrar(self, id):
        self._bovedas.cerrar(id)

    def m_boveda_cerrar_todas(self):
        self._bovedas.cerrar_todas()

    def m_boveda_recuperar(self, id, recuperacion, nueva):
        self._bovedas.recuperar(id, recuperacion, nueva)

    def m_boveda_cambiar_clave(self, id, actual, nueva):
        self._bovedas.abrir(id, actual)
        self._bovedas.boveda(id).cambiar_clave(nueva)

    def m_boveda_listar(self, id, ruta=""):
        return [{"nombre": n, "tipo": t, "tam": s, "visible": Path(n).suffix.lower() in EXTENSIONES} for n, t, s in self._bovedas.boveda(id).listar(ruta)]

    def m_boveda_importar(self, id, ruta, carpeta):
        r = self._dialogos.carpeta("Añadir una carpeta") if carpeta else self._dialogos.archivos("Añadir archivos", True, True)
        return self._bovedas.importar(id, [r] if carpeta else r, ruta) if r else None

    def m_boveda_extraer(self, id, rutas):
        r = self._dialogos.carpeta("Guardar una copia sin cifrar en")
        return self._bovedas.extraer(id, rutas, r) if r else None

    def m_boveda_copias(self, id, quitar=False):
        r = "" if quitar else self._dialogos.carpeta("Guardar las copias anónimas en", self._bovedas._info(id).get("copias", ""))
        if r or quitar:
            self._bovedas.poner_copias(id, r)
        return bool(r or quitar)

    def m_boveda_carpetas(self, id):
        return self._bovedas.carpetas(id)

    def m_boveda_crear_carpeta(self, id, ruta, nombre):
        return self._bovedas.crear_carpeta(id, ruta, nombre)

    def m_boveda_renombrar(self, id, ruta, nombre):
        self._servicio.comprobar_libre(id, [ruta])
        return self._bovedas.renombrar(id, ruta, nombre)

    def m_boveda_mover(self, id, rutas, destino):
        self._servicio.comprobar_libre(id, rutas)
        return self._bovedas.mover(id, rutas, destino)

    def m_boveda_borrar(self, id, rutas):
        self._servicio.comprobar_libre(id, rutas)
        for r in rutas:
            self._bovedas.boveda(id).borrar(r)

    def m_convertir(self, origen, clave):
        i, rec = self._bovedas.convertir(origen, clave)
        return {"id": i, "recuperacion": rec}

    def m_conversion(self, id):
        return self._bovedas.estado_conversion(id)

    def m_borrar_original(self, id):
        self._bovedas.borrar_original(id)

    def m_como_unidad(self, id):
        """Abre la carpeta con Cryptomator, si está instalado."""
        app = buscar_cryptomator()
        if not app:
            return False
        archivo = Path(self._bovedas._info(id)["ruta"]) / CONFIG
        self._bovedas.cerrar(id)
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-a", str(app), str(archivo)])
        else:
            subprocess.Popen([str(app), str(archivo)])
        return True

    # ---------- proteger de la IA ----------
    def m_aviso_ia(self):
        bs = self._bovedas.lista()
        destinos = [b["copias"] for b in bs if b["copias_existe"]] + [d for d in [self._ajustes["ultimo_destino"]] if d and Path(d).is_dir()]
        return aviso_ia.estado(bs, list(dict.fromkeys(destinos)))

    def m_bloquear_claude_code(self):
        return aviso_ia.aplicar(self._bovedas.lista())

    def m_desbloquear_claude_code(self):
        aviso_ia.quitar(self._bovedas.lista())

    def m_guia(self):
        return json.loads(GUIA.read_text("utf-8"))

    def m_abrir_fuente(self, id):
        webbrowser.open(self.m_guia()["fuentes"][id][1])

    def m_web_codigo(self):
        webbrowser.open(WEB_CODIGO)

    def m_web_cryptomator(self):
        webbrowser.open(WEB_CRYPTOMATOR)
