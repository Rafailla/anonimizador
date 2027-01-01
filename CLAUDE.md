# CLAUDE.md

preservatIAs: app de escritorio (Windows y Mac) que anonimiza documentos en local. Python 3.12 + pywebview, interfaz en HTML/JS sin librerías externas.

## Mapa
- `anonimizador/config/regiones/`: `es.json` (España) y `ad.json` (Andorra, hereda de `es`). Otro país = otro archivo. Nada regional en el código.
- `deteccion.py`: reglas > instituciones > contexto > modelo spaCy > nombres de pila. Un nombre necesita indicios (listas y vectores del modelo); lo dudoso se enseña sin marcar. `texto.py`: comparación y sustitución.
- `formatos/`: `pdf.py`, `ooxml.py` (Word y Excel editando el XML), `plano.py`. Misma interfaz, descrita en `__init__.py`.
- `boveda.py`: formato Cryptomator 8. `bovedas.py`: varias carpetas, cierre automático, convertir, explorador (mover = copiar, comprobar y borrar).
- Las carpetas seguras guardan solo originales. Las copias anónimas van siempre a una carpeta normal (`copias` de cada una, por defecto «<nombre> - preservatIAzado»). `_ruta_copia` añade ese sufijo si el destino no es la carpeta propia.
- `explorador.py`: «Mis archivos» en carpetas normales. Lista, crea carpetas, copia, mueve y borra; no renombra. Al mover: copia, comprueba y papelera (en el mismo disco, cambio directo). De segura a normal solo se copia. `_quitable` protege carpetas del sistema, seguras y de copias. En la carpeta de copias no entran originales (`comprobar_copias`). Pestañas en `ui/app.js` (`PES`): solo en memoria.
- `papelera.py`: papelera de Windows y Mac. Si el sistema no va a reciclar, se cancela: en carpetas normales no hay borrado definitivo.
- `actualizar.py`: busca la última publicación de GitHub, descarga, comprueba la huella y abre el instalador. Necesita publicaciones `vX.Y.Z` con `preservatIAs-X.Y.Z-windows.exe` y `-mac-apple-silicon.dmg`.
- `errores.py`: único sitio que traduce errores a mensajes.
- `trabajo.py`: selección, análisis, revisión, exportación, visor y buscador. Un texto pegado es una fuente `texto`: solo está en memoria y se copia, no se guarda. `almacen.py`: ajustes y equivalencias cifradas.
- Lo que se oculta a mano va a «Mi lista» y vale para los próximos análisis, salvo «Solo en este documento» (`solo` en cada valor de `trabajo.py`). Una palabra de «Mi lista» nunca parte un dato más largo.
- `aviso_ia.py`: instrucciones para la IA y bloqueo en `~/.claude/settings.json`.
- `ui/qr-cryptomator.svg`: código QR fijo hacia `WEB_CRYPTOMATOR`. Si cambia la dirección, hay que rehacerlo (una prueba lo lee).
- `config/guia.json`: textos y fuentes de «Riesgos de la IA». Al cambiarlos, comprobar las fuentes y la fecha `revisado`.
- El nombre visible es preservatIAs. No cambiar el paquete `anonimizador`, la carpeta de datos, `SERVICIO` ni `AppId`: se perderían ajustes y equivalencias.
- `empaquetado/licencias.py`: junta las licencias de las piezas; van dentro de la app con `LICENSE` (AGPL 3.0).
- El repositorio está pensado para ser público: nada de datos reales en código, pruebas, capturas ni mensajes.
- `api.py`: única puerta desde la interfaz (`llamar` → `m_*`). `ui/`: interfaz.

## Reglas que no se rompen
1. Ninguna conexión a internet desde la app, salvo buscar y descargar actualizaciones (`actualizar.py`): solo cuando la persona pulsa el botón, solo contra GitHub y sin enviar datos.
2. Nunca se modifica un original. Nunca se sobrescribe un archivo.
3. Al guardar siempre se avisa de que hay que revisar, y toda copia se reabre y se comprueba (`restos`). Si queda algo, no se guarda.
4. Nada de datos personales en registros ni en mensajes de error.
5. El texto de documentos entra en la interfaz como texto, nunca como HTML.
6. No cambiar `boveda.py` sin comprobar que Cryptomator abre la carpeta y al revés.
7. En Word y Excel, solo se tocan los atributos con texto (`CON_TEXTO`, `CON_VAL`). `anonimizar` y `restos` usan las mismas reglas.
8. `pymupdf` se importa antes que el modelo: trae una pieza de Windows que puede faltar.
9. `pymupdf` fijo en 1.27.2.3: la 2.3 descoloca el texto tras borrar.
10. Textos en español, frases cortas. WCAG 2.2 AA en claro y oscuro.

## Comprobar
- `python -m pytest -q pruebas`
- `python pruebas/recorrido_ui.py capturas` (necesita `playwright` y Chrome; `AXE=ruta/axe.min.js` añade accesibilidad)
- `python iniciar.py --autoprueba`

## Estado
- Hecho: PDF con texto, Word, Excel, txt/csv/md, varias carpetas seguras, visor, buscador, recuperar, proteger de la IA, instaladores.
- Sin probar en equipos reales: instalador de Windows, `.dmg`, arrastrar y soltar, aviso al cerrar la ventana, actualizar desde la app, detección de pantalla bloqueada, Cryptomator como unidad.
- Pendiente: fase 2, OCR de escaneados e imágenes. Fase 3, Pages y Numbers en Mac.
