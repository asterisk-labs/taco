---
name: taco-convert
description: >-
  Convert an existing public dataset (a "release": GeoTIFF folders, HDF5 or netCDF
  files, Parquet or Hugging Face tables, archives, pictures with annotation files)
  into a TACO dataset and prove that the release can be rebuilt from it, file by file.
  Use it to check first that the licence allows redistribution, to decide how each
  kind of file is stored (Rumi or the original bytes), how to choose the compression,
  what to declare (ML inputs and targets, bands, values, labels, annotations, split),
  which extensions to add from what the files hold (STAC, MajorTOM, GeoEnrich), how to
  review the metadata as a user would, what to do when TACO or the instrument catalogue
  lacks something, and how to write the 1:1 check. Use the `taco` skill for the TACO
  API itself.
---

# Converting a dataset to TACO

A conversion takes a dataset as its authors published it (the **release**) and writes
a TACO dataset (the **container**) that holds the same data. This skill gives the
rules for that work and the check that ends it. The `taco` skill documents the API
that the rules use.

`scripts/convert_example.py` is a complete conversion of a small made-up release,
with its check, and `scripts/self_test.py` proves that the check finds each kind of
difference. They need `taco-eo[rumi]` 0.19 or later, `rumi-eo` 0.36 or later,
`rasterio`, `pyproj` and `pillow`. Run both once before the first real conversion,
the self-test under `python -O` too, and copy their structure.

## Rules

1. **The container is a copy of the release.** It has the same samples, the same
   pixel values in the same data type, the same grids and the same dates. Resizing,
   cropping, cutting a scene into tiles, rescaling values and merging classes are
   choices of whoever trains a model, and they happen when the data are read.
2. **Every file of the release is accounted for.** A file that holds data (pixels,
   labels, annotations, per-sample information) is always kept, either as a file of
   the container or as metadata columns. Only files without data may be left out
   (documentation, checksums, code, download caches), and each one is listed with
   the reason. Do not drop a layer to keep the container simple: if the release
   has a confidence map beside each mask, or a second sensor for some scenes, the
   contract gets one more entry in its `structure` for it. A layer that only some
   samples have is declared as optional (`confidence*[0,1].rumi`).
3. **Declare what the data are, and say how you know.** Take the bands, the units,
   the scale factors and the classes from the release, with the authors' own codes
   and names. If the release does not state a fact, try to find it: read the paper
   and its supplement, the authors' code and the issues of their repository, search
   the web for the product's documentation, and test the data (value ranges against
   a known scale, band statistics against a known sensor, file tags). A fact found
   this way is an inference. List every inference with its evidence and ask the
   user to confirm it before you write it into the container, and record in the
   description which facts were inferred. Leave a field out if it stays unknown.
4. **The conversion ends with the 1:1 check.** A container is finished when
   `taco.validate` passes and the release has been rebuilt from the container and
   compared with the original (see [references/check.md](references/check.md)). The
   check exits with an error on any difference. Until it passes, keep the container
   under a name that marks it as unfinished (`<id>.partial`).
5. **Credit the authors.** The first provider is the dataset's author, with roles
   `producer` and `licensor`. Whoever converts is a `processor`. The container keeps
   the release's licence (procedure step 1). The description says that the container
   is a repackaging and names the exact version converted (a DOI, a commit, a file
   name).
6. **More metadata is better.** Every fact that the release holds goes to a field
   with its real type: each column of an index, each attribute of an HDF5 or netCDF
   file, sun and view angles, cloud cover, quality flags, the GeoTIFF tags that
   carry a meaning. A fact of each sample is a sample field with a description; a
   fact equal for the whole release is a collection field, explained in the
   collection description, because collection fields carry no description. Add
   every extension that applies, GeoEnrich included, `scientific` whenever there is
   a DOI or a paper, and the collection's `title` and `keywords`. Rule 3 still
   holds: nothing is invented.

## Procedure

```mermaid
flowchart TD
    L{"Does the licence allow redistribution?"}
    L -->|"no licence, or it forbids it"| Q["Stop and tell the user"]
    L -->|"it forbids it; the user asks for private use"| P["Private use only, never published"]
    L -->|yes| S["Study the release; the user confirms each inference"]
    P --> S
    S --> T{"Can Rumi hold each file?"}
    T -->|"a height axis or a local grid"| X["Stop; issue to Rumi"]
    T -->|"an array it refuses"| B["Keep its bytes; issue to Rumi"]
    T -->|yes| E["Contract, automatic extensions, metadata review"]
    B --> E
    E --> K["A few samples: the check and its self-test"]
    K --> C["Convert everything into id.partial"]
    C --> V{"Do taco.validate and the 1:1 check pass?"}
    V -->|no| C
    V -->|yes| M["Rename, measure, publish"]
```

