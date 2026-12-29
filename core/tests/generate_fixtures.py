"""Regenerate the datasets the core tests read.

python core/tests/generate_fixtures.py

data/v3/ holds TACO 3.0.0 copies of these datasets for the compatibility
tests. No writer produces that version, so they are kept as they are.
"""

from __future__ import annotations

import json
import shutil
import struct
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import pyarrow as pa
from pydantic import BaseModel

import taco
from taco.extensions.sample.split import Split

DATA = Path(__file__).resolve().parent / "data"
PAYLOAD = 40
CITIES = [(-77.04, -12.05), (2.35, 48.86), (139.69, 35.69), (-104.99, 39.74)]


class Geo(BaseModel):
    centroid: bytes
    time_start: Annotated[datetime, pa.timestamp("us", tz="UTC")]


class Info(BaseModel):
    cloud_cover: float


class VariableInfo(BaseModel):
    n_images: Annotated[int, pa.int32()]


class File(BaseModel):
    role: str
    bands: Annotated[int, pa.int32()]


class Kind(BaseModel):
    kind: str


class Raster(BaseModel):
    resolution: Annotated[int, pa.int32()]


def point(x: float, y: float) -> bytes:
    return struct.pack("<BIdd", 1, 1, x, y)


def payload(tag: str, index: int) -> bytes:
    return f"{tag}-{index}:".encode() * PAYLOAD


def sample_metadata(index: int) -> taco.Metadata:
    lon, lat = CITIES[index % len(CITIES)]
    return taco.Metadata(
        geo=Geo(centroid=point(lon, lat), time_start=datetime(2024, 1, index + 1, tzinfo=timezone.utc)),
        split=Split(split="train" if index % 2 == 0 else "validation"),
        info=Info(cloud_cover=12.5 * index),
    )


def collection(contract: taco.Contract, name: str) -> taco.Collection:
    return taco.Collection(
        contract=contract,
        id=name,
        description=name,
        licenses=["CC-BY-4.0"],
        providers=[{"name": "Asterisk Labs", "roles": ["producer"]}],
        tasks=["segmentation"],
        title=name,
    )


def write_flat(output: Path) -> None:
    contract = taco.Contract(
        structure=["image.bin", "label.bin"],
        metadata=[
            taco.Level("samples", geo=Geo, split=Split, info=Info),
            taco.Level("sample", file=File),
        ],
    )
    with taco.open_writer(collection(contract, "taco-flat"), output, overwrite=True) as writer:
        for index in range(4):
            writer.add(
                taco.Sample(
                    id=f"flat-{index}",
                    metadata=sample_metadata(index),
                    assets=[
                        taco.Asset(
                            payload("image", index),
                            path="image.bin",
                            metadata=taco.Metadata(file=File(role="image", bands=13)),
                        ),
                        taco.Asset(
                            payload("label", index),
                            path="label.bin",
                            metadata=taco.Metadata(file=File(role="label", bands=1)),
                        ),
                    ],
                )
            )
        writer.run()


def write_nested(output: Path) -> None:
    contract = taco.Contract(
        structure=["before/B02.bin", "before/B03.bin", "after/B02.bin", "change.bin"],
        metadata=[
            taco.Level("samples", geo=Geo, split=Split, info=Info),
            taco.Level("sample", node=Kind),
            taco.Level("sample/before", raster=Raster),
            taco.Level("sample/after", raster=Raster),
        ],
    )
    with taco.open_writer(collection(contract, "taco-nested"), output, overwrite=True) as writer:
        for index in range(3):
            writer.add(
                taco.Sample(
                    id=f"nested-{index}",
                    metadata=sample_metadata(index),
                    folders=[
                        taco.Folder("before", metadata=taco.Metadata(node=Kind(kind="imagery"))),
                        taco.Folder("after", metadata=taco.Metadata(node=Kind(kind="imagery"))),
                    ],
                    assets=[
                        taco.Asset(
                            payload("b02", index),
                            path="before/B02.bin",
                            metadata=taco.Metadata(raster=Raster(resolution=10)),
                        ),
                        taco.Asset(
                            payload("b03", index),
                            path="before/B03.bin",
                            metadata=taco.Metadata(raster=Raster(resolution=10)),
                        ),
                        taco.Asset(
                            payload("a02", index),
                            path="after/B02.bin",
                            metadata=taco.Metadata(raster=Raster(resolution=20)),
                        ),
                        taco.Asset(
                            payload("change", index),
                            path="change.bin",
                            metadata=taco.Metadata(node=Kind(kind="label")),
                        ),
                    ],
                )
            )
        writer.run()


def write_variable(output: Path) -> None:
    contract = taco.Contract(
        structure=["img*[1,3].bin", "mask.bin"],
        metadata=[
            taco.Level("samples", split=Split, info=VariableInfo),
            taco.Level("sample", node=Kind),
        ],
    )
    with taco.open_writer(collection(contract, "taco-variable"), output, overwrite=True) as writer:
        for index in range(3):
            assets = [
                taco.Asset(
                    payload(f"img{number}", index),
                    path=f"img{number}.bin",
                    metadata=taco.Metadata(node=Kind(kind="image")),
                )
                for number in range(index + 1)
            ]
            assets.append(
                taco.Asset(payload("mask", index), path="mask.bin", metadata=taco.Metadata(node=Kind(kind="label")))
            )
            writer.add(
                taco.Sample(
                    id=f"variable-{index}",
                    metadata=taco.Metadata(split=Split(split="train"), info=VariableInfo(n_images=index + 1)),
                    assets=assets,
                )
            )
        writer.run()


