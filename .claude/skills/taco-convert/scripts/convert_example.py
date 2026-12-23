"""Convert a small release to TACO and check that the release can be rebuilt from it.

The script makes up the release, so it runs anywhere:

    release/
        index.csv              id, date, split, cloud_cover
        images/<id>.tif        4-band uint16 GeoTIFF, nodata 0, scale 0.0001, one tag
        masks/<id>.tif         uint8 class codes, nodata 255 = not labelled
        photos/<id>.jpg        a JPEG preview
        README.txt
        LICENSE

The last scene is on a projection without an EPSG code, which Rumi stores as PROJJSON.
The writer adds the STAC profile, the 10 km MajorTOM cell and the GeoEnrich variables
of that cell to every sample. The check recomputes the STAC profile from each image and
leaves MajorTOM and GeoEnrich alone, since they are not in the release.

The container is written to example-scenes.partial/ and renamed to example-scenes/ once
the check passes. The check collects every difference, writes them to check.json beside
the container and exits 1 if there is any. self_test.py shows that it catches them.

Run:    python convert_example.py <new directory> [--no-geoenrich]
Needs:  taco-eo[rumi] 0.19 or later, rumi-eo 0.36 or later, rasterio, pyproj, pillow.
        The first run downloads the MajorTOM index (about 175 MB) into the TACO cache.
        --no-geoenrich runs without network, for trials only: publish a container
        built with GeoEnrich.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import UTC, datetime, time
from pathlib import Path

import geozl
import numpy as np
import pyproj
import rasterio
import rumi
import shapely
from PIL import Image
from pydantic import BaseModel, Field
from rasterio.enums import MaskFlags
from rasterio.transform import Affine

import taco
from taco.extensions.collection.instrument import Instrument
from taco.extensions.collection.labels import Label, Labels
from taco.extensions.collection.ml import ML
from taco.extensions.collection.values import Band, Column, Values
from taco.extensions.sample.geoenrich import GeoEnrich
from taco.extensions.sample.majortom import MajorTOM
from taco.extensions.sample.rumi import Rumi
from taco.extensions.sample.split import Split, Strategy
from taco.extensions.sample.stac import STAC

DECODE_FLOOR_MBPS = 1500.0  # see references/storage.md
SPLITS = {"train": "train", "val": "validation", "test": "test"}
BANDS = ["B2", "B3", "B4", "B8"]


# Albers equal-area on the GRS80 ellipsoid with no datum, so no EPSG code matches it.
NO_CODE = "+proj=aea +lat_0=40 +lon_0=-3 +lat_1=37 +lat_2=43 +x_0=500000 +y_0=4400000 +ellps=GRS80 +units=m +no_defs"


def make_release(root: Path, last_crs: str = NO_CODE) -> None:
    rng = np.random.default_rng(0)
    for folder in ("images", "masks", "photos"):
        (root / folder).mkdir(parents=True)
    rows = []
    for i, split in enumerate(["train", "train", "train", "val", "test", "test"]):
        name = f"scene_{i:03d}"
        transform = Affine(10, 0, 500_000 + 2_560 * i, 0, -10, 4_400_000)
        ramp = np.linspace(200, 3000, 256 * 256).reshape(256, 256)
        image = (ramp + rng.normal(0, 40, (4, 256, 256))).clip(1, 10_000).astype("uint16")
        image[:, :8, :8] = 0  # a nodata corner
        mask = (image[3] > image[2]).astype("uint8")
        mask[:8, :8] = 255
        crs = "EPSG:32630" if i < 5 else last_crs
        profile = {"driver": "GTiff", "height": 256, "width": 256, "crs": crs, "transform": transform}
        with rasterio.open(
            root / "images" / f"{name}.tif", "w", count=4, dtype="uint16", nodata=0, compress="deflate", **profile
        ) as sink:
            sink.write(image)
            sink.update_tags(PROCESSING_BASELINE="05.09")
            sink.scales = (0.0001,) * 4  # reflectance = value * 0.0001
        with rasterio.open(root / "masks" / f"{name}.tif", "w", count=1, dtype="uint8", nodata=255, **profile) as sink:
            sink.write(mask, 1)
        rgb = (image[[2, 1, 0]].transpose(1, 2, 0) / 3000 * 255).clip(0, 255).astype("uint8")
        Image.fromarray(rgb).save(root / "photos" / f"{name}.jpg", quality=85)
        rows.append([name, f"2024-0{i + 1}-15", split, f"{rng.uniform(0, 40):.2f}"])
    with (root / "index.csv").open("w", newline="") as sink:
        writer = csv.writer(sink)
        writer.writerow(["id", "date", "split", "cloud_cover"])
        writer.writerows(rows)
    (root / "README.txt").write_text("A made-up release for the TACO conversion example.\n")
    (root / "LICENSE").write_text("Creative Commons Attribution 4.0 International (CC BY 4.0)\n")


class Scene(BaseModel):
    cloud_cover: float = Field(description="Cloud cover of the scene in percent, from index.csv")


class ReleaseSample(BaseModel):
    """What the check needs to rebuild index.csv exactly."""

    split: str = Field(description="The split name as index.csv writes it")
    row: int = Field(description="Line of the sample in index.csv, from 0 after the header")
    cloud_cover: str = Field(description="cloud_cover exactly as index.csv prints it")


class ReleaseFile(BaseModel):
    """Facts of each release file that no TACO field holds, kept for the check."""

    path: str = Field(description="Path of the file in the release")
    tags: str | None = Field(
        description="GDAL metadata as JSON: the tags of every domain, and each band's description, unit, scale "
        "and offset"
    )
    nodata: float | None = Field(description="The nodata value the file sets, or null if it sets none")
    crs_wkt: str | None = Field(
        description="The file's projection as WKT, or null when Rumi stored the EPSG code the file names"
    )


def choose_recipe(array: np.ndarray) -> str:
    """Return the smallest lossless recipe that decodes at DECODE_FLOOR_MBPS or faster,
    or the fastest one if none does."""
    results = list(geozl.profile(array, prior=None, reps=3))
    fast = [r for r in results if r["decode_mbps"] >= DECODE_FLOOR_MBPS]
    if not fast:
        return max(results, key=lambda r: r["decode_mbps"])["graph"]
    return max(fast, key=lambda r: (r["ratio"], r["decode_mbps"]))["graph"]


def named_code(wkt: str) -> int | None:
    """Return the EPSG code written in the projection itself, or None. to_epsg() and
    to_authority() are no use here: they return the closest code, even one on another datum."""
    ident = pyproj.CRS.from_wkt(wkt).to_json_dict().get("id") or {}
    return ident.get("code") if ident.get("authority") == "EPSG" else None


def kept_text(stored: int | str, wkt: str) -> str | None:
    """Return release:crs_wkt. It is None when Rumi stored the EPSG code the file names, and the
    file's WKT otherwise, because a code or PROJJSON keeps the projection but not the names its
    authors wrote."""
    return None if isinstance(stored, int) and stored == named_code(wkt) else wkt


def gdal_text(src: rasterio.DatasetReader) -> str:
    """Return, as JSON, the GDAL metadata that no TACO field holds: the tags of every domain
    and each band's description, unit, scale and offset."""

    def tags(b: int = 0) -> dict:  # skip DERIVED_SUBDATASETS: GDAL fills it with the file's path
        return {"": src.tags(b)} | {
            ns: src.tags(b, ns=ns) for ns in src.tag_namespaces(b) if ns != "DERIVED_SUBDATASETS"
        }

    bands = [
        {"tags": tags(b), "description": src.descriptions[b - 1], "unit": src.units[b - 1]}
        | {"scale": src.scales[b - 1], "offset": src.offsets[b - 1]}
        for b in src.indexes
    ]
    return json.dumps({"tags": tags(), "bands": bands}, sort_keys=True)


