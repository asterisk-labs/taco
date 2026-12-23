from __future__ import annotations

import re
from collections import Counter
from typing import TYPE_CHECKING, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, model_serializer, model_validator

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....contract.contract import Contract

# An identifier, so a reader in any language can use a name as a key.
_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_]*")


def _name_problems(entries: list[str], names: dict[str, Any]) -> list[str]:
    """Return what keeps names from naming every entry once."""
    problems = []
    unnamed = [entry for entry in entries if entry not in names]
    if unnamed:
        problems.append(f"ml:names must name every entry; {unnamed} have no name")
    unknown = [entry for entry in names if entry not in entries]
    if unknown:
        problems.append(f"ml:names {unknown} are not in ml:inputs or ml:targets")
    malformed = [name for name in names.values() if not isinstance(name, str) or not _NAME.fullmatch(name)]
    if malformed:
        problems.append(f"ml:names {malformed} must be letters, digits and underscores, starting with a letter")
    repeated = sorted(name for name, count in Counter(map(str, names.values())).items() if count > 1)
    if repeated:
        problems.append(f"ml:names {repeated} name more than one entry")
    return problems


def _entry_problems(inputs: list[str], targets: list[str], contract: Contract) -> list[str]:
    """Return invalid or ambiguous entries."""
    fields: dict[str, list[str]] = {}
    for level, names in contract.metadata.items():
        for name in names:
            fields.setdefault(name, []).append(level)
    problems = []
    for entry in dict.fromkeys((*inputs, *targets)):
        # A field always has one ':'; a structure path never does.
        if ":" in entry:
            if entry not in fields:
                problems.append(f"ml entry {entry!r} is not a metadata field")
            elif len(fields[entry]) > 1:
                problems.append(f"ml entry {entry!r} appears at more than one level {fields[entry]}")
        elif entry not in contract.structure:
            problems.append(f"ml entry {entry!r} is not in taco:structure")
    return problems


class ML(BaseModel):
    """What a model reads and what it predicts.

    Each entry is a structure declaration, such as ``"s2.tif"``, or a metadata
    field, such as ``"scene:category"``. Give inputs, targets or both; an
    unlabelled dataset has inputs only. ``names`` gives every entry a short
    name, such as ``{"s1.tif": "sar", "label.tif": "flood"}``.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    __taco_scopes__: ClassVar[frozenset[str]] = frozenset({"collection"})
    __taco_namespace__: ClassVar[str | None] = "ml"

    inputs: list[str] = Field(default_factory=list)
    targets: list[str] = Field(default_factory=list)
    names: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _entries(self) -> ML:
        if not self.inputs and not self.targets:
            raise ValueError("ml needs inputs or targets")
        entries = [*self.inputs, *self.targets]
        if any(not entry.strip() for entry in entries):
            raise ValueError("ml entries must not be empty")
        if len(set(self.inputs)) != len(self.inputs) or len(set(self.targets)) != len(self.targets):
            raise ValueError("ml must not repeat an entry")
        both = sorted(set(self.inputs) & set(self.targets))
        if both:
            raise ValueError(f"{both} cannot be both an input and a target")
        if self.names:
            problems = _name_problems(entries, self.names)
            if problems:
                raise ValueError("; ".join(problems))
        return self

    def __taco_check_contract__(self, contract: Contract) -> None:
        problems = _entry_problems(self.inputs, self.targets, contract)
        if problems:
            raise ValueError("; ".join(problems))

    @model_serializer(mode="plain")
    def _serialized(self) -> dict[str, Any]:
        # An empty list is not written: ml 1.1.0 stores only lists with entries.
        stored: dict[str, Any] = {
            name: list(entries) for name, entries in (("inputs", self.inputs), ("targets", self.targets)) if entries
        }
        if self.names:
            stored["names"] = {entry: self.names[entry] for entry in (*self.inputs, *self.targets)}
        return stored


__all__ = ["ML"]
