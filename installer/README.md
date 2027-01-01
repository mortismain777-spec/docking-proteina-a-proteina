# Instalador de Windows

El instalador para Windows x64 incluye Python, Tkinter, DockQ, OpenMM para CPU
y el puente oficial de Google Colab. Crea accesos en Inicio y, si se elige, en el escritorio.
Se instala para el usuario actual. HDOCK, HDOCKlite y los visores se obtienen por
separado. El puente sigue requiriendo conexión autorizada al cuaderno y GPU
disponible para predecir.

## Compilar

1. Prepara un directorio portátil de CPython x64 con Tkinter y con
   `requirements.txt`, `requirements-md.txt`, `parallelbar>=2,<3` y `networkx>=3,<4`
   en `Lib/site-packages`. Añade el puente oficial fijado a
   la revisión declarada en `setup_colab_bridge.py` usando Python 3.13.
2. Instala Inno Setup 6.7 o superior.
3. Prepara un directorio de avisos complementarios con `RUNTIME.md`, una carpeta
   `runtime/` para las licencias nativas y, si un paquete no trae su aviso,
   `packages/<nombre>-<versión>/` para el texto de esa versión. Usa el ZIP de
   avisos de la publicación como referencia y actualízalo si cambia el runtime.
   Para OpenMM, adjunta sus licencias y el código fuente correspondiente a la
   revisión que informa `openmm.version.git_revision`.
4. Ejecuta `python setup_dockq.py` para obtener DockQ y su licencia. Pasa la carpeta
   `tools/dockq` a `-DockQDirectory`.
5. Ejecuta `installer/build.ps1 -PythonRuntime <directorio> -Iscc <ISCC.exe> -OutputDir <salida> -SupplementalNotices <avisos> -DockQDirectory <dockq>`.
6. Verifica instalación, arranque y acceso al inventario desde un directorio limpio antes de publicar.

Para probar la instalación en una carpeta aparte, ejecuta el instalador con
`/PORTABLE=1 /DIR="ruta de prueba" /NOICONS`. Este modo copia los archivos
sin registrar una instalación ni crear accesos directos.

El script inventaría los paquetes directos y transitivos que están en el runtime,
preserva sus avisos originales y detiene la compilación si falta alguno. La carpeta
`third-party-licenses/` se instala con la aplicación. El ejecutable, la huella
SHA-256 y un ZIP independiente de avisos quedan en el directorio de salida.
