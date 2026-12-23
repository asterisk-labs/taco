# Instrument Extension

- **Title:** Instrument
- **Identifier:** `https://asterisk.coop/taco/spec/extensions/instrument/v1.2.0/schema.json`
- **Namespace:** `instrument`
- **Scope:** Collection
- **Maturity:** Pilot
- **Owner:** Asterisk Labs

[JSON Schema](instrument/v1.2.0/schema.json) · [Example](instrument/examples/COLLECTION.json) · [Version 1.1.0](instrument/v1.1.0/schema.json)

This extension records which instruments can produce each declared file and lists
its bands in file order. TACO bundles the
[Awesome Earth Observation Instruments](https://github.com/awesome-spectral-indices/awesome-earth-observation-instruments)
(AEOI) catalogue under its MIT license. The writer uses it to fill in metadata
for known instruments.

## Collection fields

| Field | Type | Description |
| --- | --- | --- |
| `instrument:files` | object | Compatible instrument IDs and bands in file order, for each declared file |
| `instrument:instruments` | object | Metadata for the instruments and bands used by those files |
| `instrument:catalogue` | object | Name, version, source commit and URL of the bundled AEOI catalogue |

```json
{
  "instrument:files": {
    "s2.tif": {
      "instruments": ["MSI_S2A"],
      "bands": ["B4"]
    }
  },
  "instrument:instruments": {
    "MSI_S2A": {
      "name": "MultiSpectral Instrument",
      "acronym": "MSI",
      "type": "multispectral",
      "platform": ["Sentinel-2A"],
      "operator": ["ESA", "Copernicus"],
      "bands": {
        "B4": {
          "center_wavelength": 664.6,
          "bandwidth": 30,
          "band_description": "Red",
          "common_name": "red",
          "gsd": 10,
          "snr": 142
        }
      }
    }
  },
  "instrument:catalogue": {
    "name": "Awesome Earth Observation Instruments",
    "version": "0.4.0",
    "commit": "320cc510d69657e3920862281fa7d7473ae14ac4",
    "link": "https://github.com/awesome-spectral-indices/awesome-earth-observation-instruments/raw/320cc510d69657e3920862281fa7d7473ae14ac4/catalogue/catalogue.json"
  }
}
```

For Sentinel-1, bands such as `VV` and `VH` represent polarizations. A `VV` band
has this record:

```json
"VV": {
  "polarization": "VV",
  "center_frequency": 5.405,
  "bandwidth": 100,
  "band_designation": "C"
}
```

Radar `center_frequency` is in GHz and `bandwidth` in MHz, as in AEOI. For an
instrument with several frequencies, the band name combines the frequency key
and polarization, as in `L_HH`.

A file can list interchangeable instruments: the same band stack might come from
Sentinel-2A or Sentinel-2B. Each listed instrument MUST define every band in the
file.

For a file assembled from different instruments, list each band and its
compatible instruments in file order. Each instrument MUST define the band.
For example, Sentinel-2 bands and Sentinel-1 polarizations can share a file:

```json
"instrument:files": {
  "stack.tif": [
    {"band": "B4", "instruments": ["MSI_S2A", "MSI_S2B"]},
    {"band": "VV", "instruments": ["CSAR_S1A", "CSAR_S1C"]}
  ]
}
```

Two entries may share a band name; their positions distinguish them.

An entry with an empty `instruments` list is a band that no instrument records,
such as the alpha channel of an RGBA picture or a usable-data mask stored beside
the image bands. At least one entry of the file MUST list an instrument; a file
without any instrument band has no entry in `instrument:files`. Describe the
other band in [Values](values.md), whose band names follow this list:

```json
"instrument:files": {
  "image.png": [
    {"band": "B4", "instruments": ["OLI_L8", "OLI2_L9"]},
    {"band": "B3", "instruments": ["OLI_L8", "OLI2_L9"]},
    {"band": "B2", "instruments": ["OLI_L8", "OLI2_L9"]},
    {"band": "alpha", "instruments": []}
  ]
}
```

Instrument 1.1.0 requires an instrument on every entry.

Every key of `instrument:files` MUST be a declaration in `taco:structure`. The writer
resolves known identifiers from AEOI, copies only the bands in use, and records the
catalogue version and commit. A custom record needs a non-empty `name`, `type` and
`bands`. Spectral bands require a positive `center_wavelength` and `bandwidth`,
both in nm. Radar bands require a positive `center_frequency` in GHz and a
`polarization`: `HH`, `HV`, `VH`, `VV`, `RH`, `RV`, `LH` or `LV`.

Some sources have no published band response, such as consumer drone cameras or
imagery exported from Google Earth. A band of such a record MAY give only its
`common_name`, the colour it records, without `center_wavelength`, `bandwidth`,
`center_frequency` or `polarization`:

```json
"instrument:instruments": {
  "MAVIC_PRO_CAMERA": {
    "name": "DJI Mavic Pro camera",
    "type": "rgb",
    "bands": {
      "red": {"common_name": "red"},
      "green": {"common_name": "green"},
      "blue": {"common_name": "blue"}
    }
  }
}
```

| Key | Description |
| --- | --- |
| `common_name` | Optional on any band. One of the STAC eo common names that AEOI uses: `pan`, `coastal`, `blue`, `green`, `green05`, `yellow`, `red`, `rededge`, `rededge071`, `rededge075`, `rededge078`, `nir`, `nir08`, `nir09`, `cirrus`, `swir16`, `swir22`, `lwir`, `lwir11` or `lwir12` |
| `gsd` | Optional on any band. Positive ground sample distance in m, as in AEOI |

A band with only a `common_name` states the colour and nothing about its
spectral response. Instrument 1.1.0 requires the numbers on every band.

AEOI has no band definitions for some instruments, including `HYC_PRISMA`. To use
one, supply its record in `instruments` under the existing AEOI ID.

## Level fields

None.

## Writer

```python
from taco.extensions.collection.instrument import Instrument

taco.Collection(
    ...,
    instrument=Instrument(
        files={
            "s2.tif": {"instruments": ["MSI_S2A", "MSI_S2B"], "bands": ["B2", "B3", "B4", "B8"]},
            "s1.tif": {"instruments": ["CSAR_S1A", "CSAR_S1C"], "bands": ["VV", "VH"]},
            "cam.tif": {"instruments": ["MY_CAMERA"], "bands": ["B1"]},
            "stack.tif": [
                {"band": "B4", "instruments": ["MSI_S2A", "MSI_S2B"]},
                {"band": "VV", "instruments": ["CSAR_S1A", "CSAR_S1C"]},
            ],
        },
        instruments={
            "MY_CAMERA": {
                "name": "My camera",
                "type": "multispectral",
                "bands": {"B1": {"center_wavelength": 560, "bandwidth": 40}},
            }
        },
    ),
)
```

Use `instruments` for IDs absent from AEOI or listed there without bands. Pass an
`Instrument` object: a plain mapping skips catalogue resolution. Writing and
validation work offline.
