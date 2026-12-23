# Labels Extension

- **Title:** Labels
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/labels/v1.4.0/schema.json`
- **Namespace:** `labels`
- **Scope:** Collection
- **Maturity:** Pilot
- **Owner:** Asterisk Labs

[JSON Schema](labels/v1.4.0/schema.json) · [Example](labels/examples/COLLECTION.json) · [Version 1.3.0](labels/v1.3.0/schema.json)

This extension names integer codes in files and metadata columns, marks codes
without ground truth with `nodata`, identifies their source legend in
`labels:legends`, and lists in `labels:objects` the files whose values identify
objects. Version 1.3.0 has no `labels:objects`.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `labels:files` | object | For each structure declaration, its values and their classes |
| `labels:columns` | object | For each metadata field, its values and their classes |
| `labels:legends` | object | Source legend for a labelled file or column |
| `labels:objects` | list | Structure declarations whose values identify objects |

```json
"labels:files": {
  "mask.tif": {
    "0": {"name": "clear", "description": "No clouds or shadows"},
    "1": {"name": "thick_cloud", "description": "Opaque clouds that hide the surface"},
    "255": {"name": "unlabeled", "nodata": true}
  },
  "landcover.tif": {
    "10": {"name": "tree_cover"},
    "20": {"name": "shrubland"},
    "100": {"name": "moss_and_lichen"}
  }
},
"labels:columns": {
  "scene:category": {
    "0": {"name": "forest", "description": "More than 60% tree cover"},
    "1": {"name": "urban", "description": "Dense urban fabric, more than 80% sealed"}
  }
},
"labels:legends": {
  "landcover.tif": {"name": "ESA WorldCover", "version": "v200", "url": "https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/docs/WorldCover_PUM_V2.0.pdf"}
}
```

A dataset MUST store at least one of `labels:files`, `labels:columns` and `labels:objects`, and none may be empty.

Codes are non-negative integers written as JSON keys and need not be contiguous. Each code maps to a class with a non-empty `name` and, optionally, a non-empty `description` and a boolean `nodata`; no other keys are allowed. A class SHOULD have a description when the source defines the class, and a writer SHOULD NOT invent one when it does not. Names MUST NOT repeat within a file or column.

A code without ground truth, such as unlabelled pixels, areas outside the survey
or padding, still needs a class. That class SHOULD set `nodata` to `true` so
readers can exclude it from losses and metrics without guessing from its name,
as PyTorch's `ignore_index` does. An omitted `nodata` means `false`; several
codes MAY set it. This marks codes in the labelled file or column. Use
[Values](values.md) for nodata in other files, such as input imagery.

Every key of `labels:files` MUST be a declaration in `taco:structure`. The file contents are not checked.

Every key of `labels:columns` MUST be a field in `taco:metadata`. It may occur at more than one level; its codes have the same meaning at each. Each column MUST store integers or lists of integers, such as `list<uint8>`. Every non-null code MUST have a class. `taco.validate()` checks the stored rows.

Each key in `labels:legends` MUST also occur in `labels:files` or
`labels:columns`. A legend has a non-empty `name`, an optional non-empty
`version`, and an optional HTTP or HTTPS `url` to its code definitions. No
other fields are allowed.

Codes MUST retain the legend's original values, though a dataset MAY use only
some of them. `nodata` codes MAY fall outside the legend. TACO does not compare
stored codes with the external definition. Use the publisher's name and version,
such as ESA WorldCover v200, to identify the same legend across datasets.

`labels:objects` lists files in which each value identifies one object, such as
a field parcel, a glacier or a building, and carries no class:

```json
"labels:files": {
  "parcels.tif": {"0": {"name": "background", "description": "Outside every parcel"}}
},
"labels:objects": ["parcels.tif"]
```

Pixels with the same value belong to the same object. The value itself has no
other meaning, so readers SHOULD NOT treat it as a measurement or a class index.
A code that `labels:files` names for the same file, such as a background or a
`nodata` code, keeps its class and is not an object. Every entry MUST be a
declaration in `taco:structure` and MUST NOT repeat. The file contents are not
checked.

## Level fields

None.

## Writer

```python
from taco.extensions.collection.labels import Label, Labels, Legend

taco.Collection(
    ...,
    labels=Labels(
        files={
            "mask.tif": {
                0: Label("clear", "No clouds or shadows"),
                1: Label("thick_cloud", "Opaque clouds that hide the surface"),
                255: Label("unlabeled", nodata=True),
            },
            "landcover.tif": {
                10: Label("tree_cover"),
                20: Label("shrubland"),
                100: Label("moss_and_lichen"),
            },
        },
        columns={
            "scene:category": {
                0: Label("forest", "More than 60% tree cover"),
                1: Label("urban", "Dense urban fabric, more than 80% sealed"),
            }
        },
        legends={"landcover.tif": Legend("ESA WorldCover", "v200")},
    ),
)

taco.Collection(
    ...,
    labels=Labels(files={"parcels.tif": {0: Label("background")}}, objects=["parcels.tif"]),
)
```

The writer requires a `Label` for each code; its description may be left out, and it stores `nodata` only when it is true.
