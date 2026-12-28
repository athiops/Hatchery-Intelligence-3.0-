"""Data quality engine (Module 4).

This is the product's deliverable while no model exists, so it reports what a
researcher actually needs to judge a cohort: completeness per variable, duplicate
rate, timestamp pathologies and provenance mix.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.tables import Batch, Observation


def quality_report(session: Session, hatchery_id: str) -> dict[str, Any]:
    batch_ids = set(session.scalars(
        select(Batch.batch_id).where(Batch.hatchery_id == hatchery_id)))
    obs = list(session.scalars(
        select(Observation).where(Observation.batch_id.in_(batch_ids)))) if batch_ids else []

    by_var: dict[str, list[Observation]] = defaultdict(list)
    for o in obs:
        by_var[o.variable].append(o)

    variables = []
    for name, rows in sorted(by_var.items()):
        present = sum(1 for r in rows if r.value is not None)
        censored = sum(1 for r in rows if r.below_detection)
        lags = [(r.available_at - r.measured_at).total_seconds() / 3600 for r in rows]
        variables.append({
            "variable": name,
            "rows": len(rows),
            "values_present": present,
            "missing": len(rows) - present,
            "completeness": round(present / len(rows), 4) if rows else 0.0,
            "below_detection": censored,
            "median_availability_lag_hours": round(sorted(lags)[len(lags) // 2], 2) if lags else None,
            "units": sorted({r.unit for r in rows if r.unit}),
        })

    # A variable reported in two units is a silent corruption risk, so it is named.
    unit_conflicts = [v["variable"] for v in variables if len(v["units"]) > 1]

    keys = Counter((o.batch_id, o.variable, o.measured_at) for o in obs)
    duplicates = [
        {"batch_id": b, "variable": v, "measured_at": m.isoformat(), "count": n}
        for (b, v, m), n in keys.items() if n > 1
    ]

    return {
        "hatchery_id": hatchery_id,
        "batches": len(batch_ids),
        "observations": len(obs),
        "variables": variables,
        "unit_conflicts": unit_conflicts,
        "duplicate_measurements": duplicates,
        "provenance_mix": dict(Counter(o.provenance for o in obs)),
        "notes": [
            "Completeness is per variable; a cohort complete overall can still be "
            "unusable for a decision instant that needs a specific variable.",
            "Availability lag is the gap between measured_at and available_at. A long "
            "lag makes a variable ineligible at short horizons even when it is recorded.",
        ],
    }
