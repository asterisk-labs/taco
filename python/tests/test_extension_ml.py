from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

import taco
from taco.errors import CollectionError
from taco.extensions.collection.ml import ML

IDENTIFIER = "https://asterisk.coop/taco/spec/extensions/ml/v1.2.0/schema.json"
OLD = "https://asterisk.coop/taco/spec/extensions/ml/v1.1.0/schema.json"


class Scene(BaseModel):
    category: str


class QA(BaseModel):
    question: list[str]
    answer: list[str]
    task: list[str]
    count: int


def contract() -> taco.Contract:
    return taco.Contract(structure=["s2.tif", "mask.tif"], metadata=[taco.Level("samples", scene=Scene)])


def collection(listed: list[str] | None = None, **ml: Any) -> taco.Collection:
    """A collection whose core tasks are ``listed``."""
    return taco.Collection(
        contract=contract(), id="ml", description="ML", licenses=["MIT"], providers=["me"], tasks=listed, ml=ML(**ml)
    )


def write(tmp_path: Path, value: taco.Collection) -> Path:
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(
            taco.Sample(
                id="a",
                assets=[taco.Asset(b"x", path="s2.tif"), taco.Asset(b"y", path="mask.tif")],
                metadata=taco.Metadata(scene=Scene(category="forest")),
            )
        )
        writer.run()
    return path


def stored(path: Path) -> dict[str, Any]:
    document = json.loads((path / "COLLECTION.json").read_text())
    return {key: value for key, value in document.items() if key.startswith("ml:")}


@pytest.mark.parametrize(
    ("ml", "expected"),
    [
        ({"inputs": ["s2.tif"], "targets": ["mask.tif"]}, {"ml:inputs": ["s2.tif"], "ml:targets": ["mask.tif"]}),
        (
            {"inputs": ["s2.tif"], "targets": ["scene:category"]},
            {"ml:inputs": ["s2.tif"], "ml:targets": ["scene:category"]},
        ),
        ({"targets": ["mask.tif"]}, {"ml:targets": ["mask.tif"]}),
        ({"inputs": ["s2.tif"]}, {"ml:inputs": ["s2.tif"]}),
        ({"inputs": ["s2.tif", "scene:category"], "targets": []}, {"ml:inputs": ["s2.tif", "scene:category"]}),
    ],
)
def test_entries_are_files_or_fields(tmp_path: Path, ml: dict[str, Any], expected: dict[str, Any]) -> None:
    path = write(tmp_path, collection(**ml))
    assert stored(path) == expected
    assert taco.validate(path).ok


