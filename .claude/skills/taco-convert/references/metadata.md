# Automatic extensions and the metadata review

[SKILL.md](../SKILL.md#automatic-extensions) says which extensions to add and when.
This file gives the declarations, the edge cases, and how to inspect the metadata.

## Declarations

```python
from taco.extensions.sample.geoenrich import GeoEnrich
from taco.extensions.sample.majortom import MajorTOM
from taco.extensions.sample.stac import STAC, Spatial, Temporal

# A location and a date
taco.Level("samples", stac=STAC, majortom=MajorTOM(dist_km=10), geoenrich=GeoEnrich(), ...)
# A location and no date
taco.Level("samples", spatial=Spatial,
           majortom=MajorTOM(dist_km=10, centroid="spatial:centroid"), geoenrich=GeoEnrich(), ...)
# A date and no location
taco.Level("samples", temporal=Temporal, ...)
```

Each sample gives its location and its date, and the writer derives the rest:

```python
STAC(proj_code="EPSG:32630", proj_shape=(src.height, src.width),
     proj_transform=tuple(src.transform)[:6], datetime=when)    # a grid with a code
STAC(geometry=outline_wkb, datetime=when)                       # a grid without one, or coordinates
```

`proj_code` takes `AUTHORITY:CODE` only. For a projection without a code, give the
footprint in longitude and latitude (`where` in the example;
[storage.md](storage.md#projections)). `when` is a `datetime` in UTC. `Spatial` takes
the same fields without the date.

- **`MajorTOM(dist_km=10)`.** GeoEnrich's default backend, `majortom-index`, joins
  on the 10 km cell code. With MajorTOM's default 100 km grid the build fails with
  `MajorTOM index has no row for 'MT100km_...'`.
- **`centroid="spatial:centroid"`.** MajorTOM reads `stac:centroid` by default. With
  `Spatial` the contract fails without it.
- **Source Coop only.** `GeoEnrich()` reads the MajorTOM index on Source Coop; do
  not use `backend="earthengine"`. The first build downloads the index (about
  175 MB) into the TACO cache. Without network access, a build without GeoEnrich
  (the example's `--no-geoenrich`) is a trial: build again with it before
  publishing. MajorTOM works offline.
- **Credit.** Each GeoEnrich column names the product it comes from, and the index is
  published under CC BY 4.0. Credit both in the description.

## Edge cases

| Case | What to do |
| --- | --- |
| A centroid beyond 84 degrees north or 80 degrees south | The MajorTOM index has no cells there and the build fails. Leave GeoEnrich out and say why in the description: one of the two cases where it stays out. Beyond 85 degrees MajorTOM refuses the centroid too: give it `latitude_range=(-90, 90)` |
| Only some samples have a date | The profile follows what every sample has (`spatial`, or none). The dates go to a nullable field of their own, `acquisition:datetime`, which the check compares |
| Only some samples have a location | The profile follows what every sample has (`temporal`, or none), each Rumi file keeps its grid, and MajorTOM and GeoEnrich stay out: the other case |
| The files of a sample sit on different grids | The profile takes the grid of the first file in `ml:inputs`. Every Rumi file keeps its own grid, and the check compares each |

## Reviewing the metadata

Write the few samples into `<id>.partial` and open them as a user would:

```python
dataset = taco.open_dataset("<id>.partial/<id>.zip")
for level, fields in dataset.contract.metadata.items():
    for name, field in fields.items():
        print(level, name, field.type, field.description or "NO DESCRIPTION")
print(dataset.read().slice(0, 3).to_pylist())
```

| Point | What shows it | How to fix it |
| --- | --- | --- |
| Level | A value equal in every row of the release's own index (count it there, not in the few samples written) | Move it to the collection; the check reads it from `dataset.collection` |
| Type | `string` for a number or a date, or `timestamp[us]` without `UTC` | Annotate `float`, `int` or `bool`, and `Annotated[datetime, pa.timestamp("us", tz="UTC")]` for times |
| Description | Empty, or without a unit or a source | `Field(description="Cloud cover in percent, from index.csv")` |
| Namespace | A field for users in `release:`, or one namespace that mixes topics | One namespace per topic: `scene:`, `quality:`, `acquisition:` |
| Empty or constant | A column of your own that is null in every row, or holds one value across the release | Move it to the collection, so that the check can still rebuild the index |
| Codes | An integer column whose values are classes | `Labels(columns={"scene:landcover": {1: Label("forest"), 2: Label("water")}})` |
| Unit | A number with a unit, such as a regression target, with the unit only in its description | `Values(columns={"scene:cloud_cover": Column(unit="%")})` |

Each pass writes the samples again, runs `taco.validate` and inspects them. Stop when
a pass changes nothing, or after the third, and tell the user what is left.
