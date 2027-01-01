# Changelog

All notable changes across the TACO core, language bindings, writer, and
JavaScript reader are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## Unreleased

### Changed

- The playground shows Rumi images in Safari and in other browsers without WebAssembly Memory64.

## 0.21.0 - 2026-12-30

### Security

- Malformed or conflicting `Content-Range` headers are refused before any byte is stored.

### Changed

- The core builds with Karu 0.7.0 instead of 0.6.3.
- Some AWS and Azure credentials are now chosen in a different order, as listed in the Karu changelog.
- The `rumi` extra installs Rumi 0.38 and GeoZL 0.40 or newer, where chains of codecs replace
  the text recipes. The `taco-convert` skill and the workshop notebook use them.

### Fixed

- The workshop notebook uses the level names of TACO 4.0.0.

## 0.20.0 - 2026-12-22

### Added

- GeoEnrich 1.1.0 records the source and licence of each variable in `geoenrich:sources`.
- The `taco-convert` agent skill converts an existing dataset to TACO and checks it 1:1.

### Changed

- Datasets declaring GeoEnrich 1.0.0 remain valid, and appending to them adds the sources.
- The core builds with Karu 0.6.3 instead of 0.6.2.

### Fixed

- On Windows, the core reads environment variables that Python or R set after loading it.
- The playground places Rumi previews in ETRS89 UTM zones, EPSG 25828 to 25838,
  on the map. It showed them only in the side panel before.
- The playground zooms in to level 20.

## 0.19.0 - 2026-12-16

### Added

- Values 1.1.0 adds optional `quantity` metadata to each band.

### Changed

- Annotation 1.1.0 accepts variable sequences as `file`, with boxes per frame.
- Rumi 1.1.0 supports `.rumi` files beside other files at a level with
  `Rumi(files=[...])`.
- Datasets declaring Values, Annotation or Rumi 1.0.0 remain valid.

## 0.18.0 - 2026-12-10

### Added

- Labels 1.3.0 adds `nodata` for codes without ground truth and
  `labels:legends` for their source legend.
- Annotation 1.0.0 (proposal) describes boxes, points and polygons in metadata
  columns: their layout, pixel or normalized coordinates, reference file and
  class codes. Rotated boxes also declare their angle convention.
- Values 1.0.0, a proposal, records each band's scale, offset, unit and nodata.
  It checks band order against Instrument and leaves labeled nodata codes to Labels.

### Changed

- Instrument 1.1.0 supports radar bands alongside spectral bands, and lists
  each band with its compatible instruments in a file assembled from several
  instruments.
- Instrument, Labels and ML bundle only their current extension versions.
  Older schema URLs remain published; readers open those datasets, but writers
  and `validate()` reject them.
- The bundled AEOI catalogue is pinned to commit 320cc510d696. It adds
  Sentinel-1A through 1D, EnMAP and PRISMA identifiers; entries without bands
  require a supplied instrument record.
- The core builds with Karu 0.6.2.
- The `annotation` and `values` namespaces belong to their extensions.
- `taco-eo` supports Python 3.11 to 3.15. Python 3.10 is no longer supported.

### Fixed

- The core loads metadata paths longer than 260 characters on Windows in
  FOLDER datasets, local ZIPs and the cache.
- ZIP and TACOCAT reads reject payload ranges that are not integers, are null
  or have size 0.
- `taco_fetch` processes ranges in batches and rejects totals above
  `2^64 - 1` bytes.
- `TACO_CACHE_REFRESH=0` no longer forces a refresh; `TACO_CACHE_SIZE=-1` is
  rejected.
- `taco.read_bytes(None)` raises `TypeError`.
- The JavaScript reader rejects inconsistent sample IDs, repeated child IDs
  and non-normalized FOLDER paths.
- JavaScript wide and long reads use declared metadata fields. Long rows
  include nulls for fields absent at a file's level.
- JavaScript rejects duplicate collection keys, collections over 64 MiB and
  invalid CoZIP priority offsets. HTTP reads no longer preallocate an
  untrusted `Content-Length`.
- The writer rejects decimals above precision 38, nullable fixed-size tuples
  and date or time types that Parquet changes on write.
- Collection metadata is checked against native JSON limits when built.
- Partitioned ZIP overwrites refuse catalogs that list parts the new build
  would leave behind.
- Partition labels are shortened for CoZIP's temporary filenames. Output names
  that leave too little room fail early.
- `consolidate(overwrite=True)` refuses a target that holds a partition or is
  not a TACOCAT catalog.
- FOLDER append rejects changes to `labels:*`, `instrument:files` and
  `values:files` that would reinterpret stored data.
- New structure names reject Windows device names. Stored contracts still
  open, and `validate` reports such names.
- The core rejects structure entries that differ only in case or whose
  variable sequences can produce the same file name.
- The core rejects variable sequences used as folders, such as `a*[1,2]/b.tif`.
- Exporting a 3.0.0 dataset rejects sequences that allow no file, as the
  readers do.
- R opens non-ASCII local paths under a C locale.
- R and Julia `inspect(source, "profile")` accept CoZIP archives without a
  TACO dataset.
- Julia deep copies share the native dataset handle safely. Open datasets
  refuse serialization.
- Native wide reads use declared `samples` fields, so undeclared columns cannot
  shadow generated locations. Field names containing `::` or NUL are refused.
