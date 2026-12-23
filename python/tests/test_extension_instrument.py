from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

import taco
from taco.errors import CollectionError
from taco.extensions._builtin.instrument.models import _catalogue, _radar_bands, _source
from taco.extensions.collection.instrument import Instrument
from taco.extensions.collection.values import Band, Values

S2 = {"instruments": ["MSI_S2A", "MSI_S2B"], "bands": ["B2", "B4"]}
S1 = {"instruments": ["CSAR_S1A", "CSAR_S1C"], "bands": ["VV", "VH"]}
CAMERA = {"name": "My camera", "type": "multispectral", "bands": {"B1": {"center_wavelength": 560, "bandwidth": 40}}}
RADAR = {"name": "My radar", "type": "radar", "bands": {"VV": {"center_frequency": 9.65, "polarization": "VV"}}}
DRONE = {
    "name": "Drone camera",
    "type": "rgb",
    "bands": {name: {"common_name": name} for name in ("red", "green", "blue")},
}
RGB = {"instruments": ["DRONE"], "bands": ["red", "green", "blue"]}
STACK = [{"band": band, "instruments": part["instruments"]} for part in (S2, S1) for band in part["bands"]]


def collection(structure: list[str] | None = None, **instrument: Any) -> taco.Collection:
    return taco.Collection(
        contract=taco.Contract(structure=structure or ["s2.tif", "cam.tif", "mask.tif"]),
        id="instruments",
        description="Instruments",
        licenses=["MIT"],
        providers=["me"],
        instrument=Instrument(**instrument),
    )


def write(tmp_path: Path, value: taco.Collection) -> Path:
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(taco.Sample(id="a", assets=[taco.Asset(b"x", path=name) for name in value.contract.structure]))
        writer.run()
    return path


def stored(path: Path) -> dict[str, Any]:
    document = json.loads((path / "COLLECTION.json").read_text())
    return {key: value for key, value in document.items() if key.startswith("instrument:")}


def test_records_come_from_aeoi_with_only_the_used_bands(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2}))
    values = stored(path)
    assert values["instrument:files"] == {"s2.tif": S2}
    assert sorted(values["instrument:instruments"]) == ["MSI_S2A", "MSI_S2B"]
    s2a, s2b = values["instrument:instruments"]["MSI_S2A"], values["instrument:instruments"]["MSI_S2B"]
    assert sorted(s2a["bands"]) == ["B2", "B4"]
    aeoi = _catalogue()["instruments"]
    assert s2a["bands"]["B4"] == aeoi["MSI_S2A"]["extensions"]["spectral"]["bands"]["B4"]
    assert (
        s2b["bands"]["B4"]["center_wavelength"]
        == aeoi["MSI_S2B"]["extensions"]["spectral"]["bands"]["B4"]["center_wavelength"]
    )
    assert s2a["platform"] == ["Sentinel-2A"]
    commit = _source()["commit"]
    assert values["instrument:catalogue"] == {
        "name": _catalogue()["name"],
        "version": _catalogue()["version"],
        "commit": commit,
        "link": f"https://github.com/awesome-spectral-indices/awesome-earth-observation-instruments/raw/{commit}/catalogue/catalogue.json",
    }
    assert taco.validate(path).ok


def test_sentinel_1_bands_are_its_polarizations(tmp_path: Path) -> None:
    path = write(tmp_path, collection(structure=["s2.tif", "s1.tif"], files={"s2.tif": S2, "s1.tif": S1}))
    values = stored(path)
    assert sorted(values["instrument:instruments"]) == ["CSAR_S1A", "CSAR_S1C", "MSI_S2A", "MSI_S2B"]
    s1a = values["instrument:instruments"]["CSAR_S1A"]
    assert s1a["type"] == "radar"
    assert s1a["platform"] == ["Sentinel-1A"]
    assert s1a["bands"] == {
        "VH": {"polarization": "VH", "center_frequency": 5.405, "bandwidth": 100, "band_designation": "C"},
        "VV": {"polarization": "VV", "center_frequency": 5.405, "bandwidth": 100, "band_designation": "C"},
    }
    loaded = taco.open_dataset(path).collection
    assert loaded.extensions == ("https://asterisk.coop/taco/spec/extensions/instrument/v1.2.0/schema.json",)
    assert taco.validate(path).ok


