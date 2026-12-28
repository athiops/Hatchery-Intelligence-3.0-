"""Run the Ha 2023 extraction, validate it, compute MDR, and write result files."""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from research.extraction.ha2023 import (  # noqa: E402
    extract, validate_against_publication,
)

MDR_CLASS_THRESHOLD = 3


def mdr_for_isolates(rows, rule: str) -> dict:
    ns = (lambda i: i == "R") if rule == "resistant_only" else (lambda i: i in {"R", "I"})
    isolates = sorted({r.isolate_id for r in rows})
    per = {}
    for iso in isolates:
        mine = [r for r in rows if r.isolate_id == iso]
        classes = sorted({r.antimicrobial_class for r in mine if ns(r.interpretation)})
        per[iso] = {
            "agents_tested": len(mine),
            "classes_tested": len({r.antimicrobial_class for r in mine}),
            "non_susceptible_classes": classes,
            "class_count": len(classes),
            "mdr": len(classes) >= MDR_CLASS_THRESHOLD,
        }
    n_mdr = sum(1 for v in per.values() if v["mdr"])
    return {
        "rule": rule, "isolates": len(isolates), "mdr": n_mdr,
        "not_mdr": len(isolates) - n_mdr,
        "mdr_pct": round(100 * n_mdr / len(isolates), 2),
        "class_count_distribution": dict(sorted(Counter(
            v["class_count"] for v in per.values()).items())),
        "per_isolate": per,
    }


def main(docx: str, outdir: str = "experiments/results") -> dict:
    rows, report = extract(docx)
    validation = validate_against_publication(rows)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)

    # The extracted dataset, with provenance on every row.
    dataset = [r.as_dict() for r in rows]
    (Path("datasets/published") / "ha2023_susceptibility.json").write_text(
        json.dumps(dataset, indent=1))

    summary = {
        "extraction": {k: v for k, v in report.items() if k != "unparsed_cells"},
        "unparsed_cells": report["unparsed_cells"],
        "validation": validation,
        "mdr": {rule: {k: v for k, v in mdr_for_isolates(rows, rule).items()
                       if k != "per_isolate"}
                for rule in ("resistant_only", "resistant_or_intermediate")},
        "mdr_per_isolate": {
            rule: mdr_for_isolates(rows, rule)["per_isolate"]
            for rule in ("resistant_only", "resistant_or_intermediate")},
        "interpretation": (
            "These are real, published, isolate-level susceptibility results, so MDR "
            "is assignable here in a way it is not for the project's Ecuador table, "
            "which stores counts only. They carry no infection endpoint and come from "
            "grow-out ponds, so they support the AMR pipeline and nothing about early "
            "warning."
        ),
    }
    (out / "ha2023_extraction.json").write_text(json.dumps(summary, indent=1))
    return summary


if __name__ == "__main__":
    s = main(sys.argv[1] if len(sys.argv) > 1
             else "/home/claude/proj_b/data/raw/vietnam_2023/jwas12945-sup-0001-tables.docx")
    print(json.dumps({"extraction": s["extraction"], "validation_passed":
                      f"{s['validation']['passed']}/{s['validation']['total']}",
                      "mdr": s["mdr"]}, indent=1)[:2000])
