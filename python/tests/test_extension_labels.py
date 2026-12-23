from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Annotated, Any

import pyarrow as pa
import pytest
from pydantic import BaseModel, ValidationError

import taco
from taco.errors import CollectionError
from taco.extensions.collection.labels import Label, Labels, Legend


def label(name: str) -> Label:
    return Label(name, f"The {name} class")


def entry(name: str) -> dict[str, str]:
    """A class as COLLECTION.json stores it."""
    return {"name": name, "description": f"The {name} class"}


MASK = {0: label("clear"), 1: label("thick_cloud"), 10: label("shadow"), 255: label("unlabeled")}


def collection(structure: list[str] | None = None, **labels: Any) -> taco.Collection:
    return taco.Collection(
        contract=taco.Contract(structure=structure or ["image.tif", "mask.tif"]),
        id="labels",
        description="Labels",
        licenses=["MIT"],
        providers=["me"],
        labels=Labels(**labels),
    )


def write(tmp_path: Path, value: taco.Collection) -> Path:
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(taco.Sample(id="a", assets=[taco.Asset(b"x", path=name) for name in value.contract.structure]))
        writer.run()
    return path


def stored(path: Path) -> Any:
    return json.loads((path / "COLLECTION.json").read_text())["labels:files"]


def test_values_keep_their_codes_in_numeric_order(tmp_path: Path) -> None:
    path = write(
        tmp_path,
        collection(
            files={
                "mask.tif": {255: label("unlabeled"), 10: label("shadow"), 0: label("clear"), 1: label("thick_cloud")}
            }
        ),
    )
    labels = stored(path)["mask.tif"]
    assert labels == {"0": entry("clear"), "1": entry("thick_cloud"), "10": entry("shadow"), "255": entry("unlabeled")}
    assert list(labels) == ["0", "1", "10", "255"]
    assert taco.validate(path).ok


