"""Instala el modo Python oficial de DockQ 2.1.3 con sus avisos, sin compilador."""

import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tarfile

import requests


VERSION = "2.1.3"
URL = "https://files.pythonhosted.org/packages/c1/a5/df80285b0f2e5b94562ccc1656ba8f3eaff34f7428ea04f26dad28894ae0/dockq-2.1.3.tar.gz"
SHA256 = "50c4e2b4bced3bf865b12061ec0b56e23de1383dc70b445441848224f6c72c0d"


def install():
    output = Path(__file__).resolve().parent / "tools" / "dockq"
    response = requests.get(URL, timeout=(10, 60))
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest() != SHA256:
        raise ValueError("El archivo descargado no coincide con DockQ 2.1.3.")
    subprocess.run([
        sys.executable, "-m", "pip", "install", "--upgrade", "--target", str(output),
        "parallelbar>=2,<3", "networkx>=3,<4",
    ], check=True)
    with tarfile.open(fileobj=io.BytesIO(response.content)) as source:
        prefix = f"dockq-{VERSION}"
        for name in ("DockQ.py", "parsers.py", "constants.py", "operations_nocy.py"):
            (output / name).write_bytes(source.extractfile(f"{prefix}/src/DockQ/{name}").read())
        (output / "LICENSE").write_bytes(source.extractfile(f"{prefix}/LICENSE").read())
    subprocess.run([sys.executable, str(output / "DockQ.py"), "--help"], check=True,
                   stdout=subprocess.DEVNULL)
    print(f"DockQ {VERSION} listo en {output}")


if __name__ == "__main__":
    install()