def test_radar_bands_carry_the_frequency_when_there_are_several() -> None:
    radar = {
        "frequencies": {
            "L": {"center_frequency": 1.257, "polarizations": ["HH", "HV"]},
            "S": {"center_frequency": 3.2, "bandwidth": 75},
            "X": {"center_frequency": 9.6, "polarizations": ["VV"]},
        }
    }
    assert _radar_bands(radar) == {
        "L_HH": {"polarization": "HH", "center_frequency": 1.257},
        "L_HV": {"polarization": "HV", "center_frequency": 1.257},
        "X_VV": {"polarization": "VV", "center_frequency": 9.6},
    }
    assert _radar_bands({"frequencies": {"Ku": {"center_frequency": 13.6}}}) == {}
    assert _radar_bands({}) == {}


def test_a_radar_outside_aeoi_is_stored_as_described(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        collection(files={"cam.tif": {"instruments": ["MY_RADAR"], "bands": ["VV"]}}, instruments={"MY_RADAR": RADAR}),
    )
    record = stored(path)["instrument:instruments"]["MY_RADAR"]
    assert record["bands"] == {"VV": {"center_frequency": 9.65, "polarization": "VV"}}
    assert taco.validate(path).ok


def test_band_fields_other_than_the_kind_keep_their_nulls() -> None:
    radar = {**RADAR, "bands": {"VV": {**RADAR["bands"]["VV"], "note": None}}}
    dumped = Instrument(files={"cam.tif": {"instruments": ["R"], "bands": ["VV"]}}, instruments={"R": radar})
    assert dumped.model_dump()["instruments"]["R"]["bands"]["VV"]["note"] is None


def test_an_instrument_outside_aeoi_is_stored_as_described(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        collection(
            files={"cam.tif": {"instruments": ["MY_CAMERA"], "bands": ["B1"]}}, instruments={"MY_CAMERA": CAMERA}
        ),
    )
    record = stored(path)["instrument:instruments"]["MY_CAMERA"]
    assert record["name"] == "My camera"
    assert record["bands"] == {"B1": {"center_wavelength": 560.0, "bandwidth": 40.0}}
    assert taco.validate(path).ok


