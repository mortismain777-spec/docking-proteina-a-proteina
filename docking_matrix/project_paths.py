"""Rutas del proyecto independientes del directorio desde el que se inicia Python.

La configuración y los motores permanecen fuera del paquete. Los lotes conservan
sus rutas absolutas históricas; reorganizar código no debe mover sus estructuras.
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DOCS_DIR = PROJECT_ROOT / "docs"
EXAMPLES_DIR = PROJECT_ROOT / "examples"
