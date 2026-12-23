from __future__ import annotations

import json
from functools import cache
from importlib.resources import files
from typing import TYPE_CHECKING, Annotated, Any, ClassVar, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_serializer,
    model_validator,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

_RECORD_FIELDS = ("name", "acronym", "type", "platform", "operator")
_Name = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
_Polarization = Literal["HH", "HV", "VH", "VV", "RH", "RV", "LH", "LV"]
# The common band names of the STAC eo extension 2.0, which AEOI uses.
_CommonName = Literal[
    "pan",
    "coastal",
    "blue",
    "green",
    "green05",
    "yellow",
    "red",
    "rededge",
    "rededge071",
    "rededge075",
    "rededge078",
    "nir",
    "nir08",
    "nir09",
    "cirrus",
    "swir16",
    "swir22",
    "lwir",
    "lwir11",
    "lwir12",
]


_REPOSITORY = "https://github.com/awesome-spectral-indices/awesome-earth-observation-instruments"


def _aeoi_file(name: str) -> dict[str, Any]:
    text = files("taco.extensions._builtin.instrument").joinpath("aeoi", name).read_text(encoding="utf-8")
    loaded: dict[str, Any] = json.loads(text)
    return loaded


@cache
def _catalogue() -> dict[str, Any]:
    """Load the vendored AEOI catalogue."""
    return _aeoi_file("catalogue.json")


@cache
def _source() -> dict[str, Any]:
    """Read the commit used for the bundled AEOI catalogue."""
    return _aeoi_file("source.json")


def _catalogue_pointer() -> dict[str, str]:
    # AEOI can change without a version bump; link to the exact source commit.
    data, commit = _catalogue(), _source()["commit"]
    link = f"{_REPOSITORY}/raw/{commit}/catalogue/catalogue.json"
    return {"name": data["name"], "version": data["version"], "commit": commit, "link": link}


def _radar_bands(radar: dict[str, Any]) -> dict[str, Any]:
    """Create a band for each frequency and polarization pair."""
    frequencies = radar.get("frequencies") or {}
    bands = {}
    for key, frequency in frequencies.items():
        fields = {name: value for name, value in frequency.items() if name != "polarizations"}
        for polarization in frequency.get("polarizations") or []:
            name = polarization if len(frequencies) == 1 else f"{key}_{polarization}"
            bands[name] = {"polarization": polarization, **fields}
    return bands


def _aeoi_record(identifier: str) -> dict[str, Any]:
    entry = _catalogue()["instruments"][identifier]
    record = {name: entry[name] for name in _RECORD_FIELDS if name in entry}
    extensions = entry.get("extensions", {})
    spectral = extensions.get("spectral", {}).get("bands") or {}
    radar = _radar_bands(extensions.get("radar") or {})
    record["bands"] = {**spectral, **radar}
    return record


class _BandRecord(BaseModel):
    """Metadata for one spectral or radar band."""

    model_config = ConfigDict(extra="allow", frozen=True)

    center_wavelength: float | None = Field(default=None, gt=0, description="Center wavelength in nm")
    bandwidth: float | None = Field(
        default=None, gt=0, description="Bandwidth in nm for spectral bands or MHz for radar bands"
    )
    center_frequency: float | None = Field(default=None, gt=0, description="Center frequency in GHz")
    polarization: _Polarization | None = None
    common_name: _CommonName | None = Field(default=None, description="STAC common name of the band")
    gsd: float | None = Field(default=None, gt=0, description="Ground sample distance in m")

    @model_validator(mode="after")
    def _kind(self) -> _BandRecord:
        spectral = self.center_wavelength is not None and self.bandwidth is not None
        radar = self.center_frequency is not None and self.polarization is not None
        # A camera whose maker publishes no band response can still name the colour a band records.
        measured = (self.center_wavelength, self.bandwidth, self.center_frequency, self.polarization)
        nominal = self.common_name is not None and all(value is None for value in measured)
        if not spectral and not radar and not nominal:
            raise ValueError(
                "a band needs either center_wavelength and bandwidth, center_frequency and polarization, "
                "or only a common_name"
            )
        return self

    @model_serializer(mode="wrap")
    def _present(self, handler: Any) -> dict[str, Any]:
        optional = ("center_wavelength", "bandwidth", "center_frequency", "polarization", "common_name", "gsd")
        return {name: value for name, value in handler(self).items() if name not in optional or value is not None}