- Native long reads preserve sample indices across source lists when `files`
  filters rows. Native readers reject `idx` together with `level`.
- `validate` reports TACOCAT partitions without sample counts.
- MajorTOM builds grid rows on demand and rejects cell sizes below 1 km.
- `tools/sync_r_core.py` checks for a populated Karu checkout before replacing
  the vendored sources.

## 0.17.0 - 2026-12-06

### Added

- Seven recognized task names: `image-text-retrieval`, `region-captioning`,
  `grounded-description`, `reasoning-segmentation`, `relation-prediction`,
  `object-tracking` and `preference-ranking`.

### Changed

- TACO 4.0.0 renames the metadata levels after the folders they describe.
  `samples` has one row per sample, `sample` lists what each sample holds, and
  `sample/<folder>` lists what that folder holds. The same names are used in
  `taco:metadata`, in `Dataset.sql` and in `taco.Level`.
- Each level is stored at `METADATA/<level>.parquet`, so
  `METADATA/sample/before.parquet` mirrors `DATA/<index>/before/`. Names may
  contain `__` again. A folder name must not end with `.parquet` and must fit
  in 247 bytes.
- A variable sequence may hold no file, as in `alpha/a*[0,2].bin`. An empty
  sequence reads as an empty list, and a folder of empty sequences keeps its
  metadata row without a directory under `DATA/`. Every sample still holds at
  least one file, and `taco.validate()` reports empty directories and samples
  without files.
- Split 2.0.0 keys `split:split` on the `samples` level. Split 1.0.0 belongs
  to TACO 3.0.0 datasets, and `Collection.replace()` upgrades it.
- Split 2.0.0 adds the optional `split:strategy`, how the partitions were made:
  `random`, `stratified`, `manual`, `other`, `none` or `unknown`. Write it with
  `taco.Collection(..., split=Strategy(strategy="random"))`.
- Writers produce only TACO 4.0.0.
- Labels 1.2.0 makes the description of a class optional. `Label("clear")`
  writes `{"name": "clear"}`, and a description, when given, must still be a
  non-empty string. A class should keep its description when the source
  defines one.
- ML 1.1.0 makes `ml:targets` optional, so an unlabelled dataset can write
  `ML(inputs=[...])`. A dataset stores `ml:inputs`, `ml:targets` or both, and
  the writer leaves out a list with no entries.
- Datasets that declare labels 1.1.0 or 1.0.0, or ml 1.0.0, still validate
  and export under the version they declare.
- The core builds with Karu 0.6.1 instead of 0.5.1. Karu rejects bucket and
  account names that could change a request URL, and reloads credentials once
  per burst of rejected requests.

### Deprecated

- Python, R, Julia and JavaScript still read TACO 3.0.0 datasets, with the
  4.0.0 level names, until taco 1.0.0. Opening one warns and names the
  `taco.export()` call that converts it. Writers, append, `taco.validate()` and
  `taco.consolidate()` reject 3.0.0, and a source list cannot mix both versions.

## 0.16.1 - 2026-11-29

### Changed

- The core builds with Karu 0.5.1 instead of 0.2.3. Transfers use 4 I/O
  threads and up to 8 attempts, interrupted reads resume when an ETag pins the
  object, and S3 regions and DNS lookups are reused across reads.
- libtaco exports only the `taco_*` C API on Linux and macOS. The statically
  linked Karu, curl, OpenSSL and zlib no longer leak symbols that could bind to
  a host's own copies.

## 0.16.0 - 2026-11-29

### Added

- C API 4 adds `taco_open_all`, `taco_collection` and `TACO_ERR_ARGUMENT`.
  Python, R and Julia now use the core to open source lists and merge collections.

### Changed

- TACO is now licensed under the BSD 3-Clause License. Earlier releases
  remain under the MIT License. Release archives and wheels now carry the
  Karu, curl, OpenSSL and zlib licence texts.
- Source lists open up to 16 partitions concurrently.
- Remote ZIP opens request the size and index prefix concurrently, then fetch
  the hash window with the metadata. Small `COLLECTION.json` files can be read
  without a size request.
- R and Julia now return resolved absolute paths for local sources, like Python.
  All three use the core's errors for empty, missing and repeated sources;
  Python raises `ValueError` and Julia raises `ArgumentError` for invalid arguments.

## 0.15.1 - 2026-11-28

### Added

- The scientific extension stores a dataset DOI, a dataset citation, and
  publication citations with optional DOIs and BibTeX entries.
- Six recognized task names: `oriented-object-detection`, `change-captioning`,
  `counting`, `visual-question-answering`, `visual-grounding` and
  `referring-segmentation`. The specification now lists every recognized task.
- Labels 1.1.0 adds `labels:columns` for integer metadata fields, including
  lists of codes. `taco.validate()` reports codes missing from the label map.

### Changed

- The `scientific` namespace now belongs to the scientific extension. A dataset
  that used `scientific:` fields as its own namespace must follow the extension,
  and `taco.validate()` reports any other key.
- Labels 1.1.0 stores `Label(name, description)` objects instead of plain names
  for file codes. The published 1.0.0 schema remains available for existing datasets.

### Fixed

- Python `read_bytes` raises `ValueError` for an empty location or one that
  contains a NUL byte, instead of passing it to the core.

## 0.15.0 - 2026-11-27

### Added

- The `split` extension: `taco.extensions.sample.split.Split` stores each
  sample's partition in `split:split` as `train`, `validation`, `test` or
  `excluded`, and the writer counts them in `split:counts`.
