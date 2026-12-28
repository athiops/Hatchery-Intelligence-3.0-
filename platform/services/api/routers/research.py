"""Research result endpoints.

These serve the files written by the Milestone 3 experiments so the frontend never
hardcodes a metric. If an experiment has not been run, the endpoint says so rather
than returning a placeholder number.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, status

RESULTS = Path(__file__).resolve().parents[3] / "experiments" / "results"
router = APIRouter(prefix="/api/v1/research", tags=["research"])

_FILES = {
    "ha2023": "ha2023_extraction.json",
    "ood": "ood_experiment.json",
    "benchmark": "corrected_benchmark.json",
    "seed_sweep": "seed_sweep_1000.json",
}


def _load(key: str) -> dict[str, Any]:
    p = RESULTS / _FILES[key]
    if not p.exists():
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"experiment '{key}' has not been run; no result file at {p.name}")
    return json.loads(p.read_text())


@router.get("/experiments")
def list_experiments() -> list[dict[str, Any]]:
    out = []
    for key, fn in _FILES.items():
        p = RESULTS / fn
        manifest = RESULTS / f"manifest_{ {'ha2023':'ha2023_extraction','ood':'ood_experiment','benchmark':'corrected_benchmark','seed_sweep':'seed_sweep_1000'}[key] }.json"
        out.append({
            "key": key, "file": fn, "available": p.exists(),
            "size_bytes": p.stat().st_size if p.exists() else 0,
            "has_manifest": manifest.exists(),
        })
    return out


@router.get("/ha2023")
def ha2023() -> dict[str, Any]:
    d = _load("ha2023")
    return {
        "extraction": d["extraction"],
        "validation": d["validation"],
        "mdr": d["mdr"],
        "interpretation": d["interpretation"],
        "provenance": "imported_published",
    }


@router.get("/ha2023/isolates")
def ha2023_isolates() -> dict[str, Any]:
    d = _load("ha2023")
    per = d["mdr_per_isolate"]["resistant_only"]
    per_ri = d["mdr_per_isolate"]["resistant_or_intermediate"]
    rows = [{"isolate_id": k,
             "agents_tested": v["agents_tested"],
             "classes_tested": v["classes_tested"],
             "classes_resistant": v["class_count"],
             "classes_non_susceptible": per_ri[k]["class_count"],
             "mdr_resistant_only": v["mdr"],
             "mdr_resistant_or_intermediate": per_ri[k]["mdr"]}
            for k, v in sorted(per.items())]
    return {"isolates": rows, "count": len(rows), "provenance": "imported_published"}


@router.get("/ood")
def ood() -> dict[str, Any]:
    return _load("ood")


@router.get("/benchmark")
def benchmark() -> dict[str, Any]:
    return _load("benchmark")


@router.get("/seed-sweep")
def seed_sweep() -> dict[str, Any]:
    return _load("seed_sweep")
