from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, Literal, get_args

import pyarrow as pa
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_serializer, model_validator

from ....contract.types import parse_type

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

Format = Literal["xyxy", "xywh", "cxcywh", "cxcywha", "xyxyxyxy", "xy", "polygon"]
FORMATS: tuple[str, ...] = get_args(Format)
# The numbers of one geometry. A polygon has any number of x, y pairs, at least three.
SIZES: dict[str, int] = {"xyxy": 4, "xywh": 4, "cxcywh": 4, "cxcywha": 5, "xyxyxyxy": 8, "xy": 2}

_Text = Annotated[str, StringConstraints(pattern=r"\S")]
_Field = Annotated[str, StringConstraints(pattern=r"^[^:]+:[^:]+$")]


class Angle(BaseModel):
    """How the angle of a ``cxcywha`` box is written, as the dataset released it.

    ``range`` is ``[low, high)``, such as ``[-90, 90)`` for the ``le90`` convention.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    unit: Literal["degrees", "radians"]
    direction: Literal["clockwise", "counterclockwise"]
    range: Annotated[tuple[float, float], Field(description="Lowest and highest angle, [low, high)")] | None = None
    convention: _Text | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Angle:
        if self.range is not None and not self.range[0] < self.range[1]:
            raise ValueError("an angle range must go from low to high")
        return self

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        values = {
            "unit": self.unit,
            "direction": self.direction,
            "range": None if self.range is None else list(self.range),
            "convention": self.convention,
        }
        return {key: value for key, value in values.items() if value is not None}


class Geometry(BaseModel):
    """What one metadata column of geometries holds and the file whose pixels they refer to."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    format: Format
    coordinates: Literal["pixel", "normalized"]
    file: _Text
    angle: Angle | None = None
    classes: _Field | None = None
    texts: _Field | None = None
    text_index: _Field | None = None

    @model_validator(mode="after")
    def _consistent(self) -> Geometry:
        if (self.format == "cxcywha") != (self.angle is not None):
            raise ValueError("angle is required with cxcywha and only with it")
        if self.text_index is not None and self.texts is None:
            raise ValueError("text_index needs texts")
        return self

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        values = {
            "format": self.format,
            "coordinates": self.coordinates,
            "file": self.file,
            "angle": None if self.angle is None else self.angle.model_dump(),
            "classes": self.classes,
            "texts": self.texts,
            "text_index": self.text_index,
        }
        return {key: value for key, value in values.items() if value is not None}


def _shape(dtype: pa.DataType) -> tuple[int, pa.DataType, int | None]:
    """How many list levels wrap a type, the type they wrap, and the size of the innermost list when fixed."""
    depth = 0
    size = None
    while pa.types.is_list(dtype) or pa.types.is_large_list(dtype) or pa.types.is_fixed_size_list(dtype):
        size = dtype.list_size if pa.types.is_fixed_size_list(dtype) else None
        dtype = dtype.value_type
        depth += 1
    return depth, dtype, size


def _wrong_size(form: Any, size: int | None) -> str | None:
    """What a fixed number of values per geometry should be, when it is not."""
    if size is None or form not in FORMATS:
        return None
    if form == "polygon":
        return None if size >= 6 and size % 2 == 0 else "an even number, at least 6"
    return None if size == SIZES[form] else str(SIZES[form])


def _is_text(dtype: pa.DataType) -> bool:
    return bool(pa.types.is_string(dtype) or pa.types.is_large_string(dtype))