- `consolidate` combines the collection summaries of its partitions, such as
  `extent` and `split:counts`.
- The `instrument` extension records file bands and embeds instrument metadata
  from the bundled AEOI catalogue.
- The `labels` extension maps file values to class names.
- The `ml` extension records model inputs and targets and owns the `ml` namespace.
- `read_bytes` in Python, R and Julia reads one file or a sequence of files as
  raw bytes, in input order. C API 3 adds `taco_read_bytes` and the `taco_bytes_*`
  functions.
- The JavaScript reader can read byte ranges from an asset. The playground uses
  them to render Rumi files through Rumi's JavaScript reader instead of
  downloading the whole file.

### Changed

- R and Julia `read` return rows in `taco:sample_index` order for one source
  too, as Python does. Before, only a source list was ordered.
- Built-ins now live under `taco.extensions.sample` or
  `taco.extensions.collection`. Sample fields cover samples, folders and files.
- STAC profiles use the same class in contracts and rows and fill a missing
  `centroid`. The old aliases and folder-specific models are gone.
- `Contract.extensions` is now `Contract.operations`.
- `Collection.extensions` records schema URLs. `validate` checks those schemas,
  and rewrites preserve declared built-in versions.
- Built-ins reserve their namespaces. STAC profiles reject extra fields.
- `jsonschema` is part of the `writer` extra.
- Two levels whose Parquet filenames are equal ignoring case, such as
  `children/a_/b` and `children/a/_b`, are a `ContractError`, and readers refuse
  a `COLLECTION.json` that declares them.
- `validate` reports every entry of `METADATA/` or of a TACOCAT folder that is
  not a level's Parquet file, such as `.DS_Store`, as `unexpected files`. With
  `check_data=True` it reads every ZIP payload to check its CRC-32, so it takes
  longer on a large archive.
- MajorTOM and Split are restricted to the `sample` level and cannot be optional.
  Extensions and models declare these rules with `__taco_levels__` and
  `__taco_nullable__`; the contract checks them when it is built.
- `partition_by` removes accents and replaces unsafe filename characters with
  `_`. Labels that collide, ignoring case, receive `-2`, `-3`, and so on.
- `Collection.from_json`, `validate`, and the core require UTF-8 JSON without
  NaN or Infinity and reject `COLLECTION.json` nested beyond 256 levels.
- R and Julia use UTC for DuckDB queries and disable extension installation.
  R can load an ICU extension already installed by DuckDB.
- The spec now requires `internal:offset` and `internal:size` at every ZIP and
  TACOCAT child level, matching the writer's existing output.
- Remote ZIP cache checks use the CoZIP integrity hash, with one small request
  per open.
- Source-list level relations number `internal:current_id` and
  `internal:parent_id` across sources, as TACOCAT does.
- Readers percent-encode paths appended to HTTP URLs in metadata requests and
  file locations.
- Variable sequence bounds are decimal integers without a sign, spaces or leading
  zeros, at most 2^53 - 1, in the writer and every reader. The prefix is checked
  through the names it produces, so `img.*[1,3].tif` is valid.
- `COLLECTION.json` may not repeat a key in an object or hold a number beyond the
  finite double range, such as `1e400`.
- The contract refuses types Parquet cannot store, such as `struct<>`, a decimal
  scale outside `0..precision`, `fixed_size_binary` below 1, and `decimal32` or
  `decimal64`, which used to become `decimal128`. Struct field names may not be
  blank, padded, or hold `:,<>[]()`.
- A level whose Parquet filename would exceed 255 bytes is refused when the
  contract is built.
- Values that a column type would change are refused: float16 or float32
  overflow, and sub-unit times, timestamps and durations.
- MajorTOM refuses a centroid outside `latitude_range` or `longitude_range`, or
  south of a grid's first row, and gives every other one the cell of the whole
  grid that contains it. Cells at the edge of a range can change.
- A source list accepts partitions whose `split:counts` differ and adds them up,
  as `consolidate` does.
- `export` ignores NULL, negative and out-of-range `taco:sample_index` values, and
  accepts HUGEINT and DECIMAL indices.
- Metadata row groups hold `row_group_size` rows instead of one batch each.
- JavaScript `read` and `readLevel` use the same filter rules, with one exception
  for 64-bit integers; the reader drops a stored `taco:sample_index` and rejects
  the collections the Python reader rejects. The package requires hyparquet 1.30
  or newer.

### Fixed

- A dataset path holding `[`, `]`, `?` or `*` no longer reads the Parquet files
  of another dataset, and a folder such as `id=7/` above a local dataset no
  longer replaces its `id` column.
- Processes that open the same remote source at once with an empty cache all
  succeed instead of failing to write the cache entry.
- A process forked after reading, such as a `DataLoader` worker, opens its own
  DuckDB connection instead of hanging on its parent's.
- The Python reader no longer tries to download DuckDB's ICU extension when it
  connects, so it reads offline.
- Julia tasks that make their first Taco call at the same time no longer
  deadlock.
- A folder whose name ends in `_` and holds another folder is readable: the core
  takes the levels from `COLLECTION.json` instead of reading them back from the
  Parquet filenames.