@pytest.mark.parametrize(
    ("ml", "message"),
    [
        ({}, "ml needs inputs or targets"),
        ({"inputs": [], "targets": []}, "ml needs inputs or targets"),
        ({"inputs": [" "]}, "must not be empty"),
        ({"inputs": ["s2.tif"], "targets": ["s2.tif"]}, "['s2.tif'] cannot be both an input and a target"),
        ({"targets": ["mask.tif", "mask.tif"]}, "must not repeat an entry"),
        ({"inputs": ["s2.tif", "s2.tif"], "targets": ["mask.tif"]}, "must not repeat an entry"),
        ({"targets": [" "]}, "must not be empty"),
        ({"targets": ["mask.tif"], "task": "segmentation"}, "Extra inputs"),
    ],
)
def test_invalid_ml_fails_when_described(ml: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        ML(**ml)


@pytest.mark.parametrize(
    ("ml", "message"),
    [
        ({"targets": ["label.tif"]}, "ml entry 'label.tif' is not in taco:structure"),
        ({"targets": ["scene:label"]}, "ml entry 'scene:label' is not a metadata field"),
        ({"inputs": ["s3.tif"], "targets": ["mask.tif"]}, "ml entry 's3.tif' is not in taco:structure"),
    ],
)
def test_entries_must_exist_in_the_contract(ml: dict[str, Any], message: str) -> None:
    with pytest.raises(CollectionError, match=re.escape(message)):
        collection(**ml)


def test_metadata_fields_must_identify_one_level() -> None:
    ambiguous = taco.Contract(
        structure=["s2.tif", "mask.tif"],
        metadata=[taco.Level("samples", scene=Scene), taco.Level("sample", scene=Scene)],
    )
    with pytest.raises(CollectionError, match="appears at more than one level"):
        taco.Collection(
            contract=ambiguous,
            id="ml",
            description="ML",
            licenses=["MIT"],
            providers=["me"],
            ml=ML(targets=["scene:category"]),
        )


def test_validate_checks_stored_entries(tmp_path: Path) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"]))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["ml:inputs"] = ["s2.tif", "gone.tif", "mask.tif"]
    document["ml:targets"] = ["mask.tif", "scene:label"]
    file.write_text(json.dumps(document))
    messages = [issue.message for issue in taco.validate(path).errors if issue.code == "extensions"]
    assert any("'gone.tif' is not in taco:structure" in message for message in messages)
    assert any("'scene:label' is not a metadata field" in message for message in messages)
    assert any("['mask.tif'] cannot be both an input and a target" in message for message in messages)


def test_an_unlabelled_dataset_declares_ml_1_2_0(tmp_path: Path) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"]))
    loaded = taco.open_dataset(path).collection
    assert loaded.extensions == (IDENTIFIER,)
    assert ML(**loaded.metadata["ml"]) == ML(inputs=["s2.tif"])


def test_a_name_may_hold_upper_case() -> None:
    # Chemical elements, as in a soil property regression.
    names = {"s2.tif": "s2", "mask.tif": "Zn"}
    assert ML(inputs=["s2.tif"], targets=["mask.tif"], names=names).names == names


def test_names_are_stored_in_entry_order(tmp_path: Path) -> None:
    names = {"scene:category": "scene", "s2.tif": "s2", "mask.tif": "water"}
    value = collection(inputs=["s2.tif"], targets=["mask.tif", "scene:category"], names=names)
    path = write(tmp_path, value)
    assert list(stored(path)["ml:names"].items()) == [
        ("s2.tif", "s2"),
        ("mask.tif", "water"),
        ("scene:category", "scene"),
    ]
    assert taco.validate(path).ok
    loaded = taco.open_dataset(path).collection
    assert ML(**loaded.metadata["ml"]).names == names


@pytest.mark.parametrize(
    ("names", "message"),
    [
        ({"s2.tif": "s2"}, "ml:names must name every entry; ['mask.tif'] have no name"),
        (
            {"s2.tif": "s2", "mask.tif": "water", "cloud.tif": "cloud"},
            "ml:names ['cloud.tif'] are not in ml:inputs or ml:targets",
        ),
        ({"s2.tif": "image", "mask.tif": "image"}, "ml:names ['image'] name more than one entry"),
        ({"s2.tif": "", "mask.tif": "water"}, "must be letters, digits and underscores"),
        ({"s2.tif": "2a", "mask.tif": "water"}, "must be letters, digits and underscores"),
        ({"s2.tif": "sentinel-2", "mask.tif": "water"}, "must be letters, digits and underscores"),
        ({"s2.tif": "s2 ", "mask.tif": "water"}, "must be letters, digits and underscores"),
    ],
)
def test_invalid_names_fail_when_described(names: dict[str, str], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        ML(inputs=["s2.tif"], targets=["mask.tif"], names=names)


@pytest.mark.parametrize(
    ("names", "message"),
    [
        ({"s2.tif": "s2"}, "['mask.tif'] have no name"),
        ({"s2.tif": "s2", "mask.tif": "water", "gone.tif": "gone"}, "['gone.tif'] are not in ml:inputs or ml:targets"),
        ({"s2.tif": "water", "mask.tif": "water"}, "['water'] name more than one entry"),
        ({"s2.tif": "_s2", "mask.tif": "water"}, "must be letters"),
        ({}, "should be non-empty"),
    ],
)
def test_validate_checks_stored_names(tmp_path: Path, names: dict[str, str], message: str) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"], names={"s2.tif": "s2", "mask.tif": "m"}))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["ml:names"] = names
    file.write_text(json.dumps(document))
    assert any(message in issue.message for issue in taco.validate(path).errors)


def test_a_new_collection_declares_ml_1_2_0(tmp_path: Path) -> None:
    # Listing 1.1.0 by hand would write names that 1.1.0 rejects.
    names = {"s2.tif": "s2", "mask.tif": "water"}
    value = taco.Collection(
        contract=contract(),
        id="ml",
        description="ML",
        licenses=["MIT"],
        providers=["me"],
        extensions=[OLD],
        ml=ML(inputs=["s2.tif"], targets=["mask.tif"], names=names),
    )
    assert value.extensions == (IDENTIFIER,)
    assert taco.validate(write(tmp_path, value)).ok


def test_ml_1_1_0_still_validates_without_names(tmp_path: Path) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"]))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["taco:extensions"] = [OLD]
    file.write_text(json.dumps(document))
    assert taco.validate(path).ok
    assert ML(**taco.open_dataset(path).collection.metadata["ml"]) == ML(inputs=["s2.tif"], targets=["mask.tif"])
    document["ml:names"] = {"s2.tif": "s2", "mask.tif": "water"}
    file.write_text(json.dumps(document))
    assert any("ml:names" in issue.message for issue in taco.validate(path).errors)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ml:inputs": None, "ml:targets": None}, "breaks https://asterisk.coop/taco/spec/extensions/ml/v1.2.0"),
        ({"ml:inputs": []}, "should be non-empty"),
        ({"ml:targets": []}, "should be non-empty"),
    ],
)
def test_validate_needs_a_non_empty_list(tmp_path: Path, change: dict[str, Any], message: str) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"]))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    for key, value in change.items():
        if value is None:
            document.pop(key)
        else:
            document[key] = value
    file.write_text(json.dumps(document))
    errors = taco.validate(path).errors
    assert errors
    assert any(message in issue.message for issue in errors)


