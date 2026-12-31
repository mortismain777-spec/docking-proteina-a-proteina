# Project organization

**English** | [Español](../es/arquitectura.md) · [User guide](../../README.md)

The reorganization retains batch schemas, job identifiers, tokens and coordinates. The three root Python files are launchers; implementation lives in `docking_matrix/`.

```text
app.py                       Compatible GUI / preparation CLI launcher
setup_local.py               HDOCKlite setup and checks
result_monitor.py            Independent monitor launcher
docking_matrix/
    __main__.py              python -m docking_matrix entry point
    cli.py                   Command-line arguments
    pipeline.py              Batch coordination and persistence
    models.py                Shared data contracts
    project_paths.py         Resource and configuration locations
    provider_settings.py     Structure provider policy
    ui/                      Window, tab construction and provider dialog
    structures/              Acquisition, cache, providers and preparation
    engines/                 hdock_batch and HDOCKlite adapters
    results/                 Scores, exports and model files
    monitoring/              Independent monitor and desktop notifications
tests/                       Automated checks and shared fixtures
examples/                    Example input CSVs
docs/es/                     Spanish guides
docs/en/                     English guides
```

`.venv/`, `.playwright-browsers/`, `tools/`, `hdock_batch/`, `pdb_cache/` and `runs/` are local or generated resources excluded from Git and source distributions. `user_settings.json` is also private.

## Operation flow

1. `cli.py` starts the GUI or command-line preparation.
2. `ui/application.py` reads options, coordinates tasks and consumes events on the Tk thread. `ui/layout.py` builds tabs; `ui/provider_dialog.py` edits source policy.
3. `Pipeline` validates input and retains state. It delegates acquisition/preparation to `structures/`, then creates pairs from valid structures.
4. `engines/` adapters execute external processes. Server jobs use tokens; local HDOCKlite results remain separate.
5. `results/` interprets responses and exports tables/models. The independent monitor uses the same pipeline in another process.

## Where to make changes

| Need | Starting point |
| --- | --- |
| Layout and buttons | `docking_matrix/ui/layout.py` |
| Window actions | `docking_matrix/ui/application.py` |
| Provider settings dialog | `docking_matrix/ui/provider_dialog.py` |
| Stored data fields | `docking_matrix/models.py` and `pipeline.py` |
| Another structure source | `structures/structure_providers.py`, `data_fetcher.py`, `provider_settings.py` |
| Scores and exports | `results/results_parser.py` |
| Execution/resuming | `engines/job_runner.py` or `engines/local_engine.py` |
| Notifications and monitoring | `monitoring/` |

`TypedDict` documents fields without changing JSON representation or converting data automatically. Runtime validation remains in CSV, structure and batch validators. `_fetch_legacy` intentionally retains historical policies and explicit local PDB behavior; both acquisition paths share the cache-copy operation.

## Development checks

Automatic Google Colab separates `structures/colab_bridge.py` (client/lifecycle),
`colab_bridge_worker.py` (isolated Python 3.13 official SDK), `colab_remote.py`
(deterministic execution, transfer and validation), and `ui/colab_connection.py`
(user-approved connection). The main app keeps Python 3.9 compatibility.
`setup_colab_bridge.py` installs the connector under Git-ignored `tools/`.
Tokens stay in memory rather than batch configuration. Manual handoff remains
available and shares exact-sequence/numbering validation. No language-model agents.

Run from the project root:

```powershell
.venv\Scripts\python app.py
.venv\Scripts\python -m docking_matrix --help
.venv\Scripts\python -W error::ResourceWarning -m unittest discover -s tests -t . -v
```

Shared fixtures live in `tests/fixtures.py`; tests do not import other `test_*.py` modules. Automated tests do not submit real docking jobs. Scientific comparison runs and models belong in separate validation folders.

Formatting uses Black with 100-character lines and Python 3.9 syntax, configured in `pyproject.toml`. Black is an optional development tool, not an application dependency. Avoid multiple statements per line and document important functions' effects on files, network and state.

Moving code does not move saved batches. Their absolute paths continue to reference original files; relocating them requires a separate migration procedure. Do not delete or regenerate tokens when updating code.