1. **Check the licence first.** Read it from the release itself (its Zenodo record,
   its Hugging Face card, its LICENSE file), because papers often state a different
   one.
   - No licence means all rights reserved. Stop, and tell the user that the authors
     must grant one.
   - A licence that allows redistribution lets the work go on, and the container
     keeps it unchanged. Creative Commons 4.0 with ND allows it, because a change of
     format is not an adaptation (section 2(a)(4)), and so does NC, because the
     container keeps NC. Under ND, add no layer made from the data.
   - Terms that forbid redistribution end the work, unless the user asks for a
     conversion for private use, which is never published.
   - List each licence of a release whose parts differ in `licenses`; the most
     restrictive decides. If a text is unclear, quote it to the user and ask.
2. **Study the release.** List every file with its size, and open one of each kind.
   Read the paper and the data card for the bands, the units, the class list, the
   dates and the splits. Make a list of the facts that the release does not state
   and that you had to infer (rule 3), for the user to confirm. Write down the unit
   that the authors treat as one sample.
3. **Choose the storage of each kind of file** with the table below.
4. **Write the contract and the collection.** One sample of the container is one
   sample of the release, and its `id` is the authors' own identifier. Declare the
   extensions listed under "What to declare" and the automatic ones.
5. **Review the metadata as a user** on a few samples (see below).
6. **Check a few samples.** Run the check on them, then make each change of the
   self-test in a copy of the release and confirm that the check reports it.
7. **Convert everything** into `<id>.partial` on a local disk, with one process per
   output directory. Write partitions (`partition_size`) when the result exceeds
   what one file should hold.
8. **Run `taco.validate` and the full check**, on every sample. When both pass,
   rename `<id>.partial` to `<id>`.
9. **Measure** the size against the release as downloaded and the time to read the
   same samples from both. Record the numbers beside the container. If the container
   is larger or slower than the release, find the reason and write it in the
   description.
10. **Publish** where and when the user says, unless step 1 allowed private use
    only.

## How to store each kind of file

Rumi stores arrays without loss and reads them fast, so it is the default for
anything that is an array of measurements or of class codes. A file whose encoding
loses information is kept as its original bytes, because decoding it and storing
the pixels could never give the file back. [references/storage.md](references/storage.md)
explains each row and the compression rule.

| In the release | In the container | Checked by |
| --- | --- | --- |
| GeoTIFF or other raster without lossy compression | Rumi Image, same data type; the original bytes if it has an internal mask | Every value, grid, nodata, tags |
| Several dates of one grid | Rumi Cube with one time per step | Every value per date, the dates |
| Arrays in HDF5, netCDF, Zarr, MAT, `.npy`, `.npz`, `.pt` | Rumi, one file per array; attributes as metadata | Every value and attribute |
| PNG or TIFF that holds class codes or measurements | Rumi | Every value |
| JPEG, PNG or WebP picture for viewing | The original bytes | Byte for byte |
| Raster with lossy compression (JPEG-compressed GeoTIFF, lossy JPEG 2000) | The original bytes; Rumi with the decoded values instead, only if the user asks | Byte for byte; for Rumi, the decoded values, and the report says that the file cannot be rebuilt |
| Video, audio | The original bytes | Byte for byte |
| Images inside Parquet, Arrow, TFRecord, LMDB or WebDataset | One file per image, stored by the rows above; the other columns as metadata | Row by row, every value |
| Index and annotation files (CSV, JSON, XML, text lists) | Metadata columns | The file rebuilt from the metadata |
| Boxes, points and polygons in pixel coordinates | Metadata columns described by `annotation` | The annotation file rebuilt |
| Vector files in map coordinates (Shapefile, GeoJSON) | The original bytes | Byte for byte |
| A scene much larger than a training patch | One sample, whole | Every value |
| Test images whose labels the authors withhold | A second dataset, `<id>-test`, with inputs only | As the rows above |
| Documentation, checksums, code, download caches | Skipped with a reason | Listed in the report |

## Compression

Rumi compression is always lossless here. GeoZL offers several lossless recipes that
trade size against decoding speed, and a dataset is read many more times than it is
written. Therefore the rule fixes a minimum decoding speed and then takes the
smallest result:

- Profile the recipes on one real array of each file declaration
  (`geozl.profile(array, prior=None)`).
- Among the recipes that decode at 1500 MB/s or faster on one thread, take the one
  with the best ratio. If no recipe reaches that speed, take the fastest.
- Use that recipe for every sample of the declaration.
- Keep Rumi's default internal tile of 512 pixels. Rumi compresses a raster in
  square blocks of that side, so a reader that asks for a window decodes only the
  blocks it touches. The tile does not change the sample: a 10,000-pixel scene is
  still one file, and an image smaller than 512 pixels is one block.

`choose_recipe` in the example script implements the rule.

## What to declare

