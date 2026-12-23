"""Labels validation."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

import pyarrow as pa
import pyarrow.compute as pc

from .models import _CODE, _holds_codes, column_levels, column_problems

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....container.view import DatasetView


# The schema's code pattern. Python's jsonschema matches it with re.search, where $
# also matches before a final newline, so a key such as "1\n" passes the schema.
_SCHEMA_CODE = re.compile(r"^(0|[1-9][0-9]*)$")


def _codes_the_schema_misses(entries: dict[str, Any]) -> list[tuple[str, str]]:
    return [
        ("extensions", f"labels of {key!r} must use non-negative integer codes")
        for key, labels in entries.items()
        if isinstance(labels, dict) and any(_SCHEMA_CODE.search(code) and not _CODE.fullmatch(code) for code in labels)
    ]


def _repeated_names(entries: dict[str, Any]) -> list[tuple[str, str]]:
    issues = []
    for key, labels in entries.items():
        if not isinstance(labels, dict):
            continue
        names = [
            label if isinstance(label, str) else label.get("name") if isinstance(label, dict) else None
            for label in labels.values()
        ]
        if all(isinstance(name, str) for name in names) and len(set(names)) != len(names):
            issues.append(("extensions", f"labels of {key!r} must not repeat a name"))
    return issues


def _unnamed_codes(dataset: DatasetView, name: str, labels: Any) -> list[tuple[str, str]]:
    """Report stored codes of a labelled column that have no name."""
    # The schema reports malformed labels; only well-formed ones are compared with the rows.
    if not isinstance(labels, dict) or not all(_CODE.fullmatch(code) for code in labels):
        return []
    named = {int(code) for code in labels}
    issues = []
    for level in column_levels(name, dataset.contract):
        table = dataset.tables.get(level)
        # _check_schema reports a level or column missing from the Parquet files.
        if table is None or name not in table.column_names:
            continue
        column: pa.ChunkedArray = table.column(name)
        if not _holds_codes(column.type):
            continue
        if (
            pa.types.is_list(column.type)
            or pa.types.is_large_list(column.type)
            or pa.types.is_fixed_size_list(column.type)
        ):
            column = pc.list_flatten(column)
        stored = {value for value in pc.unique(column).to_pylist() if value is not None}
        unnamed = sorted(stored - named)
        if unnamed:
            shown = unnamed[:10]
            more = f" and {len(unnamed) - len(shown)} more" if len(unnamed) > len(shown) else ""
            issues.append(("extensions", f"{level}: {name} stores codes without a label {shown}{more}"))
    return issues


def check_dataset(dataset: DatasetView) -> list[tuple[str, str]]:
    """Check file labels, column labels, object files and legend references."""
    document = dataset.collection_json
    files = document.get("labels:files")
    columns = document.get("labels:columns")
    issues: list[tuple[str, str]] = []
    if isinstance(files, dict):
        unknown = sorted(set(files) - set(dataset.contract.structure))
        if unknown:
            issues.append(("extensions", f"labels files {unknown} are not in taco:structure"))
        issues += _codes_the_schema_misses(files)
        issues += _repeated_names(files)
    if isinstance(columns, dict):
        problems = column_problems(columns, dataset.contract)
        issues += [("extensions", problem) for problem in problems.values()]
        issues += _codes_the_schema_misses(columns)
        issues += _repeated_names(columns)
        for name, labels in columns.items():
            if name not in problems:
                issues += _unnamed_codes(dataset, name, labels)
    objects = document.get("labels:objects")
    if isinstance(objects, list):
        unknown = sorted({entry for entry in objects if isinstance(entry, str)} - set(dataset.contract.structure))
        if unknown:
            issues.append(("extensions", f"labels objects {unknown} are not in taco:structure"))
    legends = document.get("labels:legends")
    # Avoid a second error when either labels map is malformed.
    if isinstance(legends, dict) and all(isinstance(value, dict | None) for value in (files, columns)):
        labelled = set(files or ()) | set(columns or ())
        unknown = sorted(set(legends) - labelled)
        if unknown:
            issues.append(("extensions", f"labels legends must refer to a labelled file or column: {unknown}"))
    return issues
