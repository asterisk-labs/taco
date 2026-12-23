# Extensions

Built-ins live under `taco.extensions.sample.<name>` for metadata levels and
`taco.extensions.collection.<name>` for `COLLECTION.json`.

A sample extension may take producer input, generate columns, or both. The writer
runs its operation during `run()`, after assets are local. Collection extensions
store dataset-level metadata in `COLLECTION.json`.

`Collection.extensions` stores the JSON Schema URL of every extension in use.
Built-ins are inferred from their namespaces (`stac`, `spatial`, `temporal`, `rumi`,
`majortom`, `geoenrich`, `split`, `instrument`, `labels`, `ml`, `scientific`,
`annotation`, `values`). Pass `extensions=[schema_url, ...]` for another
published extension. Under `https://asterisk.coop/taco/spec/extensions/`, only
bundled identifiers are accepted. New 4.0.0 datasets use current versions.
Split 2.0.0 (`.../split/v2.0.0/schema.json`) is keyed on `samples`. Split 1.0.0
is valid only in a TACO 3.0.0 dataset; `collection.replace()` upgrades it to 2.0.0.

The dependency graph and runtime configuration exist only in the Python contract.
`COLLECTION.json` stores the resulting columns and semantic collection metadata, not
extension descriptors. A dataset read back therefore has `contract.operations == {}`.

Built-ins live in `taco/extensions/_builtin/<name>/`. Each package keeps its code and
`schema.json` together and exposes `MODELS` plus an optional `check_dataset`.
The modules under `taco.extensions.sample` and `taco.extensions.collection` only
re-export the public classes. `contract/extension_registry.py` records each name,
version and namespace without importing writer dependencies.

To add one, create its `_builtin` package, register it, add the public re-export and
publish the matching schema and example under `docs/spec/extensions/`.

## Built-in extensions

| Extension | Requires | Stores | Scope |
| --- | --- | --- | --- |
| `stac.Spatial` | `spatial:geometry` or the `proj_` grid fields | `spatial:centroid` | sample |
| `stac.STAC` | `stac:geometry` or the `proj_` grid fields, plus time | `stac:centroid` | sample |
| `rumi.Rumi(header=True, stats=False, files=None)` | nothing | `rumi:header` and optional statistics. `files` selects `.rumi` rows when a level also has other files | sample |
| `MajorTOM(dist_km=100, extra=(), latitude_range=(-85, 85), longitude_range=(-180, 180), sep="_", centroid="stac:centroid")` | the centroid field | `majortom:code` plus one per extra grid; a centroid outside either range, or south of a grid's first row, fails its sample, and every other one gets the cell of the whole grid that contains it (edges go south and west) | sample |
| `GeoEnrich(variables=None, backend="majortom-index", scale_m=5120, batch_size=250, max_concurrency=8, centroid="stac:centroid", code="majortom:code", index_url=...)` | the 10 km MajorTOM code by default; the centroid field for `earthengine` | one column per variable | sample |
| `split.Split` (the class) | nothing | `split:split`: `train`, `validation`, `test` or `excluded`, at the `samples` level only; summarized as `split:counts` with all four keys | sample |
| `split.Strategy(strategy=...)` | `split=Split` at the `samples` level | `split:strategy`: `random`, `stratified`, `manual`, `other`, `none` or `unknown`; optional, how the partitions were made | collection |
| `collection.instrument.Instrument(files=..., instruments=...)` | nothing | `instrument:files` from the producer; `instrument:instruments` (AEOI records with only the used bands) and `instrument:catalogue` from the writer | collection |
| `collection.labels.Labels(files=..., columns=..., legends=...)` | nothing | Maps file or integer column codes to `Label`; `nodata` marks codes without ground truth. `legends` identifies their published source with `Legend(name, version=None, url=None)`. Requires files or columns; `validate()` checks stored column codes | collection |
| `collection.ml.ML(inputs=..., targets=..., names=..., tasks=...)` | nothing | `ml:inputs` and `ml:targets`: structure declarations or metadata fields; inputs, targets or both (an unlabelled set gives inputs only), with no entry in both lists. Optional `ml:names` gives every entry a short name (letters, digits, underscores); optional `ml:tasks` gives an entry's task, listed in `tasks`, or a field holding each sample's task | collection |
| `collection.scientific.Scientific(doi=..., citation=..., publications=...)` | nothing | Stores a dataset DOI, a dataset citation, and publication citations with optional DOIs and BibTeX entries; at least one is required | collection |
| `collection.annotation.Annotation(columns=...)` | nothing | `annotation:columns` describes each geometry field's format, pixel or normalized coordinates, reference file, optional class field and rotated-box angle convention. A variable sequence uses one row per file at its level | collection |
| `collection.values.Values(files=...)` | nothing | `values:files` lists each file's bands in order, with scale, offset, unit, nodata and optional `quantity`. Band names must match Instrument when both list a file. For files listed by Labels, put nodata codes in Labels and omit `quantity` | collection |

