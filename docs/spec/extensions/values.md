# Values Extension

- **Title:** Values
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/values/v1.2.0/schema.json`
- **Namespace:** `values`
- **Scope:** Collection
- **Maturity:** Proposal
- **Owner:** Asterisk Labs

[JSON Schema](values/v1.2.0/schema.json) · [Example](values/examples/COLLECTION.json) · [Version 1.1.0](values/v1.1.0/schema.json) · [Version 1.0.0](values/v1.0.0/schema.json)

Values records each band's scale, offset, unit, nodata and optional quantity, and
the same keys for numeric metadata fields. Apply `physical = stored * scale + offset`
after checking for nodata.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `values:files` | object | For each structure declaration, its bands in file order |
| `values:columns` | object | For each numeric metadata field, how to read its values |

```json
"values:files": {
  "landsat.tif": [
    {"band": "SR_B1", "scale": 0.0000275, "offset": -0.2, "nodata": 0, "quantity": "surface-reflectance"},
    {"band": "SR_B2", "scale": 0.0000275, "offset": -0.2, "nodata": 0, "quantity": "surface-reflectance"},
    {"band": "ST_B10", "scale": 0.00341802, "offset": 149.0, "unit": "K", "nodata": 0, "quantity": "surface-temperature"}
  ],
  "s1.tif": [
    {"band": "VV", "unit": "dB", "nodata": "nan", "quantity": "sigma0"},
    {"band": "VH", "unit": "dB", "nodata": "nan", "quantity": "sigma0"}
  ],
  "dem.tif": [{"band": "elevation", "unit": "m", "nodata": -32768}],
  "preview.jpg": [
    {"band": "red", "quantity": "rendered"},
    {"band": "green", "quantity": "rendered"},
    {"band": "blue", "quantity": "rendered"}
  ]
}
```

| Key | Type | Description |
| --- | --- | --- |
| `band` | string | Name of the band |
| `scale` | number | Multiplier from stored to physical values; 1 when left out |
| `offset` | number | Added after scaling; 0 when left out |
| `unit` | string | Unit of the physical values, such as `m`, `K` or `dB`; omit for unitless bands |
| `nodata` | number or string | Stored value that marks missing data; a decimal string for an integer beyond 2^53 − 1; or `"nan"`, `"inf"` or `"-inf"` |
| `quantity` | string | Optional physical quantity: `digital-number`, `rendered`, `radiance`, `toa-reflectance`, `surface-reflectance`, `sigma0`, `gamma0`, `beta0`, `brightness-temperature`, `surface-temperature` or `other` |

Each key in `values:files` MUST be in `taco:structure`. The list MUST have one
entry per band of the file, in file order. Each entry MUST have a `band` and
MUST NOT have keys beyond those listed above.
Check for `nodata` before applying `scale` and `offset`. A numeric `nodata`
matches by equality. `"nan"` matches NaN; `"inf"` and `"-inf"` match positive
and negative infinity, respectively.

An integer `nodata` whose absolute value exceeds 2^53 − 1, such as the uint64
maximum, MUST be a decimal string like `"18446744073709551615"`, because
JavaScript, R and Julia read JSON numbers as doubles and would round it. Any
other integer MUST be a number.

`quantity` names what the physical values measure. It distinguishes quantities
that share a unit. Top-of-atmosphere and surface reflectance are both unitless,
and sigma0, gamma0 and beta0 may all be in dB. `digital-number` means the
stored values are sensor counts without a published conversion. `rendered`
means the stored values are a picture made for viewing, such as an 8-bit RGB
composite after a contrast stretch or a colour balance, or a SAR image
requantised to 8 bits. They come from a measured quantity through a transform
that is not published, often non-linear or different in every image, so no
`scale` and `offset` recover the quantity. A picture of a sensor's bands keeps
its `instrument:files` entry, which names the bands it shows. A band with either
quantity SHOULD NOT set `scale` or `offset`. Derived variables need no
`quantity` when their band name and unit identify them. `other` marks a
measured quantity outside the list.

If `values:files` and `instrument:files` both list a file, their band names and
order MUST match.

If `labels:files` lists a file, `values:files` MUST NOT set `nodata` or `quantity` for it.
Mark codes without ground truth in [Labels](labels.md).

A dataset MUST store `values:files`, `values:columns`, or both, and neither may be empty.

```json
"values:columns": {
  "scene:biomass": {"unit": "Mg ha-1", "nodata": -9999},
  "scene:cropland": {"unit": "%"}
}
```

Each key of `values:columns` MUST be a field in `taco:metadata`, at one or more
levels, that stores numbers or lists of numbers. Its entry takes the keys of a
band except `band`, at least one of them, with the same meaning. They apply to
every value of the field, and to each element of a list. If `labels:columns`
lists a field, `values:columns` MUST NOT set `nodata` or `quantity` for it.

The writer and `taco.validate()` check agreement with Instrument and Labels, and
that each column is a numeric metadata field.

## Level fields

None.

## Writer

```python
from taco.extensions.collection.values import Band, Column, Values

taco.Collection(
    ...,
    values=Values(
        files={
            "landsat.tif": [
                Band("SR_B1", scale=0.0000275, offset=-0.2, nodata=0, quantity="surface-reflectance"),
                Band("ST_B10", scale=0.00341802, offset=149.0, unit="K", nodata=0, quantity="surface-temperature"),
            ],
            "s1.tif": [Band("VV", unit="dB", nodata=float("nan"), quantity="sigma0")],
            "dem.tif": [Band("elevation", unit="m", nodata=-32768)],
            "preview.jpg": [Band(name, quantity="rendered") for name in ("red", "green", "blue")],
        },
        columns={"scene:biomass": Column(unit="Mg ha-1", nodata=-9999), "scene:cropland": Column(unit="%")},
    ),
)
```

A band or a column may also be a dictionary with the same keys. `nodata=float("nan")` is stored as `"nan"`, and `nodata=2**64 - 1` as `"18446744073709551615"`.