def write_rumi(path: Path, source: Path, bands: list[str], date: str, recipes: dict) -> dict:
    """Store one GeoTIFF losslessly as Rumi and return the facts the metadata needs."""
    with rasterio.open(source) as src:
        array = src.read()
        facts = {
            "crs": src.crs,
            "transform": tuple(src.transform)[:6],
            "shape": (src.height, src.width),
            "tags": gdal_text(src),
            "point": src.tags().get("AREA_OR_POINT") == "Point",
            "nodata": src.nodata,
        }
    if path.name not in recipes:  # chosen once per file kind
        recipes[path.name] = choose_recipe(array)
    frames = rumi.frames(array, "b (row h) (col w) -> row col (b h w)", tile_size=512)
    for frame in frames:
        graph = rumi.geozl.graph(frame.data, recipes[path.name])
        frame.compressed = rumi.geozl.compress(frame.data, graph=graph)
    # rasterio gives the transform of the pixel corners even for a PixelIsPoint file, whose
    # transform, in GeoTIFF and in Rumi, is that of the pixel centres (GDAL RFC 33).
    centres = Affine(*facts["transform"]) * Affine.translation(0.5, 0.5)
    rumi.write(
        path,
        frames,
        bands=bands,
        time=[date],
        crs=facts["crs"],
        transform=tuple(centres)[:6] if facts["point"] else facts["transform"],
        pixel_is_point=facts["point"],
    )
    facts["crs_wkt"] = kept_text(rumi.info(source=str(path)).crs, facts["crs"].to_wkt())
    return facts


