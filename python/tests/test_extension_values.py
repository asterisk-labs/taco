from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Annotated, Any

import pyarrow as pa
import pytest
from pydantic import BaseModel, ValidationError

import taco
from taco.errors import CollectionError
from taco.extensions._builtin.values import check_collection
from taco.extensions.collection.instrument import Instrument
from taco.extensions.collection.labels import Label, Labels
from taco.extensions.collection.values import Band, Column, Values

IDENTIFIER = "https://asterisk.coop/taco/spec/extensions/values/v1.2.0/schema.json"
SR = {"scale": 0.0000275, "offset": -0.2, "nodata": 0}
LANDSAT = [{"band": f"SR_B{index}", **SR} for index in range(1, 8)] + [
    {"band": "ST_B10", "scale": 0.00341802, "offset": 149.0, "unit": "K", "nodata": 0}
]
DEM = [{"band": "elevation", "unit": "m", "nodata": -32768}]
S2 = [{"band": "B4", "scale": 0.0001, "offset": -0.1, "nodata": 0}, {"band": "B8", "scale": 0.0001, "offset": -0.1}]


def collection(**groups: Any) -> taco.Collection:
    return taco.Collection(
        contract=taco.Contract(structure=["landsat.tif", "dem.tif", "s2.tif", "s1.tif", "mask.tif"]),
        id="values",
        description="Values",
        licenses=["MIT"],
        providers=["me"],
        **groups,
    )


def write(tmp_path: Path, value: taco.Collection) -> Path:
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(taco.Sample(id="a", assets=[taco.Asset(b"x", path=name) for name in value.contract.structure]))
        writer.run()
    return path


def edit(path: Path, change: Any) -> list[str]:
    """Change a written COLLECTION.json and return the extension errors validate reports."""
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    change(document)
    file.write_text(json.dumps(document))
    return [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]


def test_bands_are_stored_in_file_order(tmp_path: Path) -> None:
    path = write(tmp_path, collection(values=Values(files={"landsat.tif": LANDSAT, "dem.tif": DEM})))
    document = json.loads((path / "COLLECTION.json").read_text())
    assert document["values:files"] == {"landsat.tif": LANDSAT, "dem.tif": DEM}
    assert isinstance(document["values:files"]["dem.tif"][0]["nodata"], int)
    assert document["taco:extensions"] == [IDENTIFIER]
    assert taco.validate(path).ok
    loaded = taco.open_dataset(path).collection
    assert Values(**loaded.metadata["values"]) == Values(files={"landsat.tif": LANDSAT, "dem.tif": DEM})


def test_a_band_may_be_positional_or_a_dictionary() -> None:
    written = Values(files={"dem.tif": [Band("elevation", unit="m", nodata=-32768)]})
    assert written == Values(files={"dem.tif": DEM})
    assert written.model_dump() == {"files": {"dem.tif": DEM}}


def test_a_band_may_hold_only_its_name() -> None:
    assert Values(files={"dem.tif": [Band("elevation")]}).model_dump() == {
        "files": {"dem.tif": [{"band": "elevation"}]}
    }


def test_a_band_may_say_its_quantity(tmp_path: Path) -> None:
    files = {
        "s2.tif": [Band("B4", scale=0.0001, offset=-0.1, nodata=0, quantity="surface-reflectance")],
        "landsat.tif": [Band("B1", quantity="digital-number")],
        "s1.tif": [Band("VV", unit="dB", nodata=math.nan, quantity="sigma0")],
    }
    path = write(tmp_path, collection(values=Values(files=files)))
    stored = json.loads((path / "COLLECTION.json").read_text())["values:files"]
    assert stored["s2.tif"] == [{**S2[0], "quantity": "surface-reflectance"}]
    assert stored["landsat.tif"] == [{"band": "B1", "quantity": "digital-number"}]
    assert stored["s1.tif"] == [{"band": "VV", "unit": "dB", "nodata": "nan", "quantity": "sigma0"}]
    assert taco.validate(path).ok
    assert Values(**taco.open_dataset(path).collection.metadata["values"]) == Values(files=files)


