# Instalador de Windows

El instalador para Windows x64 incluye Python, Tkinter, dependencias y el puente
oficial de Google Colab. Crea accesos en Inicio y, si se elige, en el escritorio.
Se instala para el usuario actual. HDOCK, HDOCKlite y los visores se obtienen por
separado. El puente sigue requiriendo conexión autorizada al cuaderno y GPU
disponible para predecir.

## Compilar

1. Prepara un directorio portátil de CPython x64 con Tkinter y con
   `requirements.txt` en `Lib/site-packages`. Añade el puente oficial fijado a
   la revisión declarada en `setup_colab_bridge.py` usando Python 3.13.
2. Instala Inno Setup 6.7 o superior.
3. Ejecuta `installer/build.ps1 -PythonRuntime <directorio> -Iscc <ISCC.exe> -OutputDir <salida>`.
4. Verifica instalación y arranque desde un directorio limpio antes de publicar.

El script copia únicamente la aplicación, documentación, ejemplos y dependencias.
El ejecutable y su huella SHA-256 quedan en el directorio de salida.
