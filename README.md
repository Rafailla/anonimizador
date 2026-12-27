# preservatIAs

Antes se llamaba Anonimizador. Conserva tus ajustes, carpetas seguras y equivalencias. En Mac, borra tú la app antigua de Aplicaciones.

Quita datos personales de PDF, Word, Excel y texto, de España y de Andorra, antes de dárselos a una IA. Todo se procesa en tu equipo.

**El riesgo no es cero.** Ningún detector lo encuentra todo. Revisa siempre cada copia antes de compartirla.

## Crear el instalador

Cada sistema crea el suyo: el de Windows en Windows y el de Mac en Mac. Hace falta internet la primera vez.

### Windows
1. Abre PowerShell y ejecuta: `winget install Python.Python.3.12` y `winget install JRSoftware.InnoSetup`.
2. Cierra PowerShell y ábrelo otra vez en esta carpeta.
3. Ejecuta: `powershell -ExecutionPolicy Bypass -File construir_windows.ps1`
4. El instalador queda en `salida`.

### Mac
1. Instala Python 3.12 desde python.org o con `brew install python@3.12`.
2. En Terminal, dentro de esta carpeta: `bash construir_mac.sh`
3. El `.dmg` queda en `salida`. Sirve para el mismo tipo de procesador (Apple Silicon o Intel).

### Los dos a la vez, desde GitHub
Sube la carpeta a un repositorio privado. En **Actions > Instaladores > Run workflow** se crean los dos. El de Mac es para Apple Silicon.

## Instalar en otros equipos

La app no está firmada, así que el sistema avisará la primera vez.

- **Windows:** en el aviso azul, «Más información» y «Ejecutar de todas formas».
- **Mac:** arrastra la app a Aplicaciones y ábrela. Cuando la bloquee, ve a Ajustes del Sistema > Privacidad y seguridad y pulsa «Abrir igualmente».

Instálala solo si te la ha dado alguien de confianza.

## Límites que debes conocer

- **Escaneados y fotos:** todavía no se pueden anonimizar. La app los bloquea.
- **Imágenes dentro de un documento:** se quitan por defecto. Si las dejas, no se analizan.
- **Instituciones y empresas:** se detectan pero no se ocultan. Puedes marcarlas al revisar o activarlas en Ajustes.
- **Andorra:** elige el país antes de buscar. Lee catalán con el modelo de español, así que revisa con más cuidado. El número CASS solo se detecta si lleva su nombre delante.
- **Pistas indirectas:** un cargo o un pueblo pequeño pueden identificar a alguien aunque no salga su nombre.
- **PDF:** el hueco que deja un dato conserva su ancho y puede dar una pista de lo largo que era.
- **PDF y orden del texto:** algunas IA leen las etiquetas al final de la página. Si pasa, usa «Copiar texto para la IA».
- **Word:** los fragmentos borrados con control de cambios y los comentarios no van en la copia.
- **Carpeta segura abierta:** otros programas de tu usuario podrían leer lo que esté en uso. Cerrada, solo se ven datos cifrados.
- **Un virus puede borrar una carpeta segura** aunque no pueda leerla. Ten copias de seguridad.
- **Sin contraseña ni clave de recuperación no hay forma de entrar.**
- **Copias en el mismo sitio que los originales:** nunca se mezclan. La carpeta de copias se llama «<nombre> - preservatIAzado», y un archivo suelto lleva ese mismo añadido.
- **Excel y Word:** los archivos incrustados y el contenido insertado desde otros archivos no van en la copia.
- **PDF con un teléfono o una dirección partidos en dos líneas:** puede quedar una parte a la vista. Ocúltala a mano.
- **Equivalencias:** se guardan cifradas en cada equipo. No pasan de Windows a Mac.

## Probar sin instalar
`python -m venv .venv`, instala `requisitos-dev.txt` y ejecuta `python iniciar.py`.

## Licencias
PyMuPDF es AGPL y el modelo de español es GPL. Si compartes la app con otras personas, comparte también este código.
