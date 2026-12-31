"""Secuencias normalizadas y CDS; no obtiene estructuras ni ejecuta docking."""

from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import asdict, dataclass, field

STANDARD_AA = frozenset("ACDEFGHIKLMNPQRSTVWY")


def normalize_sequence(value):
    """Elimina espacios; rechaza ADN aparente sólo mediante el tipo de entrada, no intuición."""
    sequence = "".join(value.split()).upper()
    if not sequence or set(sequence) - STANDARD_AA:
        raise ValueError(
            "Secuencia proteica vacía o con residuos no estándar (X, B, Z, U, O o *). No se sustituyeron residuos."
        )
    return sequence


@dataclass
class ProteinSequence:
    sequence: str
    name: str = ""
    organism: str = ""
    taxid: int | None = None
    accession: str = ""
    source: str = "FASTA"
    gene: str = ""
    locus_tag: str = ""
    protein_id: str = ""
    annotation: str = ""
    mutations: list = field(default_factory=list)
    parent_sha256: str = ""
    warnings: list = field(default_factory=list)

    def __post_init__(self):
        self.sequence = normalize_sequence(self.sequence)
        if self.taxid is not None:
            self.taxid = int(self.taxid)
            if self.taxid <= 0:
                raise ValueError("TaxID debe ser positivo o desconocido.")

    @property
    def sha256(self):
        return hashlib.sha256(self.sequence.encode("ascii")).hexdigest()

    def to_dict(self):
        return {**asdict(self), "length": len(self.sequence), "sha256": self.sha256}

    def fasta(self):
        # El encabezado técnico evita operadores y nombres incompatibles con programas externos.
        return f">seq_{self.sha256[:16]}\n{self.sequence}\n"


def parse_fasta(text):
    """Lee uno o varios registros; no mezcla secuencias ni acepta texto sin encabezado."""
    records, header, parts = [], None, []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        if line.startswith(">"):
            if header is not None:
                records.append(ProteinSequence("".join(parts), name=header))
            header, parts = line[1:].strip(), []
            if not header:
                raise ValueError("FASTA con encabezado vacío.")
        else:
            if header is None:
                raise ValueError("FASTA debe comenzar con >nombre.")
            parts.append(line)
    if header is not None:
        records.append(ProteinSequence("".join(parts), name=header))
    if not records:
        raise ValueError("No se encontraron registros FASTA.")
    return records


def mutate(record, substitutions):
    """Todas las posiciones son de la secuencia original completa, inclusivas desde 1."""
    tokens = [v.strip().upper() for v in substitutions.split(",")]
    sequence, seen = list(record.sequence), set()
    for token in tokens:
        match = re.fullmatch(r"([ACDEFGHIKLMNPQRSTVWY])(\d+)([ACDEFGHIKLMNPQRSTVWY])", token)
        if not match:
            raise ValueError("Mutación inválida; usa A120V o A120V,G125D.")
        old, pos, new = match[1], int(match[2]), match[3]
        if pos in seen or not 1 <= pos <= len(sequence) or record.sequence[pos - 1] != old:
            raise ValueError(
                f"{token}: posición repetida, fuera de rango o residuo original distinto."
            )
        seen.add(pos)
        sequence[pos - 1] = new
    data = asdict(record)
    data.update(
        sequence="".join(sequence), mutations=record.mutations + tokens, parent_sha256=record.sha256
    )
    return ProteinSequence(**data)


