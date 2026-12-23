# Annotation Extension

- **Title:** Annotation
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/annotation/v1.2.0/schema.json`
- **Namespace:** `annotation`
- **Scope:** Collection
- **Maturity:** Proposal
- **Owner:** Asterisk Labs

[JSON Schema](annotation/v1.2.0/schema.json) · [Example](annotation/examples/COLLECTION.json) · [Version 1.1.0](annotation/v1.1.0/schema.json) · [Version 1.0.0](annotation/v1.0.0/schema.json)

Annotation describes boxes, rotated boxes, points and polygons in metadata
columns: their number layout, pixel or normalized coordinates, reference file,
and the texts they ground. Version 1.1.0 has no `texts` or `text_index`.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `annotation:columns` | object | For each geometry field, what it holds |

```json
"annotation:columns": {
  "objects:boxes": {
    "format": "xyxy",
    "coordinates": "pixel",
    "file": "image.png",
    "classes": "objects:category"
  },
  "objects:oriented": {
    "format": "cxcywha",
    "angle": {"unit": "degrees", "direction": "clockwise", "range": [-90, 90], "convention": "le90"},
    "coordinates": "pixel",
    "file": "image.png",
    "classes": "objects:category"
  }
}
```

| Key | Description |
| --- | --- |
| `format` | What the geometry is and the order of its numbers, from the table below |
| `coordinates` | `pixel`, in pixels of `file`, or `normalized`, divided by its width and height so the image spans 0 to 1 |
| `file` | The fixed file or variable sequence in `taco:structure` that supplies the pixel grid |
| `angle` | How the angle of `cxcywha` is written; required with `cxcywha` and only with it |
| `classes` | Optional field holding the class code of each geometry |
| `texts` | Optional field holding the texts the geometries ground, such as referring expressions or sentences |
| `text_index` | Optional field holding, for each geometry, the position in `texts` of the text it grounds; requires `texts` |

| `format` | Geometry | Numbers |
| --- | --- | --- |
| `xyxy` | Box | left, top, right, bottom |
| `xywh` | Box | left, top, width, height |
| `cxcywh` | Box | centre x, centre y, width, height |
| `cxcywha` | Rotated box | centre x, centre y, width, height, angle |
| `xyxyxyxy` | Rotated box | x, y of the four corners, clockwise |
| `xy` | Point | x, y |
| `polygon` | Polygon | x, y of each vertex, clockwise, at least three, without repeating the first |

Every key of `annotation:columns` MUST name a field in `taco:metadata`. `file`
MUST be a declaration in `taco:structure`.

When `file` is a variable sequence, the column MUST be at the level containing
its files. That level is `sample`, or `sample/<folder>` for a sequence in a
folder. Each file has a row there, and its geometries use that file's pixel
grid. A file without geometries holds an empty list, or null if the field is
nullable. Other rows at that level MUST hold an empty list or null.
`taco.validate()` checks those rows. Annotation 1.0.0 accepts only fixed files.

```json
"taco:structure": ["frame*[1,8].png"],
"taco:metadata": {
  "samples": {},
  "sample": {
    "tracks:boxes": {"type": "list<fixed_size_list<float, 4>>", "nullable": true, "description": "Boxes in this frame"}
  }
},
"annotation:columns": {
  "tracks:boxes": {"format": "xyxy", "coordinates": "pixel", "file": "frame*[1,8].png"}
}
```

Pixel coordinates start at the top-left corner of the top-left pixel of `file`.
x increases to the right and y downwards. Coordinates fall on pixel edges: a
box over ten pixels has left 0, right 10 and width 10. Clockwise is as seen on
screen.

Producers MUST convert inclusive or one-based corners, such as Pascal VOC's,
before writing; TACO does not convert them. `polygon` describes one ring
without holes. This version does not describe holes or multipart shapes.

`angle` records the dataset's convention for rotated boxes. It measures the
box's width side from the x axis.

| Key | Description |
| --- | --- |
| `unit` | `degrees` or `radians` |
| `direction` | `clockwise` (from x towards y, as seen on screen) or `counterclockwise` |
| `range` | Optional `[low, high)` the angles fall in, low below high, such as `[-90, 90)` for `le90`, `[-45, 135)` for `le135` or `[0, 90)` for OpenCV's `minAreaRect` |
| `convention` | Optional name of the convention, such as `le90`, `le135` or `oc` |

A column MUST store a numeric list for one geometry per row, or a list of
numeric lists for several. A fixed-size list MUST have the length required by
its format; polygons need an even length of at least 6. When given, `classes`
MUST be a field at the same levels, with one integer per geometry or a list of
integers matched by position. Its codes SHOULD be named in `labels:columns`.
`taco.validate()` checks field types, not the stored numbers.

`texts` links each geometry to the text it grounds, as in visual grounding and
referring expression datasets, where an image comes with several expressions
and each points at its own objects. Without `text_index`, geometry *i* grounds
text *i*: `texts` MUST be a field at the same levels with one string per
geometry, or a list of strings matched by position. With `text_index`, `texts`
MUST store a list of strings on each row, and `text_index` MUST be a field at
the same levels with one integer per geometry, or a list of integers matched by
position. Each integer is a zero-based position in that row's `texts`, so
several geometries may ground one text and a text may ground none.
`taco.validate()` checks that each row has one text, or one position within
its texts, per geometry.

```json
"objects:boxes": {
  "format": "xyxy",
  "coordinates": "pixel",
  "file": "image.png",
  "texts": "objects:expressions",
  "text_index": "objects:expression"
}
```

A row with the expressions `["two red cars on the left", "the shed"]` and three
boxes stores `[0, 0, 1]` in `objects:expression`: the first two boxes are the
red cars and the third is the shed.

## Level fields

None.

## Writer

```python
from taco.extensions.collection.annotation import Annotation

taco.Collection(
    ...,
    annotation=Annotation(
        columns={
            "objects:boxes": {
                "format": "xyxy",
                "coordinates": "pixel",
                "file": "image.png",
                "classes": "objects:category",
            }
        }
    ),
)
```

The writer checks the columns, their types, `file`, `texts` and `text_index` against the contract.
