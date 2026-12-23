# ML Extension

- **Title:** ML
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/ml/v1.2.0/schema.json`
- **Namespace:** `ml`
- **Scope:** Collection
- **Maturity:** Pilot
- **Owner:** Asterisk Labs

[JSON Schema](ml/v1.2.0/schema.json) · [Example](ml/examples/COLLECTION.json) · [Version 1.1.0](ml/v1.1.0/schema.json)

This extension says what a model reads and what it predicts. The core `tasks` field names the task, and the [Labels](labels.md) and [Instrument](instrument.md) extensions describe the classes and bands of the files. Version 1.2.0 adds `ml:names`, a short name for each entry. Version 1.1.0 makes `ml:targets` optional, so an unlabelled dataset, such as a pretraining set or a test companion without labels, can still name its inputs. Version 1.0.0 required at least one target.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `ml:inputs` | list | Structure declarations or metadata fields a model reads |
| `ml:targets` | list | Structure declarations or metadata fields a model predicts |
| `ml:names` | object | Optional short name of each entry, keyed by the entry |

```json
"ml:inputs": ["s1.tif", "dem.tif"],
"ml:targets": ["label.tif"],
"ml:names": {"s1.tif": "sar", "dem.tif": "dem", "label.tif": "flood"}
```

A dataset MUST store `ml:inputs`, `ml:targets`, or both, and a list it stores MUST NOT be empty.

An entry with a `:` is a metadata field, such as `scene:category` for scene classification; any other entry is a declaration in `taco:structure`. A metadata field MUST occur at only one level. Every entry MUST exist in the contract, MUST NOT repeat within its list, and MUST NOT be both an input and a target.

`ml:names` says what each entry holds where its path or field does not, such as `flood` for `label.tif`. Readers MAY use the names as the keys of a sample. If present, it MUST name every entry of `ml:inputs` and `ml:targets` and nothing else. A name MUST start with a letter and contain only letters, digits and underscores, and two entries MUST NOT share a name.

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
```

The writer leaves out a list with no entries, and writes `ml:names` in entry order.
