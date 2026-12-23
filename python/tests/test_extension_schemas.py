from __future__ import annotations

import copy
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

import taco
from taco.contract.extension_registry import BUILTINS, declared
from taco.contract.extension_registry import load as load_package
from taco.contract.extension_registry import schema as schema_of_package
from taco.writer.metadata import summary_types

jsonschema = pytest.importorskip("jsonschema")

EXTENSIONS = Path(__file__).resolve().parents[2] / "docs" / "spec" / "extensions"
BASE = "https://asterisk.coop/taco/spec/extensions"
NAMES = sorted(BUILTINS)


def identifier(name: str) -> str:
    return BUILTINS[name].identifier


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def schema_of(url: str) -> dict[str, Any]:
    assert url.startswith(BASE + "/"), url
    return load(EXTENSIONS / url.removeprefix(BASE + "/"))


def errors(document: dict[str, Any]) -> list[str]:
    found = []
    for url in document.get("taco:extensions", []):
        validator = jsonschema.Draft202012Validator(schema_of(url))
        found += [f"{url}: {error.message}" for error in validator.iter_errors(document)]
    return found


def example(name: str) -> dict[str, Any]:
    return load(EXTENSIONS / name / "examples" / "COLLECTION.json")


def document(structure: list[str], levels: dict[str, dict[str, Any]], extensions: list[str]) -> dict[str, Any]:
    contract = taco.Contract(structure=structure, metadata=[taco.Level(k, **v) for k, v in levels.items()])
    collection = taco.Collection(
        contract=contract,
        id="schema-check",
        description="Schema check",
        licenses=["CC-BY-4.0"],
        providers=[{"name": "Asterisk Labs"}],
    )
    out = collection.to_dict()
    for level in levels.values():
        for namespace, group in level.items():
            if isinstance(group, taco.Extension):
                out |= {f"{namespace}:{key}": value for key, value in group.collection_metadata().items()}
    # The summaries the writer adds, as for a dataset without rows.
    for name, summary in summary_types(contract).items():
        value = summary.merge([])
        if value is not None:
            out[name] = value
    out["taco:extensions"] = declared(out)
    assert out["taco:extensions"] == sorted(identifier(name) for name in extensions)
    return out


@pytest.mark.parametrize("name", NAMES)
def test_schema_is_valid_and_matches_its_identifier(name: str) -> None:
    schema = schema_of(identifier(name))
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == identifier(name)
    header = (EXTENSIONS / f"{name}.md").read_text(encoding="utf-8")
    assert re.search(rf"\*\*Identifier:\*\* `{re.escape(identifier(name))}`", header)


@pytest.mark.parametrize("name", NAMES)
def test_package_ships_the_published_schema(name: str) -> None:
    assert schema_of_package(identifier(name)) == schema_of(identifier(name))


@pytest.mark.parametrize(
    ("name", "version"), [(name, version) for name in NAMES for version in BUILTINS[name].previous_versions]
)
def test_package_keeps_the_previous_schema(name: str, version: str) -> None:
    old = BUILTINS[name].identifier_for(version)
    assert schema_of_package(old) == schema_of(old)


@pytest.mark.parametrize("name", NAMES)
def test_builtin_packages_share_one_shape(name: str) -> None:
    builtin = BUILTINS[name]
    package = load_package(builtin)
    assert builtin.name == name
    for namespace, model in package.MODELS.items():
        assert namespace in builtin.namespaces
        assert model.__taco_namespace__ == namespace
    assert schema_of_package(builtin.identifier)["$id"] == builtin.identifier
    public = getattr(taco.extensions.sample, name, None) or getattr(taco.extensions.collection, name)
    for exported in public.__all__:
        assert getattr(public, exported) is getattr(package, exported)


def test_builtin_namespaces_have_one_owner() -> None:
    namespaces = [namespace for builtin in BUILTINS.values() for namespace in builtin.namespaces]
    assert len(namespaces) == len(set(namespaces))


