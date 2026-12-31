"""Inventaría los paquetes del Python distribuido y conserva sus avisos originales."""

from importlib.metadata import distributions
from pathlib import Path
import shutil
import sys


def is_notice(relative):
    return "licenses" in relative.parts or relative.name.casefold().startswith(
        ("license", "licence", "copying", "notice", "copyright", "authors", "third-party", "third_party")
    )


def collect(output):
    runtime = Path(sys.executable).resolve().parent
    packages = runtime / "Lib" / "site-packages"
    installed = sorted(distributions(path=[str(packages)]), key=lambda dist: dist.name.casefold())
    if not installed:
        raise RuntimeError("No se encontraron paquetes en el runtime del instalador.")

    inventory = [
        "# Componentes incluidos / Bundled components",
        "",
        f"CPython {sys.version.split()[0]}. {len(installed)} paquetes Python / Python packages.",
        "",
        "[Python, Tcl/Tk y bibliotecas nativas / runtime libraries](RUNTIME.md)",
        "",
        "Los avisos corresponden al contenido de este instalador. / These notices apply to this installer.",
        "",
        "| Paquete / Package | Versión / Version | Licencia declarada / Declared license | Avisos / Notices |",
        "| --- | --- | --- | --- |",
    ]
    for dist in installed:
        folder = f"packages/{dist.name.lower().replace('_', '-')}-{dist.version}"
        target = output / folder
        for relative in dist.files or ():
            if relative.is_absolute() or ".." in relative.parts or not is_notice(relative):
                continue
            source = packages / relative
            if source.is_file():
                # La carpeta de destino ya identifica paquete y versión.
                notice_path = (
                    Path("metadata", *relative.parts[1:])
                    if relative.parts[0].endswith(".dist-info") else relative
                )
                destination = target / notice_path
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
        if not any(path.is_file() for path in target.rglob("*")):
            raise RuntimeError(f"Falta el aviso de {dist.name} {dist.version}.")

        classifiers = dist.metadata.get_all("Classifier", [])
        licenses = [term.rsplit(" :: ", 1)[-1] for term in classifiers if term.startswith("License ::")]
        declared = dist.metadata.get("License-Expression") or "; ".join(licenses) or "Ver avisos / See notices"
        project = f"https://pypi.org/project/{dist.name}/{dist.version}/"
        if dist.name == "colab-mcp":
            project = "https://github.com/googlecolab/colab-mcp"
        inventory.append(f"| [{dist.name}]({project}) | {dist.version} | {declared} | [Files]({folder}/) |")

    (output / "INDEX.md").write_text("\n".join(inventory) + "\n", encoding="utf-8")


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
