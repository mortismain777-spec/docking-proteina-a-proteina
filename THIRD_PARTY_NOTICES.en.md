# External tools, data and services

**English** | [Español](THIRD_PARTY_NOTICES.md)

The custom Docking Matrix license applies only to original project components. It does not change dependency terms or grant rights over third-party code, executables, models, structures or data.

On Windows, the exact bundled versions and notices are listed in the installed `third-party-licenses/INDEX.md` and in the separate notices ZIP attached to each [release](https://github.com/mortismain777-spec/docking-proteina-a-proteina/releases). The inventory includes transitive dependencies and native runtime notices.

| Component | Relationship to the app | Official conditions |
| --- | --- | --- |
| HDOCKlite | Optional engine installed by the user; its executables are not distributed in this repository or the project ZIP | [Official license](https://github.com/huang-laboratory/HDOCKlite/blob/main/LICENSE.txt): academic/noncommercial use and redistribution restrictions; contact its authors for commercial use. |
| hdock_batch | Optional external script cloned by the user; invoked through subprocess and not included in the distribution | [Repository](https://github.com/SidSin0809/hdock_batch). Review its conditions and those of the HDOCK server. |
| pandas, requests, openpyxl, Gemmi and Windows-Toasts | Dependencies installed separately through requirements.txt | Retain their licenses and notices when redistributing packages or executables that include them. [pandas](https://github.com/pandas-dev/pandas), [requests](https://github.com/psf/requests), [openpyxl](https://openpyxl.readthedocs.io/), [Gemmi](https://github.com/project-gemmi/gemmi), [Windows-Toasts](https://github.com/DatGuy1/Windows-Toasts). |
| Python / Tkinter | Runtime and interface | [Python licenses](https://docs.python.org/3/license.html). |
| PyWin32-ctypes | Access to Windows Credential Manager for remembering a Biohub key | [Project and license](https://github.com/enthought/pywin32-ctypes). |
| Google Colab MCP / FastMCP / uv | Optional connector installed in an isolated environment; downloaded packages and Python are not bundled in this repository | [Official bridge](https://github.com/googlecolab/colab-mcp), [FastMCP](https://github.com/jlowin/fastmcp), [uv](https://github.com/astral-sh/uv). Retain their licenses when redistributing and follow Google Colab terms. |
| Biopython | Separate dependency for GenBank parsing and CDS translation | Retain its [official license and notices](https://biopython.org/wiki/License) when redistributing the dependency. |
| ColabFold / AlphaFold 2 | Optional predictor run in Google Colab or in a local installation. The Docking Matrix repository contains the integration | [Original repository](https://github.com/sokrypton/ColabFold) and [LocalColabFold](https://github.com/YoshitakaMo/localcolabfold). Check the terms of the code, weights, MSA databases and Google Colab. |
| AlphaFold DB, UniProt, NCBI, PDB/PDBe and SWISS-MODEL | Remote sequence and structure sources | Their terms, data licenses, limits and citation requirements apply. Provenance is recorded for each structure. |
| Biohub ESMFold2 | Optional remote prediction using the user's account | [API documentation](https://docs.biohub.ai/api/protein/models/fold) and [ESMFold2.1-Fast model card](https://huggingface.co/biohub/ESMFold2.1-Fast). ESMFold v1 appears in historical batches. |
| PyMOL and ChimeraX | External viewers selected by the user | Not distributed or relicensed by this project. |
| DockQ 2.1.3 | Optional pose comparison against experimental structures. Its separate installation preserves the original LICENSE file | [Upstream repository and MIT license](https://github.com/wallnerlab/DockQ). If used, cite [DockQ v2](https://doi.org/10.1093/bioinformatics/btae586). |
| OpenMM, PDBFixer and Matplotlib | Optional dependencies for simulation preparation, execution, and contact plots | [OpenMM](https://github.com/openmm/openmm), [PDBFixer](https://github.com/openmm/pdbfixer), [Matplotlib](https://github.com/matplotlib/matplotlib). |
| FileLock | Optional dependency that prevents two processes from writing to the same simulation | [FileLock](https://github.com/tox-dev/filelock). |

Batches, downloaded structures, models, personal settings and results are not part of the distributed code. Business permission from Andrés Ahumada covers only rights he can grant over Docking Matrix; external providers may require additional permissions.

## References for publications

Cite Docking Matrix using [CITATION.cff](CITATION.cff) and include the version or commit. Add the references that apply to the methods and data in your study. Record the docking engine and version, sequence accessions, and PDB identifiers and chains. For predicted structures, report the provider and exact model.

| Tool or data source used | Reference |
| --- | --- |
| ColabFold with AlphaFold2 | Mirdita et al. (2022), *ColabFold: making protein folding accessible to all*. [Paper](https://doi.org/10.1038/s41592-022-01488-1). Jumper et al. (2021), *Highly accurate protein structure prediction with AlphaFold*. [Paper](https://doi.org/10.1038/s41586-021-03819-2). |
| AlphaFold DB | In addition to Jumper et al., cite Varadi et al. (2022 and 2024). [Original paper](https://doi.org/10.1093/nar/gkab1061) and [update](https://doi.org/10.1093/nar/gkad1011). |
| Biohub ESMFold2.1-Fast | Candido et al. (2026), *Language Modeling Materializes a World Model of Protein Biology*. [Preprint](https://doi.org/10.64898/2026.06.03.729735). API identifier `esmfold2.1-fast`. |
| ESMFold v1 in historical batches | Lin et al. (2023). [Original ESMFold paper](https://doi.org/10.1126/science.ade2574). |
| HDOCK web server | Yan et al. (2017 and 2020). [Server paper](https://doi.org/10.1093/nar/gkx407) and [protocol](https://doi.org/10.1038/s41596-020-0312-x). For batch submission, record [hdock_batch](https://github.com/SidSin0809/hdock_batch) and its commit. |
| Local HDOCKlite engine | Report that you used the local engine and follow the [HDOCKlite project references](https://github.com/huang-laboratory/HDOCKlite#references). |
| PDB and PDBe/SIFTS | Cite the PDB entry and its primary publication according to the [RCSB guide](https://www.rcsb.org/pages/policies). For residue mapping, see the [SIFTS references](https://www.ebi.ac.uk/pdbe/docs/sifts/index.html). For example, see [1UBQ and its paper](https://www.rcsb.org/structure/1UBQ). |
| UniProt and GenBank | UniProt Consortium (2025). [Paper](https://doi.org/10.1093/nar/gkae1010). Sayers et al. (2024). [GenBank paper](https://doi.org/10.1093/nar/gkad903). Include the record and version where applicable. |
| SWISS-MODEL Repository | Bienert et al. (2017). [Repository paper](https://doi.org/10.1093/nar/gkw1132) and [official references](https://swissmodel.expasy.org/docs/references). |
| Biopython and Gemmi | Cock et al. (2009). [Biopython](https://doi.org/10.1093/bioinformatics/btp163). Wojdyr (2022). [Gemmi](https://doi.org/10.21105/joss.04200). |
| ChimeraX and PyMOL | Pettersen et al. (2021). [ChimeraX](https://doi.org/10.1002/pro.3943). For PyMOL, report the version and use the [official citation format](https://pymol.org/pymol-support/). |
