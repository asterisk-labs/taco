"""Convert a small release to TACO and check that the release can be rebuilt from it.

The release is made up here so that the script runs anywhere:

    release/
        index.csv              id, date, split, cloud_cover
        images/<id>.tif        4-band uint16 GeoTIFF, nodata 0, one tag
        masks/<id>.tif         uint8 class codes, 255 = not labelled
        photos/<id>.jpg        a JPEG picture
        README.txt

Run:  python convert_example.py <work directory>
Needs: taco-eo[writer,rumi], geozl, rasterio, pillow.
"""

from __future__ import annotations

import csv
import io
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import geozl
import numpy as np
import rasterio
import rumi
import taco
from PIL import Image
from pydantic import BaseModel
from rasterio.transform import Affine
from taco.extensions.collection.instrument import Instrument
from taco.extensions.collection.labels import Label, Labels
from taco.extensions.collection.ml import ML
from taco.extensions.collection.values import Band, Values
from taco.extensions.sample.rumi import Rumi
from taco.extensions.sample.split import Split, Strategy
from taco.extensions.sample.stac import STAC

DECODE_FLOOR_MBPS = 1500.0   # see references/storage.md
SPLITS = {"train": "train", "val": "validation", "test": "test"}
BANDS = ["B2", "B3", "B4", "B8"]


# ---------------------------------------------------------------- the release
def make_release(root: Path) -> None:
    rng = np.random.default_rng(0)
    for folder in ("images", "masks", "photos"):
        (root / folder).mkdir(parents=True)
    rows = []
    for i, split in enumerate(["train", "train", "train", "val", "test", "test"]):
        name = f"scene_{i:03d}"
        transform = Affine(10, 0, 500_000 + 2_560 * i, 0, -10, 4_400_000)
        ramp = np.linspace(200, 3000, 256 * 256).reshape(256, 256)
        image = (ramp + rng.normal(0, 40, (4, 256, 256))).clip(1, 10_000).astype("uint16")
        image[:, :8, :8] = 0                                    # a nodata corner
        mask = (image[3] > image[2]).astype("uint8")
        mask[:8, :8] = 255
        profile = {"driver": "GTiff", "height": 256, "width": 256, "crs": "EPSG:32630", "transform": transform}
        with rasterio.open(root / "images" / f"{name}.tif", "w", count=4, dtype="uint16",
                           nodata=0, compress="deflate", **profile) as sink:
            sink.write(image)
            sink.update_tags(PROCESSING_BASELINE="05.09")
        with rasterio.open(root / "masks" / f"{name}.tif", "w", count=1, dtype="uint8", **profile) as sink:
            sink.write(mask, 1)
        rgb = (image[[2, 1, 0]].transpose(1, 2, 0) / 3000 * 255).clip(0, 255).astype("uint8")
        Image.fromarray(rgb).save(root / "photos" / f"{name}.jpg", quality=85)
        rows.append([name, f"2024-0{i + 1}-15", split, f"{rng.uniform(0, 40):.2f}"])
    with (root / "index.csv").open("w", newline="") as sink:
        writer = csv.writer(sink)
        writer.writerow(["id", "date", "split", "cloud_cover"])
        writer.writerows(rows)
    (root / "README.txt").write_text("A made-up release for the TACO conversion example.\n")


# ---------------------------------------------------------------- conversion
class Scene(BaseModel):
    """Fields of the release's index that describe a sample."""
    cloud_cover: float


class ReleaseSample(BaseModel):
    """What the 1:1 check needs and no TACO field holds, per sample."""
    split: str            # the publisher's own split name
    row: int              # position in index.csv
    cloud_cover: str      # the number exactly as index.csv prints it


class ReleaseFile(BaseModel):
    """What the 1:1 check needs and no TACO field holds, per file."""
    path: str             # path of the file in the release
    tags: str | None      # the GeoTIFF's own tags, as JSON


