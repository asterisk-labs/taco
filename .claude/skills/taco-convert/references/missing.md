# When TACO or a catalogue lacks something

A missing piece does not stop a conversion, except in the cases below that say
stop. Convert with what TACO accepts today, and open an issue or a pull
request in the project that owns the missing piece. Never edit an installed library
to get a build through, and never write your own keys into the namespace of a
built-in extension: `taco.validate` rejects them.

## An instrument that the catalogue lacks

TACO bundles the Awesome Earth Observation Instruments catalogue. If the sensor is
absent, or listed without its bands, describe it in the dataset:

```python
Instrument(
    files={"image.rumi": {"instruments": ["PS2_PLANETSCOPE"], "bands": ["Red", "Green", "Blue"]}},
    instruments={"PS2_PLANETSCOPE": {
        "name": "PlanetScope Dove Classic (PS2)",
        "type": "multispectral",
        "bands": {
            "Blue": {"center_wavelength": 485, "bandwidth": 60},
            "Green": {"center_wavelength": 545, "bandwidth": 90},
            "Red": {"center_wavelength": 630, "bandwidth": 80},
        },
    }},
)
```

A record needs a `name`, a `type` and its `bands`. A spectral band needs
`center_wavelength` and `bandwidth` in nm, and a radar band needs `center_frequency`
in GHz and a `polarization`. Take the numbers from the operator's documentation and
cite it in the description.

Then open a pull request at
`awesome-spectral-indices/awesome-earth-observation-instruments` with the same
record and its source. When TACO ships a catalogue that includes it, remove the
record from the dataset's declaration at the next rebuild, and the writer fills it
from the catalogue.

If the release names the camera or the imagery source but nobody publishes its band
response (a consumer drone camera, imagery exported from Google Earth), describe it
the same way and give each band only its `common_name`. Do not copy wavelengths from
another sensor:

```python
Instrument(
    files={"image.jpg": {"instruments": ["MAVIC_PRO_CAMERA"], "bands": ["red", "green", "blue"]}},
    instruments={"MAVIC_PRO_CAMERA": {
        "name": "DJI Mavic Pro camera",
        "type": "rgb",
        "bands": {name: {"common_name": name} for name in ("red", "green", "blue")},
    }},
)
```

A file that holds a band from no sensor beside sensor bands (the alpha channel of
an RGBA picture, a usable-data mask) lists its bands one by one and gives that band
an empty `instruments` list. Keep the file as the release ships it.

A file whose bands come from no sensor (an elevation model, a model output) gets
no entry in `instrument`. Its bands are still named and described, in the
`values` extension:

```python
Values(files={"dem.rumi": [Band("elevation", unit="m", nodata=-32768)]})
```

## A fact that no field holds

First decide what the fact is for.

- A fact that only the check needs, to rebuild the release, goes in the `release`
  namespace (see SKILL.md).
- A fact about the data that a user would filter or read (a quality flag, a sensor
  mode, a processing level) goes in a namespace named after what it describes,
  declared as a Pydantic model at the right level, with a description on each field.

If other datasets would need the same field, open an issue at `asterisk-labs/taco`
that names the field, its type, its level and two datasets that need it. Propose a
pull request when the maintainers agree on the design. The dataset keeps its own
namespace until a TACO release includes the field.

## A quantity, an annotation or a class scheme that an extension cannot express

- **`values`.** If the physical quantity is outside the list, use `quantity="other"`
  and state the quantity in the collection description.
- **`annotation`.** If the geometry is not a box, a rotated box, a point or a
  polygon in pixel coordinates (key-point skeletons, geometries in map units), keep
  the annotation file as original bytes.
- **`labels`.** Codes are non-negative integers. If the release uses negative codes
  or text labels in a raster, stop and ask; do not renumber silently.

Open an issue at `asterisk-labs/taco` in each case, with a small example file.

## Something Rumi cannot store

- **A projection with a height axis, or a local grid without a datum.** Rumi stores
  a geographic or projected grid in two dimensions, by its EPSG code or by its full
  definition. For anything else, stop: dropping the height axis or inventing a
  datum would misplace the data. Open an issue at `asterisk-labs/rumi` with the WKT
  text.
- **An array with a data type or a number of axes that Rumi refuses.** Store the
  original file as bytes and open an issue at `asterisk-labs/rumi` with the shape and
  the data type.

## A defect in TACO or Rumi

Open an issue at `asterisk-labs/taco` or `asterisk-labs/rumi` with the smallest
script that shows it, the versions of `taco-eo` and
`rumi-eo`, and the full error text. If a build depends on a fix, wait for the release
that contains it. Containers built on a patched library cannot be reproduced by
anyone else.

## A defect in the release

Releases contain errors: an annotation without its image, a file that does not open,
a class code outside the published list. Do not repair the data. Store what can be
stored, report each case in the description, and keep records that belong to no
sample in the collection, so that the check can still rebuild the index files.