- `validate` opens every partition of a TACOCAT, validates it like a ZIP and
  checks the catalog rows, collection metadata and summaries against it; a
  missing partition is an error, no longer a warning. It also checks the CoZIP
  index offsets and sizes, the local headers against the central directory, the
  general purpose flags, the end of the archive, `extent`, child row order,
  `files` restrictions and MajorTOM codes, and reports up to 10 schema violations
  per extension. Missing internal columns, null relative paths and
  untransformable CRSs are reported instead of crashing.
- `consolidate` rejects archives outside `output` rather than writing `../`
  source paths.
- The next FOLDER append recovers after a writer is killed or loses power. It
  rolls back an unfinished metadata switch or completes a committed one.
- `Extent.union` no longer shifts coordinates. Like the ZIP writer, it breaks
  ties in favor of an interval that does not cross the antimeridian.
- R and Julia `sql()` results no longer depend on the host time zone, and R can
  use an installed ICU.
- A remote ZIP republished at the same URL and size no longer uses stale cached
  offsets.
- Open remote datasets keep a snapshot of their cached metadata until the process
  exits, so they and their `native_sql` keep working across cache rebuilds and
  evictions.
- Parent joins in a source list no longer mix rows from different sources.
- Remote FOLDER and TACOCAT names with spaces, `#` or `%` open, and GDAL opens
  their locations.
- A TACOCAT whose `taco:sources` lists a path with `..` is refused, and no
  location can leave the catalog directory or, in a FOLDER, `DATA/`.
- The long view keeps a child value whose field differs from an ancestor field
  only in letter case.
- `file://` sources give the locations of the local path they name, so GDAL
  opens them, and a percent-encoded `file://` URI opens at all.
- A source written two ways, such as `a.zip` and `./a.zip` or a `file://` URI,
  is refused as a repeat in Python, R and Julia, and a leading `~` is expanded
  in all three, `inspect` included.
- R and Julia merge source-list time ranges by instant, not as text.
- A variable sequence takes only the indices below its maximum in the core, so a
  fixed `img10.tif` beside `img*[1,3].tif` keeps its own column.
- A fork while another thread opens a local ZIP, or holds a cache or progress
  lock, no longer deadlocks the child.
- The ZIP writer no longer changes the process umask, which raced with other
  threads, and new FOLDER datasets follow the umask instead of 0700.
- Publishing with `overwrite=False` works where the file system has no hard
  links.
- A FOLDER append switches `METADATA/` in one step where the system can swap
  two directories, so it is never missing.
- With `TACO_CACHE_REFRESH`, GeoEnrich downloads its index once per process
  instead of once per batch.
- A NaN inside a list no longer looks like a value that depends on other rows.
- The Pydantic path of `taco.Level` and a contract built from a mapping apply
  the same type, name and extension checks as the other paths, and malformed
  input raises TACO errors instead of raw Python exceptions.
- `consolidate` matches partition columns by name, so a partition that stores
  its columns in another order no longer swaps or rejects their values.
- JavaScript requests reject on failure without crashing Node, and failed level
  loads can be retried. Filters handle nulls, Dates, arrays and column names with
  dots, and row ranges select stored rows before filtering. Level URLs of FOLDER
  and TACOCAT are encoded, levels holding only folders are read, long rows are
  ordered by sample and structure, and the playground shows no location for
  folder rows.
- JavaScript asset reads detect archive size or ETag changes, keep cached bytes
  private, bound oversized HTTP responses, and handle chunked or encoded full
  responses without losing range-read concurrency.
- Rumi previews bound total decode work, remain cancellable with cached files,
  adapt their crop to the decode budget, and handle Sentinel-2 band suffixes,
  polar grids and unsupported map footprints.

### Removed

- `taco.metadata`, with `Split`, `Scaling`, `Labels`, `Optical`, `Publications`
  and `SplitStrategy`. Define a Pydantic model or pass a mapping in your own
  namespace instead.
- `taco.DerivedMetadata`; use `taco.Extension`.
- `taco:derived`, `Contract(..., derived=...)` and the readers' `derived` field.
  Removing `taco_dataset_derived` raises the C API version to 3.

## 0.14.2 - 2026-09-29

### Added

- ZIP writers can combine `partition_by` and `partition_size` to split each metadata group by size.

## 0.14.1 - 2026-09-28

### Fixed

- Local ZIP metadata remains available after `fork` and while using generated SQL.

## 0.14.0 - 2026-09-28

### Changed

- `GeoEnrich` now caches and revalidates the MajorTOM index.
- Built-in extensions skip the redundant row-independence check.
- Local ZIP metadata now uses temporary storage instead of the cache.
- The default cache limit is 5 GiB.

## 0.13.2 - 2026-09-28

### Changed

- `workers > 1` builds partitions in processes instead of threads. The
  collection must be picklable, and scripts need an
  `if __name__ == "__main__":` guard.
- `add()` validates each sample once and is about twice as fast.
- Rumi percentiles use counting for narrow integer ranges and partial selection
  for wider ranges.

### Fixed

- Rumi percentiles no longer wrap on integer files that span most of their
  type's range.
- Mapping-based `Rumi` extensions can be reconstructed from their normalized
  `stats` attribute, including through `dataclasses.replace`. Byte strings now
  fail with the expected `stats` type error instead of being read as sequences
  of integers.
- A failed or interrupted parallel partition build terminates the other workers
  instead of waiting for their current partitions to finish.

## 0.13.0 - 2026-09-28

### Changed