def choose_recipe(array: np.ndarray) -> str:
    """Lossless recipes that decode at DECODE_FLOOR_MBPS or faster: the smallest.
    If none is that fast: the fastest."""
    results = list(geozl.profile(array, prior=None, reps=3))
    fast = [r for r in results if r["decode_mbps"] >= DECODE_FLOOR_MBPS]
    if not fast:
        return max(results, key=lambda r: r["decode_mbps"])["graph"]
    return max(fast, key=lambda r: (r["ratio"], r["decode_mbps"]))["graph"]


def write_rumi(path: Path, source: Path, bands: list[str], date: str, recipes: dict) -> dict:
    """Store one GeoTIFF as Rumi, losslessly, and return what the release file says."""
    with rasterio.open(source) as src:
        array = src.read()
        facts = {"crs": src.crs.to_epsg(), "transform": tuple(src.transform)[:6],
                 "shape": (src.height, src.width), "tags": src.tags()}
    if path.name not in recipes:                       # chosen once per file kind
        recipes[path.name] = choose_recipe(array)
    frames = rumi.frames(array, "b (row h) (col w) -> row col (b h w)", tile_size=512)
    for frame in frames:
        graph = rumi.geozl.graph(frame.data, recipes[path.name])
        frame.compressed = rumi.geozl.compress(frame.data, graph=graph)
    rumi.write(path, frames, bands=bands, time=[date], crs=facts["crs"], transform=facts["transform"])
    return facts


def convert(release: Path, output: Path, scratch: Path) -> None:
    contract = taco.Contract(
        structure=["image.rumi", "mask.rumi", "photo.jpg"],
        metadata=[
            taco.Level("samples", stac=STAC, split=Split, scene=Scene, release=ReleaseSample),
            taco.Level("sample", rumi=Rumi(files=["image.rumi", "mask.rumi"]), release=ReleaseFile),
        ],
    )
    collection = taco.Collection(
        contract=contract,
        id="example-scenes",
        description="Six made-up Sentinel-2 scenes with a water mask and a preview picture.",
        licenses=["CC-BY-4.0"],
        providers=[{"name": "The example's authors", "roles": ["producer", "licensor"]}],
        tasks=["semantic-segmentation"],
        ml=ML(inputs=["image.rumi"], targets=["mask.rumi"]),
        split=Strategy(strategy="unknown"),
        instrument=Instrument(files={"image.rumi": {"instruments": ["MSI_S2A", "MSI_S2B"], "bands": BANDS}}),
        values=Values(files={"image.rumi": [
            Band(b, scale=0.0001, nodata=0, quantity="surface-reflectance") for b in BANDS]}),
        labels=Labels(files={"mask.rumi": {
            0: Label("land"), 1: Label("water"), 255: Label("not labelled", nodata=True)}}),
    )
    recipes: dict[str, str] = {}
    with (release / "index.csv").open(newline="") as source:
        rows = list(csv.DictReader(source))
    with taco.open_writer(collection, str(output), overwrite=True) as writer:
        for position, row in enumerate(rows):
            name = row["id"]
            work = scratch / name
            work.mkdir(parents=True, exist_ok=True)
            image = write_rumi(work / "image.rumi", release / "images" / f"{name}.tif",
                               BANDS, row["date"], recipes)
            mask = write_rumi(work / "mask.rumi", release / "masks" / f"{name}.tif",
                              ["class"], row["date"], recipes)

            def facts(path: str, tags: dict | None = None) -> taco.Metadata:
                return taco.Metadata(release=ReleaseFile(
                    path=path, tags=json.dumps(tags, sort_keys=True) if tags else None))

            writer.add(taco.Sample(
                id=name,
                assets=[
                    taco.Asset(work / "image.rumi", path="image.rumi",
                               metadata=facts(f"images/{name}.tif", image["tags"])),
                    taco.Asset(work / "mask.rumi", path="mask.rumi",
                               metadata=facts(f"masks/{name}.tif", mask["tags"])),
                    # A JPEG is lossy: decoding it and storing the pixels could not give
                    # the file back, so its bytes are stored as they are.
                    taco.Asset(release / "photos" / f"{name}.jpg", path="photo.jpg",
                               metadata=facts(f"photos/{name}.jpg")),
                ],
                metadata=taco.Metadata(
                    stac=STAC(proj_code=f"EPSG:{image['crs']}", proj_shape=image["shape"],
                              proj_transform=image["transform"],
                              datetime=datetime.fromisoformat(row["date"]).replace(tzinfo=timezone.utc)),
                    split=Split(split=SPLITS[row["split"]]),
                    scene=Scene(cloud_cover=float(row["cloud_cover"])),
                    release=ReleaseSample(split=row["split"], row=position, cloud_cover=row["cloud_cover"]),
                ),
            ))
        writer.run()