@pytest.mark.parametrize("value", ["s2.tif", [1], {"a": "b"}])
def test_validate_handles_malformed_entries(tmp_path: Path, value: Any) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"]))
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["ml:inputs"] = value
    file.write_text(json.dumps(document))
    assert any(issue.code == "extensions" for issue in taco.validate(path).errors)


def test_export_keeps_ml(tmp_path: Path) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"], names={"s2.tif": "s2", "mask.tif": "m"}))
    exported = tmp_path / "subset"
    taco.export(path, exported, sql="SELECT * FROM samples")
    assert stored(exported) == stored(path)
    assert taco.validate(exported).ok


def test_replacing_the_contract_drops_ml(tmp_path: Path) -> None:
    path = write(tmp_path, collection(inputs=["s2.tif"], targets=["mask.tif"]))
    changed = taco.open_dataset(path).collection.replace(contract=taco.Contract(structure=["s2.tif"]))
    assert "ml" not in changed.metadata


def test_tasks_are_stored_in_target_order(tmp_path: Path) -> None:
    tasks = {"scene:category": "scene-classification", "mask.tif": "semantic-segmentation"}
    value = collection(
        ["semantic-segmentation", "scene-classification"],
        inputs=["s2.tif"],
        targets=["mask.tif", "scene:category"],
        tasks=tasks,
    )
    path = write(tmp_path, value)
    assert list(stored(path)["ml:tasks"]) == ["mask.tif", "scene:category"]
    assert taco.validate(path).ok
    assert ML(**taco.open_dataset(path).collection.metadata["ml"]).tasks == tasks


def test_questions_and_answers_take_their_task_from_one_field(tmp_path: Path) -> None:
    qa = taco.Contract(structure=["s2.tif"], metadata=[taco.Level("samples", qa=QA)])
    value = taco.Collection(
        contract=qa,
        id="ml",
        description="ML",
        licenses=["MIT"],
        providers=["me"],
        tasks=["visual-question-answering", "counting"],
        ml=ML(
            inputs=["s2.tif", "qa:question"],
            targets=["qa:answer"],
            tasks={"qa:answer": "qa:task", "qa:question": "qa:task"},
        ),
    )
    path = tmp_path / "dataset"
    with taco.open_writer(value, path) as writer:
        writer.add(
            taco.Sample(
                id="a",
                assets=[taco.Asset(b"x", path="s2.tif")],
                metadata=taco.Metadata(
                    qa=QA(
                        question=["Is there water?", "How many buildings?"],
                        answer=["yes", "12"],
                        task=["visual-question-answering", "counting"],
                        count=2,
                    )
                ),
            )
        )
        writer.run()
    # Stored in entry order: inputs first.
    assert list(stored(path)["ml:tasks"].items()) == [("qa:question", "qa:task"), ("qa:answer", "qa:task")]
    assert taco.validate(path).ok