An extension or Pydantic model may declare `__taco_levels__` to restrict its levels
(empty means any level), and `__taco_nullable__ = False` to require a value in
every row. `taco.Level` checks both rules when building the contract. MajorTOM
and Split allow only `samples` and cannot be optional; invalid declarations raise
`ContractError`.

The same profile class is used in a level and its rows. `Spatial` and `STAC` fill a
missing `centroid`; `Temporal` has no operation. `STAC | None` makes the whole group
optional. Extra fields belong in another namespace.

```python
class Quality(BaseModel):
    cloud_cover: float

taco.Level("samples", stac=taco.extensions.sample.stac.STAC, quality=Quality)
```

A subclass that adds a field fails with `STAC metadata at level 'samples' has fields
the STAC extension does not define ['cloud_cover']; store them in your own
namespace`. Every built-in must be bound to the namespace it owns: `STAC must use
metadata namespace 'stac', got 'st'`, and likewise `majortom` and `geoenrich`.

### Parquet encodings

Use `Annotated[T, taco.Encoding(name)]` on model fields or
`taco.Encoding(name).metadata` on extension fields. Names are `dictionary`, `plain`,
`byte_stream_split`, and `delta`. Without a hint, the writer tests 10,000 rows. The
choice is per file and not stored. Explicit encoding options take precedence. ZSTD
defaults to level 9; strings use `DELTA_LENGTH_BYTE_ARRAY` for hyparquet compatibility.

### Centroids and footprints

The extensions derive only a float32 `centroid`. `grid_footprint`, `grid_bbox`, and
`grid_bboxes` derive footprints or bounds on demand with half-pixel edge precision.
The writer and validator reject unknown CRSs, grids wider than one turn, and grids
outside their CRS domain.

### Rumi

`Rumi` requires a local `.rumi` asset on each row it reads. It reads every row
unless `files` is set. It gets the canonical header from
`rumi.info(source=...)`. Producers must never construct it. Bind the extension
as `rumi=`. No other group may use that namespace.

`stats` decodes each asset and stores one nullable `double` column per statistic:
`minimum`, `maximum`, `mean`, `stddev` (population), `p2` and `p98` (linear
interpolation). `stats=True` stores the six over the whole array: every band and, in a
Cube, every time step. A list selects exactly those columns, each optionally
restricted with `_b<band>`, `_t<time>` or `_t<time>_b<band>`, zero-based without
leading zeros:

```python
taco.extensions.sample.rumi.Rumi(stats=True)                                  # rumi:mean, rumi:p98, ...
taco.extensions.sample.rumi.Rumi(stats=["mean", "mean_b10", "p98_t0_b3"])
taco.extensions.sample.rumi.Rumi(stats={
    "rumi/image.rumi": ["mean", "p98"],
    "rumi/cube.rumi": ["mean_t0", "p98_t0_b3"],
})
```

The simple boolean, string, and list forms configure every `.rumi` file at the level.
A mapping is bound at the `sample` or `sample/...` level that owns the assets and uses complete
structure declarations as keys. Its values may be `True`, a statistic name, or a
non-empty list of names. Omit a declaration to store no statistics for that file. A
variable sequence key is the declaration itself, such as `rumi/image*[1,4].rumi`.

The Parquet level contains the union of those columns and uses null where a statistic
does not apply. The serialized field records its applicable declarations in `files`,
so wide readers only place that statistic beside the right file.

A level may also hold other files or folders. `files` lists its `.rumi`
declarations. The extension reads only those rows. Other rows have null Rumi
fields. `rumi:header` and each statistic declare their applicable `files`.
The header is nullable. A per-file `stats` mapping may name only declarations
in `files`.