@pytest.mark.parametrize("name", NAMES)
def test_example_validates(name: str) -> None:
    document = example(name)
    assert identifier(name) in document["taco:extensions"]
    assert errors(document) == []
    # The example is a whole COLLECTION.json, every level included.
    assert taco.Collection.from_dict(document).to_dict()["taco:version"] == "4.0.0"


E = taco.extensions.sample
WRITER_CONTRACTS: dict[str, tuple[list[str], dict[str, dict[str, Any]], list[str]]] = {
    "temporal": (["a.tif"], {"samples": {"temporal": taco.extensions.sample.stac.Temporal}}, ["stac"]),
    "spatial": (["a.tif"], {"samples": {"spatial": E.stac.Spatial}}, ["stac"]),
    "optional stac": (["a.tif"], {"samples": {"stac": taco.extensions.sample.stac.STAC | None}}, ["stac"]),
    "folder stac": (["x/a.tif"], {"sample": {"stac": taco.extensions.sample.stac.STAC}}, ["stac"]),
    "rumi header": (["a.rumi"], {"samples": {"rumi": E.rumi.Rumi()}}, ["rumi"]),
    "rumi stats": (["x/a.rumi"], {"sample/x": {"rumi": E.rumi.Rumi(stats=True)}}, ["rumi"]),
    "rumi beside other files": (
        ["x/a.rumi", "x/b.jpg"],
        {"sample/x": {"rumi": E.rumi.Rumi(stats=["mean"], files=["x/a.rumi"])}},
        ["rumi"],
    ),
    "rumi per file": (
        ["x/a.rumi", "x/b*[1,3].rumi"],
        {
            "sample/x": {
                "rumi": E.rumi.Rumi(header=False, stats={"x/a.rumi": "mean_b2", "x/b*[1,3].rumi": ["p2_t0_b10"]})
            }
        },
        ["rumi"],
    ),
    "majortom": (
        ["a.tif"],
        {
            "samples": {
                "stac": E.stac.STAC,
                "majortom": E.majortom.MajorTOM(dist_km=50, extra={"fine": 1, "wide": 1000}, sep="-"),
            }
        },
        ["stac", "majortom"],
    ),
    "majortom on spatial": (
        ["a.tif"],
        {"samples": {"spatial": E.stac.Spatial, "majortom": E.majortom.MajorTOM(centroid="spatial:centroid")}},
        ["stac", "majortom"],
    ),
    "geoenrich index": (
        ["a.tif"],
        {
            "samples": {
                "stac": E.stac.STAC,
                "majortom": E.majortom.MajorTOM(dist_km=10),
                "geoenrich": E.geoenrich.GeoEnrich(),
            }
        },
        ["stac", "majortom", "geoenrich"],
    ),
    "geoenrich earthengine": (
        ["a.tif"],
        {"samples": {"stac": E.stac.STAC, "geoenrich": E.geoenrich.GeoEnrich(["elevation"], backend="earthengine")}},
        ["stac", "geoenrich"],
    ),
    "split": (["a.tif"], {"samples": {"split": E.split.Split}}, ["split"]),
    "split with stac": (["a.tif"], {"samples": {"stac": E.stac.STAC, "split": E.split.Split}}, ["split", "stac"]),
}


@pytest.mark.parametrize("case", sorted(WRITER_CONTRACTS))
def test_writer_contracts_validate(case: str) -> None:
    assert errors(document(*WRITER_CONTRACTS[case])) == []


def sample(doc: dict[str, Any]) -> dict[str, Any]:
    return doc["taco:metadata"]["samples"]


def rumi_level(doc: dict[str, Any]) -> dict[str, Any]:
    return doc["taco:metadata"]["sample/rumi"]


def without_extension(name: str) -> Callable[[dict[str, Any]], None]:
    return lambda doc: doc["taco:extensions"].remove(identifier(name))


def drop(key: str) -> Callable[[dict[str, Any]], None]:
    return lambda doc: doc.pop(key)


