"""ML validation."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from .models import _entry_problems, _name_problems, _task_problems

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ....container.view import DatasetView


def _names(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(entry, str) for entry in value)


def check_collection(document: Mapping[str, Any]) -> list[str]:
    """Check that each task named in ml:tasks is one the collection lists."""
    tasks = document.get("ml:tasks")
    if not isinstance(tasks, dict):
        return []
    listed = document.get("tasks")
    listed = listed if isinstance(listed, list) else []
    missing = sorted({task for task in tasks.values() if isinstance(task, str) and ":" not in task} - set(listed))
    return [f"ml:tasks {missing} are not listed in tasks {listed}"] if missing else []


def check_dataset(dataset: DatasetView) -> list[tuple[str, str]]:
    """Validate ml entries against the contract."""
    document = dataset.collection_json
    inputs = document.get("ml:inputs", [])
    targets = document.get("ml:targets", [])
    # The schema reports entries of the wrong shape.
    if not _names(inputs) or not _names(targets):
        return []
    issues = [("extensions", problem) for problem in _entry_problems(inputs, targets, dataset.contract)]
    both = sorted(set(inputs) & set(targets))
    if both:
        issues.append(("extensions", f"{both} cannot be both an input and a target"))
    names = document.get("ml:names")
    if isinstance(names, dict):
        issues += [("extensions", problem) for problem in _name_problems([*inputs, *targets], names)]
    tasks = document.get("ml:tasks")
    if isinstance(tasks, dict):
        issues += [("extensions", problem) for problem in _task_problems([*inputs, *targets], tasks, dataset.contract)]
    issues += [("extensions", problem) for problem in check_collection(document)]
    return issues
