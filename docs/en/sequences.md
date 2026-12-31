# Structure retrieval from protein sequences

Development version: `0.5.0.dev0`. Sequence resolution is in `structures/sequences.py`,
exact model lookup/conversion in `sequence_models.py`, orchestration in `universal.py`,
versioned cache in `sequence_cache.py`, and external prediction in
`colabfold_provider.py`. The UI delegates these operations from
`ui/structure_workspace.py`; docking engines remain separate.

Supports proteins without UniProt, while preserving existing CSV files, batches
and docking engines. This does not guarantee a suitable model for every sequence.
The interface remains Spanish; see the [Spanish guide](../es/secuencias.md).

## Workflow

Open **Obtener estructuras · FASTA / NCBI** on the Proteins tab. Paste multi-FASTA
or identifiers, one per line, or load FASTA/GenBank. **Leer entrada** retrieves
sequences and annotations only. Filter and select proteins; genomes are never
automatically folded. Excluded CDS and reasons appear in the log.

Optionally apply a 1-based inclusive residue interval or create point variants
(positions refer to the complete reference sequence). **Buscar modelos** lists
AlphaFold/PDB candidates; **Obtener estructuras** follows preferences or an explicit
provider. These operations send sequences to the remote provider; obtain appropriate
authorization before sharing confidential sequences. ColabFold may use remote MSA.

Review provenance, coverage and confidence. Download another exact candidate,
assign a local PDB, open models in PyMOL/ChimeraX or export FASTA. Choose group and
category and **Añadir seleccionadas a la matriz**. Repeat for the other group,
then prepare a new batch normally. Sessions persist under `runs/estructuras_*`;
keep their PDB files until batch preparation copies them. No docking is submitted
from the sequence window.

## Inputs and exact retrieval

- UniProt: `P04637`, or an unambiguous gene/protein name.
- NCBI Protein: `NP_000537.3` or `NCBI:NP_000537.3`; resolved versions are recorded.
- Genome: `NCBI_GENOME:NC_012920.1#ALL_CDS` lists CDS, without predicting them.
- Specific CDS: `NCBI_GENOME:accession#CDS:gene=value`, `#CDS:locus_tag=value`, or
  `#CDS:protein_id=value`. These are distinct fields; matches must be unique.
- FASTA: standard amino acids only; ambiguous/nonstandard residues and `*` are
  rejected without replacement. CSV uses `SEQ:name` with `secuencia`, optionally
  `organismo`, `taxid`, `residuo_inicio`, `residuo_fin` and `pdb_local`.
- Variants: `P04637@R175H`; quote comma-separated mutation lists in CSV. Reference
  residues are checked and parent sequence hashes retained.
- Local PDB: existing import remains available. Sequence-workspace imports require
  exact coverage of the requested sequence/interval.
  **Importar PDB** can also derive entries from observed chains, with an explicit
  warning about possible missing sequence. The import-source selector records
  user-declared provenance; Local remains the default and does not assume pLDDT.

GenBank prefers `/translation`; otherwise only complete CDS without recoding
exceptions are translated, respecting genetic code, codon start, strand and joined
locations. Pseudogenes/unusable translations are reported. Annotated partial
translations carry warnings. Install Biopython with `pip install -r requirements.txt`.

The documented [AlphaFold API](https://alphafold.ebi.ac.uk/api-docs) endpoint
`/api/sequence/summary`, `type=sequence`, retrieves exact matches, including non-UniProt
records when returned. This does not automate website BLAST similarity search or
guarantee coverage of all collaborator datasets. Original model/provider are stored.
UniProt sequence workflows first try accession retrieval and verify the result.

[RCSB sequence search](https://search.rcsb.org/) queries experimental entities
(minimum 25 residues). Downloaded chains must exactly cover the requested sequence
with all C-alpha residues. Homologues, variants and partial models are not silently
substituted. Coordinates are preserved; isolated chains are renumbered to reference
positions. Assemblies, glycans and cofactors require scientific review. Automatic
selection is recorded; previous model files remain separate for comparison.

## Optional ColabFold / AlphaFold 2

**Cargar Excel** reads the first sheet of an `.xlsx` with `identificador` or
`secuencia` in the header. Optional headers include `nombre_comun`, `tipo`,
`categoria`, `organismo`, `taxid`, `residuo_inicio`, and `residuo_fin`.
Use **Aplicar grupo/categoría** before adding rows without a role to the matrix.
**Buscar en todas las bases** lists existing candidates and keeps results from
successful sources if a different source fails.

For computers without NVIDIA GPUs, use [automatic or manual Google Colab](google-colab.md).
Automatic mode uses Google's official bridge after notebook connection and returns
verified models to the app. Manual ZIP/PDB import remains available. Both preserve
provenance and reference numbering; the preferred mode is stored in Settings.

### Alternative local installation

Install [ColabFold](https://github.com/sokrypton/ColabFold) or
[LocalColabFold](https://github.com/YoshitakaMo/localcolabfold) separately, preferably
in WSL2 on Windows. Do not install JAX into the Tkinter environment. No predictor,
weights or large databases are installed automatically.

In **⚙ Configuración**, configure a command JSON list such as
`["/home/your_user/colabfold/bin/colabfold_batch"]`, using a real path, and the WSL
distribution name (blank for native execution). Enable/reorder explicitly or
select ColabFold just for one workspace operation.

Uses `alphafold2_ptm` monomer prediction through subprocess without a shell.
Recycles and seed are configurable; JSON also accepts `max_length` (1000) and
`timeout_seconds` (14400). Checks `--help` and `nvidia-smi`, which do not certify
JAX/CUDA compatibility. CPU needs explicit opt-in (`JAX_PLATFORMS=cpu`) and may be
impractically slow. Retains FASTA, command, parameters, state, elapsed time, process
log, models and available PAE/JSON. Rank 001 is selected, preferring relaxed, and
sequence-checked. After cancelling a WSL launcher, check for surviving children.

Local prediction commonly queries a remote shared MSA server and may download
weights; respect service limits. Configure a real installation/weights revision
and update it after upgrades. Without one, results are archived but not reused
automatically from cache. Retain MSAs/software versions for reproducibility.

Without local installation, connect the automatic bridge or export FASTA and use
the official notebook manually. There is no AlphaFold Server backend.
Free Colab quotas, GPU availability and runtime are not guaranteed.

## Storage and CLI

`pdb_cache/sequence_models/` stores integrity-checked immutable versions keyed by
sequence, region start, chains, provider, selection and protocol. ColabFold adds
settings and installation revision. Previous cache remains compatible. Sequence
or interval changes require a new batch.

`pipeline_config.json` retains provenance/hashes. `structure_report.csv` adds
sequence source/hash, organism, TaxID, length, identity, coverage and model ID.
`needs_manual_modeling.txt` records failures; transient errors remain retryable,
while genomic requests may require explicit CDS selection. Existing docking
tables retain source and pLDDT for each participant.

`python app.py --prepare-csv input.csv --output new_batch --providers alphafold,pdb,esmfold`
prepares without docking. Add `colabfold` and `--colabfold-config settings.json` for
an installed predictor. `--no-fallback` tries only AlphaFold while preserving
explicit local input. `python app.py --list-cds NC_012920.1 --output cds` writes
`cds.json` and `cds_omitidas.json` without prediction.

[CSV](../../examples/entrada_universal.csv) and [FASTA](../../examples/proteinas.fasta)
examples demonstrate syntax, not interactions or negative controls. High pLDDT
does not establish binding, stability or mutation-induced changes. Experimental
and manual B-factors are not treated as pLDDT; low-confidence warnings do not block docking.