INVALID: dict[str, tuple[str, Callable[[dict[str, Any]], Any]]] = {
    # STAC
    "stac not listed": ("majortom", without_extension("stac")),
    "unknown stac field": ("stac", lambda d: sample(d).update({"stac:cloud": sample(d)["stac:bbox"]})),
    "stac collection field": ("stac", lambda d: d.update({"stac:version": "1.1.0"})),
    "wrong centroid type": (
        "stac",
        lambda d: sample(d)["stac:centroid"].update(type="struct<lon: double, lat: double>"),
    ),
    "millisecond datetime": ("stac", lambda d: sample(d)["stac:datetime"].update(type="timestamp[ms, UTC]")),
    "required datetime": ("stac", lambda d: sample(d)["stac:datetime"].update(nullable=False)),
    "incomplete profile": ("stac", lambda d: sample(d).pop("stac:end_datetime")),
    "two profiles": (
        "stac",
        lambda d: sample(d).update(
            {f"temporal:{f}": sample(d)[f"stac:{f}"] for f in ("datetime", "start_datetime", "end_datetime")}
        ),
    ),
    "files on stac": ("stac", lambda d: sample(d)["stac:bbox"].update(files=["image.tif"])),
    "unknown declaration key": ("stac", lambda d: sample(d)["stac:bbox"].update(unit="degree")),
    "missing description": ("stac", lambda d: sample(d)["stac:bbox"].pop("description")),
    # Rumi
    "unknown statistic": ("rumi", lambda d: rumi_level(d).update({"rumi:median": rumi_level(d)["rumi:mean"]})),
    "leading zero band": ("rumi", lambda d: rumi_level(d).update({"rumi:mean_b01": rumi_level(d)["rumi:mean"]})),
    "band before time": ("rumi", lambda d: rumi_level(d).update({"rumi:mean_b1_t0": rumi_level(d)["rumi:mean"]})),
    "old stats field": ("rumi", lambda d: rumi_level(d).update({"rumi:stats": rumi_level(d)["rumi:mean"]})),
    "float statistic": ("rumi", lambda d: rumi_level(d)["rumi:mean"].update(type="float")),
    "required statistic": ("rumi", lambda d: rumi_level(d)["rumi:mean"].update(nullable=False)),
    "string header": ("rumi", lambda d: rumi_level(d)["rumi:header"].update(type="string")),
    "required header with files": ("rumi", lambda d: rumi_level(d)["rumi:header"].update(nullable=False)),
    "nullable header without files": ("rumi", lambda d: rumi_level(d)["rumi:header"].pop("files")),
    "empty files": ("rumi", lambda d: rumi_level(d)["rumi:mean"].update(files=[])),
    "repeated files": ("rumi", lambda d: rumi_level(d)["rumi:mean"].update(files=["a.rumi", "a.rumi"])),
    "rumi not listed": ("rumi", lambda d: d.update({"taco:extensions": []})),
    # MajorTOM
    "missing dist_km": ("majortom", drop("majortom:dist_km")),
    "zero dist_km": ("majortom", lambda d: d.update({"majortom:dist_km": 0})),
    "extra named code": ("majortom", lambda d: d.update({"majortom:extra": {"code": 10}})),
    "extra with colon": ("majortom", lambda d: d.update({"majortom:extra": {"a:b": 10}})),
    "negative extra": ("majortom", lambda d: d.update({"majortom:extra": {"fine": -1}})),
    "alphanumeric sep": ("majortom", lambda d: d.update({"majortom:sep": "x"})),
    "latitude out of range": ("majortom", lambda d: d.update({"majortom:latitude_range": [-95, 85]})),
    "centroid not a centroid": ("majortom", lambda d: d.update({"majortom:centroid": "stac:bbox"})),
    "unknown collection field": ("majortom", lambda d: d.update({"majortom:version": 2})),
    "nullable code": ("majortom", lambda d: sample(d)["majortom:code"].update(nullable=True)),
    "integer code": ("majortom", lambda d: sample(d)["majortom:code"].update(type="int64")),
    # GeoEnrich
    "unknown variable": ("geoenrich", lambda d: sample(d).update({"geoenrich:ndvi": sample(d)["geoenrich:elevation"]})),
    "double variable": ("geoenrich", lambda d: sample(d)["geoenrich:elevation"].update(type="double")),
    "nullable admin": ("geoenrich", lambda d: sample(d)["geoenrich:admin_countries"].update(nullable=True)),
    "backend without index": ("geoenrich", drop("geoenrich:index_url")),
    "index without backend": ("geoenrich", drop("geoenrich:backend")),
    "unknown backend": ("geoenrich", lambda d: d.update({"geoenrich:backend": "gee"})),
    "earthengine with index": ("geoenrich", lambda d: d.update({"geoenrich:backend": "earthengine"})),
    "index without majortom": ("geoenrich", without_extension("majortom")),
    "geoenrich without sources": ("geoenrich", lambda d: d.pop("geoenrich:sources")),
    "source without license": ("geoenrich", lambda d: d["geoenrich:sources"]["elevation"].pop("license")),
    "source without citation": ("geoenrich", lambda d: d["geoenrich:sources"]["elevation"].pop("citation")),
    "license that is not an spdx id": (
        "geoenrich",
        lambda d: d["geoenrich:sources"]["population"].update(license="CC BY 4.0"),
    ),
    "source url that is not a link": ("geoenrich", lambda d: d["geoenrich:sources"]["population"].update(url="GPW")),
    "public index without its source": ("geoenrich", lambda d: d.pop("geoenrich:index_source")),
    "private index with the public source": (
        "geoenrich",
        lambda d: d.update({"geoenrich:index_url": "s3://bucket/index.parquet"}),
    ),
    "source of unknown variable": ("geoenrich", lambda d: d["geoenrich:sources"].update(ndvi={})),
    "malformed doi": ("geoenrich", lambda d: d["geoenrich:sources"]["population"].update(doi="H49C6VHW")),
    "earthengine with index source": (
        "geoenrich",
        lambda d: (d.update({"geoenrich:backend": "earthengine"}), d.pop("geoenrich:index_url")),
    ),
    # Split
    "split not listed": ("split", without_extension("split")),
    "split strategy outside the list": ("split", lambda d: d.update({"split:strategy": "geographic"})),
    "split strategy not a string": ("split", lambda d: d.update({"split:strategy": ["random"]})),
    "unknown split collection field": ("split", lambda d: d.update({"split:description": "10% of train"})),
    "unknown split field": ("split", lambda d: sample(d).update({"split:original": sample(d)["split:split"]})),
    "nullable split": ("split", lambda d: sample(d)["split:split"].update(nullable=True)),
    "integer split": ("split", lambda d: sample(d)["split:split"].update(type="int64")),
    "split below the sample": (
        "split",
        lambda d: d["taco:metadata"]["sample"].update({"split:split": sample(d)["split:split"]}),
    ),
    "split missing": ("split", lambda d: sample(d).pop("split:split")),
    "counts missing": ("split", drop("split:counts")),
    # ML
    "ml not listed": ("ml", without_extension("ml")),
    "ml inputs and targets missing": ("ml", lambda d: [d.pop("ml:inputs"), d.pop("ml:targets")]),
    "ml inputs empty": ("ml", lambda d: d.update({"ml:inputs": []})),
    "ml targets empty": ("ml", lambda d: d.update({"ml:targets": []})),
    "ml entry repeated": ("ml", lambda d: d.update({"ml:inputs": ["s2.tif", "s2.tif"]})),
    "ml entry not a string": ("ml", lambda d: d.update({"ml:inputs": [1]})),
    "unknown ml field": ("ml", lambda d: d.update({"ml:task": "segmentation"})),
    "ml level field": (
        "ml",
        lambda d: sample(d).update({"ml:split": {"type": "string", "nullable": False, "description": ""}}),
    ),
    # Labels
    "labels not listed": ("labels", without_extension("labels")),
    "labels files and columns missing": ("labels", lambda d: [d.pop("labels:files"), d.pop("labels:columns")]),
    "labels columns empty": ("labels", lambda d: d.update({"labels:columns": {}})),
    "labels column without a namespace": (
        "labels",
        lambda d: d["labels:columns"].update({"category": {"0": {"name": "x", "description": "x"}}}),
    ),
    "column without labels": ("labels", lambda d: d["labels:columns"].update({"scene:other": {}})),
    "column label value not an integer": (
        "labels",
        lambda d: d["labels:columns"]["scene:category"].update(water="x"),
    ),
    "unknown labels field": ("labels", lambda d: d.update({"labels:legend": "lc11"})),
    "labels legends empty": ("labels", lambda d: d.update({"labels:legends": {}})),
    "legend without a name": ("labels", lambda d: d["labels:legends"]["landcover.tif"].pop("name")),
    "legend with an empty version": ("labels", lambda d: d["labels:legends"]["landcover.tif"].update(version=" ")),
    "legend url not a url": ("labels", lambda d: d["labels:legends"]["landcover.tif"].update(url="worldcover")),
    "legend url with a trailing newline": (
        "labels",
        lambda d: d["labels:legends"]["landcover.tif"].update(url="https://esa-worldcover.org/\n"),
    ),
    "legend with an extra key": ("labels", lambda d: d["labels:legends"]["landcover.tif"].update(codes="all")),
    "legend as a plain name": ("labels", lambda d: d["labels:legends"].update({"landcover.tif": "ESA WorldCover"})),
    "label value not an integer": ("labels", lambda d: d["labels:files"]["mask.tif"].update(water="x")),
    "label value with leading zero": ("labels", lambda d: d["labels:files"]["mask.tif"].update({"01": "x"})),
    "empty label name": (
        "labels",
        lambda d: d["labels:files"]["mask.tif"].update({"7": {"name": " ", "description": "x"}}),
    ),
    "empty label description": ("labels", lambda d: d["labels:files"]["mask.tif"]["0"].update(description="")),
    "blank label description": ("labels", lambda d: d["labels:files"]["mask.tif"]["0"].update(description=" ")),
    "column label with an empty description": (
        "labels",
        lambda d: d["labels:columns"]["scene:category"]["0"].update(description=""),
    ),
    "label as a plain name": ("labels", lambda d: d["labels:files"]["mask.tif"].update({"0": "clear"})),
    "label with an extra key": ("labels", lambda d: d["labels:files"]["mask.tif"]["0"].update(color="#fff")),
    "label nodata not a boolean": ("labels", lambda d: d["labels:files"]["mask.tif"]["255"].update(nodata="yes")),
    "file without labels": ("labels", lambda d: d["labels:files"].update({"image.tif": {}})),
    "labels level field": (
        "labels",
        lambda d: sample(d).update({"labels:class": {"type": "string", "nullable": True, "description": ""}}),
    ),
    # Scientific
    "scientific not listed": ("scientific", without_extension("scientific")),
    "scientific doi, citation and publications missing": (
        "scientific",
        lambda d: [d.pop("scientific:doi"), d.pop("scientific:citation"), d.pop("scientific:publications")],
    ),
    "scientific with an empty citation": ("scientific", lambda d: d.update({"scientific:citation": " "})),
    "scientific publications empty": ("scientific", lambda d: d.update({"scientific:publications": []})),
    "scientific doi with a resolver": ("scientific", lambda d: d.update({"scientific:doi": "https://doi.org/10.1/x"})),
    "scientific doi not a doi": ("scientific", lambda d: d.update({"scientific:doi": "zenodo.1234"})),
    "publication without a citation": ("scientific", lambda d: d["scientific:publications"][0].pop("citation")),
    "publication with an empty citation": (
        "scientific",
        lambda d: d["scientific:publications"][0].update(citation=" "),
    ),
    "publication doi not a doi": ("scientific", lambda d: d["scientific:publications"][0].update(doi="x")),
    "publication bibtex not bibtex": ("scientific", lambda d: d["scientific:publications"][0].update(bibtex="x")),
    "publication with an extra key": ("scientific", lambda d: d["scientific:publications"][0].update(url="x")),
    "unknown scientific field": ("scientific", lambda d: d.update({"scientific:url": "x"})),
    "scientific level field": (
        "scientific",
        lambda d: sample(d).update({"scientific:doi": {"type": "string", "nullable": True, "description": ""}}),
    ),
    # Annotation
    "annotation not listed": ("annotation", without_extension("annotation")),
    "annotation columns missing": ("annotation", drop("annotation:columns")),
    "annotation columns empty": ("annotation", lambda d: d.update({"annotation:columns": {}})),
    "annotation column without a namespace": (
        "annotation",
        lambda d: d["annotation:columns"].update({"boxes": d["annotation:columns"]["objects:boxes"]}),
    ),
    "annotation without a file": ("annotation", lambda d: d["annotation:columns"]["objects:boxes"].pop("file")),
    "annotation with a type": ("annotation", lambda d: d["annotation:columns"]["objects:boxes"].update(type="box")),
    "annotation unknown format": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:boxes"].update(format="xy4"),
    ),
    "annotation oriented box without angle": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:oriented"].pop("angle"),
    ),
    "annotation box with angle": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:boxes"].update(angle={"unit": "degrees", "direction": "clockwise"}),
    ),
    "annotation angle without direction": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:oriented"]["angle"].pop("direction"),
    ),
    "annotation angle as a unit": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:oriented"].update(angle="degrees"),
    ),
    "annotation angle range of one number": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:oriented"]["angle"].update(range=[-90]),
    ),
    "annotation unknown coordinates": (
        "annotation",
        lambda d: d["annotation:columns"]["objects:boxes"].update(coordinates="geographic"),
    ),
    "annotation extra key": ("annotation", lambda d: d["annotation:columns"]["objects:boxes"].update(crs="x")),
    "unknown annotation field": ("annotation", lambda d: d.update({"annotation:boxes": {}})),
    "annotation level field": (
        "annotation",
        lambda d: sample(d).update({"annotation:box": {"type": "string", "nullable": True, "description": ""}}),
    ),
    # Values
    "values not listed": ("values", without_extension("values")),
    "values files missing": ("values", drop("values:files")),
    "values files empty": ("values", lambda d: d.update({"values:files": {}})),
    "values file without bands": ("values", lambda d: d["values:files"].update({"dem.tif": []})),
    "values file as an object": (
        "values",
        lambda d: d["values:files"].update({"dem.tif": d["values:files"]["dem.tif"][0]}),
    ),
    "values band without a name": ("values", lambda d: d["values:files"]["dem.tif"][0].pop("band")),
    "values blank band name": ("values", lambda d: d["values:files"]["dem.tif"][0].update(band=" ")),
    "values string scale": ("values", lambda d: d["values:files"]["dem.tif"][0].update(scale="0.0001")),
    "values boolean offset": ("values", lambda d: d["values:files"]["dem.tif"][0].update(offset=True)),
    "values empty unit": ("values", lambda d: d["values:files"]["dem.tif"][0].update(unit="")),
    "values nodata word": ("values", lambda d: d["values:files"]["dem.tif"][0].update(nodata="none")),
    "values boolean nodata": ("values", lambda d: d["values:files"]["dem.tif"][0].update(nodata=False)),
    "values decimal nodata with a plus": (
        "values",
        lambda d: d["values:files"]["dem.tif"][0].update(nodata="+18446744073709551615"),
    ),
    "values extra key": ("values", lambda d: d["values:files"]["dem.tif"][0].update(gsd=30)),
    "values unknown quantity": ("values", lambda d: d["values:files"]["dem.tif"][0].update(quantity="L2A")),
    "unknown values field": ("values", lambda d: d.update({"values:bands": []})),
    "values level field": (
        "values",
        lambda d: sample(d).update({"values:scale": {"type": "double", "nullable": True, "description": ""}}),
    ),
    # Instrument
    "instrument not listed": ("instrument", without_extension("instrument")),
    "instrument files missing": ("instrument", drop("instrument:files")),
    "instrument records missing": ("instrument", drop("instrument:instruments")),
    "instrument catalogue missing": ("instrument", drop("instrument:catalogue")),
    "unknown instrument field": ("instrument", lambda d: d.update({"instrument:sensor": "MSI"})),
    "instrument file option": ("instrument", lambda d: d["instrument:files"]["s2.tif"].update(nodata=0)),
    "instrument empty band list": ("instrument", lambda d: d["instrument:files"].update({"stack.tif": []})),
    "instrument band list of entries": (
        "instrument",
        lambda d: d["instrument:files"].update({"stack.tif": [d["instrument:files"]["s2.tif"]]}),
    ),
    "instrument band option": ("instrument", lambda d: d["instrument:files"]["stack.tif"][1].update(nodata=0)),
    "instrument band without name": ("instrument", lambda d: d["instrument:files"]["stack.tif"][1].pop("band")),
    "instrument band repeats an instrument": (
        "instrument",
        lambda d: d["instrument:files"]["stack.tif"][1].update(instruments=["MSI_S2A", "MSI_S2A"]),
    ),
    "instrument band without bandwidth": (
        "instrument",
        lambda d: d["instrument:instruments"]["MSI_S2A"]["bands"]["B2"].pop("bandwidth"),
    ),
    "negative center wavelength": (
        "instrument",
        lambda d: d["instrument:instruments"]["MSI_S2A"]["bands"]["B2"].update(center_wavelength=-1),
    ),
    "radar band without polarization": (
        "instrument",
        lambda d: d["instrument:instruments"]["CSAR_S1A"]["bands"]["VV"].pop("polarization"),
    ),
    "radar band without center frequency": (
        "instrument",
        lambda d: d["instrument:instruments"]["CSAR_S1A"]["bands"]["VV"].pop("center_frequency"),
    ),
    "unknown polarization": (
        "instrument",
        lambda d: d["instrument:instruments"]["CSAR_S1A"]["bands"]["VV"].update(polarization="XY"),
    ),
    "zero center frequency": (
        "instrument",
        lambda d: d["instrument:instruments"]["CSAR_S1A"]["bands"]["VV"].update(center_frequency=0),
    ),
    "instrument unknown common name": (
        "instrument",
        lambda d: d["instrument:instruments"]["MAVIC_PRO_CAMERA"]["bands"]["red"].update(common_name="Red"),
    ),
    "instrument common name with a bandwidth only": (
        "instrument",
        lambda d: d["instrument:instruments"]["MAVIC_PRO_CAMERA"]["bands"]["red"].update(bandwidth=60),
    ),
    "instrument gsd not positive": (
        "instrument",
        lambda d: d["instrument:instruments"]["MSI_S2A"]["bands"]["B2"].update(gsd=0),
    ),
    "instrument file with no band from an instrument": (
        "instrument",
        lambda d: d["instrument:files"].update({"rgba.png": [{"band": "alpha", "instruments": []}]}),
    ),
    "catalogue without link": ("instrument", lambda d: d["instrument:catalogue"].pop("link")),
    "catalogue without commit": ("instrument", lambda d: d["instrument:catalogue"].pop("commit")),
    "catalogue with a short commit": ("instrument", lambda d: d["instrument:catalogue"].update(commit="320cc510d696")),
    "instrument level field": (
        "instrument",
        lambda d: sample(d).update({"instrument:id": {"type": "string", "nullable": True, "description": ""}}),
    ),
    "count missing": ("split", lambda d: d["split:counts"].pop("excluded")),
    "unknown count": ("split", lambda d: d["split:counts"].update(val=1)),
    "negative count": ("split", lambda d: d["split:counts"].update(test=-1)),
    "fractional count": ("split", lambda d: d["split:counts"].update(test=1.5)),
}


