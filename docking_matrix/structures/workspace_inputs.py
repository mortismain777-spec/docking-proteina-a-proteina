"""Lectura de entradas por lote y asignación explícita de papeles en la matriz."""
from __future__ import annotations

from openpyxl import load_workbook

from docking_matrix.structures.sequence_models import selected_sequence


def matrix_group(role, category):
    role = role.strip().lower()
    if role == "rbp":
        role = "ligando"
    if role not in ("ligando", "receptor"):
        raise ValueError("Grupo debe ser ligando o receptor.")
    category = "control" if category.strip().lower() == "control" else category.strip().upper()
    if role == "receptor" and category not in ("A", "B", "C", "control"):
        raise ValueError("Categoría de receptor debe ser A, B, C o control.")
    return role, category if role == "receptor" else ""


def excel_entries(path):
    """Lee la primera hoja y conserva el número de fila para los diagnósticos."""
    book = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = book.worksheets[0].values
        headers = [str(value or "").strip().lower() for value in next(rows, ())]
        if not {"identificador", "secuencia"}.intersection(headers):
            raise ValueError("La primera fila debe incluir identificador o secuencia.")
        defined = [header for header in headers if header]
        if len(defined) != len(set(defined)):
            raise ValueError("Hay encabezados duplicados en el Excel.")
        for line, row in enumerate(rows, 2):
            item = {
                key: str(value).strip()
                for key, value in zip(headers, row)
                if key and value is not None and str(value).strip()
            }
            if item:
                yield line, item
    finally:
        book.close()


def resolve_excel_entry(resolver, item):
    identifier = item.get("identificador", "")
    sequence = item.get("secuencia", "")
    if not (identifier or sequence):
        raise ValueError("Indica identificador o secuencia.")
    if identifier and sequence and not identifier.upper().startswith("SEQ:"):
        raise ValueError("Usa solo la accesión oficial o una secuencia propia con nombre SEQ:.")
    if item.get("taxid") and (not item["taxid"].isdigit() or int(item["taxid"]) < 1):
        raise ValueError("TaxID debe ser un entero positivo.")
    group = matrix_group(item["tipo"], item.get("categoria", "")) if item.get("tipo") else None
    if item.get("categoria") and group is None:
        raise ValueError("Indica también el grupo al asignar una categoría.")
    record = resolver.resolve({**item, "identificador": identifier or "SEQ:Excel"})
    start, end = item.get("residuo_inicio", ""), item.get("residuo_fin", "")
    interval = None
    if start or end:
        if not (start.isdecimal() and end.isdecimal()):
            raise ValueError("Indica inicio y fin con enteros positivos.")
        interval = (int(start), int(end))
        selected_sequence(record, interval)
    return record, group, interval
