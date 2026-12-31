"""Instala sólo el puente oficial en un entorno aislado; no instala modelos en el PC."""

from __future__ import annotations
import os
from pathlib import Path
import subprocess
import sys
import venv

REVISION = "b9ab3899e0f1fa493390b1fd6d54aa2e464ecdf1"


def install():
    root = Path(__file__).resolve().parent / "tools" / "colab-bridge"
    bootstrap = root / "bootstrap"
    bin_dir = "Scripts" if os.name == "nt" else "bin"
    executable = "python.exe" if os.name == "nt" else "python"
    uv_name = "uv.exe" if os.name == "nt" else "uv"
    venv.EnvBuilder(with_pip=True).create(bootstrap)
    subprocess.run(
        [str(bootstrap / bin_dir / executable), "-m", "pip", "install", "uv==0.13.9"], check=True
    )
    env = {**os.environ, "UV_PYTHON_INSTALL_DIR": str(root / "python")}
    uv = str(bootstrap / bin_dir / uv_name)
    subprocess.run(
        [uv, "python", "install", "3.13", "--no-bin", "--no-registry", "--system-certs"],
        env=env,
        check=True,
    )
    python = subprocess.check_output(
        [uv, "python", "find", "--managed-python", "3.13"], env=env, text=True
    ).strip()
    target = root / "env"
    if not (target / bin_dir / executable).exists():
        subprocess.run([uv, "venv", "--python", python, str(target)], env=env, check=True)
    subprocess.run(
        [
            uv,
            "pip",
            "install",
            "--python",
            str(target / bin_dir / executable),
            "--system-certs",
            f"https://github.com/googlecolab/colab-mcp/archive/{REVISION}.zip",
        ],
        env=env,
        check=True,
    )
    print("Puente instalado. Abre ⚙ Configuración → Conectar Google Colab en la app.")


if __name__ == "__main__":
    install()
