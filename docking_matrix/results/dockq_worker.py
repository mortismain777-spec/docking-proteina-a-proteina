"""Ejecuta la implementación oficial y serializa las métricas en un proceso aislado."""

import json
from pathlib import Path
import runpy
import sys


def main(script, pose, native):
    sys.path.insert(0, str(Path(script).parent))
    dockq = runpy.run_path(script)
    load = dockq["load_PDB"]
    result, _ = dockq["run_on_all_native_interfaces"](
        load(pose), load(native), chain_map={"A": "A", "B": "B"}, no_align=True,
    )
    if len(result) != 1:
        raise ValueError("Las cadenas experimentales elegidas no contienen una interfaz evaluable.")
    # Algunas versiones de NumPy conservan escalares float32 en los resultados de DockQ.
    print(json.dumps(next(iter(result.values())), default=lambda value: value.item(), allow_nan=False))


if __name__ == "__main__":
    main(*sys.argv[1:])
