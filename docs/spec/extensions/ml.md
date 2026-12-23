# ML Extension

- **Title:** ML
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/ml/v1.2.0/schema.json`
- **Namespace:** `ml`
- **Scope:** Collection
- **Maturity:** Pilot
- **Owner:** Asterisk Labs

[JSON Schema](ml/v1.2.0/schema.json) · [Example](ml/examples/COLLECTION.json) · [Version 1.1.0](ml/v1.1.0/schema.json)

This extension says what a model reads and what it predicts. The core `tasks` field names the task, and the [Labels](labels.md) and [Instrument](instrument.md) extensions describe the classes and bands of the files. Version 1.2.0 adds `ml:names`, a short name for each entry, and `ml:tasks`, the task each entry serves. Version 1.1.0 makes `ml:targets` optional, so an unlabelled dataset, such as a pretraining set or a test companion without labels, can still name its inputs. Version 1.0.0 required at least one target.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `ml:inputs` | list | Structure declarations or metadata fields a model reads |
| `ml:targets` | list | Structure declarations or metadata fields a model predicts |
| `ml:names` | object | Optional short name of each entry, keyed by the entry |
| `ml:tasks` | object | Optional task of an entry, keyed by the entry: a task listed in `tasks`, or a metadata field holding each sample's task |

```json
"ml:inputs": ["s1.tif", "dem.tif"],
"ml:targets": ["label.tif"],
"ml:names": {"s1.tif": "sar", "dem.tif": "dem", "label.tif": "flood"}
```

A dataset MUST store `ml:inputs`, `ml:targets`, or both, and a list it stores MUST NOT be empty.

An entry with a `:` is a metadata field, such as `scene:category` for scene classification; any other entry is a declaration in `taco:structure`. A metadata field MUST occur at only one level. Every entry MUST exist in the contract, MUST NOT repeat within its list, and MUST NOT be both an input and a target.

`ml:names` says what each entry holds where its path or field does not, such as `flood` for `label.tif`. Readers MAY use the names as the keys of a sample. If present, it MUST name every entry of `ml:inputs` and `ml:targets` and nothing else. A name MUST start with a letter and contain only letters, digits and underscores, and two entries MUST NOT share a name.

`ml:tasks` says which task an entry serves when `tasks` lists several. Each key MUST be an entry of `ml:inputs` or `ml:targets`, and an entry it leaves out serves the tasks of the collection as a whole. A value without a `:` is a task and MUST be listed in `tasks`:

```json
"tasks": ["change-detection", "semantic-segmentation"],
"ml:inputs": ["before.tif", "after.tif"],
"ml:targets": ["change.tif", "landcover.tif"],
"ml:tasks": {"change.tif": "change-detection", "landcover.tif": "semantic-segmentation"}
```

A value with a `:` is a metadata field that holds the task of each sample, for an entry whose task changes from sample to sample. The field MUST occur at only one level and MUST hold a string, or a list of strings with one task per item of the entry, in the same order. Its values SHOULD be listed in `tasks`. Questions and their answers, stored as aligned lists, name the same field:

```json
"tasks": ["visual-question-answering", "counting"],
"ml:inputs": ["image.tif", "qa:question"],
"ml:targets": ["qa:answer"],
"ml:tasks": {"qa:question": "qa:task", "qa:answer": "qa:task"}
```

## Level fields

None.

## Writer

```python
from taco.extensions.collection.ml import ML

taco.Collection(..., tasks=["segmentation"], ml=ML(inputs=["s2.tif"], targets=["mask.tif"]))
taco.Collection(..., ml=ML(inputs=["s2.tif"]))  # unlabelled, nothing to predict
taco.Collection(
    ...,
    ml=ML(
        inputs=["s1.tif", "dem.tif"],
        targets=["label.tif"],
        names={"s1.tif": "sar", "dem.tif": "dem", "label.tif": "flood"},
    ),
)
taco.Collection(
    ...,
    tasks=["change-detection", "semantic-segmentation"],
    ml=ML(
        inputs=["before.tif", "after.tif"],
        targets=["change.tif", "landcover.tif"],
        tasks={"change.tif": "change-detection", "landcover.tif": "semantic-segmentation"},
    ),
)
```

The writer leaves out a list with no entries, and writes `ml:names` and `ml:tasks` in entry order. It rejects a task that `tasks` does not list.