def write_optional(output: Path) -> None:
    # Only the middle sample has the alpha file, so the other two have no alpha/ directory.
    contract = taco.Contract(
        structure=["image.bin", "alpha/a*[0,1].bin"],
        metadata=[taco.Level("samples", split=Split)],
    )
    with taco.open_writer(collection(contract, "taco-optional"), output, overwrite=True) as writer:
        for index in range(3):
            assets = [taco.Asset(payload("image", index), path="image.bin")]
            if index == 1:
                assets.append(taco.Asset(payload("alpha", index), path="alpha/a0.bin"))
            writer.add(
                taco.Sample(id=f"optional-{index}", metadata=taco.Metadata(split=Split(split="train")), assets=assets)
            )
        writer.run()


def write_shadow(output: Path) -> None:
    contract = taco.Contract(
        structure=["before/B02.bin", "change.bin"],
        metadata=[
            taco.Level("samples", split=Split, info=VariableInfo),
            taco.Level("sample", raster=Raster),
            taco.Level("sample/before", raster=Raster),
        ],
    )
    with taco.open_writer(collection(contract, "taco-shadow"), output, overwrite=True) as writer:
        for index in range(2):
            writer.add(
                taco.Sample(
                    id=f"shadow-{index}",
                    metadata=taco.Metadata(split=Split(split="train"), info=VariableInfo(n_images=1)),
                    folders=[taco.Folder("before", metadata=taco.Metadata(raster=Raster(resolution=1)))],
                    assets=[
                        taco.Asset(
                            payload("b02", index),
                            path="before/B02.bin",
                            metadata=taco.Metadata(raster=Raster(resolution=3)),
                        ),
                        taco.Asset(
                            payload("change", index),
                            path="change.bin",
                            metadata=taco.Metadata(raster=Raster(resolution=2)),
                        ),
                    ],
                )
            )
        writer.run()


def write_tacocat(output: Path) -> None:
    output.mkdir(parents=True)
    contract = taco.Contract(
        structure=["image.bin"],
        metadata=[taco.Level("samples", geo=Geo, split=Split, info=Info)],
    )
    with taco.open_writer(
        collection(contract, "taco-cat"), output / "part.zip", partition_by="split:split", overwrite=True
    ) as writer:
        for index in range(6):
            writer.add(
                taco.Sample(
                    id=f"catalog-{index}",
                    metadata=sample_metadata(index),
                    assets=[taco.Asset(payload("image", index), path="image.bin")],
                )
            )
        writer.run()


def write_rumi(output: Path) -> None:
    import geozl
    import numpy as np
    import rumi

    def image(path: Path, first: int) -> None:
        array = np.arange(first, first + 32, dtype=np.int16).reshape(2, 4, 4)
        frames = rumi.frames(array, "b (row h) (col w) -> row col b (h w)", tile_size=2)
        for frame in frames:
            frame.compressed = geozl.compress(frame.data, geozl.chain(geozl.openzl.Zstd()))
        rumi.write(path, frames, bands=["red", "nir"], time=["2024-01-01"])

    contract = taco.Contract(
        structure=["scene/image.rumi", "scene/series*[1,2].rumi", "mask.bin"],
        metadata=[
            taco.Level(
                "sample/scene",
                rumi=taco.extensions.sample.rumi.Rumi(
                    stats={
                        "scene/image.rumi": "mean",
                        "scene/series*[1,2].rumi": "maximum_b1",
                    }
                ),
            )
        ],
    )
    with (
        tempfile.TemporaryDirectory() as scratch,
        taco.open_writer(collection(contract, "taco-rumi"), output, overwrite=True) as writer,
    ):
        for index in range(2):
            names = ["image.rumi", "series1.rumi", "series0.rumi"]
            for offset, name in enumerate(names):
                image(Path(scratch) / f"{index}-{name}", 100 * index + 10 * offset)
            writer.add(
                taco.Sample(
                    id=f"rumi-{index}",
                    assets=[
                        *(taco.Asset(Path(scratch) / f"{index}-{name}", path=f"scene/{name}") for name in names),
                        taco.Asset(payload("mask", index), path="mask.bin"),
                    ],
                )
            )
        writer.run()


def edit_collection(folder: Path, change) -> None:
    path = folder / "COLLECTION.json"
    data = json.loads(path.read_text())
    change(data)
    path.write_text(json.dumps(data))


def main() -> None:
    if DATA.exists():
        for path in DATA.iterdir():
            if path.name.startswith("taco_"):
                shutil.rmtree(path) if path.is_dir() else path.unlink()
    DATA.mkdir(parents=True, exist_ok=True)

    write_flat(DATA / "taco_flat.zip")
    write_flat(DATA / "taco_folder")
    write_nested(DATA / "taco_nested.zip")
    write_variable(DATA / "taco_variable.zip")
    write_optional(DATA / "taco_optional.zip")
    write_shadow(DATA / "taco_shadow.zip")
    write_tacocat(DATA / "taco_cat")
    write_rumi(DATA / "taco_rumi.zip")

    shutil.copytree(DATA / "taco_folder", DATA / "taco_badjson")
    (DATA / "taco_badjson" / "COLLECTION.json").write_text("{ not json")
    shutil.copytree(DATA / "taco_folder", DATA / "taco_badversion")
    edit_collection(DATA / "taco_badversion", lambda data: data.update({"taco:version": "2.0.0"}))
    shutil.copytree(DATA / "taco_folder", DATA / "taco_badstructure")
    edit_collection(DATA / "taco_badstructure", lambda data: data.update({"taco:structure": None}))


if __name__ == "__main__":
    main()