```python
taco.extensions.sample.rumi.Rumi(stats=["mean"], files=["scene/image.rumi"])  # beside scene/photo.jpg
```

Non-finite values are excluded, booleans count as 0 and 1, and complex values are
rejected; a selection without valid values is null. `Rumi` has no `nodata` parameter;
dataset-specific masking belongs in another extension. Errors include `Rumi statistic
'mean_t0' needs a Cube, but 'x.rumi' is an Image`, `Rumi statistic 'p2_b2' reads band
2, but 'x.rumi' has 2 bands`, `the Rumi extension requires one local asset for every
metadata row`, `the Rumi extension only accepts .rumi assets, got 'x.tif'`, and `the
Rumi extension requires 'taco-eo[rumi]'`.

After each `{file}::location`, the reader emits `{file}::header` when declared and
the applicable `{file}::<statistic>` columns. No other field is valid in the reserved
`rumi` namespace.

### MajorTOM and GeoEnrich

`MajorTOM` assigns the spherical grid cell containing each centroid, at `dist_km`
kilometres, plus one column per `extra` grid. An extra grid may not be called `code`,
may not contain `:`, and needs a positive distance. `sep` must contain no
alphanumerics.

`GeoEnrich` attaches elevation, climate, soil, population, and administrative
variables through one of two backends. The default `majortom-index` backend joins
the sample's 10 km MajorTOM identifier against
`https://data.source.coop/major-tom/index/global.parquet`; it needs no Earth Engine
account. Use `MajorTOM(dist_km=10)` before it, or set `code=` to another metadata
field containing those identifiers.

Set `backend="earthengine"` explicitly to sample every centroid. That backend needs
`earthengine-api`: `GeoEnrich requires earthengine-api; install taco-eo[geoenrich]`.
Both extensions default to `centroid="stac:centroid"`; point them at
`spatial:centroid` when the level uses the Spatial profile. The value must match
`[a-z][a-z0-9_]*:centroid`.

The index is downloaded once into the cache and revalidated against the origin on each
build; `TACO_CACHE_REFRESH` downloads it again.

`GeoEnrich` buffers its complete level. Collection metadata always records the backend
in `geoenrich:backend`. With `majortom-index` it also records the index in
`geoenrich:index_url`, and with `earthengine` it records no index URL.

## Writing an extension

```python
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, ClassVar

import pyarrow as pa
from taco import Extension, ExtensionContext


@dataclass(frozen=True)
class Area(Extension):
    """Area of each sample grid, in square CRS units."""

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"sample"})

    @property
    def requires(self) -> tuple[str, ...]:
        return ("stac:proj_shape", "stac:proj_transform")

    @property
    def fields(self) -> pa.Schema:                     # unqualified; the namespace is added
        return pa.schema([pa.field("units2", pa.float64(), nullable=True,
                                   metadata={b"description": b"Grid area in square CRS units"})])

    def configuration(self) -> Mapping[str, Any]:      # active writer contract only
        return {}

    def collection_metadata(self) -> Mapping[str, Any]:  # stored in COLLECTION.json
        return {}

    def run(self, context: ExtensionContext) -> Mapping[str, Sequence[Any]]:
        shapes = context.columns["stac:proj_shape"]
        transforms = context.columns["stac:proj_transform"]
        # A row that supplied only a footprint has no grid.
        return {"units2": [None if s is None else abs(s[0] * s[1] * (t[0] * t[4] - t[1] * t[3]))
                           for s, t in zip(shapes, transforms)]}


taco.Level("samples", stac=taco.extensions.sample.stac.STAC, area=Area())
```

If `area` is a published format extension rather than a private user namespace, pass
its JSON Schema identifier to `Collection(extensions=[...])`.

### Contract rules

- `requires` names **fully qualified** fields, which may come from another group or
  another extension's output. `fields` names **unqualified** fields, which the writer
  prefixes with the group's namespace. At least one output field is mandatory.
- `input_model` is optional; return a Pydantic model to also accept producer values.
  A name appearing in both must use the same Arrow type: `extension output
  'rumi:header' has type binary, but its input model declares string`.