@pytest.mark.parametrize(
    ("instrument", "message"),
    [
        ({"files": {"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B13"]}}}, "does not have"),
        ({"files": {"s2.tif": {"instruments": ["MSI_S2A", "OLI_L8"], "bands": ["B8A"]}}}, "does not have"),
        ({"files": {"s2.tif": {"instruments": ["NOPE"], "bands": ["B1"]}}}, "not in AEOI"),
        (
            {"files": {"s2.tif": {"instruments": ["SEQUOIA_RGB_PARROT"], "bands": ["B1"]}}},
            "AEOI 0.4.0 has no bands for 'SEQUOIA_RGB_PARROT' used by 's2.tif'; supply its record in instruments",
        ),
        ({"files": {"s1.tif": {"instruments": ["CSAR_S1A"], "bands": ["B4"]}}}, "does not have"),
        ({"files": {"s1.tif": {"instruments": ["CSAR_S1A", "MSI_S2A"], "bands": ["VV"]}}}, "does not have"),
        (
            {"files": {"s2.tif": S2}, "instruments": {"MSI_S2A": CAMERA}},
            "already defines bands for ['MSI_S2A']; remove them from instruments",
        ),
        ({"files": {"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B2", "B2"]}}}, "must not repeat"),
        ({"files": {"s2.tif": {"instruments": [], "bands": ["B2"]}}}, "at least 1 item"),
        ({"files": {"s2.tif": {"instruments": ["MSI_S2A"], "bands": []}}}, "at least 1 item"),
        ({"files": {"": {"instruments": ["MSI_S2A"], "bands": ["B2"]}}}, "at least 1 character"),
        ({"files": {"s2.tif": {"instruments": [""], "bands": ["B2"]}}}, "at least 1 character"),
        ({"files": {}}, "at least 1 item"),
        ({"files": {"s2.tif": {**S2, "nodata": 0}}}, "Extra inputs"),
        (
            {
                "files": {"cam.tif": {"instruments": ["MY_CAMERA"], "bands": ["B1"]}},
                "instruments": {"MY_CAMERA": {"name": "x", "type": "x", "bands": {"B1": {"center_wavelength": 560}}}},
            },
            "needs either center_wavelength and bandwidth, center_frequency and polarization, or only a common_name",
        ),
        (
            {
                "files": {"cam.tif": {"instruments": ["MY_RADAR"], "bands": ["VV"]}},
                "instruments": {"MY_RADAR": {**RADAR, "bands": {"VV": {"center_frequency": 9.65}}}},
            },
            "needs either center_wavelength and bandwidth, center_frequency and polarization, or only a common_name",
        ),
        (
            {
                "files": {"cam.tif": {"instruments": ["MY_RADAR"], "bands": ["VV"]}},
                "instruments": {
                    "MY_RADAR": {**RADAR, "bands": {"VV": {"center_frequency": 9.65, "polarization": "XY"}}}
                },
            },
            "Input should be 'HH'",
        ),
        (
            {
                "files": {"cam.tif": {"instruments": ["MY_RADAR"], "bands": ["VV"]}},
                "instruments": {"MY_RADAR": {**RADAR, "bands": {"VV": {"center_frequency": 0, "polarization": "VV"}}}},
            },
            "greater than 0",
        ),
        (
            {
                "files": {"cam.tif": {"instruments": ["MY_CAMERA"], "bands": ["B1"]}},
                "instruments": {"MY_CAMERA": {**CAMERA, "bands": {"B1": {"center_wavelength": -1, "bandwidth": 40}}}},
            },
            "greater than 0",
        ),
        (
            {"files": {"cam.tif": RGB}, "instruments": {"DRONE": {**DRONE, "bands": {"red": {"common_name": "Red"}}}}},
            "Input should be 'pan'",
        ),
        (
            {
                "files": {"cam.tif": RGB},
                "instruments": {"DRONE": {**DRONE, "bands": {"red": {"common_name": "red", "bandwidth": 60}}}},
            },
            "or only a common_name",
        ),
        (
            {
                "files": {"cam.tif": RGB},
                "instruments": {"DRONE": {**DRONE, "bands": {"red": {"common_name": "red", "gsd": 0}}}},
            },
            "greater than 0",
        ),
    ],
)
def test_invalid_instruments_fail_when_described(instrument: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Instrument(**instrument)


def test_a_camera_without_a_published_response_names_only_its_colours(tmp_path: Path) -> None:
    drone = {**DRONE, "bands": {**DRONE["bands"], "red": {"common_name": "red", "gsd": 0.3}}}
    path = write(tmp_path, collection(files={"cam.tif": RGB}, instruments={"DRONE": drone}))
    record = stored(path)["instrument:instruments"]["DRONE"]
    assert record == {
        "name": "Drone camera",
        "type": "rgb",
        "bands": {
            "red": {"common_name": "red", "gsd": 0.3},
            "green": {"common_name": "green"},
            "blue": {"common_name": "blue"},
        },
    }
    assert taco.validate(path).ok


RGBA = [
    *({"band": band, "instruments": ["MSI_S2A", "MSI_S2B"]} for band in ("B4", "B3", "B2")),
    {"band": "alpha", "instruments": []},
]


def test_a_band_from_no_instrument_has_an_empty_list(tmp_path: Path) -> None:
    value = taco.Collection(
        contract=taco.Contract(structure=["cam.tif"]),
        id="instruments",
        description="Instruments",
        licenses=["MIT"],
        providers=["me"],
        instrument=Instrument(files={"cam.tif": RGBA}),
        values=Values(files={"cam.tif": [Band(name) for name in ("B4", "B3", "B2", "alpha")]}),
    )
    path = write(tmp_path, value)
    values = stored(path)
    assert values["instrument:files"] == {"cam.tif": RGBA}
    assert sorted(values["instrument:instruments"]) == ["MSI_S2A", "MSI_S2B"]
    assert taco.validate(path).ok


def test_a_file_needs_one_band_from_an_instrument() -> None:
    with pytest.raises(ValidationError, match="at least one band must come from an instrument"):
        Instrument(files={"cam.tif": [{"band": "alpha", "instruments": []}]})


def test_instrument_1_1_0_needs_an_instrument_on_every_band(tmp_path: Path) -> None:
    old = "https://asterisk.coop/taco/spec/extensions/instrument/v1.1.0/schema.json"
    path = write(tmp_path, collection(files={"cam.tif": RGBA}))
    document = json.loads((path / "COLLECTION.json").read_text())
    (path / "COLLECTION.json").write_text(json.dumps({**document, "taco:extensions": [old]}))
    assert not taco.validate(path).ok


def test_instrument_1_1_0_still_validates_but_needs_band_numbers(tmp_path: Path) -> None:
    old = "https://asterisk.coop/taco/spec/extensions/instrument/v1.1.0/schema.json"
    measured = write(
        tmp_path / "measured",
        collection(
            files={"cam.tif": {"instruments": ["MY_CAMERA"], "bands": ["B1"]}}, instruments={"MY_CAMERA": CAMERA}
        ),
    )
    document = json.loads((measured / "COLLECTION.json").read_text())
    (measured / "COLLECTION.json").write_text(json.dumps({**document, "taco:extensions": [old]}))
    assert taco.validate(measured).ok
    nominal = write(tmp_path / "nominal", collection(files={"cam.tif": RGB}, instruments={"DRONE": DRONE}))
    document = json.loads((nominal / "COLLECTION.json").read_text())
    (nominal / "COLLECTION.json").write_text(json.dumps({**document, "taco:extensions": [old]}))
    messages = [issue.message for issue in taco.validate(nominal).errors if issue.code == "extensions"]
    assert len(messages) == 3
    assert all(message.endswith("is not valid under any of the given schemas") for message in messages)


def test_a_file_stacked_from_several_instruments_lists_each_band(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2, "cam.tif": STACK}))
    values = stored(path)
    assert values["instrument:files"] == {"s2.tif": S2, "cam.tif": STACK}
    assert sorted(values["instrument:instruments"]) == ["CSAR_S1A", "CSAR_S1C", "MSI_S2A", "MSI_S2B"]
    assert sorted(values["instrument:instruments"]["CSAR_S1A"]["bands"]) == ["VH", "VV"]
    assert sorted(values["instrument:instruments"]["MSI_S2A"]["bands"]) == ["B2", "B4"]
    assert taco.validate(path).ok
    loaded = taco.open_dataset(path).collection
    assert loaded.extensions == ("https://asterisk.coop/taco/spec/extensions/instrument/v1.2.0/schema.json",)


