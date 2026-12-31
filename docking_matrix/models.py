"""Contratos de datos compartidos, compatibles con los JSON históricos.

TypedDict documenta claves y tipos sin transformar los valores guardados. Los
campos opcionales permiten leer lotes anteriores a la incorporación de metadatos.
Los validadores de entrada y de estructuras conservan la validación en ejecución.
"""

from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional, TypedDict

PairState = Literal[
    "preparado",
    "enviado",
    "completado",
    "pendiente_o_formato_desconocido",
    "error_envio",
    "error_consulta",
    "error_local",
]


class ProteinInput(TypedDict, total=False):
    """Fila normalizada del CSV; los límites de residuos son inclusivos."""

    tipo: Literal["ligando", "receptor"]
    identificador: str
    nombre_comun: str
    categoria: str
    residuo_inicio: Optional[int]
    residuo_fin: Optional[int]
    cadenas: str
    pdb_local: str
    range_source: str
    secuencia: str
    organismo: str
    taxid: str
    modelo_id: str
    metadatos_secuencia: str
    modelo_metadatos: str


class ProviderPolicy(TypedDict):
    """Preferencias persistentes; nunca sustituyen estructuras ya fijadas."""

    provider_order: List[str]
    use_structure_cache: bool
    continue_provider_errors: bool


class StructureRecord(TypedDict, total=False):
    """Archivo de una proteína con identidad, procedencia y confianza aplicable."""

    path: str
    sha256: str
    source: str
    structure_source: str
    structure_status: str
    resolved_accession: str
    residue_range: Optional[List[int]]
    mean_plddt: Optional[float]
    pct_plddt_below_50: Optional[float]
    cache_hit: bool
    provider_attempts: List[Dict[str, Any]]
    uniprot: str
    provider_id: str
    prediction_method: str
    retrieved_at: str
    confidence_input_scale: str
    input_sequence_sha256: str
    numbering_map: Dict[str, Any]


class JobRecord(TypedDict, total=False):
    """Par dirigido con nombres estables; los PDB pueden ser rutas históricas."""

    receptor_pdb: str
    ligand_pdb: str
    jobname: str
    email: str
    Ligando: str
    Receptor: str
    Categoria_Receptor: str
    Fuente_Ligando: str
    Fuente_Receptor: str
    pLDDT_Ligando: Optional[float]
    pLDDT_Receptor: Optional[float]
    Metodo_Ligando: str
    Metodo_Receptor: str
    Origen_Ligando: str
    Origen_Receptor: str
    Calidad_Ligando: str
    Calidad_Receptor: str


class DockingResult(TypedDict, total=False):
    """Resultado de un motor; los tokens pertenecen exclusivamente al servidor."""

    state: PairState
    score: Optional[float]
    token: str
    checked_at: str
    error: str
    download_error: str
    model_directory: str
    models: List[Dict[str, Any]]


class PipelineConfig(TypedDict, total=False):
    """Estado persistente del lote, conservando schema_version y claves antiguas."""

    schema_version: int
    app_version: str
    created_at: str
    updated_at: str
    taxon: int
    proteins: List[ProteinInput]
    local_pdb: Dict[str, str]
    structures: Dict[str, StructureRecord]
    docking_structures: Dict[str, Dict[str, Any]]
    errors: Dict[str, str]
    jobs: List[JobRecord]
    results: Dict[str, DockingResult]
    local_results: Dict[str, DockingResult]
    provider_order: List[str]
    use_structure_cache: bool
    continue_provider_errors: bool
    allow_fallback: bool
    cache_directory: str
    email: str
    optional_references: Dict[str, bool]
    region_mode: str
    esm_max_length: int
    control_note: str
    active_mode: str
    engine: Dict[str, Any]
    structure_attempts: Dict[str, List[Dict[str, Any]]]
    skipped_pairs: List[Dict[str, str]]