class SequenceResolver:
    """Usa el cliente HTTP con reintentos y pausas del recuperador existente."""

    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.cds_issues = []

    def resolve(self, item):
        identifier = item.get("identificador", "").strip()
        base, marker, variants = identifier.partition("@")
        if item.get("secuencia"):
            text = item["secuencia"].strip()
            records = parse_fasta(text) if text.startswith(">") else [ProteinSequence(text)]
            if len(records) != 1:
                raise ValueError(
                    "Cada fila debe contener una única secuencia; importa el multi-FASTA desde la interfaz."
                )
            record = records[0]
            record.accession = base
            if item.get("metadatos_secuencia"):
                metadata = json.loads(item["metadatos_secuencia"])
                fields = set(ProteinSequence.__dataclass_fields__) - {"sequence"}
                record = ProteinSequence(
                    record.sequence, **{k: v for k, v in metadata.items() if k in fields}
                )
        elif base.upper().startswith("NCBI_GENOME:"):
            accession, sep, selector = base[12:].partition("#")
            if not sep or selector.upper() == "ALL_CDS":
                raise ValueError(
                    "REQUIRES_SELECTION: abre Obtener estructuras y selecciona las CDS; no se predice todo el genoma."
                )
            if not selector.upper().startswith("CDS:"):
                raise ValueError(
                    "Selector inválido: usa #CDS:gene=nombre, locus_tag=valor o protein_id=valor."
                )
            key, equal, value = selector[4:].partition("=")
            key = key.lower()
            if not equal or key not in ("gene", "locus_tag", "protein_id"):
                raise ValueError(
                    "El selector CDS debe indicar gene=, locus_tag= o protein_id= explícitamente."
                )
            hits = [r for r in self.genome(accession) if getattr(r, key) == value]
            if len(hits) != 1:
                raise ValueError("REQUIRES_SELECTION: selector CDS ausente o ambiguo.")
            record = hits[0]
        elif base.upper().startswith("NCBI:") or self._is_ncbi(base):
            record = self.ncbi_protein(base[5:] if base.upper().startswith("NCBI:") else base)
        else:
            accession = self.fetcher.resolve(base)
            response = self.fetcher._request(
                "get", f"https://rest.uniprot.org/uniprotkb/{accession}.json", timeout=(10, 60)
            )
            data = response.json()
            organism = data.get("organism", {})
            record = ProteinSequence(
                data["sequence"]["value"],
                accession=accession,
                source="UniProt",
                organism=organism.get("scientificName", ""),
                taxid=organism.get("taxonId"),
                gene=(data.get("genes") or [{}])[0].get("geneName", {}).get("value", ""),
            )
        record.name = item.get("nombre_comun") or record.name or identifier
        if item.get("organismo"):
            record.organism = item["organismo"]
        if item.get("taxid"):
            supplied = int(item["taxid"])
            if record.taxid and record.taxid != supplied:
                raise ValueError("TaxID indicado no coincide con el registro recuperado.")
            record.taxid = supplied
        return mutate(record, variants) if marker else record

    @staticmethod
    def _is_ncbi(identifier):
        from docking_matrix.structures.data_fetcher import ACCESSION, REFSEQ

        return bool(
            REFSEQ.fullmatch(identifier.upper()) and not ACCESSION.fullmatch(identifier.upper())
        )

    def _genbank(self, accession, database):
        if not re.fullmatch(r"[A-Za-z0-9_.]+", accession):
            raise ValueError("Accesión NCBI inválida.")
        response = self.fetcher._request(
            "get",
            "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi",
            params={
                "db": database,
                "id": accession,
                "rettype": "gp" if database == "protein" else "gbwithparts",
                "retmode": "text",
                "tool": "DockingMatrix",
            },
            timeout=(10, 90),
        )
        from Bio import SeqIO

        records = list(SeqIO.parse(io.StringIO(response.text), "genbank"))
        if len(records) != 1:
            raise ValueError(
                "NCBI no devolvió un único registro GenBank; usa una accesión con versión."
            )
        return records[0]

    def ncbi_protein(self, accession):
        entry = self._genbank(accession, "protein")
        taxid = self._taxid(entry)
        return ProteinSequence(
            str(entry.seq),
            accession=entry.id,
            protein_id=entry.id,
            name=entry.description,
            annotation=entry.description,
            source="NCBI Protein",
            organism=entry.annotations.get("organism", ""),
            taxid=taxid,
        )

    @staticmethod
    def _taxid(entry):
        ids = [
            v[6:]
            for f in entry.features
            if f.type == "source"
            for v in f.qualifiers.get("db_xref", [])
            if v.startswith("taxon:")
        ]
        return int(ids[0]) if ids else None

    def genome(self, accession):
        self.cds_issues = []
        records = self.cds_from_record(self._genbank(accession, "nuccore"), self.cds_issues)
        for issue in self.cds_issues:
            self.fetcher.callback(
                {
                    "kind": "message",
                    "text": "CDS no incorporada: " + json.dumps(issue, ensure_ascii=False),
                }
            )
        return records

    @classmethod
    def cds_from_record(cls, entry, issues=None):
        """Respeta /translation, tabla genética, orientación y localizaciones compuestas."""
        from Bio.SeqFeature import ExactPosition
        from Bio.Data.CodonTable import TranslationError

        issues = issues if issues is not None else []
        records = []
        for feature in entry.features:
            if feature.type != "CDS":
                continue
            q = feature.qualifiers

            def omitted(reason):
                issues.append(
                    {
                        "record": entry.id,
                        "location": str(feature.location),
                        "gene": q.get("gene", []),
                        "locus_tag": q.get("locus_tag", []),
                        "protein_id": q.get("protein_id", []),
                        "reason": reason,
                    }
                )

            if "pseudo" in q or "pseudogene" in q:
                omitted("Pseudogén anotado; no se traduce automáticamente.")
                continue
            if feature.location is None:
                omitted("CDS sin localización interpretable.")
                continue
            first = lambda key: q.get(key, [""])[0]
            sequence = first("translation")
            if not sequence:
                # No inventar traducciones de regiones incompletas ni recodificaciones.
                if (
                    not isinstance(feature.location.start, ExactPosition)
                    or not isinstance(feature.location.end, ExactPosition)
                    or "transl_except" in q
                    or "exception" in q
                ):
                    omitted("CDS parcial o recodificada sin traducción anotada.")
                    continue
                coding = feature.extract(entry.seq)[int(first("codon_start") or 1) - 1 :]
                try:
                    sequence = str(
                        coding.translate(table=int(first("transl_table") or 1), cds=True)
                    )
                except (ValueError, TranslationError) as exc:
                    # Biopython incluye TranslationError, que no hereda ValueError.
                    omitted("Traducción no válida: " + str(exc))
                    continue
            try:
                record = ProteinSequence(
                    sequence,
                    name=first("product") or first("protein_id"),
                    accession=entry.id,
                    source="NCBI CDS",
                    organism=entry.annotations.get("organism", ""),
                    taxid=cls._taxid(entry),
                    gene=first("gene"),
                    locus_tag=first("locus_tag"),
                    protein_id=first("protein_id"),
                    annotation=first("product"),
                )
                if not isinstance(feature.location.start, ExactPosition) or not isinstance(
                    feature.location.end, ExactPosition
                ):
                    record.warnings.append(
                        "CDS parcial: traducción anotada; no representa necesariamente la proteína completa."
                    )
                records.append(record)
            except ValueError as exc:
                omitted(str(exc))
                continue
        return records