def test_bands_from_different_instruments_may_share_a_name(tmp_path: Path) -> None:
    # Sentinel-2 and Landsat 8 both call their blue band B2; the position tells them apart.
    files = {"cam.tif": [{"band": "B2", "instruments": ["MSI_S2A"]}, {"band": "B2", "instruments": ["OLI_L8"]}]}
    path = write(tmp_path, collection(files=files))
    assert stored(path)["instrument:files"] == files
    assert taco.validate(path).ok


def test_a_bandless_aeoi_instrument_takes_custom_bands_band_by_band() -> None:
    files = {"cam.tif": [{"band": "B1", "instruments": ["HYC_PRISMA"]}]}
    with pytest.raises(ValidationError, match="has no bands for 'HYC_PRISMA'"):
        Instrument(files=files)
    prisma = {"name": "Hyperspectral Camera", "type": "hyperspectral", "bands": CAMERA["bands"]}
    assert Instrument(files=files, instruments={"HYC_PRISMA": prisma}).model_dump()["instruments"]["HYC_PRISMA"]


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({"s2.tif": []}, "at least 1 item"),
        ({"s2.tif": [{"band": "B2", "instruments": ["CSAR_S1A"]}]}, "lists bands ['B2'] that 'CSAR_S1A' does not have"),
        ({"s2.tif": [{"band": "B2", "instruments": []}]}, "at least one band must come from an instrument"),
        ({"s2.tif": [{"band": "B2", "instruments": ["MSI_S2A", "MSI_S2A"]}]}, "must not repeat a name"),
        ({"s2.tif": [{"band": " ", "instruments": ["MSI_S2A"]}]}, "String should match pattern"),
        ({"s2.tif": [{"band": "B2", "instruments": ["MSI_S2A"], "nodata": 0}]}, "Extra inputs are not permitted"),
        ({"s2.tif": [{"band": "B2", "instruments": ["NOPE"]}]}, "'NOPE' used by 's2.tif' is not in AEOI"),
    ],
)
def test_invalid_band_lists_fail_when_described(files: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Instrument(files=files)


def test_validate_checks_every_band(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"cam.tif": STACK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["instrument:files"]["cam.tif"][2]["band"] = "HH"
    document["instrument:files"]["cam.tif"][3]["instruments"].append("MSI_S2C")
    file.write_text(json.dumps(document))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert any("'cam.tif' lists bands ['HH'] that 'CSAR_S1A' does not have" in message for message in messages)
    assert any("'MSI_S2C' used by 'cam.tif' has no instrument record" in message for message in messages)


def test_files_must_be_in_the_structure() -> None:
    with pytest.raises(CollectionError, match=r"not in taco:structure \['s3.tif'\]"):
        collection(files={"s3.tif": S2})


def test_the_group_survives_rewrites(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2}))
    loaded = taco.open_dataset(path).collection
    assert loaded.metadata["instrument"] == {key.partition(":")[2]: value for key, value in stored(path).items()}
    assert loaded.replace(title="Renamed").metadata["instrument"] == loaded.metadata["instrument"]
    exported = tmp_path / "subset"
    taco.export(path, exported, sql="SELECT * FROM samples")
    assert stored(exported) == stored(path)
    assert taco.validate(exported).ok