class _InstrumentRecord(BaseModel):
    """Caller-provided metadata for a new instrument or a bandless AEOI entry."""

    model_config = ConfigDict(extra="allow", frozen=True)

    name: _Name
    type: _Name
    bands: dict[_Name, _BandRecord] = Field(min_length=1)


class _FileRecord(BaseModel):
    """Bands that each of the listed instruments can provide, in file order."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    instruments: list[_Name] = Field(min_length=1)
    bands: list[_Name] = Field(min_length=1)

    @field_validator("instruments", "bands")
    @classmethod
    def _distinct(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("must not repeat a name")
        return values


class _BandEntry(BaseModel):
    """One band of a file and the instruments that can provide it; none for an alpha or a mask band."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    band: _Name
    instruments: list[_Name]

    @field_validator("instruments")
    @classmethod
    def _distinct(cls, values: list[str]) -> list[str]:
        if len(set(values)) != len(values):
            raise ValueError("must not repeat a name")
        return values


def _some_instrument(entries: list[_BandEntry]) -> list[_BandEntry]:
    if not any(entry.instruments for entry in entries):
        raise ValueError("at least one band must come from an instrument")
    return entries


_File = _FileRecord | Annotated[list[_BandEntry], Field(min_length=1), AfterValidator(_some_instrument)]


def _bands(file: _File) -> list[tuple[str, list[str]]]:
    """Each band of a file, in order, with the instruments that can provide it."""
    if isinstance(file, list):
        return [(entry.band, entry.instruments) for entry in file]
    return [(band, file.instruments) for band in file.bands]


class Instrument(BaseModel):
    """Instruments and ordered bands for each file.

    A mixed stack lists each band with its compatible instruments.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "instrument"

    files: dict[_Name, _File] = Field(min_length=1)
    instruments: dict[_Name, _InstrumentRecord] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _known(self) -> Instrument:
        known = _catalogue()["instruments"]
        version = _catalogue()["version"]
        # Caller-provided records may fill in AEOI entries that have no bands.
        clashes = sorted(
            identifier for identifier in self.instruments if identifier in known and _aeoi_record(identifier)["bands"]
        )
        if clashes:
            raise ValueError(f"AEOI {version} already defines bands for {clashes}; remove them from instruments")
        for path, file in self.files.items():
            pairs = _bands(file)
            for identifier in dict.fromkeys(name for _, names in pairs for name in names):
                if identifier in self.instruments:
                    bands = set(self.instruments[identifier].bands)
                elif identifier in known:
                    bands = set(_aeoi_record(identifier)["bands"])
                    if not bands:
                        raise ValueError(
                            f"AEOI {version} has no bands for {identifier!r} used by {path!r}; "
                            "supply its record in instruments"
                        )
                else:
                    raise ValueError(f"{identifier!r} used by {path!r} is not in AEOI {version}. Add it to instruments")
                missing = [band for band, names in pairs if identifier in names and band not in bands]
                if missing:
                    raise ValueError(f"{path!r} lists bands {missing} that {identifier!r} does not have")
        return self

    def __taco_check_contract__(self, contract: Contract) -> None:
        unknown = sorted(set(self.files) - set(contract.structure))
        if unknown:
            raise ValueError(f"instrument files are not in taco:structure {unknown}")

    @model_serializer(mode="plain")
    def _resolved(self) -> dict[str, Any]:
        used: dict[str, set[str]] = {}
        for file in self.files.values():
            for band, identifiers in _bands(file):
                for identifier in identifiers:
                    used.setdefault(identifier, set()).add(band)
        records = {}
        for identifier in sorted(used):
            if identifier in self.instruments:
                record = self.instruments[identifier].model_dump(mode="json")
            else:
                record = _aeoi_record(identifier)
            record["bands"] = {name: value for name, value in record["bands"].items() if name in used[identifier]}
            records[identifier] = record
        return {
            "files": {
                path: [entry.model_dump(mode="json") for entry in file]
                if isinstance(file, list)
                else file.model_dump(mode="json")
                for path, file in self.files.items()
            },
            "instruments": records,
            "catalogue": _catalogue_pointer(),
        }


__all__ = ["Instrument"]
