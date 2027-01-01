# Herramientas, datos y servicios externos

[English](THIRD_PARTY_NOTICES.en.md) | **Español**

La licencia personalizada de Docking Matrix se aplica únicamente a los componentes originales del proyecto. No cambia las condiciones de sus dependencias ni concede derechos sobre código, ejecutables, modelos, estructuras o datos de terceros.

Para Windows, el inventario de versiones y avisos de los paquetes realmente incluidos está en `third-party-licenses/INDEX.md` dentro de la instalación y en el ZIP de avisos de cada [publicación](https://github.com/mortismain777-spec/docking-proteina-a-proteina/releases). Ese inventario incluye las dependencias transitivas y los avisos del runtime nativo.

| Componente | Relación con la app | Condiciones oficiales |
| --- | --- | --- |
| HDOCKlite | Motor opcional instalado por el usuario; no se distribuyen sus ejecutables en este repositorio ni en el ZIP del proyecto | [Licencia oficial](https://github.com/huang-laboratory/HDOCKlite/blob/main/LICENSE.txt): uso académico/no comercial y restricciones de redistribución; consultar a sus autores para uso comercial. |
| hdock_batch | Script externo opcional clonado por el usuario; se invoca por subprocess y no se incluye en la distribución | [Repositorio](https://github.com/SidSin0809/hdock_batch). Revisar sus condiciones y las del servidor HDOCK. |
| pandas, requests, openpyxl, Gemmi y Windows-Toasts | Dependencias instaladas por separado mediante requirements.txt | Conservar sus licencias y avisos si se redistribuyen paquetes o ejecutables que las incluyan. [pandas](https://github.com/pandas-dev/pandas), [requests](https://github.com/psf/requests), [openpyxl](https://openpyxl.readthedocs.io/), [Gemmi](https://github.com/project-gemmi/gemmi), [Windows-Toasts](https://github.com/DatGuy1/Windows-Toasts). |
| Python / Tkinter | Entorno de ejecución e interfaz | [Licencias de Python](https://docs.python.org/3/license.html). |
| PyWin32-ctypes | Acceso al Administrador de credenciales de Windows para recordar la clave de Biohub | [Proyecto y licencia](https://github.com/enthought/pywin32-ctypes). |
| Google Colab MCP / FastMCP / uv | Conector opcional instalado en un entorno independiente; no se incluyen sus paquetes ni Python descargado en el repositorio | [Puente oficial](https://github.com/googlecolab/colab-mcp), [FastMCP](https://github.com/jlowin/fastmcp), [uv](https://github.com/astral-sh/uv). Conservar sus licencias al redistribuirlos y respetar las condiciones de Google Colab. |
| Biopython | Lectura de GenBank y traducción de CDS; dependencia separada | [Licencia y avisos oficiales](https://biopython.org/wiki/License); conservarlos al redistribuir la dependencia. |
| ColabFold / AlphaFold 2 | Proveedor opcional ejecutado en Google Colab o en una instalación local. El repositorio de Docking Matrix contiene la integración | [Repositorio original](https://github.com/sokrypton/ColabFold) y [LocalColabFold](https://github.com/YoshitakaMo/localcolabfold). Consulta las condiciones del código, los pesos, las bases de datos de MSA y Google Colab. |
| AlphaFold DB, UniProt, NCBI, PDB/PDBe y SWISS-MODEL | Fuentes remotas de secuencias y estructuras | Se aplican sus términos, licencias de datos, límites y requisitos de citación. La procedencia se registra por estructura. |
| Biohub ESMFold2 | Predicción remota opcional con la cuenta del usuario | [Documentación de la API](https://docs.biohub.ai/api/protein/models/fold) y [ficha de ESMFold2.1-Fast](https://huggingface.co/biohub/ESMFold2.1-Fast). ESMFold v1 figura en lotes históricos. |
| PyMOL y ChimeraX | Visores externos seleccionados por el usuario | No se distribuyen ni relicencian en este proyecto. |
| DockQ 2.1.3 | Comparación opcional de poses experimentales. La instalación separada conserva el archivo LICENSE original | [Proyecto original y licencia MIT](https://github.com/wallnerlab/DockQ). Si se usa, cita [DockQ v2](https://doi.org/10.1093/bioinformatics/btae586). |
| OpenMM, PDBFixer y Matplotlib | Dependencias opcionales para preparar, simular y visualizar contactos durante la dinámica | [OpenMM](https://github.com/openmm/openmm), [PDBFixer](https://github.com/openmm/pdbfixer), [Matplotlib](https://github.com/matplotlib/matplotlib). |
| FileLock | Dependencia opcional que evita abrir una simulación para escritura desde dos procesos a la vez | [FileLock](https://github.com/tox-dev/filelock). |

Los lotes, estructuras descargadas, modelos, configuraciones personales y resultados no forman parte del código distribuido. Una autorización empresarial de Andrés Ahumada cubre sólo los derechos que pueda conceder sobre Docking Matrix; puede ser necesario obtener permisos adicionales de los proveedores externos.

## Referencias para publicaciones

Cita Docking Matrix con [CITATION.cff](CITATION.cff) e indica la versión o el commit. Añade las referencias que correspondan al método y a los datos de tu estudio. Registra el motor y su versión, las accesiones de secuencia y los identificadores y cadenas PDB utilizados. Para modelos generados, registra el proveedor y el modelo exacto.

| Herramienta o fuente utilizada | Referencia |
| --- | --- |
| ColabFold con AlphaFold2 | Mirdita et al. (2022), *ColabFold: making protein folding accessible to all*. [Artículo](https://doi.org/10.1038/s41592-022-01488-1). Jumper et al. (2021), *Highly accurate protein structure prediction with AlphaFold*. [Artículo](https://doi.org/10.1038/s41586-021-03819-2). |
| AlphaFold DB | Además de Jumper et al., Varadi et al. (2022 y 2024). [Artículo original](https://doi.org/10.1093/nar/gkab1061) y [actualización](https://doi.org/10.1093/nar/gkad1011). |
| Biohub ESMFold2.1-Fast | Candido et al. (2026), *Language Modeling Materializes a World Model of Protein Biology*. [Preprint](https://doi.org/10.64898/2026.06.03.729735). Identificador de API `esmfold2.1-fast`. |
| ESMFold v1 en lotes históricos | Lin et al. (2023). [Artículo original de ESMFold](https://doi.org/10.1126/science.ade2574). |
| HDOCK web | Yan et al. (2017 y 2020). [Artículo del servidor](https://doi.org/10.1093/nar/gkx407) y [protocolo](https://doi.org/10.1038/s41596-020-0312-x). Si automatizaste los envíos, incluye [hdock_batch](https://github.com/SidSin0809/hdock_batch) y su commit. |
| Motor local HDOCKlite | Indica que usaste el motor local y sigue las [referencias del proyecto HDOCKlite](https://github.com/huang-laboratory/HDOCKlite#references). |
| PDB y PDBe/SIFTS | Cita la entrada PDB y su publicación original según la [guía de RCSB](https://www.rcsb.org/pages/policies). Para el mapeo de residuos, usa las [referencias de SIFTS](https://www.ebi.ac.uk/pdbe/docs/sifts/index.html). Por ejemplo, [1UBQ y su artículo](https://www.rcsb.org/structure/1UBQ). |
| UniProt y GenBank | UniProt Consortium (2025). [Artículo](https://doi.org/10.1093/nar/gkae1010). Sayers et al. (2024). [Artículo de GenBank](https://doi.org/10.1093/nar/gkad903). Incluye el registro y la versión cuando corresponda. |
| SWISS-MODEL Repository | Bienert et al. (2017). [Artículo del repositorio](https://doi.org/10.1093/nar/gkw1132) y [referencias oficiales](https://swissmodel.expasy.org/docs/references). |
| Biopython y Gemmi | Cock et al. (2009). [Biopython](https://doi.org/10.1093/bioinformatics/btp163). Wojdyr (2022). [Gemmi](https://doi.org/10.21105/joss.04200). |
| ChimeraX y PyMOL | Pettersen et al. (2021). [ChimeraX](https://doi.org/10.1002/pro.3943). Para PyMOL usa la versión empleada y el [formato oficial](https://pymol.org/pymol-support/). |