@pytest.mark.parametrize(
    ("tasks", "message"),
    [
        ({"cloud.tif": "segmentation"}, "ml:tasks ['cloud.tif'] are not in ml:inputs or ml:targets"),
        ({"mask.tif": " "}, "ml tasks must not be empty"),
    ],
)
def test_invalid_tasks_fail_when_described(tasks: dict[str, str], message: str) -> None:
    with pytest.raises(ValidationError, match=re.escape(message)):
        ML(inputs=["s2.tif"], targets=["mask.tif"], tasks=tasks)


@pytest.mark.parametrize(
    ("listed", "tasks", "message"),
    [
        (None, {"mask.tif": "segmentation"}, "ml:tasks ['segmentation'] are not listed in tasks []"),
        (["classification"], {"mask.tif": "segmentation"}, "ml:tasks ['segmentation'] are not listed in tasks"),
        (["segmentation"], {"mask.tif": "scene:label"}, "ml:tasks field 'scene:label' of 'mask.tif' is not a metadata"),
    ],
)
def test_tasks_must_be_listed_or_be_fields(listed: list[str] | None, tasks: dict[str, str], message: str) -> None:
    with pytest.raises(CollectionError, match=re.escape(message)):
        collection(listed, inputs=["s2.tif"], targets=["mask.tif"], tasks=tasks)


def test_replace_cannot_drop_a_task_that_ml_tasks_names() -> None:
    value = collection(["segmentation"], inputs=["s2.tif"], targets=["mask.tif"], tasks={"mask.tif": "segmentation"})
    with pytest.raises(CollectionError, match=re.escape("ml:tasks ['segmentation'] are not listed in tasks")):
        value.replace(tasks=["classification"])
    assert value.replace(tasks=["segmentation", "classification"]).metadata["ml"]["tasks"] == {
        "mask.tif": "segmentation"
    }


def test_a_task_field_holds_strings() -> None:
    qa = taco.Contract(structure=["s2.tif"], metadata=[taco.Level("samples", qa=QA)])
    with pytest.raises(
        CollectionError, match=re.escape("'qa:count' of 'qa:answer' must hold a string or a list of strings")
    ):
        taco.Collection(
            contract=qa,
            id="ml",
            description="ML",
            licenses=["MIT"],
            providers=["me"],
            ml=ML(inputs=["s2.tif"], targets=["qa:answer"], tasks={"qa:answer": "qa:count"}),
        )


def test_a_task_field_must_identify_one_level() -> None:
    ambiguous = taco.Contract(
        structure=["s2.tif", "mask.tif"],
        metadata=[taco.Level("samples", scene=Scene), taco.Level("sample", scene=Scene)],
    )
    with pytest.raises(
        CollectionError, match=re.escape("'scene:category' of 'mask.tif' appears at more than one level")
    ):
        taco.Collection(
            contract=ambiguous,
            id="ml",
            description="ML",
            licenses=["MIT"],
            providers=["me"],
            ml=ML(inputs=["s2.tif"], targets=["mask.tif"], tasks={"mask.tif": "scene:category"}),
        )


@pytest.mark.parametrize(
    ("tasks", "message"),
    [
        ({"mask.tif": "classification"}, "ml:tasks ['classification'] are not listed in tasks"),
        ({"gone.tif": "segmentation"}, "ml:tasks ['gone.tif'] are not in ml:inputs or ml:targets"),
        ({"mask.tif": "scene:label"}, "ml:tasks field 'scene:label' of 'mask.tif' is not a metadata field"),
        ({}, "should be non-empty"),
    ],
)
def test_validate_checks_stored_tasks(tmp_path: Path, tasks: dict[str, str], message: str) -> None:
    value = collection(["segmentation"], inputs=["s2.tif"], targets=["mask.tif"], tasks={"mask.tif": "segmentation"})
    path = write(tmp_path, value)
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["ml:tasks"] = tasks
    file.write_text(json.dumps(document))
    assert any(message in issue.message for issue in taco.validate(path).errors)


def test_ml_1_1_0_rejects_tasks(tmp_path: Path) -> None:
    value = collection(["segmentation"], inputs=["s2.tif"], targets=["mask.tif"], tasks={"mask.tif": "segmentation"})
    path = write(tmp_path, value)
    file = path / "COLLECTION.json"
    document = json.loads(file.read_text())
    document["taco:extensions"] = [OLD]
    file.write_text(json.dumps(document))
    assert any("ml:tasks" in issue.message for issue in taco.validate(path).errors)