def where(image: dict, date: datetime) -> STAC:
    """Return the sample's STAC profile. proj_code only takes an EPSG code, so a grid without
    one is described by its outline in longitude and latitude; the Rumi file keeps the grid."""
    code = image["crs"].to_authority()
    same = code and pyproj.CRS.from_user_input(":".join(code)) == pyproj.CRS.from_wkt(image["crs"].to_wkt())
    if same:
        return STAC(
            proj_code=":".join(code), proj_shape=image["shape"], proj_transform=image["transform"], datetime=date
        )
    height, width = image["shape"]
    corners = [Affine(*image["transform"]) * xy for xy in ((0, 0), (width, 0), (width, height), (0, height))]
    outline = shapely.segmentize(shapely.Polygon(corners), 500.0)
    to_lonlat = pyproj.Transformer.from_crs(image["crs"].to_wkt(), "EPSG:4326", always_xy=True)
    lonlat = shapely.transform(outline, lambda xy: np.column_stack(to_lonlat.transform(xy[:, 0], xy[:, 1])))
    return STAC(geometry=shapely.to_wkb(lonlat), datetime=date)


def convert(release: Path, output: Path, scratch: Path, geoenrich: bool = True) -> Path:
    """Write the container and return its path."""
    # GeoEnrich joins on 10 km MajorTOM cells, so MajorTOM needs dist_km=10 (references/metadata.md).
    derived = {"stac": STAC, "majortom": MajorTOM(dist_km=10)}
    if geoenrich:
        derived["geoenrich"] = GeoEnrich()
    contract = taco.Contract(
        structure=["image.rumi", "mask.rumi", "photo.jpg"],
        metadata=[
            taco.Level("samples", **derived, split=Split, scene=Scene, release=ReleaseSample),
            taco.Level("sample", rumi=Rumi(files=["image.rumi", "mask.rumi"]), release=ReleaseFile),
        ],
    )
    description = (
        "Six made-up Sentinel-2 scenes with a water mask and a preview picture. A TACO repackaging "
        "of the example release that convert_example.py writes. processing:baseline is the Sentinel-2 "
        "processing baseline, from the PROCESSING_BASELINE tag of every image."
    )
    if geoenrich:
        description += (
            " The geoenrich columns come from the MajorTOM index (https://source.coop/major-tom/index, "
            "CC BY 4.0) and from the product that each column names."
        )
    collection = taco.Collection(
        contract=contract,
        id="example-scenes",
        title="Example Sentinel-2 scenes with water masks",
        description=description,
        licenses=["CC-BY-4.0"],
        providers=[{"name": "The example's authors", "roles": ["producer", "licensor"]}],
        keywords=["sentinel-2", "water", "segmentation", "example"],
        tasks=["semantic-segmentation"],
        ml=ML(inputs=["image.rumi"], targets=["mask.rumi"]),
        split=Strategy(strategy="unknown"),
        instrument=Instrument(files={"image.rumi": {"instruments": ["MSI_S2A", "MSI_S2B"], "bands": BANDS}}),
        values=Values(
            files={
                "image.rumi": [Band(b, scale=0.0001, nodata=0, quantity="surface-reflectance") for b in BANDS],
                # The preview is a stretched 8-bit picture: no scale gives reflectance back.
                "photo.jpg": [Band(name, quantity="rendered") for name in ("red", "green", "blue")],
            },
            columns={"scene:cloud_cover": Column(unit="%")},
        ),
        labels=Labels(
            files={"mask.rumi": {0: Label("land"), 1: Label("water"), 255: Label("not labelled", nodata=True)}}
        ),
        processing={"baseline": "05.09"},  # the same PROCESSING_BASELINE tag in every image
    )
    recipes: dict[str, str] = {}
    with (release / "index.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    with taco.open_writer(collection, str(output), overwrite=True) as writer:
        for position, row in enumerate(rows):
            name = row["id"]
            work = scratch / name
            work.mkdir(parents=True, exist_ok=True)
            image = write_rumi(work / "image.rumi", release / "images" / f"{name}.tif", BANDS, row["date"], recipes)
            mask = write_rumi(work / "mask.rumi", release / "masks" / f"{name}.tif", ["class"], row["date"], recipes)

            def facts(path: str, raster: dict | None = None) -> taco.Metadata:
                return taco.Metadata(
                    release=ReleaseFile(
                        path=path,
                        tags=raster["tags"] if raster else None,
                        crs_wkt=raster["crs_wkt"] if raster else None,
                        nodata=raster["nodata"] if raster else None,
                    )
                )

            writer.add(
                taco.Sample(
                    id=name,
                    assets=[
                        taco.Asset(work / "image.rumi", path="image.rumi", metadata=facts(f"images/{name}.tif", image)),
                        taco.Asset(work / "mask.rumi", path="mask.rumi", metadata=facts(f"masks/{name}.tif", mask)),
                        # A JPEG is lossy: decoding it and storing the pixels could not give
                        # the file back, so its bytes are stored as they are.
                        taco.Asset(
                            release / "photos" / f"{name}.jpg", path="photo.jpg", metadata=facts(f"photos/{name}.jpg")
                        ),
                    ],
                    metadata=taco.Metadata(
                        stac=where(image, datetime.fromisoformat(row["date"]).replace(tzinfo=UTC)),
                        split=Split(split=SPLITS[row["split"]]),
                        scene=Scene(cloud_cover=float(row["cloud_cover"])),
                        release=ReleaseSample(split=row["split"], row=position, cloud_cover=row["cloud_cover"]),
                    ),
                )
            )
        return Path(writer.run().path)


SKIPPED = {
    "README.txt": "documentation, not data; its content is in the collection description",
    "LICENSE": "the licence text; the licence is in licenses",
}
# Where each file of a sample lives in the release, so a file swapped between samples is caught.
LAYOUT = {"image.rumi": "images/{}.tif", "mask.rumi": "masks/{}.tif", "photo.jpg": "photos/{}.jpg"}


def size(path: Path) -> int:
    """Bytes of a file, or of every file under a directory (a partitioned container)."""
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else path.stat().st_size


def same_number(a: float | None, b: float | None) -> bool:
    """Equal, with None equal to None and NaN equal to NaN."""
    return a == b or (a is not None and b is not None and bool(np.isnan(a) and np.isnan(b)))


def check(release: Path, container: Path) -> dict:
    """Compare the container with the release and return a report. The check collects every
    difference instead of stopping at the first, and uses no assert, so python -O changes nothing."""
    problems: list[str] = []

    def expect(same: bool, where: str, what: str) -> None:
        if not same:
            problems.append(f"{where}: {what}")

    report = taco.validate(str(container))
    expect(report.ok, "taco.validate", str(report))
    dataset = taco.open_dataset(str(container))
    samples = dataset.read().to_pylist()
    files = dataset.sql('SELECT * FROM "sample"').to_pylist()
    declared = dataset.collection.to_dict()
    # TACO writes a NaN nodata as the text "nan".
    values = {
        name: [None if band.get("nodata") is None else float(band["nodata"]) for band in bands]
        for name, bands in declared["values:files"].items()
    }
    gains = {
        name: [(band.get("scale", 1.0), band.get("offset", 0.0)) for band in bands]
        for name, bands in declared["values:files"].items()
    }
    names = {name: entry["bands"] for name, entry in declared["instrument:files"].items()}
    no_truth = {
        name: {float(code) for code, label in codes.items() if label.get("nodata")}
        for name, codes in declared["labels:files"].items()
    }
    seen: set[str] = set()

    by_sample = {s["taco:sample_index"]: s for s in samples}
    for row in files:
        sample = by_sample[row["internal:parent_id"]]
        leaf = row["internal:relative_path"].split("/", 1)[1]
        name = row["release:path"]
        original = release / name
        location = sample[f"{leaf}::location"]
        seen.add(name)
        expect(name == LAYOUT[leaf].format(sample["id"]), name, f"is not the {leaf} of sample {sample['id']}")
        if not original.is_file():
            expect(False, name, "in the container but not in the release")
        elif leaf.endswith(".rumi"):
            stored = rumi.read(location, sample[f"{leaf}::header"])
            info = rumi.info(source=taco.read_bytes(location))
            with rasterio.open(original) as src:
                expected = src.read()
                wkt = src.crs.to_wkt()
                # Byte for byte: a NaN payload or the sign of a zero is a difference too.
                same = (stored.dtype, stored.shape, stored.tobytes()) == (
                    expected.dtype,
                    expected.shape,
                    expected.tobytes(),
                )
                expect(same, name, "values differ")
                internal = any(MaskFlags.per_dataset in flags for flags in src.mask_flag_enums)
                expect(not internal, name, "has an internal mask, which Rumi does not store")
                expect(list(info.bands) == names.get(leaf, list(info.bands)), name, "band names differ from instrument")
                expect(
                    info.pixel_is_point == (src.tags().get("AREA_OR_POINT") == "Point"), name, "pixel is point differs"
                )
                # Rumi stores a code when the projection equals it ignoring axis order, so compare the same way.
                same_crs = pyproj.CRS.from_user_input(info.crs).equals(wkt, ignore_axis_order=True)
                expect(same_crs, name, "the projection differs")
                expect(row["release:crs_wkt"] == kept_text(info.crs, wkt), name, "release:crs_wkt is wrong")
                corners = src.transform  # Rumi holds the centres when the file is PixelIsPoint
                stated = corners * Affine.translation(0.5, 0.5) if info.pixel_is_point else corners
                expect(tuple(info.transform) == tuple(stated)[:6], name, "the transform differs")
                if leaf == "image.rumi":  # recompute the STAC profile from the file
                    grid = {"crs": src.crs, "transform": tuple(src.transform)[:6], "shape": src.shape}
                    given = where(grid, sample["stac:datetime"])
                    for key in ("proj_code", "proj_shape", "proj_transform", "geometry"):
                        value = sample[f"stac:{key}"]
                        value = tuple(value) if isinstance(value, list) else value
                        expect(value == getattr(given, key), name, f"stac:{key} differs")
                expect(row["release:tags"] == gdal_text(src), name, "the tags or band descriptions differ")
                if leaf == "image.rumi":
                    baseline = src.tags().get("PROCESSING_BASELINE")
                    expect(declared.get("processing:baseline") == baseline, name, "processing:baseline differs")
                # release:nodata must equal the file's nodata. In a values file the declared nodata
                # must match it too; in a labels file it must be a code that labels marks as nodata.
                expect(same_number(row["release:nodata"], src.nodata), name, "release:nodata differs")
                if leaf in no_truth:
                    marked = src.nodata is None or src.nodata in no_truth[leaf]
                    expect(marked, name, f"nodata {src.nodata} is not a code that labels marks nodata")
                else:
                    found, stated = [src.nodata] * src.count, values.get(leaf, [None] * src.count)
                    same = len(found) == len(stated) and all(map(same_number, found, stated))
                    expect(same, name, f"nodata {found} != {stated} in values")
                    # A scale or offset the file sets must be the declared one; a file that sets none passes.
                    found, wanted = (
                        list(zip(src.scales, src.offsets, strict=True)),
                        gains.get(leaf, [(1.0, 0.0)] * src.count),
                    )
                    same = len(found) == len(wanted) and all(
                        f in ((1.0, 0.0), d) for f, d in zip(found, wanted, strict=True)
                    )
                    expect(same, name, f"scale and offset {found} differ from values")
            # index.csv has dates without a time of day, so Rumi must hold the date itself.
            same = info.time_kind == "instant" and list(info.time) == [sample["stac:datetime"].date()]
            expect(same, name, "the date differs")
        else:
            expect(taco.read_bytes(location) == original.read_bytes(), name, "the bytes differ")

    # Rebuild index.csv from the metadata and compare bytes.
    rebuilt = io.StringIO(newline="")
    writer = csv.writer(rebuilt)
    writer.writerow(["id", "date", "split", "cloud_cover"])
    for s in sorted(samples, key=lambda s: s["release:row"]):
        writer.writerow([s["id"], s["stac:datetime"].date().isoformat(), s["release:split"], s["release:cloud_cover"]])
        # The typed fields must agree with the raw text kept to rebuild the index.
        same = s["split:split"] == SPLITS[s["release:split"]] and s["stac:datetime"].time() == time()
        same = same and same_number(s["scene:cloud_cover"], float(s["release:cloud_cover"]))
        expect(same, s["id"], "split:split, scene:cloud_cover or a midnight stac:datetime differ from index.csv")
    index = release / "index.csv"
    same = index.is_file() and rebuilt.getvalue().encode() == index.read_bytes()
    expect(same, "index.csv", "differs when rebuilt, or is missing")
    seen.add("index.csv")

    # Every file of the release is either compared or skipped with a reason.
    everything = {p.relative_to(release).as_posix() for p in release.rglob("*") if p.is_file()}
    unaccounted = sorted(everything - seen - set(SKIPPED))
    expect(not unaccounted, "release", f"files neither compared nor skipped: {unaccounted}")
    release_bytes = sum((release / name).stat().st_size for name in everything)
    return {
        "ok": not problems,
        "problems": problems,
        "compared": len(seen & everything),
        "skipped": SKIPPED,
        "container_over_release": round(size(container) / release_bytes, 3),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Convert a made-up release to TACO and check it 1:1.")
    parser.add_argument("work", type=Path, help="a new or empty directory")
    parser.add_argument(
        "--no-geoenrich", action="store_true", help="leave GeoEnrich out to run without network, for trials only"
    )
    args = parser.parse_args()
    if args.work.exists() and any(args.work.iterdir()):
        parser.error(f"{args.work} is not empty")
    partial = args.work / "example-scenes.partial"
    make_release(args.work / "release")
    container = convert(
        args.work / "release", partial / "example-scenes.zip", args.work / "scratch", not args.no_geoenrich
    )
    result = check(args.work / "release", container)
    (partial / "check.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    if not result["ok"]:
        sys.exit(1)
    partial.rename(args.work / "example-scenes")