# ---------------------------------------------------------------- the 1:1 check
SKIPPED = {"README.txt": "documentation, not data; its content is in the collection description"}


def check(release: Path, container: Path) -> dict:
    """Rebuild every file of the release from the container and compare."""
    report = taco.validate(str(container))
    assert report.ok, report
    dataset = taco.open_dataset(str(container))
    samples = dataset.read().to_pylist()
    files = dataset.sql('SELECT * FROM "sample"').to_pylist()
    nodata = {name: [band.get("nodata") for band in bands]
              for name, bands in dataset.collection.to_dict()["values:files"].items()}
    seen: set[str] = set()

    by_sample = {s["taco:sample_index"]: s for s in samples}
    for row in files:
        sample = by_sample[row["internal:parent_id"]]
        leaf = row["internal:relative_path"].split("/", 1)[1]
        original = release / row["release:path"]
        location = sample[f"{leaf}::location"]
        if leaf.endswith(".rumi"):
            stored = rumi.read(location, sample[f"{leaf}::header"])
            info = rumi.info(source=taco.read_bytes(location))
            with rasterio.open(original) as src:
                expected = src.read()
                assert stored.dtype == expected.dtype and np.array_equal(stored, expected), original
                assert info.crs == src.crs.to_epsg(), original
                assert tuple(info.transform) == tuple(src.transform)[:6], original
                assert json.loads(row["release:tags"] or "{}") == src.tags(), original
                if src.nodata is not None:
                    assert nodata[leaf] == [src.nodata] * src.count, original
            date = np.datetime64(info.time[0], "D")
            assert str(date) == str(sample["stac:datetime"].date()), original
        else:
            assert taco.read_bytes(location) == original.read_bytes(), original
        seen.add(row["release:path"])

    # The index file, rebuilt from the metadata, byte for byte.
    rebuilt = io.StringIO(newline="")
    writer = csv.writer(rebuilt)
    writer.writerow(["id", "date", "split", "cloud_cover"])
    for s in sorted(samples, key=lambda s: s["release:row"]):
        writer.writerow([s["id"], s["stac:datetime"].date().isoformat(), s["release:split"], s["release:cloud_cover"]])
    assert rebuilt.getvalue().encode() == (release / "index.csv").read_bytes(), "index.csv"
    seen.add("index.csv")

    # Every file of the release is either compared or skipped with a reason.
    everything = {str(p.relative_to(release)) for p in release.rglob("*") if p.is_file()}
    unaccounted = everything - seen - set(SKIPPED)
    assert not unaccounted, f"release files neither compared nor skipped: {sorted(unaccounted)}"
    release_bytes = sum((release / name).stat().st_size for name in everything)
    return {"ok": True, "compared": len(seen), "skipped": SKIPPED,
            "container_over_release": round(container.stat().st_size / release_bytes, 3)}


if __name__ == "__main__":
    work = Path(sys.argv[1])
    make_release(work / "release")
    convert(work / "release", work / "example-scenes.zip", work / "scratch")
    print(json.dumps(check(work / "release", work / "example-scenes.zip"), indent=2))