- `run` receives one batch: `context.level`, `context.columns` (every column present
  in those rows, by qualified name) and `context.assets` (the local `Path` of each
  row's asset, or `None`). It must return exactly its declared field names, each a
  sequence of the same length as the batch.
- `__taco_complete_level__ = True` buffers the whole level instead of flushing per
  batch, for an operation that needs every row at once.

### Row independence

Output must depend only on its own row. On the first useful batch of each level the
writer re-runs the extension on row 0 alone and compares; a mismatch raises:

```
extension group 'area' depends on the other rows of its batch; it runs once per
batch, so a value that aggregates across samples belongs in a collection summary
```

This exists because `batch_size` would otherwise change the stored data. A dataset-wide
value belongs in a `CollectionSummary`.

### Dependency resolution

The writer sorts extensions by their `requires`, so declaration order does not matter.
Three failures are contract errors:

```
extensions at 'samples' require missing fields ['stac:centroid']
extensions at 'samples' contain a dependency cycle
extensions at 'samples' produce a field more than once
```

Runtime failures are sample errors: a non-mapping return, wrong field names
(`extension group 'area' returned ['area'], expected ['units2']`), a wrong row count, or
a value that will not coerce (`invalid extension output 'area:units2' at 'samples': ...`).

### Configuration versus collection metadata

`configuration()` records how the group was set up in the live contract descriptor;
it is descriptive and, per the note above, is not written to disk. `collection_metadata()` returns parameters that change what a stored
column **means**, and the writer promotes them to qualified keys in `COLLECTION.json`
under the group's namespace. `MajorTOM(dist_km=100)` stores `majortom:dist_km: 100`,
so an append with `dist_km=50` is refused rather than mixing two grid sizes in one
column. Operational settings (batch size, workers, credentials, temporary paths) must
never be stored.

Two extensions declaring the same collection key with different values raise
`extensions declare conflicting collection metadata 'majortom:dist_km'`, and a
collection value that contradicts an active extension raises `collection metadata
'majortom:dist_km' conflicts with the active extension`.

## Collection summaries

A `CollectionSummary` is a streaming reducer attached to a metadata model through
`__taco_summaries__`. It declares `field` (the `COLLECTION.json` key it writes) and
`requires` (unqualified field names read from its own namespace), and implements
`update(columns)`, `finish()` and `close()`. The writer feeds it every batch, including
rows copied during an append, and writes `finish()` into the collection; returning
`None` removes the key. A value the producer supplied is replaced. Each ZIP partition
summarizes its own rows; the partitioned writer summarizes all rows for its TACOCAT,
and `consolidate` combines separately written partitions with the classmethod
`merge(values)` (union for `extent`, sum for `split:counts`). `consolidate` reads
partitions without their models, so it only combines built-in summaries; a custom
summary must be equal in every partition or the partitions are rejected.

`_SpatialExtent` and `_SpatioTemporalExtent` use each row's `bbox`, `geometry`, or grid.
They stream longitude intervals to disk; `longitude_cover` omits the widest gap to
handle the antimeridian without loading the table.

## Instrument

For each declared file, `Instrument(files=...)` lists compatible instruments
and bands in file order. Each instrument must define every band listed for that file.
Sentinel-1 (`CSAR_S1A` through `CSAR_S1D`) uses polarization names such as `VV`
and `VH`. A mixed stack uses `[{"band": ..., "instruments": [...]}]` in file order
(Instrument 1.1.0). Known IDs resolve against the bundled AEOI catalogue. Use
`instruments=...` for new IDs or AEOI entries without bands. Pass an `Instrument`
model so the writer resolves known records. Refresh the catalogue with
`python tools/update_aeoi.py`.

## ML

`ML` records the files and metadata fields a model reads and predicts. A metadata
field must occur at only one contract level. Use the `split` extension for train,
validation, test and excluded samples. `names` maps every entry to a short name
(`{"s1.tif": "sar", "label.tif": "flood"}`): letters, digits and underscores,
starting with a letter, and no name twice. Name all entries or none.
When `tasks` lists several, `tasks` maps an input or target to the one it serves
(`{"change.tif": "change-detection"}`), or to a metadata field that holds each
sample's task, a string or one per item of a list entry (`{"qa:question": "qa:task",
"qa:answer": "qa:task"}`). A task named directly must be in the collection's `tasks`.
