"""Built-in extension registry."""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from types import ModuleType
from typing import Any

BASE = "https://asterisk.coop/taco/spec/extensions"


@dataclass(frozen=True)
class Builtin:
    name: str
    version: str
    namespaces: tuple[str, ...]
    previous_versions: tuple[str, ...] = ()
    # Previous versions that only a TACO 3.0.0 dataset may declare, because
    # they name its levels. Rewriting the collection moves them to the current one.
    legacy_versions: tuple[str, ...] = ()
    collection_check: bool = False

    def identifier_for(self, version: str) -> str:
        return f"{BASE}/{self.name}/v{version}/schema.json"

    @property
    def identifier(self) -> str:
        return self.identifier_for(self.version)

    @property
    def identifiers(self) -> tuple[str, ...]:
        return (self.identifier, *(self.identifier_for(version) for version in self.previous_versions))

    @property
    def module(self) -> str:
        return f"taco.extensions._builtin.{self.name}"


BUILTINS = {
    builtin.name: builtin
    for builtin in (
        Builtin("stac", "1.0.0", ("temporal", "spatial", "stac")),
        Builtin("rumi", "1.1.0", ("rumi",), ("1.0.0",)),
        Builtin("majortom", "1.0.0", ("majortom",)),
        Builtin("geoenrich", "1.1.0", ("geoenrich",), ("1.0.0",), collection_check=True),
        Builtin("split", "2.0.0", ("split",), ("1.0.0",), ("1.0.0",)),
        Builtin("instrument", "1.1.0", ("instrument",)),
        Builtin("labels", "1.3.0", ("labels",)),
        Builtin("ml", "1.2.0", ("ml",), ("1.1.0",), collection_check=True),
        Builtin("scientific", "1.0.0", ("scientific",)),
        Builtin("annotation", "1.1.0", ("annotation",), ("1.0.0",)),
        Builtin("values", "1.1.0", ("values",), ("1.0.0",), collection_check=True),
    )
}
OWNERS = {namespace: builtin.identifier for builtin in BUILTINS.values() for namespace in builtin.namespaces}
SUPPORTED_OWNERS = {namespace: builtin.identifiers for builtin in BUILTINS.values() for namespace in builtin.namespaces}
_BY_IDENTIFIER = {identifier: builtin for builtin in BUILTINS.values() for identifier in builtin.identifiers}
# Identifiers valid only in a TACO 3.0.0 dataset, with the one that replaces each.
LEGACY = {
    builtin.identifier_for(version): builtin.identifier
    for builtin in BUILTINS.values()
    for version in builtin.legacy_versions
}


# Older bundled versions can use the current identifier because they are compatible.
_CURRENT = {identifier: builtin.identifier for builtin in BUILTINS.values() for identifier in builtin.identifiers}


def current(identifiers: Iterable[str]) -> list[str]:
    """Use current built-in identifiers and remove duplicates."""
    return list(dict.fromkeys(_CURRENT.get(identifier, identifier) for identifier in identifiers))


def upgraded(identifiers: Iterable[str]) -> list[str]:
    """Replace the identifiers that only a TACO 3.0.0 dataset may declare."""
    return [LEGACY.get(identifier, identifier) for identifier in identifiers]


def unbundled(identifiers: Iterable[str]) -> list[str]:
    """Return TACO extension identifiers absent from this installation."""
    return [
        identifier
        for identifier in identifiers
        if identifier.startswith(f"{BASE}/") and identifier not in _BY_IDENTIFIER
    ]


def used_namespaces(document: Mapping[str, Any]) -> set[str]:
    names = [key for key in document if ":" in key]
    for fields in document.get("taco:metadata", {}).values():
        names.extend(fields)
    return {name.partition(":")[0] for name in names}


def used_builtins(document: Mapping[str, Any]) -> list[Builtin]:
    """Return the built-ins used by a collection document."""
    identifiers = {OWNERS[namespace] for namespace in used_namespaces(document) if namespace in OWNERS}
    return sorted((_BY_IDENTIFIER[identifier] for identifier in identifiers), key=lambda builtin: builtin.name)


def declared(document: Mapping[str, Any]) -> list[str]:
    identifiers = set(document.get("taco:extensions", ()))
    for builtin in used_builtins(document):
        if identifiers.isdisjoint(builtin.identifiers):
            identifiers.add(builtin.identifier)
    return sorted(identifiers)


def load(builtin: Builtin) -> ModuleType:
    """Import a built-in package."""
    return importlib.import_module(builtin.module)


def models() -> dict[str, type]:
    """Return built-in models by namespace."""
    return {namespace: model for builtin in BUILTINS.values() for namespace, model in load(builtin).MODELS.items()}


def _namespace_classes(builtin: Builtin, module: ModuleType) -> list[tuple[str, type]]:
    """Return the public classes of a built-in with the namespace each binds, in export order."""
    found = []
    for name in module.__all__:
        value = getattr(module, name)
        namespace = getattr(value, "__taco_namespace__", None) if isinstance(value, type) else None
        if namespace in builtin.namespaces:
            found.append((namespace, value))
    return found


def bindings() -> dict[str, type]:
    """Return the built-in model or extension class that binds each namespace.

    A namespace with several classes is bound by the one its package lists in MODELS.
    """
    found: dict[str, type] = {}
    for builtin in BUILTINS.values():
        module = load(builtin)
        for namespace, value in _namespace_classes(builtin, module):
            found.setdefault(namespace, value)
        found.update(
            {namespace: model for namespace, model in module.MODELS.items() if namespace in builtin.namespaces}
        )
    return found


def namespace_summaries() -> dict[str, list[Any]]:
    """Return every collection summary a built-in namespace can produce, across all its classes."""
    found: dict[str, list[Any]] = {}
    for builtin in BUILTINS.values():
        for namespace, value in _namespace_classes(builtin, load(builtin)):
            summaries = found.setdefault(namespace, [])
            summaries += [summary for summary in getattr(value, "__taco_summaries__", ()) if summary not in summaries]
    return found


def check_collection(document: Mapping[str, Any]) -> list[str]:
    """Run the built-in checks that compare one extension's fields with another's."""
    found: list[str] = []
    for builtin in used_builtins(document):
        if not builtin.collection_check:
            continue
        check: Callable[[Mapping[str, Any]], list[str]] | None = getattr(load(builtin), "check_collection", None)
        if check is not None:
            found += check(document)
    return found


def checks(builtin: Builtin) -> Callable[[Any], list[tuple[str, str]]] | None:
    """Return a built-in's dataset check, if it has one."""
    check: Callable[[Any], list[tuple[str, str]]] | None = getattr(load(builtin), "check_dataset", None)
    return check


@cache
def schema(identifier: str) -> dict[str, Any] | None:
    """Return a bundled schema."""
    builtin = _BY_IDENTIFIER.get(identifier)
    if builtin is None:
        return None
    version = identifier.rpartition("/v")[2].partition("/")[0]
    filename = "schema.json" if version == builtin.version else f"schema_v{version}.json"
    text = files(builtin.module).joinpath(filename).read_text(encoding="utf-8")
    loaded: dict[str, Any] = json.loads(text)
    return loaded
