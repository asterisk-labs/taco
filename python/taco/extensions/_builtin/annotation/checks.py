"""Annotation validation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pyarrow as pa
import pyarrow.compute as pc

from ....contract.extension_registry import BUILTINS
from ....contract.naming import RELATIVE_PATH
from ....contract.structure import parse_leaf
from .models import _shape, problems, sequence_level

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....container.view import DatasetView

# Annotation 1.0.0 does not support sequence references.
_FIXED_ONLY = BUILTINS["annotation"].identifier_for("1.0.0")


def _stray_geometries(dataset: DatasetView, name: str, file: str) -> list[tuple[str, str]]:
    """Report geometries on rows outside the declared sequence."""
    level = sequence_level(file)
    table = dataset.tables.get(level)
    # Contract and schema checks report missing columns.
    if table is None or name not in table.column_names or RELATIVE_PATH not in table.column_names:
        return []
    column = table.column(name)
    if not (
        pa.types.is_list(column.type) or pa.types.is_large_list(column.type) or pa.types.is_fixed_size_list(column.type)
    ):
        return []
    leaf = parse_leaf(file)
    paths = table.column(RELATIVE_PATH).to_pylist()
    lengths = pc.list_value_length(column).to_pylist()
    stray = [
        path
        for path, length in zip(paths, lengths, strict=True)
        if length and isinstance(path, str) and leaf.match_index(path.rsplit("/", 1)[-1]) is None
    ]
    if not stray:
        return []
    return [("extensions", f"{level}: {name} has geometries on {stray[0]!r}, outside {file!r}")]


def _geometry_count(value: Any, several: bool) -> int:
    if value is None:
        return 0
    return len(value) if several else 1


def _text_mismatch(geometries: Any, texts: Any, positions: Any, several: bool, indexed: bool) -> str | None:
    """Why one row's texts or text positions do not fit its geometries, if they do not."""
    count = _geometry_count(geometries, several)
    if not indexed:
        # Without text_index, a row with several geometries holds one text per geometry.
        if several and count != (0 if texts is None else len(texts)):
            return "one text per geometry"
        return None
    if count == 0:
        return None
    items = 0 if texts is None else len(texts)
    wanted = positions if several else [positions]
    if wanted is None or len(wanted) != count:
        return "one text position per geometry"
    if any(position is None or not 0 <= position < items for position in wanted):
        return "text positions within its texts"
    return None


def _text_rows(dataset: DatasetView, name: str, geometry: dict[str, Any]) -> list[tuple[str, str]]:
    """Report rows whose texts or text positions do not match their geometries."""
    texts = geometry.get("texts")
    index = geometry.get("text_index")
    if not isinstance(texts, str) or not (index is None or isinstance(index, str)):
        return []
    issues = []
    for level in [level for level, fields in dataset.contract.metadata.items() if name in fields]:
        table = dataset.tables.get(level)
        needed = [name, texts, *([index] if index else [])]
        # Contract and schema checks report missing columns and wrong types.
        if table is None or any(column not in table.column_names for column in needed):
            continue
        depth, _, _ = _shape(table.column(name).type)
        several = depth == 2
        positions = table.column(index).to_pylist() if index else [None] * table.num_rows
        paths = table.column(RELATIVE_PATH).to_pylist() if RELATIVE_PATH in table.column_names else None
        rows = zip(table.column(name).to_pylist(), table.column(texts).to_pylist(), positions, strict=True)
        for row, (geometries, items, wanted) in enumerate(rows):
            problem = _text_mismatch(geometries, items, wanted, several, index is not None)
            if problem is not None:
                where = paths[row] if paths else f"row {row}"
                issues.append(("extensions", f"{level}: {name} needs {problem} in {texts!r}, at {where}"))
                break
    return issues


def check_dataset(dataset: DatasetView) -> list[tuple[str, str]]:
    """Check annotation contracts, sequence rows and the texts of each row."""
    document = dataset.collection_json
    columns = document.get("annotation:columns")
    if not isinstance(columns, dict):
        return []
    # The schema reports entries of the wrong shape.
    columns = {name: value for name, value in columns.items() if isinstance(value, dict)}
    contract = dataset.contract
    issues = [("extensions", problem) for problem in problems(columns, contract.structure, contract.metadata)]
    declared: Any = document.get("taco:extensions")
    old = isinstance(declared, list) and _FIXED_ONLY in declared
    if not issues:
        for name, geometry in columns.items():
            issues += _text_rows(dataset, name, geometry)
    for name, geometry in columns.items():
        file = geometry.get("file")
        if not isinstance(file, str) or "*" not in file or file not in contract.structure:
            continue
        if old:
            issues.append(
                ("extensions", f"annotation column {name!r} names the sequence {file!r}, which needs Annotation 1.1.0")
            )
        else:
            issues += _stray_geometries(dataset, name, file)
    return issues
