"""Experiment registry: every result traceable to its inputs and configuration.

A result that cannot name the exact bytes it was computed from is not reproducible,
so a run manifest carries input hashes, the seed, the environment and the code
version. Audit section 4 verified Version 1's integrity chain this way; this extends
it to Version 2 experiments.
"""
from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


def file_sha256(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def environment() -> dict[str, Any]:
    mods = {}
    for name in ("numpy", "scipy", "sklearn", "pydantic", "sqlalchemy"):
        try:
            mods[name] = __import__(name).__version__
        except Exception:  # noqa: BLE001 — absence is itself worth recording
            mods[name] = None
    try:
        commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True,
                                text=True, timeout=5).stdout.strip() or None
    except Exception:  # noqa: BLE001
        commit = None
    return {"python": sys.version.split()[0], "platform": platform.platform(),
            "packages": mods, "git_commit": commit}


def manifest(*, config_id: str, seed: int, inputs: Iterable[str | Path],
             metrics: dict[str, Any] | None = None,
             model_version: str | None = None,
             scope: str = "SYNTHETIC SOFTWARE EVALUATION") -> dict[str, Any]:
    paths = [Path(p) for p in inputs]
    return {
        "run_id": str(uuid.uuid4()),
        "config_id": config_id,
        "seed": seed,
        "scope": scope,
        "input_hashes": {str(p): (file_sha256(p) if p.exists() else None) for p in paths},
        "environment": environment(),
        "model_version": model_version,
        "metrics": metrics or {},
        "started_at": datetime.now(timezone.utc).isoformat(),
    }


def write_manifest(man: dict[str, Any], outdir: str = "experiments/results") -> Path:
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    p = out / f"manifest_{man['config_id']}.json"
    man = {**man, "finished_at": datetime.now(timezone.utc).isoformat()}
    p.write_text(json.dumps(man, indent=1))
    return p


def persist(session, man: dict[str, Any]) -> None:
    """Record a manifest in the experiment_run table."""
    from services.api.db.tables import ExperimentRun
    session.add(ExperimentRun(
        run_id=man["run_id"], config_id=man["config_id"], seed=man["seed"],
        input_hashes=man["input_hashes"], environment=man["environment"],
        model_version=man.get("model_version"), metrics=man.get("metrics"),
        started_at=datetime.fromisoformat(man["started_at"]),
        finished_at=datetime.now(timezone.utc)))
    session.flush()
