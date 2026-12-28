"""CSV ingestion with per-row validation.

Rejections carry a row number and a reason and are returned to the caller; a row
is never silently dropped or coerced (audit 16.1). Provenance is declared by the
uploader, not inferred, so a synthetic file cannot enter as real data.
"""
from __future__ import annotations

import csv
import hashlib
import io
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

from sqlalchemy.orm import Session

from ..db.tables import IngestJob, Observation, IsolateSusceptibility

OBSERVATION_TEMPLATE = [
    "batch_id", "variable", "value", "unit",
    "measured_at", "available_at", "below_detection", "method",
]
SUSCEPTIBILITY_TEMPLATE = [
    "isolate_id", "episode_id", "agent", "antimicrobial_class", "interpretation",
    "mic_value", "zone_mm", "method", "breakpoint_standard", "breakpoint_version",
    "qc_strain_pass", "result_available_at",
]
_PROVENANCE = {"real", "synthetic", "imported_published"}


_REASON_CODES: dict[str, str] = {
    "ValueError": "invalid_value",
    "KeyError": "missing_column",
    "TypeError": "invalid_value",
    "IntegrityError": "constraint_violated",
    "DataError": "constraint_violated",
}


def _classify(exc: Exception) -> tuple[str, str]:
    """Map an exception to a stable reason code and a caller-safe detail.

    The exception class name is an implementation detail and changes with the
    driver, so it is not returned as the reason. A database error also carries
    the failing statement and its parameters, which must not be echoed to an
    uploader: only the constraint's own name is reported.
    """
    name = type(exc).__name__
    reason = _REASON_CODES.get(name, "rejected")
    detail = str(exc)
    if name in {"IntegrityError", "DataError"}:
        text = detail.replace("\n", " ")
        constraint = re.search(r"(FOREIGN KEY constraint failed|UNIQUE constraint failed[^\s\[]*"
                               r"|CHECK constraint failed[^\s\[]*|violates [a-z- ]+constraint "
                               r"\"?[A-Za-z0-9_]+\"?)", text)
        detail = constraint.group(1) if constraint else "a database constraint rejected this row"
        if "FOREIGN KEY" in detail:
            detail = "references a row that does not exist (check batch_id or isolate_id)"
    return reason, detail[:200]


@dataclass
class Rejection:
    row: int
    reason: str
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {"row": self.row, "reason": self.reason, "detail": self.detail}


@dataclass
class IngestResult:
    job_id: str
    accepted: int = 0
    rejected: int = 0
    rejections: list[Rejection] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id, "accepted": self.accepted, "rejected": self.rejected,
            "rejections": [r.as_dict() for r in self.rejections],
        }


def _parse_ts(raw: str) -> datetime:
    v = (raw or "").strip()
    if not v:
        raise ValueError("empty timestamp")
    dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp must carry a timezone offset")
    return dt.astimezone(timezone.utc)


def _parse_float(raw: str | None) -> float | None:
    v = (raw or "").strip()
    return None if v == "" else float(v)


def _parse_bool(raw: str | None) -> bool:
    return (raw or "").strip().lower() in {"true", "1", "yes", "y"}


def _check_header(reader: csv.DictReader, template: Iterable[str]) -> None:
    required = set(template)
    present = set(reader.fieldnames or [])
    missing = required - present
    if missing:
        raise ValueError(f"missing required columns: {sorted(missing)}")


def _start_job(session: Session, *, hatchery_id: str, kind: str, filename: str,
               content: bytes, provenance: str) -> IngestJob:
    if provenance not in _PROVENANCE:
        raise ValueError(f"declared_provenance must be one of {sorted(_PROVENANCE)}")
    job = IngestJob(
        job_id=str(uuid.uuid4()), hatchery_id=hatchery_id, kind=kind, filename=filename,
        file_sha256=hashlib.sha256(content).hexdigest(),
        declared_provenance=provenance, created_at=datetime.now(timezone.utc),
    )
    session.add(job)
    session.flush()
    return job


