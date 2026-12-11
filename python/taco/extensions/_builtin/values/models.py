from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    Strict,
    StrictInt,
    StringConstraints,
    field_validator,
    model_serializer,
)
from pydantic.dataclasses import dataclass

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

_Name = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
# Strict keeps booleans and numeric strings out, as JSON Schema does.
_Finite = Annotated[float, Strict(), Field(allow_inf_nan=False)]
_FIELDS = ("scale", "offset", "unit", "nodata", "quantity")
# What the physical values measure, when two quantities share a unit or have none.
_Quantity = Literal[
    "digital-number",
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
    """Scale, offset, unit, nodata and quantity for one stored band.

    Physical values are ``stored * scale + offset``; ``unit`` and ``quantity``
    describe them.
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


def _stored(band: Band) -> dict[str, Any]:
    stored: dict[str, Any] = {"band": band.band}
    stored.update({name: getattr(band, name) for name in _FIELDS if getattr(band, name) is not None})
    nodata = stored.get("nodata")
    if isinstance(nodata, int) and abs(nodata) > SAFE_INTEGER:
        stored["nodata"] = str(nodata)
    return stored


class Values(BaseModel):
    """Scale, offset, unit, nodata and quantity of each band of a file, in file order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "values"

    files: dict[_Name, Annotated[list[Band], Field(min_length=1)]] = Field(min_length=1)

    def __taco_check_contract__(self, contract: Contract) -> None:
        unknown = sorted(set(self.files) - set(contract.structure))
        if unknown:
            raise ValueError(f"values files are not in taco:structure {unknown}")

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        return {"files": {path: [_stored(band) for band in bands] for path, bands in self.files.items()}}


__all__ = ["Band", "Values"]