| Fact | Where |
| --- | --- |
| Which files and fields a model reads and which it predicts | `ml` (`ML(inputs=..., targets=...)`) |
| Sensor and bands of each file, in file order | `instrument` |
| Scale, offset, unit, nodata and physical quantity of each band; `quantity="rendered"` for a picture made for viewing | `values` |
| Unit, scale and nodata of a numeric metadata field (a regression target, an angle, a percentage) | `values`, as `columns={"scene:cloud_cover": Column(unit="%")}` |
| Class code, name and description; codes without ground truth | `labels`, with `nodata=True` on those codes |
| Geometry columns (boxes, points, polygons) | `annotation` |
| Train, validation and test | `split`, with `Strategy` for how the authors made them |
| Footprint and date of each sample | `stac`, `spatial` or `temporal` (next section) |
| Dataset DOI, citation and BibTeX | `scientific`, whenever there is a DOI or a paper |
| Header and statistics of Rumi files | `rumi` |
| Authors, converter, licence, version converted | `providers`, `licenses`, `description` |
| Name and subject of the dataset | `title`, `keywords` |

Facts that only the check needs, and that no TACO field holds, go in the `release`
namespace: the path of each original file (`release:path`), its GeoTIFF tags and
each band's description, unit, scale and offset (`release:tags`), its nodata
(`release:nodata`), the authors' own split name (`release:split`), the original text
of a projection written without a code (`release:crs_wkt`), the original encoding
of a decoded file (`release:encoding`), and any value whose exact printed form is
needed to rebuild an index file. Other fields of the dataset (cloud cover, a scene name, a quality flag)
go in a namespace named after what they describe.

## Automatic extensions

Add these without asking, from what every sample holds.
[references/metadata.md](references/metadata.md) has the declarations and the edge
cases.

| Every sample has | Profile | Also |
| --- | --- | --- |
| A location (a grid or coordinates) and a date | `stac=STAC` | `majortom=MajorTOM(dist_km=10)`, `geoenrich=GeoEnrich()` |
| A location and no date | `spatial=Spatial` | `majortom=MajorTOM(dist_km=10, centroid="spatial:centroid")`, `geoenrich=GeoEnrich()` |
| A date and no location | `temporal=Temporal` | Nothing |

The writer derives the centroid of each sample, its 10 km MajorTOM cell, and the
GeoEnrich variables of that cell (elevation, climate, soil, population,
administrative names). These columns are not facts of the release, so the check does
not compare them. GeoEnrich always goes in, with all its variables (`GeoEnrich()`).
It reads only the MajorTOM index on Source Coop, published under CC BY 4.0: credit
it in the description. A container built without it, for lack of network, is a
trial and is not published. GeoEnrich stays out only where it cannot run (the
[edge cases](references/metadata.md#edge-cases)).

## Review the metadata as a user

Before converting everything, write a few samples that cover every case (each split,
each optional file), and read them as a user would, with `taco.open_dataset`,
`Dataset.read` and `Dataset.sql`. Check that each field:

- sits at its level: a value equal in every sample of the release goes to the
  collection;
- has its real type: times are `timestamp[us, UTC]`, and no string holds a number or
  a date;
- has a description that names its unit and its source, and, for a number with a unit, an entry in `values:columns`;
- sits in a namespace named after its topic (`scene:cloud_cover`), while `release:`
  holds only what the check needs.

Fix what fails and write the samples again, three passes at most. The review moves,
renames and retypes fields. It never adds a fact: a new inference goes to the user
first (rule 3). [references/metadata.md](references/metadata.md#reviewing-the-metadata)
shows how to inspect each point.

## When something is missing

Convert the dataset now with what TACO allows, and ask for the missing piece in
the project that owns it. [references/missing.md](references/missing.md) gives each
case.

| Missing | Now | Then |
| --- | --- | --- |
| The instrument, or its bands, in the catalogue | Describe it in `Instrument(instruments=...)` | Pull request to awesome-earth-observation-instruments |
| A field for a fact about the data | A namespace of your own | Issue or pull request to TACO |
| A physical quantity in `values` | `quantity="other"`, with the quantity named in the collection description | Issue to TACO |
| A geometry that `annotation` cannot describe | The annotation file as original bytes | Issue to TACO |
| A projection without an EPSG code | Nothing is missing: Rumi stores its definition (PROJJSON) | Nothing |
| A projection with a height axis, or a local grid without a datum | Stop; do not convert the dataset yet | Issue to Rumi (`asterisk-labs/rumi`) |
| A date for the imagery | The `spatial` profile, and 1970-01-01 as the Rumi time | Nothing |
| An array Rumi cannot hold | The original bytes | Issue to Rumi (`asterisk-labs/rumi`) |
| A split | Every sample `train`, `Strategy(strategy="none")`, or a split of your own made by the rules in storage.md | Nothing |

## Reference map

| Task | Read |
| --- | --- |
| Storage of each file kind, compression, dates, projections, nodata, sizes | [references/storage.md](references/storage.md) |
| Writing the 1:1 check and its report | [references/check.md](references/check.md) |
| Automatic extensions, their edge cases, and the metadata review | [references/metadata.md](references/metadata.md) |
| Missing instruments, fields and formats; what to send upstream | [references/missing.md](references/missing.md) |
| A complete conversion and check | [scripts/convert_example.py](scripts/convert_example.py) |
| Proof that the check finds each difference | [scripts/self_test.py](scripts/self_test.py) |