def _text_problems(
    name: str, geometry: Mapping[str, Any], level: str, depth: int, fields: Mapping[str, Any]
) -> list[str]:
    """Check the text items a geometry column grounds, and the position of each geometry's item."""
    texts = geometry.get("texts")
    index = geometry.get("text_index")
    if not isinstance(texts, str):
        return []
    if texts not in fields:
        return [f"annotation texts {texts!r} of {name!r} are not a field at {level}"]
    found = []
    items, leaf, _ = _shape(parse_type(fields[texts].type))
    if index is None:
        # Without text_index, geometry i grounds text i: one text per geometry, as for classes.
        if items != depth - 1 or not _is_text(leaf):
            wanted = "a string" if depth == 1 else "a list of strings"
            found.append(f"annotation texts {texts!r} of {name!r} must store {wanted} at {level}")
        return found
    if items != 1 or not _is_text(leaf):
        found.append(f"annotation texts {texts!r} of {name!r} must store a list of strings at {level}")
    if not isinstance(index, str):
        return found
    if index not in fields:
        return [*found, f"annotation text_index {index!r} of {name!r} is not a field at {level}"]
    positions, leaf, _ = _shape(parse_type(fields[index].type))
    if positions != depth - 1 or not pa.types.is_integer(leaf):
        wanted = "an integer" if depth == 1 else "a list of integers"
        found.append(f"annotation text_index {index!r} of {name!r} must store {wanted} at {level}")
    return found


def sequence_level(file: str) -> str:
    """Return the metadata level for a sequence's files (SPEC 5.4)."""
    return "/".join(("sample", *file.split("/")[:-1]))


def problems(columns: Mapping[str, Any], structure: Any, metadata: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Check annotated columns against the contract: files, column types, class and text columns."""
    found = []
    for name, geometry in columns.items():
        file = geometry.get("file")
        form = geometry.get("format")
        classes = geometry.get("classes")
        own_level = None
        if isinstance(file, str) and file not in structure:
            found.append(f"annotation file {file!r} of {name!r} is not in taco:structure")
        elif isinstance(file, str) and "*" in file:
            own_level = sequence_level(file)
        # The schema cannot compare the two ends of a range, so validate() checks them here.
        angle = geometry.get("angle")
        span = angle.get("range") if isinstance(angle, dict) else None
        if (
            isinstance(span, (list, tuple))
            and len(span) == 2
            and all(isinstance(end, (int, float)) and not isinstance(end, bool) for end in span)
            and not span[0] < span[1]
        ):
            found.append(f"annotation angle range of {name!r} must go from low to high")
        levels = [level for level, fields in metadata.items() if name in fields]
        if not levels:
            found.append(f"annotation column {name!r} is not a metadata field")
        for level in levels:
            if own_level is not None and level != own_level:
                found.append(f"annotation column {name!r} for {file!r} must be at {own_level}, not at {level}")
                continue
            depth, leaf, size = _shape(parse_type(metadata[level][name].type))
            if depth not in (1, 2) or not (pa.types.is_integer(leaf) or pa.types.is_floating(leaf)):
                found.append(f"annotation column {name!r} must store a list of numbers, or a list of them, at {level}")
                continue
            wanted = _wrong_size(form, size)
            if wanted is not None:
                found.append(f"annotation column {name!r} holds {size} numbers per geometry, {form} has {wanted}")
            found += _text_problems(name, geometry, level, depth, metadata[level])
            if not isinstance(classes, str):
                continue
            if classes not in metadata[level]:
                found.append(f"annotation classes {classes!r} of {name!r} are not a field at {level}")
                continue
            # One geometry per row has one code; a list of geometries has a list of codes.
            codes, leaf, _ = _shape(parse_type(metadata[level][classes].type))
            if codes != depth - 1 or not pa.types.is_integer(leaf):
                wanted = "an integer" if depth == 1 else "a list of integers"
                found.append(f"annotation classes {classes!r} of {name!r} must store {wanted} at {level}")
    return found


class Annotation(BaseModel):
    """The geometry columns of a dataset: their format, coordinates, file, class codes and texts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "annotation"

    columns: Annotated[dict[_Field, Geometry], Field(min_length=1)]

    def __taco_check_contract__(self, contract: Contract) -> None:
        found = problems(
            {name: geometry.model_dump() for name, geometry in self.columns.items()},
            contract.structure,
            contract.metadata,
        )
        if found:
            raise ValueError("; ".join(found))

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        return {"columns": {name: geometry.model_dump() for name, geometry in self.columns.items()}}


__all__ = ["FORMATS", "SIZES", "Angle", "Annotation", "Format", "Geometry", "problems"]
