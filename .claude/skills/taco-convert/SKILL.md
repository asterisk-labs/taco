---
name: taco-convert
description: >-
  Convert an existing public dataset (a "release": GeoTIFF folders, HDF5 or netCDF
  files, Parquet or Hugging Face tables, archives, pictures with annotation files)
  into a TACO dataset and prove that the release can be rebuilt from it, file by file.
  Use it to decide how each kind of file is stored (Rumi or the original bytes), how
  to choose the compression, what to declare (ML inputs and targets, bands, values,
  labels, annotations, split), what to do when TACO or the instrument catalogue lacks
  something, and how to write the 1:1 check. Use the `taco` skill for the TACO API
  itself.
---

# Converting a dataset to TACO

A conversion takes a dataset as its authors published it (the **release**) and writes
a TACO dataset (the **container**) that holds the same data. This skill gives the
rules for that work and the check that ends it. The `taco` skill documents the API
that the rules use.

`scripts/convert_example.py` is a complete conversion of a small made-up release,
with its check. It needs only `taco-eo[writer,rumi]`, `geozl`, `rasterio` and
`pillow`. Run it once before the first real conversion, and copy its structure.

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
5. **Credit the authors and read the licence from the release.** The first provider
   is the dataset's author, with roles `producer` and `licensor`. Whoever converts is
   a `processor`. Take the licence from the release itself (its Zenodo record, its
   Hugging Face card, its LICENSE file), because papers often state a different one.
   The description says that the container is a repackaging and names the exact
   version converted (a DOI, a commit, a file name).

## Procedure

1. **Study the release.** List every file with its size, and open one of each kind.
   Read the paper and the data card for the bands, the units, the class list, the
   dates, the splits and the licence. Make a list of the facts that the release
   does not state and that you had to infer (rule 3), for the user to confirm. Write down the unit that the authors treat as
   one sample.
2. **Choose the storage of each kind of file** with the table below.
3. **Write the contract and the collection.** One sample of the container is one
   sample of the release, and its `id` is the authors' own identifier. Declare the
   extensions listed under "What to declare".
4. **Convert a few samples and run the check on them.** Change one pixel of a copy
   of the release and confirm that the check fails.
5. **Convert everything** on a local disk, with one process per output directory.
   Write partitions (`partition_size`) when the result exceeds what one file should
   hold.
6. **Run `taco.validate` and the full check**, on every sample.
7. **Measure** the size against the release as downloaded and the time to read the
   same samples from both. Record the numbers beside the container. If the container
   is larger or slower than the release, find the reason and write it in the
   description.
8. **Publish** only when the licence allows redistribution.

## How to store each kind of file

Rumi stores arrays without loss and reads them fast, so it is the default for
anything that is an array of measurements or of class codes. A file whose encoding
loses information is kept as its original bytes, because decoding it and storing
the pixels could never give the file back. [references/storage.md](references/storage.md)
explains each row and the compression rule.

| In the release | In the container | Checked by |
| --- | --- | --- |
| GeoTIFF or other raster without lossy compression | Rumi Image, same data type | Every value, grid, nodata, tags |
| Several dates of one grid | Rumi Cube with one time per step | Every value per date, the dates |
| Arrays in HDF5, netCDF, Zarr, MAT, `.npy`, `.npz`, `.pt` | Rumi, one file per array; attributes as metadata | Every value and attribute |
| PNG or TIFF that holds class codes or measurements | Rumi | Every value |
| JPEG, PNG or WebP picture for viewing | The original bytes | Byte for byte |
| JPEG 2000 or JPEG-compressed GeoTIFF | Rumi with the decoded values; the original encoding is recorded | Every decoded value, grid |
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
| Scale, offset, unit, nodata and physical quantity of each band | `values` |
| Class code, name and description; codes without ground truth | `labels`, with `nodata=True` on those codes |
| Geometry columns (boxes, points, polygons) | `annotation` |
| Train, validation and test | `split`, with `Strategy` for how the authors made them |
| Footprint and date of each sample | `stac` (or `spatial` when the samples have no date) |
| Dataset DOI, citation and BibTeX | `scientific` |
| Header and statistics of Rumi files | `rumi` |
| Authors, converter, licence, version converted | `providers`, `licenses`, `description` |

Facts that only the check needs, and that no TACO field holds, go in the `release`
namespace: the path of each original file (`release:path`), its GeoTIFF tags
(`release:tags`), the authors' own split name (`release:split`), a projection given
as text (`release:crs_wkt`), the original encoding of a decoded file
(`release:encoding`), and any value whose exact printed form is needed to rebuild an
index file. Other fields of the dataset (cloud cover, a scene name, a quality flag)
go in a namespace named after what they describe.

## When something is missing

Convert the dataset now with what TACO allows, and ask for the missing piece in
the project that owns it. [references/missing.md](references/missing.md) gives each
case.

| Missing | Now | Then |
| --- | --- | --- |
| The instrument, or its bands, in the catalogue | Describe it in `Instrument(instruments=...)` | Pull request to awesome-earth-observation-instruments |
| A field for a fact about the data | A namespace of your own | Issue or pull request to TACO |
| A physical quantity in `values` | `quantity="other"`, with the name in the band's description | Issue to TACO |
| A geometry that `annotation` cannot describe | The annotation file as original bytes | Issue to TACO |
| A projection without an EPSG code | Stop; do not convert the dataset yet | Issue to Rumi (`asterisk-labs/rumi`) |
| A date for the imagery | The `spatial` profile, and 1970-01-01 as the Rumi time | Nothing |
| An array Rumi cannot hold | The original bytes | Issue to Rumi (`asterisk-labs/rumi`) |
| A split | Every sample `train`, `Strategy(strategy="none")`, or a split of your own made by the rules in storage.md | Nothing |

## Reference map

| Task | Read |
| --- | --- |
| Storage of each file kind, compression, dates, projections, nodata, sizes | [references/storage.md](references/storage.md) |
| Writing the 1:1 check and its report | [references/check.md](references/check.md) |
| Missing instruments, fields and formats; what to send upstream | [references/missing.md](references/missing.md) |
| A complete conversion and check | [scripts/convert_example.py](scripts/convert_example.py) |