@pytest.mark.parametrize("case", sorted(INVALID))
def test_invalid_collection_is_rejected(case: str) -> None:
    name, mutate = INVALID[case]
    doc = copy.deepcopy(example(name))
    mutate(doc)
    if case.endswith(" not listed") and not doc["taco:extensions"]:
        # Without its identifier no schema runs; the rule is that the schema requires it.
        schema = schema_of(identifier(name))
        assert list(jsonschema.Draft202012Validator(schema).iter_errors(doc))
        return
    assert errors(doc)


def test_a_label_needs_only_a_name() -> None:
    doc = copy.deepcopy(example("labels"))
    doc["labels:files"]["mask.tif"]["0"].pop("description")
    doc["labels:columns"]["scene:category"]["0"].pop("description")
    assert errors(doc) == []


@pytest.mark.parametrize("missing", ["ml:inputs", "ml:targets"])
def test_ml_needs_inputs_or_targets(missing: str) -> None:
    doc = copy.deepcopy(example("ml"))
    doc.pop(missing)
    assert errors(doc) == []


@pytest.mark.parametrize("strategy", [None, "random", "stratified", "manual", "other", "none", "unknown"])
def test_split_strategy_is_optional_and_one_of_six(strategy: str | None) -> None:
    doc = copy.deepcopy(example("split"))
    doc.pop("split:strategy")
    if strategy is not None:
        doc["split:strategy"] = strategy
    assert errors(doc) == []


