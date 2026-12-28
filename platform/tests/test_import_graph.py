"""The eligibility engine must stay independently releasable (audit 16.6).

It imports nothing from the model engine, so it can be published and cited as a
reusable artefact rather than as a description of this codebase.
"""
from __future__ import annotations

import ast
import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
ELIGIBILITY = ROOT / "services" / "api" / "eligibility"
FORBIDDEN_PREFIXES = ("services.models", "models.", "sklearn", "xgboost", "torch", "mlflow")


def _imported_modules(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text())
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
    return names


def test_eligibility_imports_nothing_from_the_model_engine():
    offenders = {}
    for py in ELIGIBILITY.rglob("*.py"):
        bad = {m for m in _imported_modules(py)
               if any(m.startswith(p) for p in FORBIDDEN_PREFIXES)}
        if bad:
            offenders[py.name] = sorted(bad)
    assert not offenders, f"eligibility engine imports model-engine code: {offenders}"


def test_eligibility_has_no_scientific_stack_dependency():
    """No numpy, pandas or scipy, so the engine runs against database rows."""
    heavy = {"numpy", "pandas", "scipy"}
    offenders = {}
    for py in ELIGIBILITY.rglob("*.py"):
        bad = {m for m in _imported_modules(py) if m.split(".")[0] in heavy}
        if bad:
            offenders[py.name] = sorted(bad)
    assert not offenders, f"eligibility engine pulls in a scientific stack: {offenders}"


def test_the_actual_third_party_surface_is_pinned_and_small():
    """The engine is NOT standard-library-only; it depends on Pydantic via the schema.

    Pinning the real surface here stops the looser claim from creeping back into the
    documentation, and makes any new dependency a deliberate, reviewed change.
    """
    import sys as _sys

    before = set(_sys.modules)
    import services.api.eligibility  # noqa: F401

    pulled = {m.split(".")[0] for m in set(_sys.modules) - before}
    third_party = {
        m for m in pulled
        if m not in _sys.stdlib_module_names and not m.startswith("_")
    } - {"packages", "services", "tests"}

    allowed = {"pydantic", "pydantic_core", "annotated_types",
               "typing_extensions", "typing_inspection"}
    assert third_party <= allowed, (
        f"new third-party dependency in the eligibility engine: "
        f"{sorted(third_party - allowed)}"
    )