def test_validate_rejects_an_unknown_quantity(tmp_path: Path) -> None:
    path = write(tmp_path, collection(values=Values(files={"dem.tif": DEM})))
    messages = edit(path, lambda document: document["values:files"]["dem.tif"][0].update(quantity="L2A"))
    assert any("quantity" in message for message in messages)


def test_a_new_collection_declares_values_1_2_0(tmp_path: Path) -> None:
    # Listing 1.0.0 by hand would write a quantity that 1.0.0 rejects.
    old = "https://asterisk.coop/taco/spec/extensions/values/v1.0.0/schema.json"
    files = {"s1.tif": [Band("VV", unit="dB", quantity="sigma0")]}
    value = collection(extensions=[old], values=Values(files=files))
    assert value.extensions == (IDENTIFIER,)
    assert taco.validate(write(tmp_path, value)).ok
    assert value.replace(extensions=[old]).extensions == (IDENTIFIER,)


def test_a_rendered_picture_keeps_its_instrument_bands(tmp_path: Path) -> None:
    # An 8-bit RGB picture of Sentinel-2 bands: Instrument names the bands, Values says
    # the numbers are a rendering and not reflectance.
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B3", "B2"]}})
    files = {"s2.tif": [Band(name, quantity="rendered") for name in ("B4", "B3", "B2")]}
    path = write(tmp_path, collection(instrument=instrument, values=Values(files=files)))
    stored = json.loads((path / "COLLECTION.json").read_text())["values:files"]
    assert stored["s2.tif"] == [{"band": name, "quantity": "rendered"} for name in ("B4", "B3", "B2")]
    assert taco.validate(path).ok
    assert Values(**taco.open_dataset(path).collection.metadata["values"]) == Values(files=files)


def test_values_1_1_0_still_validates_without_rendered(tmp_path: Path) -> None:
    files = {"s1.tif": [Band("VV", unit="dB", quantity="sigma0")]}
    path = write(tmp_path, collection(values=Values(files=files)))
    old = "https://asterisk.coop/taco/spec/extensions/values/v1.1.0/schema.json"
    assert edit(path, lambda document: document.update({"taco:extensions": [old]})) == []
    assert Values(**taco.open_dataset(path).collection.metadata["values"]) == Values(files=files)
    messages = edit(path, lambda document: document["values:files"]["s1.tif"][0].update(quantity="rendered"))
    assert any("quantity" in message for message in messages)


def test_values_1_0_0_still_validates_without_quantity(tmp_path: Path) -> None:
    path = write(tmp_path, collection(values=Values(files={"dem.tif": DEM})))
    old = "https://asterisk.coop/taco/spec/extensions/values/v1.0.0/schema.json"
    assert edit(path, lambda document: document.update({"taco:extensions": [old]})) == []
    assert Values(**taco.open_dataset(path).collection.metadata["values"]) == Values(files={"dem.tif": DEM})
    messages = edit(path, lambda document: document["values:files"]["dem.tif"][0].update(quantity="other"))
    assert any("quantity" in message for message in messages)


def test_a_band_name_may_repeat() -> None:
    # Position tells the bands apart, as in instrument:files.
    files = {"s2.tif": [{"band": "B4"}, {"band": "B4", "nodata": 0}]}
    assert Values(files=files).model_dump() == {"files": files}