- `taco.extensions.Rumi` stores each statistic as its own `double` column.
  `stats=True` stores `rumi:minimum`, `rumi:maximum`, `rumi:mean`,
  `rumi:stddev`, `rumi:p2` and `rumi:p98` over the whole array, and a list
  such as `stats=["mean", "mean_b10", "p98_t0_b3"]` selects bands and time
  steps. A mapping selects different statistics for each structure declaration,
  while omitted files get none. `rumi:stats` and its counts are gone. Datasets
  that store the old field must be rebuilt.
- `Rumi(nodata=...)` is gone; statistics exclude only non-finite values.
- Wide reads carry each Rumi statistic next to its file, such as
  `dem.rumi::mean`.
- `taco.Level` reserves the `rumi` metadata namespace for
  `taco.extensions.Rumi`; serialized mapping contracts accept validated Rumi
  fields.
- The viewer does not show Rumi statistics in its metadata panel. SQL still
  reads them.

## 0.12.1 - 2026-09-27

### Added

- The viewer filters its samples with SQL on laptops and desktops. The query
  reads `dataset` or `sample`, and the point limit applies to the samples it
  returns. DuckDB loads alongside the sample metadata.
- The viewer accepts Source Cooperative product pages and Hugging Face dataset,
  tree and file pages as dataset URLs.
- The JavaScript `cacheLevel` resolves with the cached Parquet bytes.

### Changed

- The ZIP writer reuses the asset sizes that `add()` already measures when it
  plans the archive, so planning no longer stats every data file a second
  time. This requires cozip 2026.9.27 or newer.

## 0.12.0 - 2026-09-26

### Changed

- `pip install taco-eo` installs only the reader: cffi, DuckDB, Arrow and tqdm.
  Writing, validation, export, consolidation and the built-in metadata models
  need `pip install 'taco-eo[writer]'`.
- Spatial and STAC store grids without derived `geometry` or `bbox`. `centroid` is a
  float32 `{lon, lat}` struct. Datasets using the previous profiles must be rebuilt.
- Grid footprints use half-pixel edge precision. Invalid CRS domains and grids wider
  than one turn are rejected.
- Metadata uses stronger ZSTD compression and per-column encoding selection.
- Generated columns and relations keep structure paths. Quote relations containing
  `/` in SQL. Parquet filenames remain unchanged.

### Added

- `taco.Encoding` provides Parquet encoding hints for model and extension fields.

### Fixed

- Names that differ only by case are rejected for portable reads.

## 0.11.0 - 2026-09-25

### Changed

- `Contract(metadata=...)` takes a list of `taco.Level` objects.
  `taco.MetadataSchema` is removed; replace `taco.MetadataSchema(a, b)` with
  `[a, b]`. An empty list is the same as no metadata.
- `Collection` accepts metadata as keyword groups, such as
  `labels=taco.metadata.collection.Labels(...)` or `poi={"category": "volcano"}`.
  Replace `metadata=taco.CollectionMetadata(a=A, b=B)` with `a=A, b=B`.
  All parameters are keyword-only. `collection.metadata` holds the groups as
  JSON values; `to_dict()` returns an independent copy. `Collection.replace()`
  and `taco.export()` replace whole groups by name; `None` removes a group.
- The spatial and temporal profiles follow STAC. `temporal` stores `datetime`
  or an inclusive `start_datetime`/`end_datetime` range, `spatial` stores the
  EPSG:4326 `geometry` footprint and its `bbox`, and `stac` stores both. A
  sample supplies its footprint, or its grid as `proj_code`, `proj_shape` and
  `proj_transform` in the STAC `proj:transform` order, and the writer computes
  the footprint and bounding box, splitting a footprint at the antimeridian.
  The writer also stores `centroid`: the exact grid center, or the centroid of
  the footprint when the sample has no grid.
- `ISpatial`, `ISTAC` and `taco.extensions.Temporal` are removed, together
  with the `crs`, `tensor_shape`, `geotransform`, `time_start`, `time_end` and
  `time_middle` fields. Pass `geometry=` to `STAC` or `Spatial`
  for an irregular footprint, and declare `temporal=taco.metadata.sample.Temporal`.
- The collection `extent` covers the sample bounding boxes instead of their
  centroids.
- `taco.validate` checks every row of a profile against its rules.
- The Python reader rejects datasets written with the previous profiles, as a
  contract error that names the missing fields. They must be rebuilt.
- The `antimeridian` extra is removed.

### Added

- `taco.extensions.Rumi(header=False)` stores `rumi:stats` without the
  `rumi:header` column, so wide reads carry no `::header` column for those
  files. `header` defaults to `True`, and disabling both `header` and `stats`
  is an error. The setting is stored with the extension configuration.

## 0.10.3 - 2026-09-24

### Added

- `GeoEnrich` defaults to the public 10 km MajorTOM index on Source Cooperative,
  providing its enrichment variables without an Earth Engine account. Earth
  Engine remains available explicitly with `backend="earthengine"`.

## 0.10.2 - 2026-09-23

### Changed

- Filtered `dataset` queries resolve file columns only for matching samples
  instead of pivoting every file in the dataset.
- Python exports rebuild samples in bounded batches and restrict TACOCAT
  origin lookups to the selected samples.
- R and Julia datasets reuse their native handles across reads and SQL
  queries.
- Remote directory datasets validate cached metadata files concurrently.

## 0.10.1 - 2026-09-23

### Changed