def test_replacing_the_contract_drops_instrument_metadata(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2}))
    loaded = taco.open_dataset(path).collection
    changed = loaded.replace(contract=taco.Contract(structure=["mask.tif"]))
    assert "instrument" not in changed.metadata
    assert not changed.extensions


def test_validate_checks_files_and_records(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["instrument:files"]["gone.tif"] = S2
    document["instrument:files"]["s2.tif"] = {"instruments": ["MSI_S2A", "MSI_S2C"], "bands": ["B2", "B8"]}
    file.write_text(json.dumps(document))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert any("not in taco:structure ['gone.tif']" in message for message in messages)
    assert any("'MSI_S2C' used by 's2.tif' has no instrument record" in message for message in messages)
    assert any("'s2.tif' lists bands ['B8'] that 'MSI_S2A' does not have" in message for message in messages)


@pytest.mark.parametrize(
    "value",
    [
        "bad",
        [],
        3,
        {"instruments": [[]], "bands": ["B2"]},
        ["bad"],
        [{"band": 3, "instruments": ["MSI_S2A"]}],
        [{"band": "B2"}],
        [{"band": "B2", "instruments": [3]}],
    ],
)
def test_validate_handles_malformed_file_records(tmp_path: Path, value: Any) -> None:
    path = write(tmp_path, collection(files={"s2.tif": S2}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["instrument:files"]["s2.tif"] = value
    file.write_text(json.dumps(document))
    issues = taco.validate(path).errors
    assert any(issue.code == "extensions" for issue in issues)


def test_a_plain_mapping_is_not_resolved(tmp_path: Path) -> None:
    value = taco.Collection(
        contract=taco.Contract(structure=["s2.tif"]),
        id="raw",
        description="Raw",
        licenses=["MIT"],
        providers=["me"],
        instrument={"files": {"s2.tif": S2}},
    )
    path = write(tmp_path, value)
    assert any("instrument:instruments" in issue.message for issue in taco.validate(path).errors)


def test_a_bandless_aeoi_instrument_takes_custom_bands(tmp_path: Path) -> None:
    assert not _catalogue()["instruments"]["HYC_PRISMA"].get("extensions", {}).get("spectral", {}).get("bands")
    prisma = {"name": "Hyperspectral Camera", "type": "hyperspectral", "bands": CAMERA["bands"]}
    path = write(
        tmp_path,
        collection(
            files={"cam.tif": {"instruments": ["HYC_PRISMA"], "bands": ["B1"]}}, instruments={"HYC_PRISMA": prisma}
        ),
    )
    record = stored(path)["instrument:instruments"]["HYC_PRISMA"]
    assert record["name"] == "Hyperspectral Camera"
    assert record["bands"] == {"B1": {"center_wavelength": 560.0, "bandwidth": 40.0}}
    assert taco.validate(path).ok


def test_the_vendored_catalogue_matches_its_readme() -> None:
    readme = (Path(taco.__file__).parent / "extensions/_builtin/instrument/aeoi/README.md").read_text()
    assert f"- Version: {_catalogue()['version']}" in readme
    source = _source()
    assert re.fullmatch(r"[0-9a-f]{40}", source["commit"])
    assert f"- Commit: {source['commit'][:12]} ({source['date']})" in readme
    assert {"CSAR_S1A", "CSAR_S1B", "CSAR_S1C", "CSAR_S1D"} <= set(_catalogue()["instruments"])
    assert (
        (Path(taco.__file__).parent / "extensions/_builtin/instrument/aeoi/LICENSE")
        .read_text()
        .startswith("MIT License")
    )


def test_validate_handles_a_record_without_a_band_object(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"cam.tif": STACK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["instrument:instruments"]["CSAR_S1A"]["bands"] = "VV"
    file.write_text(json.dumps(document))
    assert any(issue.code == "extensions" for issue in taco.validate(path).errors)
