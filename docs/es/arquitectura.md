# Cómo está organizado el proyecto

[English](../en/architecture.md) | **Español** · [Guía de uso](../../README.es.md)

La reorganización conserva el esquema de los lotes, los identificadores de trabajos, los tokens y las coordenadas. Los tres archivos Python de la raíz son lanzadores; la implementación está dentro de `docking_matrix/`.

```text
app.py                       Inicio habitual y CLI compatible
setup_local.py               Instalación y comprobación de HDOCKlite
result_monitor.py            Lanzador del monitor independiente
docking_matrix/
    __main__.py              Inicio con python -m docking_matrix
    cli.py                   Argumentos de consola
    pipeline.py              Coordinación y persistencia del lote
    models.py                Definición de datos compartidos
    project_paths.py         Ubicación de recursos y configuración
    provider_settings.py     Política de fuentes de estructuras
    ui/                      Interfaz, construcción de pestañas y diálogo de fuentes
    structures/              Descarga, caché, proveedores y preparación
    engines/                 Adaptadores de hdock_batch y HDOCKlite
    results/                 Scores, exportación y archivos de modelos
    monitoring/              Monitor y notificaciones de escritorio
tests/                       Pruebas automatizadas y fixtures compartidas
examples/                    CSV de ejemplo
docs/es/                     Guías en español
docs/en/                     Guías en inglés
```

Los directorios `.venv/`, `.playwright-browsers/`, `tools/`, `hdock_batch/`, `pdb_cache/` y `runs/` son recursos locales o generados, excluidos de Git. No forman parte de la arquitectura del código ni se incluyen en su distribución. `user_settings.json` también es privado.

## Recorrido de una operación

La ampliación por secuencias usa `structures/sequences.py` para normalizar FASTA,
UniProt, NCBI y CDS; `sequence_models.py` consulta APIs documentadas y verifica las
cadenas; `universal.py` coordina la cascada; `sequence_cache.py` conserva versiones
por secuencia/protocolo y `colabfold_provider.py` aísla el proceso externo opcional.
`ui/structure_workspace.py` coordina su ventana y delega la lógica científica.
Consulta [secuencias](secuencias.md). Estos módulos no contienen lógica de docking.

1. `cli.py` inicia la interfaz o la preparación por consola.
2. `ui/application.py` recoge las opciones, coordina tareas y consume eventos en el hilo Tk. `ui/layout.py` construye las pestañas y `ui/provider_dialog.py` edita la política.
3. `Pipeline` valida entradas y conserva el estado. Delega la obtención y preparación a `structures/`; genera los pares a partir de las estructuras válidas.
4. Los adaptadores de `engines/` ejecutan procesos externos. El servidor usa tokens; HDOCKlite guarda resultados locales independientes.
5. `results/` interpreta respuestas y genera tablas/modelos. El monitor usa el mismo pipeline desde un proceso separado.

## Qué modificar según la necesidad

| Necesidad | Punto de entrada |
| --- | --- |
| Cambiar distribución visual o botones | `docking_matrix/ui/layout.py` |
| Cambiar una acción de la ventana | `docking_matrix/ui/application.py` |
| Cambiar el diálogo de configuración | `docking_matrix/ui/provider_dialog.py` |
| Entender los campos guardados | `docking_matrix/models.py` y `pipeline.py` |
| Añadir una fuente de estructuras | `structures/structure_providers.py`, `data_fetcher.py` y `provider_settings.py` |
| Cambiar score o exportación | `results/results_parser.py` |
| Cambiar ejecución o reanudación | `engines/job_runner.py` o `engines/local_engine.py` |
| Cambiar notificaciones o seguimiento | `monitoring/` |

`TypedDict` explica las claves sin cambiar la representación JSON ni convertir automáticamente los datos. La validación en ejecución sigue en los validadores de CSV, modelos y lotes. El flujo `_fetch_legacy` se conserva intencionalmente para políticas históricas y PDB propios; comparte la copia de caché con el flujo configurable.

## Trabajar y comprobar cambios

El modo Google Colab automático se divide en `structures/colab_bridge.py`
(cliente y ciclo de vida), `colab_bridge_worker.py` (proceso Python 3.13 con el
SDK oficial), `colab_remote.py` (protocolo determinista, transferencia y verificación)
y `ui/colab_connection.py` (conexión autorizada por el usuario). El resto de la app
conserva compatibilidad Python 3.9. `setup_colab_bridge.py` instala el conector en
`tools/`, excluido de Git. Los tokens viven en memoria; no pertenecen a los lotes.
El modo manual sigue en `colab_handoff.py`; ambos importan modelos con la misma
validación de identidad y numeración. No se utilizan agentes de lenguaje.

Desde la raíz:

```powershell
.venv\Scripts\python app.py
.venv\Scripts\python -m docking_matrix --help
.venv\Scripts\python -W error::ResourceWarning -m unittest discover -s tests -t . -v
```

Las fixtures están en `tests/fixtures.py`; los tests no dependen de otros archivos `test_*.py`. Las pruebas no envían docking real. Los ensayos científicos y sus modelos se conservan en carpetas de validación externas al código.

El formato usa Black, 100 caracteres por línea y sintaxis objetivo Python 3.9, configurados en `pyproject.toml`. Black es una herramienta de desarrollo opcional, no una dependencia de la aplicación. Evita agrupar instrucciones con punto y coma y documenta los efectos sobre archivos, red y estado de las funciones importantes.

Mover el código no mueve los lotes existentes: sus rutas absolutas siguen apuntando a sus archivos originales. Para cambiarlos de ubicación hace falta un procedimiento de migración separado. No borres ni regeneres tokens para actualizar código.