def test_labels_read_back_into_the_model(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    loaded = taco.open_dataset(path).collection.metadata["labels"]
    assert Labels(**loaded).files == {"mask.tif": MASK}


@pytest.mark.parametrize(
    ("files", "message"),
    [
        ({}, "labels files must not be empty"),
        ({"mask.tif": {}}, "must name at least one value"),
        ({"mask.tif": {-1: label("nodata")}}, "non-negative integer codes"),
        ({"mask.tif": {0: label("cloud"), 1: label("cloud")}}, "must not repeat a name"),
        ({"mask.tif": {"water": label("cloud")}}, "non-negative integer codes"),
        ({"mask.tif": {"01": label("cloud")}}, "non-negative integer codes"),
        ({"mask.tif": {1.0: label("cloud")}}, "non-negative integer codes"),
        ({"mask.tif": {True: label("cloud")}}, "non-negative integer codes"),
        ({"mask.tif": {1: label("clear"), "1": label("cloud")}}, "must not repeat a code"),
        ({"mask.tif": {0: "clear"}}, "label 0 of 'mask.tif' must be a Label; use Label('clear')"),
        ({"mask.tif": {0: {"description": "Clear"}}}, "Field required"),
        ({"mask.tif": {0: {"name": "  ", "description": "Clear"}}}, "String should match pattern"),
        ({"mask.tif": {0: {"name": "clear", "description": ""}}}, "String should match pattern"),
        ({"mask.tif": {0: {"name": "clear", "description": " "}}}, "String should match pattern"),
        ({"mask.tif": {0: {"name": "clear", "description": "Clear", "color": "#fff"}}}, "Unexpected keyword argument"),
        ({"mask.tif": {255: {"name": "unlabeled", "nodata": "yes"}}}, "Input should be a valid boolean"),
        ({"mask.tif": {255: {"name": "unlabeled", "nodata": "no"}}}, "Input should be a valid boolean"),
        ({"mask.tif": {255: {"name": "unlabeled", "nodata": 1}}}, "Input should be a valid boolean"),
    ],
)
def test_invalid_labels_fail_when_described(files: dict[Any, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Labels(files=files)


def test_labels_files_must_be_in_the_structure() -> None:
    with pytest.raises(CollectionError, match=r"\['label.tif'\] are not in taco:structure"):
        collection(files={"label.tif": MASK})


def test_replacing_the_contract_drops_labels(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    changed = taco.open_dataset(path).collection.replace(contract=taco.Contract(structure=["mask.tif"]))
    assert "labels" not in changed.metadata
    assert not changed.extensions


def test_export_keeps_labels(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    exported = tmp_path / "subset"
    taco.export(path, exported, sql="SELECT * FROM samples")
    assert stored(exported) == stored(path)
    assert taco.validate(exported).ok


def test_a_label_may_leave_out_its_description(tmp_path: Path) -> None:
    files = {"mask.tif": {0: Label("clear"), 1: label("cloud")}}
    path = write(tmp_path, collection(files=files))
    assert stored(path)["mask.tif"] == {"0": {"name": "clear"}, "1": entry("cloud")}
    assert taco.validate(path).ok
    loaded = taco.open_dataset(path).collection
    assert loaded.extensions == ("https://asterisk.coop/taco/spec/extensions/labels/v1.4.0/schema.json",)
    assert Labels(**loaded.metadata["labels"]).files == files


def test_validate_rejects_an_empty_stored_description(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:files"]["mask.tif"]["0"]["description"] = ""
    file.write_text(json.dumps(document))
    assert not taco.validate(path).ok


def test_nodata_marks_a_code_without_ground_truth(tmp_path: Path) -> None:
    files = {"mask.tif": {0: label("clear"), 255: Label("unlabeled", nodata=True)}}
    path = write(tmp_path, collection(files=files))
    assert stored(path)["mask.tif"] == {"0": entry("clear"), "255": {"name": "unlabeled", "nodata": True}}
    assert taco.validate(path).ok
    assert Labels(**taco.open_dataset(path).collection.metadata["labels"]).files == files


def test_validate_rejects_a_nodata_that_is_not_a_boolean(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:files"]["mask.tif"]["255"]["nodata"] = "yes"
    file.write_text(json.dumps(document))
    assert not taco.validate(path).ok


WORLDCOVER_URL = "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf"
WORLDCOVER = Legend("ESA WorldCover", "v200", WORLDCOVER_URL)


def test_a_legend_names_the_legend_of_a_file(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}, legends={"mask.tif": WORLDCOVER}))
    document = json.loads((path / "COLLECTION.json").read_text())
    assert document["labels:legends"] == {
        "mask.tif": {"name": "ESA WorldCover", "version": "v200", "url": WORLDCOVER_URL}
    }
    assert taco.validate(path).ok
    assert Labels(**taco.open_dataset(path).collection.metadata["labels"]).legends == {"mask.tif": WORLDCOVER}


def test_a_legend_may_give_only_a_name(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}, legends={"mask.tif": Legend("CORINE Land Cover")}))
    assert json.loads((path / "COLLECTION.json").read_text())["labels:legends"] == {
        "mask.tif": {"name": "CORINE Land Cover"}
    }


@pytest.mark.parametrize(
    ("legends", "message"),
    [
        ({}, "labels legends must not be empty"),
        ({"image.tif": WORLDCOVER}, "labels legends must refer to a labelled file or column: ['image.tif']"),
        ({"mask.tif": {"name": " "}}, "String should match pattern"),
        ({"mask.tif": {"name": "ESA WorldCover", "url": "esa-worldcover.org"}}, "String should match pattern"),
        ({"mask.tif": {"name": "ESA WorldCover", "codes": "all"}}, "Unexpected keyword argument"),
        ({"mask.tif": {"name": "ESA WorldCover", "version": " "}}, "String should match pattern"),
        ({"mask.tif": {"name": "ESA WorldCover", "url": WORLDCOVER_URL + "\n"}}, "String should match pattern"),
        ({"mask.tif": {"name": "ESA WorldCover", "url": "https://esa worldcover.org"}}, "String should match pattern"),
    ],
)
def test_bad_legends_are_rejected(legends: Any, message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Labels(files={"mask.tif": MASK}, legends=legends)


def test_validate_rejects_a_legend_for_an_unlabelled_key(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}, legends={"mask.tif": WORLDCOVER}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:legends"]["image.tif"] = {"name": "ESA WorldCover"}
    file.write_text(json.dumps(document))
    report = taco.validate(path)
    assert not report.ok
    assert "labels legends must refer to a labelled file or column: ['image.tif']" in str(report)


def test_validate_rejects_a_stored_url_with_a_trailing_newline(tmp_path: Path) -> None:
    # JSON Schema's $ accepts a final newline unless the pattern forbids it.
    path = write(tmp_path, collection(files={"mask.tif": MASK}, legends={"mask.tif": WORLDCOVER}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:legends"]["mask.tif"]["url"] = WORLDCOVER_URL + "\n"
    file.write_text(json.dumps(document))
    assert not taco.validate(path).ok


def test_malformed_files_are_not_also_reported_as_unlabelled_legends(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}, legends={"mask.tif": WORLDCOVER}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:files"] = ["mask.tif"]
    file.write_text(json.dumps(document))
    report = taco.validate(path)
    assert not report.ok
    assert "must refer to a labelled file or column" not in str(report)


def test_validate_checks_files_and_names(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:files"]["gone.tif"] = {"0": entry("clear")}
    document["labels:files"]["mask.tif"] = {"0": entry("cloud"), "1": entry("cloud")}
    file.write_text(json.dumps(document))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert any("['gone.tif'] are not in taco:structure" in message for message in messages)
    assert any("labels of 'mask.tif' must not repeat a name" in message for message in messages)


@pytest.mark.parametrize(
    "value", ["bad", [], 3, {"0": []}, {"0": "clear"}, {"0": {"name": "clear", "description": ""}}]
)
def test_validate_handles_malformed_labels(tmp_path: Path, value: Any) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["labels:files"]["mask.tif"] = value
    file.write_text(json.dumps(document))
    assert any(issue.code == "extensions" for issue in taco.validate(path).errors)


SCENES = {0: label("forest"), 1: label("urban"), 2: label("water")}


class Scene(BaseModel):
    category: Annotated[int, pa.uint8()]


class Tags(BaseModel):
    codes: Annotated[list[int], pa.list_(pa.uint8())]


class Kind(BaseModel):
    category: str


def labelled(tmp_path: Path, rows: list[BaseModel], group: str = "scene", **labels: Any) -> Path:
    """Write one sample per row, each holding that row as its metadata group."""
    value = taco.Collection(
        contract=taco.Contract(structure=["image.tif"], metadata=[taco.Level("samples", **{group: type(rows[0])})]),
        id="labels",
        description="Labels",
        licenses=["MIT"],
        providers=["me"],
        labels=Labels(**labels),
    )
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        for index, row in enumerate(rows):
            metadata = taco.Metadata(**{group: row})
            writer.add(taco.Sample(id=f"s{index}", assets=[taco.Asset(b"x", path="image.tif")], metadata=metadata))
        writer.run()
    return path


def document(path: Path) -> Any:
    return json.loads((path / "COLLECTION.json").read_text())


def test_a_column_code_may_be_nodata(tmp_path: Path) -> None:
    columns = {"scene:category": {0: label("urban"), 9: Label("unsurveyed", "Outside the survey", nodata=True)}}
    path = labelled(tmp_path, [Scene(category=9)], columns=columns)
    assert document(path)["labels:columns"]["scene:category"] == {
        "0": entry("urban"),
        "9": {"name": "unsurveyed", "description": "Outside the survey", "nodata": True},
    }
    assert taco.validate(path).ok
    assert Labels(**taco.open_dataset(path).collection.metadata["labels"]).columns == columns


def test_columns_keep_their_codes_in_numeric_order(tmp_path: Path) -> None:
    path = labelled(
        tmp_path,
        [Scene(category=2), Scene(category=0)],
        columns={"scene:category": {2: label("water"), 0: label("forest"), 1: label("urban")}},
    )
    stored_columns = document(path)["labels:columns"]
    assert stored_columns == {"scene:category": {"0": entry("forest"), "1": entry("urban"), "2": entry("water")}}
    assert list(stored_columns["scene:category"]) == ["0", "1", "2"]
    assert "labels:files" not in document(path)
    assert taco.validate(path).ok


def test_labels_need_files_columns_or_objects() -> None:
    with pytest.raises(ValidationError, match="labels needs files, columns or objects"):
        Labels()


def test_files_alone_store_no_columns(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    assert "labels:columns" not in document(path)


def test_columns_read_back_into_the_model(tmp_path: Path) -> None:
    path = labelled(tmp_path, [Scene(category=1)], columns={"scene:category": SCENES})
    loaded = taco.open_dataset(path).collection.metadata["labels"]
    assert Labels(**loaded).columns == {"scene:category": SCENES}


def test_multi_label_columns_name_every_code_in_the_lists(tmp_path: Path) -> None:
    path = labelled(tmp_path, [Tags(codes=[0, 2]), Tags(codes=[])], group="tags", columns={"tags:codes": SCENES})
    assert taco.validate(path).ok


@pytest.mark.parametrize(
    ("columns", "message"),
    [
        ({"scene:category": {}}, "must name at least one value"),
        ({"scene:category": {-1: label("nodata")}}, "non-negative integer codes"),
        ({"scene:category": {0: label("urban"), 1: label("urban")}}, "must not repeat a name"),
        ({"scene:category": {0: "urban"}}, "must be a Label"),
        ({"scene:category": {0: {"name": "urban", "description": ""}}}, "String should match pattern"),
    ],
)
def test_invalid_column_labels_fail_when_described(columns: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        Labels(columns=columns)


@pytest.mark.parametrize(
    ("group", "row", "columns", "message"),
    [
        (
            "scene",
            Scene(category=0),
            {"scene:missing": SCENES},
            "labels column 'scene:missing' is not a metadata field",
        ),
        (
            "kind",
            Kind(category="forest"),
            {"kind:category": SCENES},
            "must store integers or lists of integers, not string",
        ),
    ],
)
def test_labelled_columns_must_fit_the_contract(
    tmp_path: Path, group: str, row: BaseModel, columns: dict[str, Any], message: str
) -> None:
    with pytest.raises(CollectionError, match=re.escape(message)):
        labelled(tmp_path, [row], group=group, columns=columns)


def two_levels(tmp_path: Path, file_codes: list[int], **labels: Any) -> Path:
    """Write one sample whose own row and each file row store scene:category."""
    contract = taco.Contract(
        structure=["a.tif", "b.tif"], metadata=[taco.Level("samples", scene=Scene), taco.Level("sample", scene=Scene)]
    )
    value = taco.Collection(
        contract=contract,
        id="labels",
        description="Labels",
        licenses=["MIT"],
        providers=["me"],
        labels=Labels(**labels),
    )
    assets = [
        taco.Asset(b"x", path=name, metadata=taco.Metadata(scene=Scene(category=code)))
        for name, code in zip(["a.tif", "b.tif"], file_codes, strict=True)
    ]
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(taco.Sample(id="s0", assets=assets, metadata=taco.Metadata(scene=Scene(category=0))))
        writer.run()
    return path


def test_a_labelled_column_may_occur_at_several_levels(tmp_path: Path) -> None:
    path = two_levels(tmp_path, [1, 2], columns={"scene:category": SCENES})
    assert taco.validate(path).ok

    edited = document(path)
    edited["labels:columns"]["scene:category"] = {"0": entry("forest"), "1": entry("urban")}
    (path / "COLLECTION.json").write_text(json.dumps(edited))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert messages == ["sample: scene:category stores codes without a label [2]"]


def test_a_labelled_column_must_store_codes_at_every_level() -> None:
    contract = taco.Contract(
        structure=["image.tif"], metadata=[taco.Level("samples", scene=Scene), taco.Level("sample", scene=Kind)]
    )
    with pytest.raises(CollectionError, match=re.escape("not string at sample")):
        taco.Collection(
            contract=contract,
            id="labels",
            description="Labels",
            licenses=["MIT"],
            providers=["me"],
            labels=Labels(columns={"scene:category": SCENES}),
        )


@pytest.mark.parametrize("field", ["files", "columns"])
def test_labels_must_not_be_empty(field: str) -> None:
    other = {"columns": {"scene:category": SCENES}} if field == "files" else {"files": {"mask.tif": MASK}}
    with pytest.raises(ValidationError, match=f"labels {field} must not be empty"):
        Labels(**{field: {}}, **other)


def test_validate_reports_stored_codes_without_a_label(tmp_path: Path) -> None:
    path = labelled(
        tmp_path,
        [Scene(category=0), Scene(category=7), Scene(category=9)],
        columns={"scene:category": SCENES | {7: label("ice"), 9: label("snow")}},
    )
    edited = document(path)
    edited["labels:columns"]["scene:category"] = {"0": entry("forest")}
    (path / "COLLECTION.json").write_text(json.dumps(edited))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert "samples: scene:category stores codes without a label [7, 9]" in messages


def test_validate_reports_unnamed_codes_inside_lists(tmp_path: Path) -> None:
    path = labelled(tmp_path, [Tags(codes=[0, 5])], group="tags", columns={"tags:codes": SCENES | {5: label("ice")}})
    edited = document(path)
    edited["labels:columns"]["tags:codes"] = {"0": entry("forest")}
    (path / "COLLECTION.json").write_text(json.dumps(edited))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert "samples: tags:codes stores codes without a label [5]" in messages


def test_validate_reports_a_stored_label_column_with_the_wrong_type(tmp_path: Path) -> None:
    import pyarrow.parquet as pq

    path = labelled(tmp_path, [Tags(codes=[0, 2])], group="tags", columns={"tags:codes": SCENES})
    file = path / "METADATA" / "samples.parquet"
    table = pq.read_table(file)
    index = table.schema.get_field_index("tags:codes")
    field = table.schema.field(index)
    invalid = pa.array([[[0, 2]]], type=pa.list_(pa.list_(pa.uint8())))
    table = table.set_column(index, pa.field(field.name, invalid.type, nullable=field.nullable), invalid)
    pq.write_table(table, file)

    report = taco.validate(path)
    assert not report.ok
    assert any("tags:codes" in issue.message for issue in report.errors)


def test_validate_checks_labelled_columns_against_the_contract(tmp_path: Path) -> None:
    path = labelled(tmp_path, [Scene(category=0)], columns={"scene:category": SCENES})
    edited = document(path)
    edited["labels:columns"]["scene:gone"] = {"0": entry("forest")}
    edited["labels:columns"]["scene:category"] = {"0": entry("forest"), "1": entry("forest"), "2": entry("water")}
    (path / "COLLECTION.json").write_text(json.dumps(edited))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert "labels column 'scene:gone' is not a metadata field" in messages
    assert "labels of 'scene:category' must not repeat a name" in messages


def test_export_keeps_column_labels(tmp_path: Path) -> None:
    path = labelled(tmp_path, [Scene(category=0), Scene(category=2)], columns={"scene:category": SCENES})
    exported = tmp_path / "subset"
    taco.export(path, exported, sql='SELECT * FROM samples WHERE "scene:category" = 2')
    assert document(exported)["labels:columns"] == document(path)["labels:columns"]
    assert taco.validate(exported).ok


@pytest.mark.parametrize(
    ("code", "reported"), [("²", "does not match"), ("1\n", "must use non-negative integer codes")]
)
def test_validate_reports_codes_it_cannot_read(tmp_path: Path, code: str, reported: str) -> None:
    path = labelled(tmp_path, [Scene(category=0)], columns={"scene:category": SCENES})
    edited = document(path)
    edited["labels:columns"]["scene:category"] = {code: entry("forest")}
    edited["labels:files"] = {"image.tif": {code: entry("forest")}}
    (path / "COLLECTION.json").write_text(json.dumps(edited))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert any(reported in message for message in messages)


def test_a_legend_may_name_the_legend_of_a_column(tmp_path: Path) -> None:
    columns = {"scene:category": {1: label("evergreen_needleleaf_forest"), 13: label("urban_and_built_up")}}
    legends = {"scene:category": Legend("IGBP")}
    path = labelled(tmp_path, [Scene(category=13)], columns=columns, legends=legends)
    assert document(path)["labels:legends"] == {"scene:category": {"name": "IGBP"}}
    assert taco.validate(path).ok
    assert Labels(**taco.open_dataset(path).collection.metadata["labels"]).legends == legends


def test_an_old_labels_version_opens_but_is_not_bundled(tmp_path: Path) -> None:
    path = write(tmp_path, collection(files={"mask.tif": MASK}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["taco:extensions"] = ["https://asterisk.coop/taco/spec/extensions/labels/v1.2.0/schema.json"]
    file.write_text(json.dumps(document))
    # Only the current version is bundled; reading never checks the list.
    assert taco.open_dataset(path).collection.metadata["labels"]
    assert any("not bundled" in issue.message for issue in taco.validate(path).errors)
    with pytest.raises(CollectionError, match="not bundled"):
        taco.export(path, tmp_path / "subset", sql="SELECT * FROM samples")


def test_objects_name_files_whose_values_identify_objects(tmp_path: Path) -> None:
    files = {"parcels.tif": {0: Label("background")}}
    path = write(tmp_path, collection(["image.tif", "parcels.tif"], files=files, objects=["parcels.tif"]))
    assert document(path)["labels:objects"] == ["parcels.tif"]
    assert taco.validate(path).ok
    loaded = Labels(**taco.open_dataset(path).collection.metadata["labels"])
    assert loaded.objects == ["parcels.tif"]
    assert loaded.files == files


def test_objects_alone_are_enough(tmp_path: Path) -> None:
    path = write(tmp_path, collection(["image.tif", "parcels.tif"], objects=["parcels.tif"]))
    assert "labels:files" not in document(path)
    assert taco.validate(path).ok


@pytest.mark.parametrize(
    ("objects", "message"),
    [
        ([], "labels objects must not be empty"),
        (["parcels.tif", "parcels.tif"], "labels objects must not repeat a file"),
        ([""], "String should match pattern"),
    ],
)
def test_invalid_objects_fail_when_described(objects: list[str], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Labels(objects=objects)


def test_objects_must_be_in_the_structure() -> None:
    with pytest.raises(CollectionError, match=r"labels objects \['ids.tif'\] are not in taco:structure"):
        collection(["image.tif", "parcels.tif"], objects=["ids.tif"])


def test_validate_reports_objects_outside_the_structure(tmp_path: Path) -> None:
    path = write(tmp_path, collection(["image.tif", "parcels.tif"], objects=["parcels.tif"]))
    file = path / "COLLECTION.json"
    stored_document = json.loads(file.read_text())
    stored_document["labels:objects"] = ["ids.tif"]
    file.write_text(json.dumps(stored_document))
    assert any(
        "labels objects ['ids.tif'] are not in taco:structure" in issue.message for issue in taco.validate(path).errors
    )


def test_labels_1_3_0_rejects_objects(tmp_path: Path) -> None:
    path = write(tmp_path, collection(["image.tif", "parcels.tif"], objects=["parcels.tif"]))
    file = path / "COLLECTION.json"
    stored_document = json.loads(file.read_text())
    stored_document["taco:extensions"] = ["https://asterisk.coop/taco/spec/extensions/labels/v1.3.0/schema.json"]
    file.write_text(json.dumps(stored_document))
    assert not taco.validate(path).ok
    stored_document.pop("labels:objects")
    stored_document["labels:files"] = {"parcels.tif": {"0": {"name": "background"}}}
    file.write_text(json.dumps(stored_document))
    assert taco.validate(path).ok