- `taco.export()` now requires a SQL query. The query may select rows from any
  dataset relation, while the export always writes complete samples.
- Python datasets reuse their native handles across SQL queries.

### Fixed

- Python exports resolve TACOCAT partitions correctly when the source is the
  release root rather than the `.tacocat` directory.

## 0.10.0 - 2026-09-23

### Changed

- `Dataset.sql()` exposes one `dataset` relation with the same wide sample
  shape returned by `read()`. Raw metadata levels remain available by name.
- `read(files=...)` is the ordered projection of `dataset` for the selected
  structure declarations.

### Removed

- The `data` and `files` SQL relations. Queries can select generated file
  columns from `dataset` or inspect hierarchy levels directly.

## 0.9.1 - 2026-09-23

### Changed

- Maintenance release with no user-facing changes.

## 0.9.0 - 2026-09-23

### Added

- Samples carry a required `id`, passed as `taco.Sample(id=...)` and stored in
  the `id` column of `sample.parquet`. It must be unique across the dataset and
  its TACOCAT partitions; the row position stays the physical identity.
- `MajorTOM` takes `extra`, a mapping of name to distance, so one extension
  produces several codes in its namespace, such as a cell id and a coarser code
  for `partition_by`.

### Changed

- Every contract declares a non-empty `taco:structure`. Single-file datasets
  use one fixed leaf instead of `taco:structure: null`.
- Variable sequences require at least one file, so their lower bound must be
  one or greater.
- Dataset identity no longer includes `dataset_version`. A path ending in
  `.zip` selects a ZIP container and every other path selects a folder.
- Nested list, struct, and map values preserve their nullability in contract
  type names.
- TACOCAT assigns global row identifiers and exposes the sample row position
  as `taco:sample_index` in every public reader view.
- R and Julia expose SQL over the same `data`, `files`, and metadata-level
  relations as Python.
- Python, R, and Julia share the same high-level `read(source, files)` and
  `inspect(source, query)` operations.

### Fixed

- `export()` dropped the sample `id` when subsetting.
- Writers and validators now reject missing, blank, or duplicate sample ids.
- `MajorTOM` preserves fractional distances and records the parameters that
  determine its grid in `COLLECTION.json`.
- Remote FOLDER and TACOCAT cache entries revalidate every metadata object
  before reuse. Appends and removed metadata levels invalidate the cache.
- Source-list index selection is applied after assigning global
  `taco:sample_index` values.
- Passive profile values are checked against canonical field nullability when
  samples are added instead of failing during Parquet serialization.
- The `files` relation orders effective metadata by qualified field name.

## 0.8.2 - 2026-09-18

### Changed

- Package descriptions use one wording across the core, Python, R, Julia, and
  JavaScript packages.
- `@asterisk-labs/taco` follows the TACO version, starting at 0.8.2, and
  replaces the npm 1.0.0 release.

## 0.8.1 - 2026-09-18

### Changed

- Wide reads now use `{file}::location` for calculated file locations and
  `{file}::header` for Rumi headers. The second colon keeps these names separate
  from regular metadata such as `image:location`. Nested paths use `__` in the
  JavaScript reader too, matching the other readers.
- `tasks` is optional in `COLLECTION.json`. When present it must still list at
  least one task. `Collection(tasks=...)` defaults to `None`, and the core,
  Python, R, Julia, and JavaScript readers accept collections without it.
- `MajorTOM` codes start with `MT`, for example `MT10km_0770U_0395R`.
- `GeoEnrich` writes physical units (mm per year, degrees Celsius, soil scale
  factors applied) and returns `null` where the source has no data instead of
  zero. Population comes from GPW v4.11 in people per km2 and is 0 over water
  and Antarctica.

### Fixed

- The JavaScript reader prefixes remote FOLDER file locations with `/vsicurl/`,
  matching the core reader.
- `GeoEnrich` samples on a fixed EPSG:4326 grid, so a value no longer depends
  on which other variables are requested with it.
- `GeoEnrich` descriptions name the real sources and units, the 2020 human
  modification epoch is read directly, and failed Earth Engine requests are
  retried.

## 0.8.0 - 2026-09-15

### Added

- `Dataset.read(files=...)` provides the complete wide sample table, while
  `Dataset.sql(query)` provides partial access through `data`, `files`, and
  named raw level relations.
- `export()` writes the samples of a ZIP, FOLDER, or TACOCAT, local or remote,
  as a new dataset. `samples` is a PyArrow-compatible table, normally selected
  from the `data` SQL relation. Keyword arguments replace fields of the
  collection, such as `id` or `description`; the rest is inherited. The subset
  keeps the contract and recomputes its extent. Without `samples` it
  converts a FOLDER to ZIP or merges a TACOCAT into one dataset. The data is
  copied through Karu, so a small dataset can be cut from a large one on
  Hugging Face, S3, or Source Cooperative while downloading only the payload
  files belonging to its selected samples.
- Remote reads and exports report download progress in interactive terminals.
  Python exports also report copy progress, and writers retain their explicit
  `progress=True` option.
- The metadata cache has readable dataset-based entry names, a configurable
  `TACO_CACHE_SIZE` limit, and least-recently-opened eviction.

### Changed

- Concrete remote datasets trust their cached metadata until
  `TACO_CACHE_REFRESH=1` is set, while mutable version manifests are read again
  so changes to `taco:default_version` remain visible. Local archives are
  invalidated by size and modification time.
