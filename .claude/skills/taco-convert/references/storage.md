# Storage of each kind of file

Each section gives the rule for one kind of release file and the reason for it.

## Lossless rasters

A GeoTIFF, an ENVI file or any raster whose compression loses nothing goes to a Rumi
Image with the same data type, the same band order and the same grid. Do not convert
integers to floats, apply the scale factor or replace nodata values: `values` records
the scale, the offset and the nodata value, and a reader applies them. A GeoTIFF
with an internal validity mask (`MaskFlags.per_dataset` in `src.mask_flag_enums`)
keeps its bytes, because Rumi has no mask.

Several dates of the same grid go to one Rumi Cube with axes (time, band, row,
column) and one time per step. Dates on different grids stay separate files, declared
as a variable sequence (`img*[1,12].rumi`).

A Rumi file that shares its level with other files needs `Rumi(files=[...])` listing
the Rumi declarations (TACO 0.19.0 and later).

## Arrays in scientific containers

HDF5, netCDF, Zarr, MAT, `.npy`, `.npz` and PyTorch `.pt` files are containers of
arrays. Store each array as one Rumi file and each attribute as metadata: per sample
if it changes from sample to sample, in the collection if it is the same for all.
One Rumi file then reads faster than opening the container, and the bands, units and
nodata become visible to every TACO reader.

Keep the original file as bytes in two cases only: Rumi cannot hold the array (see
"When something is missing" in SKILL.md), or the file holds structures that are not
arrays (compound tables, variable-length records) and no metadata column can express
them.

## Pictures

A JPEG, a WebP or a PNG made for viewing is stored as its original bytes. A lossy
picture cannot be rebuilt from its pixels, and an 8-bit picture is already small.

A PNG or TIFF that holds data (class codes, 16-bit measurements, one band of a
sensor) goes to Rumi like any other raster. The check then compares pixel values,
because a PNG encoder will not write the same bytes twice.

A raster with lossy compression (a GeoTIFF with JPEG compression, a lossy JPEG
2000) keeps its bytes too, so that the release can be rebuilt. Store its decoded
values in Rumi instead only if the user asks: then `release:encoding` records the
original encoding, the check compares the decoded values exactly and lists the file
in its report as compared by value, and the description says that the original
file cannot be rebuilt and why the container grew.

## Video and audio

Video and audio files are stored as their original bytes. Record the frame count,
the frame rate or the sampling rate as metadata when the release states them, so
that a reader can select without opening the file.

## Tables that contain images

Parquet and Arrow files, Hugging Face datasets, TFRecord, LMDB and WebDataset
archives often hold one encoded image per row. Extract each image to its own file
and store it by the rules above: the bytes of a JPEG stay as they are, and an array
goes to Rumi. Every other column becomes a metadata column.

The check rebuilds the table from the container and compares it with the original
row by row and value by value, including the images: the bytes of a picture kept as
bytes, the values of an array stored in Rumi. It does not compare the Parquet files
byte for byte, because the bytes of a Parquet file depend on the library version,
the compression and the row-group size that wrote it, while the content does not.

## Index and annotation files

The content of a CSV, JSON, XML or text file that lists or describes samples becomes
metadata columns. Keep every field, including those that look redundant. The check
rebuilds the file from the metadata, byte for byte when the format allows it. That
needs the original order of the rows, and sometimes the exact printed form of a
number (`12.50`), which goes in a `release:` column beside the numeric value.

Boxes, points and polygons in pixel coordinates go to columns that `annotation`
describes. TACO stores the coordinates as given, so keep the release's vertex order
and its closing vertex.

Vector files in map coordinates (Shapefile, GeoJSON, GeoPackage) are stored as their
original bytes. If a model needs them as a raster mask, store that mask too as a Rumi
file, and state in the description how it was drawn (which attribute, which value
for touched pixels). The check redraws the mask from the vector file and compares.

A per-sample text or JSON file that is not tabular (a long caption, a report) may
stay as a file. TACO stores files inside a ZIP without compression, so such a file
costs its full size.

## Archives

Convert the content of a zip or tar file, never the archive itself. The check
compares against the members of the downloaded archive, so that a file lost or
changed during extraction is found.

## Large scenes

A release that ships large scenes keeps one sample per scene, whole. Rumi compresses
a raster in blocks of 512 pixels and reads a window by decoding only the blocks it
touches, so a reader takes
patches of any size and position from the scene. Cutting tiles during conversion
fixes one patch size for everyone and makes the release impossible to rebuild if a
tile is dropped.

## Compression

All Rumi files are lossless. The chain of GeoZL codecs is chosen once per file
declaration, on a real array of that declaration that has content (avoid an empty or
constant one):

1. `geozl.profile(array, full=True, reps=3)` measures every candidate chain and
   returns its ratio and its decoding speed in MB of decoded data per second, on one
   thread.
2. Keep the chains that decode at 1500 MB/s or faster and take the one with the
   best ratio.
3. If no chain reaches 1500 MB/s, take the fastest.

