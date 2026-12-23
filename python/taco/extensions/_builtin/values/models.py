from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, Literal

import pyarrow as pa
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StrictInt,
    StringConstraints,
    field_validator,
    model_serializer,
    model_validator,
)
from pydantic.dataclasses import dataclass

from ....contract.types import parse_type

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

_Name = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
# Strict keeps booleans and numeric strings out, as JSON Schema does.
_Finite = Annotated[float, Strict(), Field(allow_inf_nan=False)]
_FIELDS = ("scale", "offset", "unit", "nodata", "quantity")
# Units do not distinguish every physical quantity.
_Quantity = Literal[
    "digital-number",
    "rendered",
    "radiance",
    "toa-reflectance",
    "surface-reflectance",
    "sigma0",
    "gamma0",
    "beta0",
    "brightness-temperature",
    "surface-temperature",
    "other",
]
# JavaScript, R and Julia read JSON numbers as doubles, exact for integers only up to here.
SAFE_INTEGER = 2**53 - 1
_DECIMAL = re.compile(r"-?[1-9][0-9]*")


@dataclass(frozen=True, config=ConfigDict(extra="forbid"))
class Band:
    """Describe a stored band's physical values.

    Apply ``stored * scale + offset`` after checking for nodata.
    ``unit`` and ``quantity`` describe the result.
    """

    band: _Name
    scale: _Finite | None = None
    offset: _Finite | None = None
    unit: _Name | None = None
    nodata: Literal["nan", "inf", "-inf"] | StrictInt | _Finite | None = None
    quantity: _Quantity | None = None

    @field_validator("nodata", mode="before")
    @classmethod
    def _special(cls, value: Any) -> Any:
        return _special(value)


@dataclass(frozen=True, config=ConfigDict(extra="forbid"))
class Column:
    """Describe the physical values of a numeric metadata field.

    The keys mean what they mean for a band, and apply to every value of the field,
    including each element of a list.
    """

    scale: _Finite | None = None
    offset: _Finite | None = None
    unit: _Name | None = None
    nodata: Literal["nan", "inf", "-inf"] | StrictInt | _Finite | None = None
    quantity: _Quantity | None = None

    @field_validator("nodata", mode="before")
    @classmethod
    def _special(cls, value: Any) -> Any:
        return _special(value)

    @model_validator(mode="after")
    def _something(self) -> Column:
        if all(getattr(self, name) is None for name in _FIELDS):
            raise ValueError(f"a values column needs at least one of {', '.join(_FIELDS)}")
        return self


def _special(value: Any) -> Any:
    # JSON has no NaN or infinity, so they are stored as strings, as in STAC.
    if isinstance(value, float) and not math.isfinite(value):
        return "nan" if math.isnan(value) else ("inf" if value > 0 else "-inf")
    # An integer beyond SAFE_INTEGER is stored as a decimal string, so every reader keeps it exact.
    if isinstance(value, str) and _DECIMAL.fullmatch(value):
        number = int(value)
        if abs(number) <= SAFE_INTEGER:
            raise ValueError(f"nodata {value!r} fits a JSON number; give it as {number}")
        return number
    return value


def _stored(entry: Band | Column) -> dict[str, Any]:
    stored: dict[str, Any] = {"band": entry.band} if isinstance(entry, Band) else {}
    stored.update({name: getattr(entry, name) for name in _FIELDS if getattr(entry, name) is not None})
    nodata = stored.get("nodata")
    if isinstance(nodata, int) and abs(nodata) > SAFE_INTEGER:
        stored["nodata"] = str(nodata)
    return stored


def _numeric(dtype: pa.DataType) -> bool:
    """Whether a field stores numbers or lists of numbers."""
    if pa.types.is_list(dtype) or pa.types.is_large_list(dtype) or pa.types.is_fixed_size_list(dtype):
        dtype = dtype.value_type
    return bool(pa.types.is_integer(dtype) or pa.types.is_floating(dtype) or pa.types.is_decimal(dtype))


def column_problems(columns: Mapping[str, Any], contract: Contract) -> list[str]:
    """Find values columns that are not metadata fields or do not store numbers."""
    problems = []
    for name in columns:
        levels = [level for level, fields in contract.metadata.items() if name in fields]
        if not levels:
            problems.append(f"values column {name!r} is not a metadata field")
            continue
        wrong = [
            f"{contract.metadata[level][name].type} at {level}"
            for level in levels
            if not _numeric(parse_type(contract.metadata[level][name].type))
        ]
        if wrong:
            problems.append(f"values column {name!r} must store numbers or lists of numbers, not {', '.join(wrong)}")
    return problems


class Values(BaseModel):
    """Describe each file's bands in file order, and numeric metadata fields.

    Supply ``files``, ``columns`` or both.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "values"

    files: Annotated[dict[_Name, Annotated[list[Band], Field(min_length=1)]], Field(min_length=1)] | None = None
    columns: Annotated[dict[_Name, Column], Field(min_length=1)] | None = None

    @model_validator(mode="after")
    def _something(self) -> Values:
        if self.files is None and self.columns is None:
            raise ValueError("values needs files or columns")
        return self

    def __taco_check_contract__(self, contract: Contract) -> None:
        unknown = sorted(set(self.files or {}) - set(contract.structure))
        problems = [f"values files are not in taco:structure {unknown}"] if unknown else []
        problems += column_problems(self.columns or {}, contract)
        if problems:
            raise ValueError("; ".join(problems))

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        stored: dict[str, Any] = {}
        if self.files is not None:
            stored["files"] = {path: [_stored(band) for band in bands] for path, bands in self.files.items()}
        if self.columns is not None:
            stored["columns"] = {name: _stored(column) for name, column in self.columns.items()}
        return stored


__all__ = ["Band", "Column", "Values"]