- Wide columns replace `/` in structural paths with the reversible `__`
  separator, for example `before/B02.tif` becomes `before__B02.tif`.
- Python `read()` now accepts only `source` and `files`; row filtering and raw
  level access use `Dataset.sql()`.
- Python `read()` orders rows by their sample key and aggregates file locations
  before joining the sample metadata.
- The low-level SQL inspector is named `taco.reader.inspect.native_sql()`;
  the unused legacy `read_table()` helper was removed.

### Fixed

- `export()` rejects sample keys that do not exist and refuses unsafe
  `internal:relative_path` or `internal:source_file` values before using them
  as paths.
- `files` includes a nullable `path` column for datasets whose structure is
  null, and empty native transfers no longer leave progress bars open.
- Writers accept a collection version such as `2.0.0` as a FOLDER directory,
  `export(overwrite=True)` replaces an existing TACO output, and trailing SQL
  line comments no longer break `Dataset.sql()` query wrapping.
- `taco.reader.inspect` is available directly after `import taco` instead of
  depending on another module having imported it first.

## 0.7.0 - 2026-09-15

### Added

- A C++ reader core shared by Python, R, and Julia opens local and remote ZIP,
  FOLDER, and TACOCAT datasets through Karu and generates DuckDB SQL for their
  metadata.
- Versioned dataset roots resolve `taco.json` in one read, use its embedded
  collection, select the declared default version, and expose immutable
  releases directly.
- Python `export()` can write selected samples from a local ZIP, FOLDER, or
  TACOCAT while preserving the contract and recomputing collection summaries.
- The JavaScript reader recognizes suffixless CoZIP archives and preserves
  transport errors while probing ambiguous URLs.

### Changed

- Python, R, and Julia use the native reader instead of loading the published
  `cozip` DuckDB extension. HTTP, S3, GCS, Azure, Hugging Face, and Source
  Cooperative use the same transport path.
- The R source package carries synchronized TACO and Karu source trees rather
  than depending on a source checkout at build time.
- Native archives, Python wheels, Julia artifacts, and R packages are built by
  the cross-platform release workflow.
- `read(layout="long", files=...)` keeps only the selected structural files.

### Fixed

- Remote directory probes preserve authentication, TLS, server, and network
  errors instead of reporting every failure as a missing collection.
- Windows builds use the system certificate store, keep DLL permissions, and
  normalize manifest paths in R and Julia.
- R stops the native transport before unloading, avoiding process-exit hangs
  on Windows toolchains.

### Removed

- The `COZIP_EXTENSION` environment variable; the native core owns container
  access in every binding.

## 0.6.3 - 2026-09-13

### Fixed

- `GeoEnrich` now receives the complete metadata level before applying the
  same globally sorted, concurrent Earth Engine batching used by Taco v2.

## 0.6.2 - 2026-09-13

### Removed

- Writer-time extension graphs and operational configuration are no longer
  serialized as `taco:derived` in `COLLECTION.json`. The active contract keeps
  them only in memory while `run()` computes the declared metadata columns.

## 0.6.1 - 2026-09-13

### Changed

- Rename the standalone `SAC`, `ISAC`, and `TAC` APIs and namespaces to the
  explicit `Spatial`/`spatial`, `ISpatial`/`ispatial`, and
  `Temporal`/`temporal` names. `STAC` and `ISTAC` are unchanged.

## 0.6.0 - 2026-09-13

### Added

- Distinct `SAC`, `ISAC`, and `TAC` metadata profiles for regular spatial,
  irregular spatial, and temporal-only samples. `STAC` and `ISTAC` remain the
  combined spatial-temporal profiles.
- `MajorTOM` and `GeoEnrich` accept a qualified `centroid` dependency, allowing
  them to compose with any spatial profile without copying columns.

## 0.5.1 - 2026-09-13

### Fixed

- `GeoEnrich` once again batches and spatially orders Earth Engine requests,
  groups products by reducer, fills masked numeric values with zero, and
  resolves administrative raster codes to human-readable country, state, and
  district names using lookup tables shipped in the wheel.
- GeoEnrich numeric outputs are rounded explicitly to their declared
  `float32` representation before strict contract validation.

## 0.5.0 - 2026-09-13

### Added

- `Extension` and `ExtensionContext` provide one writer-time metadata API for
  operations with validated sample inputs, declared outputs, dependencies, and
  access to local assets. Extensions are explicitly attached to a metadata
  level and run in dependency order.
- Explicit `taco.extensions.STAC()` and `ISTAC()` operations derive centroids
  and temporal midpoints during `writer.run()`. `MajorTOM` composes with STAC
  through its `stac:centroid` dependency regardless of declaration order.
- `taco.extensions.Rumi()` stores the canonical binary `rumi:header` for local
  `.rumi` assets and can calculate named per-band `rumi:stats`.

### Changed

- Active STAC and ISTAC metadata can run at sample or folder scope according
  to their configured input model.
- Development and release checks exercise real Rumi and antimeridian runtimes
  instead of silently skipping those integrations.

### Removed

- `metadata.asset.Raster` and `RasterStats`. Their manually repeated shape,
  dtype, resolution, and positional statistics duplicated format metadata and
  did not inspect raster assets.

## 0.4.0 - 2026-09-10

### Added

