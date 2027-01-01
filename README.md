# preservatIAs

Quita datos personales de PDF, Word, Excel y texto antes de dárselos a una IA. Todo se procesa en tu equipo: tus documentos no salen de él. La app solo se conecta a internet si buscas actualizaciones.

**[Descargar la última versión](https://github.com/Rafailla/anonimizador/releases/latest)** · Gratis y de código abierto

> **El riesgo no es cero.** Ningún detector lo encuentra todo. Revisa siempre cada copia antes de compartirla.

![Pantalla de inicio: elegir documentos o pegar un texto](docs/inicio.jpg)

## Qué hace
- **Oculta datos** de España y Andorra: nombres, DNI y NIE, cuentas, direcciones, teléfonos, correos y más.
- **Te deja revisar** el original y el resultado, uno al lado del otro, y cambiar lo que quieras.
- **Vuelve a poner los datos** en la respuesta de la IA. Cada dato tiene su etiqueta, como `[PERSONA_1]`.
- **Guarda tus originales cifrados** en carpetas seguras, compatibles con el formato de Cryptomator.
- **Navega por tus carpetas** seguras y normales desde la misma pantalla, y copia y pega entre ellas.
- **Nunca modifica tus originales.** Si mueves o borras algo de una carpeta normal, va a la papelera. Si no se puede, no se borra.

![Revisión: el original y el resultado con los datos ocultos](docs/revision.jpg)

![Mis archivos: carpetas seguras, copias anónimas y el resto del equipo](docs/archivos.jpg)

## Instalar

La app no está firmada, así que el sistema te avisará la primera vez. Descárgala solo desde esta página.

### Windows 10 u 11
1. Entra en [Descargas](https://github.com/Rafailla/anonimizador/releases/latest) y baja el archivo que termina en `-windows.exe`.
2. Ábrelo. Si sale «Windows protegió su PC», pulsa **Más información** y después **Ejecutar de todas formas**.
3. Sigue los pasos. No hace falta ser administrador.

### Mac con chip Apple (M1 o posterior) y macOS 14 o posterior
Míralo en el **menú Apple > Acerca de este Mac**.

1. Entra en [Descargas](https://github.com/Rafailla/anonimizador/releases/latest) y baja el archivo que termina en `.dmg`.
2. Ábrelo y arrastra preservatIAs a **Aplicaciones**.
3. Abre la app. El sistema la bloqueará la primera vez.
4. Ve a **Ajustes del Sistema > Privacidad y seguridad** y pulsa **Abrir igualmente**. Solo hace falta la primera vez con cada versión.

La versión de Mac todavía no se ha probado en equipos reales. No hay instalador para Mac con procesador Intel.

### Actualizar
En **Actualizaciones**, pulsa **Buscar actualizaciones**. Si hay una versión nueva y quieres instalarla, pulsa **Actualizar ahora**. En Windows se instala y la app vuelve a abrirse. En Mac se abre el instalador: arrastra la app a Aplicaciones. La app nunca busca por su cuenta.

Desde la 0.10.0 o anterior, descarga la última e instálala encima. En todos los casos conservas tus ajustes, carpetas seguras y etiquetas. Si usabas Anonimizador en Mac, borra tú la app antigua.

## Primeros pasos
1. En **Anonimizar**, elige documentos o pega un texto.
2. Pulsa **Buscar datos sensibles**.
3. Revisa. Pulsa un dato para mostrarlo u ocultarlo, o selecciona un texto para ocultarlo.
4. Guarda la copia o copia el resultado, y dáselo a la IA.
5. Pega su respuesta en **Volver a poner los datos**.

## Límites que debes conocer

- **Escaneados y fotos:** todavía no se pueden anonimizar. La app los bloquea.
- **Imágenes dentro de un documento:** se quitan por defecto. Si las dejas, no se analizan.
- **Instituciones y empresas:** se detectan pero no se ocultan. Puedes marcarlas al revisar o activarlas en Ajustes.
- **Andorra:** elige el país antes de buscar. Lee catalán con el modelo de español, así que revisa con más cuidado. El número CASS solo se detecta si lleva su nombre delante.
- **Pistas indirectas:** un cargo o un pueblo pequeño pueden identificar a alguien aunque no salga su nombre.
- **PDF:** el hueco que deja un dato conserva su ancho y puede dar una pista de lo largo que era.
- **PDF y orden del texto:** algunas IA leen las etiquetas al final de la página. Si pasa, usa «Copiar resultado».
- **Word:** los fragmentos borrados con control de cambios y los comentarios no van en la copia.
- **Carpeta segura abierta:** otros programas de tu usuario podrían leer lo que esté en uso. Cerrada, solo se ven datos cifrados.
- **Un virus puede borrar una carpeta segura** aunque no pueda leerla. Ten copias de seguridad.
- **Sin contraseña ni clave de recuperación no hay forma de entrar.**
- **Copias en el mismo sitio que los originales:** nunca se mezclan. La carpeta de copias se llama `<nombre> - preservatIAzado`, y un archivo suelto lleva ese mismo añadido.
- **Excel y Word:** los archivos incrustados y el contenido insertado desde otros archivos no van en la copia.
- **PDF con un teléfono o una dirección partidos en dos líneas:** puede quedar una parte a la vista. Ocúltala a mano.
- **Equivalencias:** se guardan cifradas en cada equipo. No pasan de Windows a Mac.

## ¿Algo no funciona?
Cuéntalo en [Issues](https://github.com/Rafailla/anonimizador/issues). Es público: no subas documentos reales ni capturas con datos de personas.

## Para desarrollar

`python -m venv .venv`, instala `requisitos-dev.txt` y ejecuta `python iniciar.py`. Las pruebas: `python -m pytest -q pruebas`.

### Crear el instalador

Cada sistema crea el suyo: el de Windows en Windows y el de Mac en Mac. Hace falta internet la primera vez.

#### Windows
1. Abre PowerShell y ejecuta: `winget install Python.Python.3.12` y `winget install JRSoftware.InnoSetup`.
2. Cierra PowerShell y ábrelo otra vez en esta carpeta.
3. Ejecuta: `powershell -ExecutionPolicy Bypass -File construir_windows.ps1`
4. El instalador queda en `salida`.

#### Mac
1. Instala Python 3.12 desde python.org o con `brew install python@3.12`.
2. En Terminal, dentro de esta carpeta: `bash construir_mac.sh`
3. El `.dmg` queda en `salida`. Sirve para el mismo tipo de procesador (Apple Silicon o Intel).

#### Los dos a la vez, desde GitHub
En **Actions > Instaladores > Run workflow** se crean los dos. El de Mac es para Apple Silicon.

## Licencia
[AGPL 3.0](LICENSE), sin garantía. Puedes usar, estudiar, cambiar y compartir la app. Si compartes una versión cambiada, comparte también su código con la misma licencia.

Usa, entre otras piezas, [PyMuPDF](https://github.com/pymupdf/PyMuPDF) (AGPL 3.0), [spaCy](https://spacy.io) (MIT) y su modelo de español `es_core_news_md` (GPL 3.0). La lista completa, con sus licencias, va dentro de la app instalada.

preservatIAs no tiene relación con Cryptomator ni con los fabricantes de las IA que menciona.