def test_earthengine_needs_stac_listed() -> None:
    doc = document(*WRITER_CONTRACTS["geoenrich earthengine"])
    doc["taco:extensions"].remove(identifier("stac"))
    assert errors(doc)


def test_user_namespaces_pass() -> None:
    doc = copy.deepcopy(example("stac"))
    sample(doc)["info:split"] = {"type": "string", "nullable": False, "description": "Dataset split"}
    doc["poi:category"] = "volcano"
    assert errors(doc) == []


@pytest.mark.parametrize("nodata", ["18446744073709551615", "-9223372036854775808", "nan", -3.4028234663852886e38])
def test_values_nodata_may_be_a_decimal_string(nodata: object) -> None:
    doc = copy.deepcopy(example("values"))
    doc["values:files"]["dem.tif"][0]["nodata"] = nodata
    assert errors(doc) == []


def test_only_values_1_1_0_knows_quantity() -> None:
    doc = copy.deepcopy(example("values"))
    doc["taco:extensions"] = [f"{BASE}/values/v1.0.0/schema.json"]
    assert errors(doc)
    for bands in doc["values:files"].values():
        for band in bands:
            band.pop("quantity", None)
    assert errors(doc) == []


def test_only_instrument_1_2_0_knows_bands_without_numbers_or_instruments() -> None:
    doc = copy.deepcopy(example("instrument"))
    doc["taco:extensions"] = [f"{BASE}/instrument/v1.1.0/schema.json"]
    assert errors(doc)
    del doc["instrument:files"]["photo.jpg"]
    del doc["instrument:instruments"]["MAVIC_PRO_CAMERA"]
    assert errors(doc)
    del doc["instrument:files"]["rgba.png"]
    assert errors(doc) == []


def test_only_geoenrich_1_1_0_knows_sources() -> None:
    doc = copy.deepcopy(example("geoenrich"))
    doc["taco:extensions"] = [url.replace("geoenrich/v1.1.0", "geoenrich/v1.0.0") for url in doc["taco:extensions"]]
    assert errors(doc)
    doc.pop("geoenrich:sources")
    doc.pop("geoenrich:index_source")
    assert errors(doc) == []


def test_rumi_1_0_0_still_validates_but_keeps_its_header_on_every_row() -> None:
    doc = copy.deepcopy(example("rumi"))
    doc["taco:extensions"] = [f"{BASE}/rumi/v1.0.0/schema.json"]
    header = rumi_level(doc)["rumi:header"]
    assert errors(doc)
    del header["files"]
    header["nullable"] = False
    assert errors(doc) == []