Decoding speed is the constraint and size is what the rule minimises, because a
training run reads each file many times and writes it once. We measured the floor in
December 2026 on 15 arrays of five datasets (8-bit and 16-bit optical, float SAR
series, hyperspectral): with it, every Rumi read was faster than reading the same
array from an uncompressed GeoTIFF with GDAL, and the files were 0-25% larger than
with the best-ratio chain in all cases but one (a float32 array, whose ratio went
from 3.1 to 1.7). Decoding speeds depend on the machine, so profile on the machine
that builds.

Metadata Parquet files use the writer's defaults.

## Dates

A date that the release states goes to the sample's `stac:datetime` and to the Rumi
file's time. A product that covers a period (a monthly mean) uses
`start_datetime`/`end_datetime` and a Rumi interval.

If the release gives no date, use the `spatial` profile for the sample and
1970-01-01 as the Rumi time, and state in the description that the imagery is
undated. Do not estimate a date.

## Projections

Give `rumi.write` the projection of the release file as the file states it
(`crs=src.crs` with rasterio), with `pyproj` installed. Rumi (0.36.0 or later) then
stores an EPSG code when the projection is exactly that code, and the full
definition as PROJJSON otherwise: a custom Albers projection, the MODIS sinusoidal
grid, a UTM zone whose datum the file does not name. Never reproject, and never
pass a code that you looked up yourself. `src.crs.to_epsg()` can return a near
match: for an Albers projection on an unnamed GRS80 datum it returns 10857, which
is a different datum.

Three things follow from this:

- **The check compares definitions.** `pyproj.CRS.from_user_input(info.crs)` must
  equal the file's projection ignoring axis order, the rule Rumi uses to store a
  code: `.equals(src.crs.to_wkt(), ignore_axis_order=True)`.
- **The original text is kept when it has no code.** A code or a PROJJSON document
  keeps the definition and loses the names the authors wrote. Store the file's WKT
  in `release:crs_wkt` whenever Rumi did not store a plain code that the file
  itself names. Decide it from what Rumi stored (`rumi.info(...).crs`) and from the
  code written in the file's own text, never from `to_epsg()` or `to_authority()`
  (`named_code` in the example).
- **The `stac` fields hold a code only.** `proj_code` accepts `AUTHORITY:CODE`
  (`EPSG:32630`, `ESRI:54009`). For a projection without a code, leave out the three
  `proj_*` fields and give `geometry`, the footprint in longitude and latitude. The
  grid itself is in the Rumi file.

When the file's `AREA_OR_POINT` tag is `Point`, pass `pixel_is_point=True` to
`rumi.write` with the transform of the pixel centres,
`src.transform * Affine.translation(0.5, 0.5)`: rasterio gives the corners, and Rumi
reads the coordinates of a PixelIsPoint grid as centres.

Rumi stores a geographic or projected grid in two dimensions. If the file's
projection adds a height axis (a compound projection) or is a local grid without a
datum, stop and report it.

A file without georeferencing gets no grid. Do not invent one.

## Nodata and class codes

For measurements, the nodata value of the release goes to `values` (`Band(...,
nodata=...)`) and the stored pixels keep it. For label files, the codes stay as the
authors wrote them, `labels` names each code, and the codes without ground truth
(not labelled, outside the survey, padding) carry `nodata=True`. `values` must not
set nodata for a file that `labels` lists.

## Splits

Map the authors' split names to `train`, `validation`, `test` or `excluded`, and
keep the original name in `release:split` whenever it differs. `Strategy` records how
the authors made the split.

If the release has no split, the default is to set every sample to `train` with
`Strategy(strategy="none")`, because making a validation set is a training decision.

Whoever publishes the container may add a split of their own, for example a
validation set for a release that has none. In that case:

- Take the new part from the authors' training samples and leave their test set as
  it is.
- Assign whole groups of related samples (the same scene, the same area, the same
  acquisition) to one side, with a rule that gives the same result on every run,
  such as a hash of the group's name.
- State the rule in the description, and keep the authors' own name in
  `release:split`, so that their split can always be recovered.

## Test samples without labels

Many releases, competitions above all, publish the test images and withhold their
labels. Put those samples in a second dataset with its own `id` (`<id>-test`), in
which `ml` lists inputs only and every sample has `split:split` equal to `test`. Its
description names the labelled dataset. Each dataset then keeps a strict contract:
every sample of the labelled one has its label file, and a reader never has to ask
whether a target exists.

Declaring the label as optional in one dataset (`mask*[0,1].rumi`) also works, but
it turns the label into a list for every sample, including the labelled ones. Use
it only if a few samples lack a label for other reasons.

The 1:1 check runs once over the release and looks for each file in either dataset.

## Sizes

Record the size of the container against the release as downloaded (the archives,
if it ships archives). A container can be larger for three known reasons: a lossy
raster was decoded into Rumi, text or audio files sit uncompressed in the ZIP, or
the release used a slow, strong compression that the speed floor excludes. Name the
reason in the description.