@pytest.mark.parametrize(
    ("value", "stored_value"),
    [
        (math.nan, "nan"),
        (math.inf, "inf"),
        (-math.inf, "-inf"),
        ("nan", "nan"),
        (0.5, 0.5),
        (2**53 - 1, 2**53 - 1),
        (-(2**53 - 1), -(2**53 - 1)),
        (2**53, "9007199254740992"),
        (2**64 - 1, "18446744073709551615"),
        (-(2**63), "-9223372036854775808"),
        ("18446744073709551615", "18446744073709551615"),
        (-3.4028234663852886e38, -3.4028234663852886e38),
    ],
)
def test_nodata_keeps_its_value_and_writes_special_floats_as_strings(value: float | str, stored_value: Any) -> None:
    dumped = Values(files={"dem.tif": [Band("elevation", nodata=value)]}).model_dump()
    assert dumped["files"]["dem.tif"][0]["nodata"] == stored_value


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({}, "at least 1 item"),
        ({"dem.tif": []}, "at least 1 item"),
        ({"dem.tif": [{"unit": "m"}]}, "band"),
        ({"dem.tif": [{"band": " "}]}, "String should match pattern"),
        ({"dem.tif": [{"band": "elevation", "unit": ""}]}, "at least 1 character"),
        ({"dem.tif": [{"band": "elevation", "gsd": 30}]}, "Unexpected keyword argument"),
        ({"s2.tif": [{"band": "B4", "quantity": "L2A"}]}, "Input should be 'digital-number'"),
        ({"dem.tif": [{"band": "elevation", "scale": math.inf}]}, "finite number"),
        ({"dem.tif": [{"band": "elevation", "offset": math.nan}]}, "finite number"),
        ({"dem.tif": [{"band": "elevation", "scale": True}]}, "valid number"),
        ({"dem.tif": [{"band": "elevation", "offset": "0.1"}]}, "valid number"),
        ({"dem.tif": [{"band": "elevation", "nodata": True}]}, "nodata"),
        ({"dem.tif": [{"band": "elevation", "nodata": "NaN"}]}, "nodata"),
        ({"dem.tif": [{"band": "elevation", "nodata": "-32768"}]}, "give it as -32768"),
        ({"dem.tif": [{"band": "elevation", "nodata": "9007199254740991"}]}, "give it as 9007199254740991"),
        ({"dem.tif": [{"band": "elevation", "nodata": "018446744073709551615"}]}, "nodata"),
        ({"dem.tif": [{"band": "elevation", "nodata": "+18446744073709551615"}]}, "nodata"),
        ({"dem.tif": {"band": "elevation"}}, "valid list"),
        ({" ": DEM}, "String should match pattern"),
    ],
)
def test_invalid_files_fail_when_described(files: Any, message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Values(files=files)


def test_files_must_be_in_the_structure() -> None:
    with pytest.raises(CollectionError, match=r"values files are not in taco:structure \['gone.tif'\]"):
        collection(values=Values(files={"gone.tif": DEM}))


def test_instrument_names_must_match_in_order() -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    collection(instrument=instrument, values=Values(files={"s2.tif": S2}))
    with pytest.raises(CollectionError, match=re.escape("values bands of 's2.tif' are ['B8', 'B4'] but")):
        collection(instrument=instrument, values=Values(files={"s2.tif": S2[::-1]}))
    with pytest.raises(CollectionError, match=re.escape("instrument:files lists ['B4', 'B8']")):
        collection(instrument=instrument, values=Values(files={"s2.tif": S2[:1]}))


def test_instrument_band_lists_are_compared_too() -> None:
    stack = [{"band": "B4", "instruments": ["MSI_S2A"]}, {"band": "VV", "instruments": ["CSAR_S1A"]}]
    instrument = Instrument(files={"s2.tif": stack})
    collection(instrument=instrument, values=Values(files={"s2.tif": [Band("B4", nodata=0), Band("VV", unit="dB")]}))
    with pytest.raises(CollectionError, match=re.escape("are ['B4', 'VH'] but instrument:files lists ['B4', 'VV']")):
        collection(instrument=instrument, values=Values(files={"s2.tif": [Band("B4"), Band("VH")]}))


def test_only_files_both_extensions_list_are_compared() -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    # dem.tif is not in instrument:files, so its band names are free.
    collection(instrument=instrument, values=Values(files={"dem.tif": DEM}))


def test_a_labels_file_keeps_its_nodata_in_labels() -> None:
    labels = Labels(files={"mask.tif": {0: Label("clear"), 255: Label("unlabeled", nodata=True)}})
    collection(labels=labels, values=Values(files={"mask.tif": [Band("class")]}))
    with pytest.raises(CollectionError, match=re.escape("values sets nodata for 'mask.tif'")):
        collection(labels=labels, values=Values(files={"mask.tif": [Band("class", nodata=255)]}))
    # Another file may set nodata beside labels.
    collection(labels=labels, values=Values(files={"dem.tif": DEM}))


def test_a_labels_file_has_no_quantity() -> None:
    labels = Labels(files={"mask.tif": {0: Label("clear")}})
    with pytest.raises(CollectionError, match=re.escape("values cannot set a quantity for 'mask.tif'")):
        collection(labels=labels, values=Values(files={"mask.tif": [Band("class", quantity="other")]}))


def test_replace_checks_the_extensions_against_each_other() -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    value = collection(instrument=instrument, values=Values(files={"s2.tif": S2}))
    other = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B8", "B4"]}})
    with pytest.raises(CollectionError, match=re.escape("values bands of 's2.tif'")):
        value.replace(instrument=other)
    replaced = value.replace(values=None, instrument=other)
    assert replaced.metadata["instrument"]["files"]["s2.tif"]["bands"] == ["B8", "B4"]


def test_validate_reports_structure_instrument_and_labels(tmp_path: Path) -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    labels = Labels(files={"mask.tif": {0: Label("clear")}})
    path = write(tmp_path, collection(instrument=instrument, labels=labels, values=Values(files={"s2.tif": S2})))

    def change(document: dict[str, Any]) -> None:
        document["values:files"]["gone.tif"] = DEM
        document["values:files"]["s2.tif"].reverse()
        document["values:files"]["mask.tif"] = [{"band": "class", "nodata": 255}]

    messages = edit(path, change)
    assert "values files are not in taco:structure ['gone.tif']" in messages
    assert any(
        "values bands of 's2.tif' are ['B8', 'B4'] but instrument:files lists ['B4', 'B8']" in m for m in messages
    )
    assert any("values sets nodata for 'mask.tif'" in message for message in messages)
    # Reading never compares extensions, so the dataset still opens.
    assert taco.open_dataset(path).collection.metadata["values"]


@pytest.mark.parametrize(
    "value", ["bad", [], [3], [{"unit": "m"}], [{"band": 3}], [{"band": "B4", "nodata": "none"}, {"band": "B8"}]]
)
def test_validate_handles_malformed_files(tmp_path: Path, value: Any) -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    path = write(tmp_path, collection(instrument=instrument, values=Values(files={"s2.tif": S2})))
    messages = edit(path, lambda document: document["values:files"].update({"s2.tif": value}))
    assert messages
    assert not any("values bands" in message for message in messages)


@pytest.mark.parametrize("value", ["bad", [3], [{"instruments": ["MSI_S2A"]}], {"bands": "B4"}])
def test_validate_skips_a_malformed_instrument_file(tmp_path: Path, value: Any) -> None:
    instrument = Instrument(files={"s2.tif": {"instruments": ["MSI_S2A"], "bands": ["B4", "B8"]}})
    path = write(tmp_path, collection(instrument=instrument, values=Values(files={"s2.tif": S2})))
    messages = edit(path, lambda document: document["instrument:files"].update({"s2.tif": value}))
    assert messages
    assert not any("values bands" in message for message in messages)


def test_the_group_survives_an_export(tmp_path: Path) -> None:
    path = write(tmp_path, collection(values=Values(files={"landsat.tif": LANDSAT, "dem.tif": DEM})))
    exported = tmp_path / "subset"
    taco.export(path, exported, sql="SELECT * FROM samples")
    stored = json.loads((exported / "COLLECTION.json").read_text())["values:files"]
    assert stored == {"landsat.tif": LANDSAT, "dem.tif": DEM}
    assert taco.validate(exported).ok


def test_replacing_the_contract_drops_values() -> None:
    value = collection(values=Values(files={"dem.tif": DEM}))
    assert "values" not in value.replace(contract=taco.Contract(structure=["dem.tif"])).metadata


def test_validate_handles_a_files_value_that_is_not_an_object(tmp_path: Path) -> None:
    path = write(tmp_path, collection(values=Values(files={"dem.tif": DEM})))
    messages = edit(path, lambda document: document.update({"values:files": "bad"}))
    assert any("values:files" in message for message in messages)
    assert check_collection({"values:files": "bad"}) == []


def test_a_big_integer_nodata_round_trips_as_text(tmp_path: Path) -> None:
    files = {"dem.tif": [Band("count", nodata=2**64 - 1)]}
    path = write(tmp_path, collection(values=Values(files=files)))
    stored = json.loads((path / "COLLECTION.json").read_text())["values:files"]["dem.tif"][0]["nodata"]
    assert stored == "18446744073709551615"
    assert taco.validate(path).ok
    loaded = taco.open_dataset(path).collection.metadata["values"]
    assert Values(**loaded) == Values(files=files)
    assert Values(**loaded).files["dem.tif"][0].nodata == 2**64 - 1


@pytest.mark.parametrize(
    ("nodata", "message"),
    [
        (2**64 - 1, "must be the decimal string '18446744073709551615'"),
        (-(2**53), "must be the decimal string '-9007199254740992'"),
        ("-32768", "must be the number -32768"),
    ],
)
def test_validate_reports_an_integer_nodata_in_the_wrong_form(tmp_path: Path, nodata: Any, message: str) -> None:
    path = write(tmp_path, collection(values=Values(files={"dem.tif": DEM})))
    messages = edit(path, lambda document: document["values:files"]["dem.tif"][0].update(nodata=nodata))
    assert any(message in found for found in messages)


class Scene(BaseModel):
    biomass: Annotated[float, pa.float64()]
    heights: Annotated[list[float], pa.list_(pa.float32())]
    category: Annotated[int, pa.uint8()]
    name: str


def with_columns(tmp_path: Path, **groups: Any) -> Path:
    value = taco.Collection(
        contract=taco.Contract(structure=["dem.tif"], metadata=[taco.Level("samples", scene=Scene)]),
        id="values",
        description="Values",
        licenses=["MIT"],
        providers=["me"],
        **groups,
    )
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        row = Scene(biomass=120.5, heights=[12.5, 30.0], category=1, name="a")
        writer.add(taco.Sample(id="a", assets=[taco.Asset(b"x", path="dem.tif")], metadata=taco.Metadata(scene=row)))
        writer.run()
    return path


def test_a_numeric_column_states_its_unit_and_nodata(tmp_path: Path) -> None:
    columns = {"scene:biomass": Column(unit="Mg ha-1", nodata=math.nan), "scene:heights": Column(unit="m")}
    path = with_columns(tmp_path, values=Values(columns=columns))
    document = json.loads((path / "COLLECTION.json").read_text())
    assert document["values:columns"] == {
        "scene:biomass": {"unit": "Mg ha-1", "nodata": "nan"},
        "scene:heights": {"unit": "m"},
    }
    assert "values:files" not in document
    assert document["taco:extensions"] == [IDENTIFIER]
    assert taco.validate(path).ok
    assert Values(**taco.open_dataset(path).collection.metadata["values"]) == Values(columns=columns)


def test_values_need_files_or_columns() -> None:
    with pytest.raises(ValidationError, match="values needs files or columns"):
        Values()


def test_a_column_entry_needs_a_key() -> None:
    with pytest.raises(ValidationError, match="a values column needs at least one of"):
        Column()


@pytest.mark.parametrize(
    ("name", "message"),
    [
        ("scene:missing", "values column 'scene:missing' is not a metadata field"),
        ("scene:name", "values column 'scene:name' must store numbers or lists of numbers, not string at samples"),
    ],
)
def test_a_column_must_be_a_numeric_metadata_field(tmp_path: Path, name: str, message: str) -> None:
    with pytest.raises(CollectionError, match=re.escape(message)):
        with_columns(tmp_path, values=Values(columns={name: Column(unit="m")}))


def test_validate_checks_stored_columns(tmp_path: Path) -> None:
    path = with_columns(tmp_path, values=Values(columns={"scene:biomass": Column(unit="Mg ha-1")}))
    messages = edit(path, lambda document: document["values:columns"].update({"scene:name": {"unit": "m"}}))
    assert any("must store numbers" in message for message in messages)


def test_a_labelled_column_keeps_its_nodata_in_labels(tmp_path: Path) -> None:
    labels = Labels(columns={"scene:category": {1: Label("forest")}})
    with pytest.raises(CollectionError, match=re.escape("values cannot set nodata for 'scene:category'")):
        with_columns(tmp_path, labels=labels, values=Values(columns={"scene:category": Column(nodata=255)}))


def test_values_1_1_0_has_no_columns(tmp_path: Path) -> None:
    path = with_columns(tmp_path, values=Values(columns={"scene:biomass": Column(unit="Mg ha-1")}))
    old = "https://asterisk.coop/taco/spec/extensions/values/v1.1.0/schema.json"
    assert edit(path, lambda document: document.update({"taco:extensions": [old]}))