def ingest_observations_csv(
    session: Session, *, hatchery_id: str, filename: str, content: bytes,
    provenance: str,
) -> IngestResult:
    job = _start_job(session, hatchery_id=hatchery_id, kind="observation",
                     filename=filename, content=content, provenance=provenance)
    result = IngestResult(job_id=job.job_id)
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    _check_header(reader, OBSERVATION_TEMPLATE)

    for i, row in enumerate(reader, start=2):  # row 1 is the header
        savepoint = session.begin_nested()
        try:
            measured = _parse_ts(row["measured_at"])
            available = _parse_ts(row["available_at"])
            if available < measured:
                raise ValueError("available_at precedes measured_at")
            value = _parse_float(row.get("value"))
            below = _parse_bool(row.get("below_detection"))
            if value is None and not below:
                raise ValueError("a null value must be explained by below_detection")
            session.add(Observation(
                observation_id=str(uuid.uuid4()), batch_id=row["batch_id"].strip(),
                variable=row["variable"].strip(), value=value,
                unit=(row.get("unit") or "").strip() or None,
                measured_at=measured, available_at=available, below_detection=below,
                method=(row.get("method") or "").strip() or None,
                source_file=filename, provenance=provenance,
            ))
            session.flush()
            savepoint.commit()
            result.accepted += 1
        except Exception as exc:  # noqa: BLE001 - the reason is reported, not swallowed
            savepoint.rollback()
            result.rejected += 1
            reason, detail = _classify(exc)
            result.rejections.append(Rejection(i, reason, detail))

    job.rows_accepted = result.accepted
    job.rows_rejected = result.rejected
    job.rejections = [r.as_dict() for r in result.rejections]
    session.add(job)
    session.flush()
    return result


def ingest_susceptibility_csv(
    session: Session, *, hatchery_id: str, filename: str, content: bytes,
    provenance: str,
) -> IngestResult:
    job = _start_job(session, hatchery_id=hatchery_id, kind="susceptibility",
                     filename=filename, content=content, provenance=provenance)
    result = IngestResult(job_id=job.job_id)
    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    _check_header(reader, SUSCEPTIBILITY_TEMPLATE)

    for i, row in enumerate(reader, start=2):
        savepoint = session.begin_nested()
        try:
            interp = (row["interpretation"] or "").strip().upper()
            if interp not in {"R", "I", "S"}:
                raise ValueError("interpretation must be R, I or S")
            mic = _parse_float(row.get("mic_value"))
            zone = _parse_float(row.get("zone_mm"))
            if mic is None and zone is None:
                raise ValueError(
                    "a raw measurement (mic_value or zone_mm) is required so the "
                    "result stays re-interpretable when breakpoints change")
            if not (row.get("breakpoint_standard") or "").strip():
                raise ValueError("breakpoint_standard is required")
            session.add(IsolateSusceptibility(
                isolate_id=row["isolate_id"].strip(),
                episode_id=(row.get("episode_id") or "").strip() or None,
                agent=row["agent"].strip(),
                antimicrobial_class=row["antimicrobial_class"].strip(),
                interpretation=interp, mic_value=mic, zone_mm=zone,
                method=(row.get("method") or "").strip() or None,
                breakpoint_standard=row["breakpoint_standard"].strip(),
                breakpoint_version=(row.get("breakpoint_version") or "").strip() or "unspecified",
                qc_strain_pass=_parse_bool(row["qc_strain_pass"]) if (row.get("qc_strain_pass") or "").strip() else None,
                result_available_at=_parse_ts(row["result_available_at"]),
                provenance=provenance,
            ))
            session.flush()
            savepoint.commit()
            result.accepted += 1
        except Exception as exc:  # noqa: BLE001
            savepoint.rollback()
            result.rejected += 1
            reason, detail = _classify(exc)
            result.rejections.append(Rejection(i, reason, detail))

    job.rows_accepted = result.accepted
    job.rows_rejected = result.rejected
    job.rejections = [r.as_dict() for r in result.rejections]
    session.add(job)
    session.flush()
    return result
