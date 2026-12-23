from __future__ import annotations

import re
from collections.abc import Mapping
from numbers import Integral
from typing import TYPE_CHECKING, Annotated, Any, ClassVar

import pyarrow as pa
from pydantic import (
    BaseModel,
    ConfigDict,
    StrictBool,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_serializer,
    model_validator,
)
from pydantic.dataclasses import dataclass

from ....contract.types import parse_type

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

_CODE = re.compile(r"0|[1-9][0-9]*")
_Text = Annotated[str, StringConstraints(pattern=r"\S")]


@dataclass(frozen=True, config=ConfigDict(extra="forbid"))
class Label:
    """A class name and an optional description, each a non-empty string when given.

    ``nodata`` marks a code that carries no ground truth, such as unlabelled pixels,
    areas outside the survey or padding.
    """

    name: _Text
    description: _Text | None = None
    nodata: StrictBool = False


@dataclass(frozen=True, config=ConfigDict(extra="forbid"))
class Legend:
    """Reference to a published code legend for a file or column."""

    name: _Text
    version: _Text | None = None
    url: Annotated[str, StringConstraints(pattern=r"^https?://\S+$")] | None = None


def _parse_code(value: object) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, Integral):
        parsed = int(value)
        return parsed if parsed >= 0 else None
    if isinstance(value, str) and _CODE.fullmatch(value):
        return int(value)
    return None


def _normalize(entries: Any) -> Any:
    """Convert code keys to integers and reject duplicates."""
    if not isinstance(entries, Mapping):
        return entries
    normalized = {}
    for key, labels in entries.items():
        if not isinstance(labels, Mapping):
            normalized[key] = labels
            continue
        values = {}
        for code, label in labels.items():
            parsed = _parse_code(code)
            if parsed is None:
                raise ValueError(f"labels of {key!r} must use non-negative integer codes")
            if parsed in values:
                raise ValueError(f"labels of {key!r} must not repeat a code")
            if isinstance(label, str):
                raise ValueError(f"label {parsed} of {key!r} must be a Label; use Label({label!r})")
            values[parsed] = label
        normalized[key] = values
    return normalized


def _check_names(entries: dict[str, dict[int, Label]]) -> dict[str, dict[int, Label]]:
    for key, labels in entries.items():
        if not labels:
            raise ValueError(f"labels of {key!r} must name at least one value")
        if len({label.name for label in labels.values()}) != len(labels):
            raise ValueError(f"labels of {key!r} must not repeat a name")
    return entries


def _holds_codes(dtype: pa.DataType) -> bool:
    """Whether a column stores integers or lists of integers."""
    if pa.types.is_list(dtype) or pa.types.is_large_list(dtype) or pa.types.is_fixed_size_list(dtype):
        dtype = dtype.value_type
    return bool(pa.types.is_integer(dtype))


def column_levels(name: str, contract: Contract) -> list[str]:
    """Return the metadata levels that declare a field."""
    return [level for level, fields in contract.metadata.items() if name in fields]


def column_problems(columns: Mapping[str, Any], contract: Contract) -> dict[str, str]:
    """Find missing columns and columns with non-integer code types."""
    problems = {}
    for name in columns:
        levels = column_levels(name, contract)
        if not levels:
            problems[name] = f"labels column {name!r} is not a metadata field"
            continue
        wrong = {
            level: contract.metadata[level][name].type
            for level in levels
            if not _holds_codes(parse_type(contract.metadata[level][name].type))
        }
        if wrong:
            found = ", ".join(f"{dtype} at {level}" for level, dtype in wrong.items())
            problems[name] = f"labels column {name!r} must store integers or lists of integers, not {found}"
    return problems


def _class(label: Label) -> dict[str, Any]:
    stored: dict[str, Any] = {"name": label.name}
    if label.description is not None:
        stored["description"] = label.description
    if label.nodata:
        stored["nodata"] = True
    return stored


def _stored(entries: dict[str, dict[int, Label]]) -> dict[str, dict[str, dict[str, Any]]]:
    return {key: {str(code): _class(labels[code]) for code in sorted(labels)} for key, labels in entries.items()}


class Labels(BaseModel):
    """Classes for file values or integer metadata columns.

    Supply ``files``, ``columns`` or both. Each code needs a ``Label`` with a
    name, a description when the source defines the class, and ``nodata=True``
    when the code carries no ground truth. Use ``legends`` to identify the
    published source of a file's or column's codes. List in ``objects`` the
    files whose values identify objects, such as field parcels; their codes in
    ``files``, such as a background, keep their class.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "labels"

    files: dict[str, dict[int, Label]] | None = None
    columns: dict[str, dict[int, Label]] | None = None
    legends: dict[str, Legend] | None = None
    objects: list[_Text] | None = None

    @field_validator("files", "columns", mode="before")
    @classmethod
    def _codes(cls, entries: Any) -> Any:
        return _normalize(entries)

    @field_validator("files", "columns")
    @classmethod
    def _names(
        cls, entries: dict[str, dict[int, Label]] | None, info: ValidationInfo
    ) -> dict[str, dict[int, Label]] | None:
        if entries is None:
            return None
        if not entries:
            raise ValueError(f"labels {info.field_name} must not be empty")
        return _check_names(entries)

    @model_validator(mode="after")
    def _something(self) -> Labels:
        if self.files is None and self.columns is None and self.objects is None:
            raise ValueError("labels needs files, columns or objects")
        if self.objects is not None:
            if not self.objects:
                raise ValueError("labels objects must not be empty")
            if len(set(self.objects)) != len(self.objects):
                raise ValueError("labels objects must not repeat a file")
        if self.legends is not None:
            if not self.legends:
                raise ValueError("labels legends must not be empty")
            unknown = sorted(set(self.legends) - set(self.files or {}) - set(self.columns or {}))
            if unknown:
                raise ValueError(f"labels legends must refer to a labelled file or column: {unknown}")
        return self

    def __taco_check_contract__(self, contract: Contract) -> None:
        unknown = sorted(set(self.files or {}) - set(contract.structure))
        problems = [f"labels files {unknown} are not in taco:structure"] if unknown else []
        unknown = sorted(set(self.objects or ()) - set(contract.structure))
        if unknown:
            problems.append(f"labels objects {unknown} are not in taco:structure")
        problems += column_problems(self.columns or {}, contract).values()
        if problems:
            raise ValueError("; ".join(problems))

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        stored: dict[str, Any] = {}
        if self.files is not None:
            stored["files"] = _stored(self.files)
        if self.columns is not None:
            stored["columns"] = _stored(self.columns)
        if self.legends is not None:
            stored["legends"] = {
                key: {
                    field: value
                    for field, value in (("name", legend.name), ("version", legend.version), ("url", legend.url))
                    if value is not None
                }
                for key, legend in self.legends.items()
            }
        if self.objects is not None:
            stored["objects"] = list(self.objects)
        return stored


__all__ = ["Label", "Labels", "Legend", "column_levels", "column_problems"]
