"""MDR computed on read, never stored (audit 16.2, Module 7).

MDR follows Magnusson et al. 2012: non-susceptibility to at least one agent in
three or more antimicrobial classes. Two rules are fixed here because audit
section 11 showed the choice is not neutral:

  - the primary definition counts RESISTANT only; INTERMEDIATE counts as susceptible
  - the resistant-plus-intermediate variant is always reported alongside, never instead

In the Ecuador data of audit section 11 that choice moved the count meeting a
three-agent threshold from 5 of 20 to 10 of 20, which is why it cannot be left to
be decided after seeing results.
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any, Iterable, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.tables import IsolateSusceptibility

Rule = Literal["resistant_only", "resistant_or_intermediate"]
MDR_CLASS_THRESHOLD = 3

# A minimal published mapping; the deployed table is versioned (antimicrobial_class_map).
DEFAULT_CLASS_MAP = {
    "ampicillin": "penicillins", "amoxicillin": "penicillins",
    "ceftazidime": "cephalosporins", "cefotaxime": "cephalosporins",
    "imipenem": "carbapenems", "meropenem": "carbapenems",
    "gentamicin": "aminoglycosides", "amikacin": "aminoglycosides",
    "ciprofloxacin": "fluoroquinolones", "enrofloxacin": "fluoroquinolones",
    "flumequine": "quinolones",
    "tetracycline": "tetracyclines", "doxycycline": "tetracyclines",
    "oxytetracycline": "tetracyclines",
    "chloramphenicol": "phenicols", "florfenicol": "phenicols",
    "erythromycin": "macrolides",
    "colistin": "polymyxins",
    "sulfamethoxazole-trimethoprim": "folate_pathway_inhibitors",
    "nitrofurantoin": "nitrofurans",
}


def _non_susceptible(interpretation: str, rule: Rule) -> bool:
    return (
        interpretation == "R" if rule == "resistant_only"
        else interpretation in {"R", "I"}
    )


def mdr_status(rows: Iterable[IsolateSusceptibility], rule: Rule = "resistant_only") -> dict[str, Any]:
    """Classify one isolate. Requires agent identities; counts alone cannot be used."""
    rows = list(rows)
    if not rows:
        return {"assignable": False,
                "reason": "no isolate-agent rows; MDR cannot be assigned from counts"}
    classes = {r.antimicrobial_class for r in rows
               if _non_susceptible(r.interpretation, rule)}
    agents = [r.agent for r in rows if _non_susceptible(r.interpretation, rule)]
    return {
        "assignable": True,
        "rule": rule,
        "agents_tested": len(rows),
        "classes_tested": len({r.antimicrobial_class for r in rows}),
        "non_susceptible_agents": sorted(agents),
        "non_susceptible_classes": sorted(classes),
        "class_count": len(classes),
        "threshold": MDR_CLASS_THRESHOLD,
        "mdr": len(classes) >= MDR_CLASS_THRESHOLD,
        "definition": "Magnusson et al. 2012: >=1 agent in >=3 antimicrobial classes",
    }


def mdr_summary(session: Session, episode_ids: list[str] | None = None) -> dict[str, Any]:
    """Both conventions, always. Reporting one alone is what audit 11 flagged."""
    stmt = select(IsolateSusceptibility)
    if episode_ids is not None:
        stmt = stmt.where(IsolateSusceptibility.episode_id.in_(episode_ids))
    by_isolate: dict[str, list[IsolateSusceptibility]] = defaultdict(list)
    for r in session.scalars(stmt):
        by_isolate[r.isolate_id].append(r)

    out: dict[str, Any] = {"isolates": len(by_isolate), "by_rule": {}, "per_isolate": {}}
    for rule in ("resistant_only", "resistant_or_intermediate"):
        statuses = {i: mdr_status(rows, rule) for i, rows in by_isolate.items()}  # type: ignore[arg-type]
        out["by_rule"][rule] = {
            "mdr": sum(1 for s in statuses.values() if s.get("mdr")),
            "not_mdr": sum(1 for s in statuses.values() if s.get("assignable") and not s["mdr"]),
            "unassignable": sum(1 for s in statuses.values() if not s.get("assignable")),
        }
        out["per_isolate"][rule] = statuses
    out["note"] = (
        "Both conventions are reported because the choice changes the count. "
        "The primary definition is resistant_only; intermediate is a distinct CLSI/EUCAST "
        "category, not resistance. A published MAR index that folds intermediate into "
        "resistant is a different quantity and is not an MDR classification."
    )
    return out