- `@asterisk-labs/taco` 1.0.0, a standalone JavaScript reader for TACO v3
  FOLDER, ZIP, and TACOCAT datasets over HTTP. It supports raw-level reads,
  wide and long layouts, sample and file selection, semantic filters,
  reader-calculated `taco:location` values, and targeted payload range reads.
- A browser TACO viewer backed by the JavaScript reader and the public
  TACO/Rumi fixtures. It maps STAC and ISTAC centroids, navigates the Parquet
  hierarchy for each sample, presents the dataset-wide contract separately,
  and provides copy, download, and Rumi-read actions for payloads.

### Changed

- Python, R, and Julia now expose only the `location` reader argument. Stored
  `cozip:location` and `taco:location` values remain protected and are never
  surfaced as trusted locations.
- The project README now presents all four language bindings and links to the
  viewer, specification, package registries, and release checks.
- Python release checks enforce formatting, linting, strict typing, warnings,
  and branch coverage before building and publishing artifacts.

## 0.3.0 - 2026-09-08

### Changed

- Python, R, and Julia now share `open_dataset()` and `read()`. An open dataset
  exposes its sources, collection, and contract in each language.
- STAC once again represents regular raster chunks with `tensor_shape` and a
  six-value GDAL `geotransform`; it no longer stores a WKB footprint on every
  sample. ISTAC is now a distinct irregular-geometry model instead of an alias
  of STAC. Both retain centroid-based collection summaries, and metadata levels
  must choose one of the two profiles.
- The reader keeps one DuckDB connection per thread.
- Collection and nested sample values are validated before writing.
- Python checks now cover formatting, strict typing, warnings and branch
  coverage.
- The writer internals now follow the build flow explicitly (`core`, `archive`,
  `folder`, `metadata_tables`, and `staging`) and use descriptive class and
  method names. STAC/ISTAC definitions moved to `metadata.spatiotemporal`,
  while `metadata.sample` remains a compatible import facade.

### Removed

- The unused `staging_dir` writer option and `writer.ARCHIVE_SUFFIX` constant.

## 0.2.0 - 2026-09-04

### Changed

- The package is laid out as subpackages: `taco.contract` for the contract
  vocabulary, `taco.writer` for the two writers and `taco.reader` for metadata
  access, with `tacocat` and `validate` beside them. The top level exports ten
  names, down from thirty-eight; everything else is imported from the
  subpackage that owns it.
- `COLLECTION.json` records only the fields the caller declares. Nothing is
  inferred from field names, so the writer no longer guesses an extent from
  `stac:centroid` or `time_start`, and `_extent.py`, `auto_extent`,
  `ExtentSpec`, `compute_extent` and `wkb_bounds` are gone. STAC is not part
  of the core. A TACOCAT still reports the union of its partition extents.
- Archives use `.zip`. The profile byte at offset zero is authoritative; the
  filename extension carries no format meaning. Outputs are extensionless or
  end in `.zip`; any other suffix is rejected.
- Reading a dataset is the `cozip` DuckDB extension's job. `open_dataset`,
  `TacoDataset` and `vsi_subfile` are gone from the top-level API;
  `taco.reader` forwards to the extension and builds no VSI paths itself. The
  old Python mapping covered four URL schemes and the C++ one covers seven,
  so the two had already drifted.
- The ZIP writer now delegates layout planning and serialization to cozip's
  native TACO ABI through `cozip._taco.plan()` / `write()` instead of driving
  the low-level entry API itself. Archive names, priority ordering, padding
  placement and post-write verification are enforced in C. Local source and
  output paths may contain Unicode.
- `Contract`, `Collection` and the writers raise `taco.errors.*`
  exceptions (`ContractError`, `SampleError`, `CollectionError`,
  `WriterError`, ...). They still subclass `ValueError` / `RuntimeError`.
- Metadata levels without fields may be omitted from `Contract(metadata=...)`
  and from `Sample(metadata=...)`.
- `internal:relative_path` is written in `collection.parquet` too (the sample
  index), matching the normative text of spec section 7.2.
- Lossy value conversions (floats into integer fields, bytes into strings,
  ISO strings into timestamps) are rejected at `add()` time.

### Added

- `taco:structure = null` datasets (one file per sample) in every container.
- Inline `bytes` assets, materialized into the staging directory on `add()`.
- `FolderWriter` / `open_folder()` for FOLDER mode with `append=True` and
  optional hard links.
- Partitioned builds (`partition_size`, `partition_by`) producing
  `<stem>_partNNNN.zip` / `<stem>_<value>.zip` plus a `.tacocat` directory;
  `consolidate()` to build a TACOCAT from existing archives.
- An internal metadata view for ZIP, FOLDER and TACOCAT, used by
  `consolidate` and `validate`.
- `validate()` for structural and contract checks across all three containers.
- Type specification parser supporting `timestamp[unit, tz]`, `list<...>`,
  `struct<...>`, `map<...>`, `decimal128(p, s)`, `fixed_size_list<...>`.
- `parse_size()` and file-name sanitizing for partitioned builds.

### Fixed

- `overwrite=False` uses an atomic no-replace publication step, so a file
  created by another process during the build is left untouched.

### Removed

- Direct use of `cozip.profile()` and the entry-based `cozip_plan` /
  `cozip_finalize` calls.

## 0.1.0 - 2026-09-02

- First prototype: `Contract`, `Asset`, `Sample`, `Collection`, staged
  `TacoWriter` producing profile-2 `.tacozip` archives.
