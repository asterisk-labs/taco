# Annotation Extension

- **Title:** Annotation
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/annotation/v1.1.0/schema.json`
- **Namespace:** `annotation`
- **Scope:** Collection
- **Maturity:** Proposal
- **Owner:** Asterisk Labs

[JSON Schema](annotation/v1.1.0/schema.json) · [Example](annotation/examples/COLLECTION.json)

Annotation describes boxes, rotated boxes, points and polygons in metadata
columns: their number layout, pixel or normalized coordinates, and reference file.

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
| `file` | The declaration in `taco:structure` whose pixel grid the coordinates refer to: a fixed file, or a variable sequence |
| `angle` | How the angle of `cxcywha` is written; required with `cxcywha` and only with it |
| `classes` | Optional field holding the class code of each geometry |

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

When `file` is a variable sequence, such as `frame*[1,8].png`, the column MUST
be declared only at the level that lists the files of the sequence: `sample`, or
`sample/<folder>` for a sequence inside a folder. Each file of the sequence has
its own row there, and its geometries refer to that file's own pixel grid, so
the files need not share one. A file without geometries holds an empty list, or
null when the field is nullable. Rows of other entries at that level hold no
geometries of the column.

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

The writer checks the columns, their types and `file` against the contract.
