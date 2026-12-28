"""Extraction of Ha et al. 2023 supplementary susceptibility tables.

Source: Pham Thi Hai Ha, Quach Van Cao Thi, Nguyen Phuong Thuy, Nguyen Thanh Luan
(2023), "Multi-antibiotics resistance phenotype of pathogenic Vibrio parahaemolyticus
isolated from acute hepatopancreatic necrosis disease in Litopenaeus vannamei farmed
in the Mekong Delta", Journal of the World Aquaculture Society.
DOI 10.1111/jwas.12945. File jwas12945-sup-0001-tables.docx.

Why this matters. Audit section 11 established that the project's processed Ecuador
table stores resistance COUNTS, which cannot be mapped to antimicrobial classes, so
isolate-level MDR is unassignable from it. This supplement is different: it reports a
zone diameter and an interpretation for each isolate-agent pair, which is exactly the
shape audit 14.4 requires. It therefore lets the AMR pipeline be exercised on real
published susceptibility data.

What it does NOT provide, and must not be claimed: any infection endpoint, any
pre-onset measurement, or any hatchery. These isolates come from grow-out ponds and
from shrimp that were already symptomatic. Provenance stays imported_published.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zipfile import ZipFile

# Agent codes as printed in the supplement, with the full name and the class used
# for MDR. Codes are taken from the table header; names and classes are standard.
AGENT_CODES: dict[str, tuple[str, str]] = {
    "AMO": ("amoxicillin", "penicillins"),
    "CEF": ("cefalexin", "cephalosporins"),
    "CAZ": ("ceftazidime", "cephalosporins"),
    "FLU": ("flumequine", "quinolones"),
    "CIP": ("ciprofloxacin", "fluoroquinolones"),
    "TET": ("tetracycline", "tetracyclines"),
    "DOX": ("doxycycline", "tetracyclines"),
    "FLO": ("florfenicol", "phenicols"),
    "RIF": ("rifampicin", "ansamycins"),
    "COL": ("colistin", "polymyxins"),
    "NOV": ("novobiocin", "aminocoumarins"),
    "ERY": ("erythromycin", "macrolides"),
    "TRI": ("trimethoprim", "folate_pathway_inhibitors"),
    "SXT": ("sulfamethoxazole-trimethoprim", "folate_pathway_inhibitors"),
}

_CELL_RE = re.compile(r"<w:tc>(.*?)</w:tc>", re.S)
_ROW_RE = re.compile(r"<w:tr[ >].*?</w:tr>", re.S)
_TBL_RE = re.compile(r"<w:tbl>.*?</w:tbl>", re.S)
# <w:t> or <w:t xml:space="preserve">, but never <w:tcPr> or <w:tblPr>
_TEXT_RE = re.compile(r"<w:t(?: [^>]*)?>(.*?)</w:t>", re.S)
_ZONE_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*\(\s*([RIS])\s*\)\s*$")


@dataclass(frozen=True)
class SusceptibilityRow:
    isolate_id: str
    agent_code: str
    agent: str
    antimicrobial_class: str
    zone_mm: float
    interpretation: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "isolate_id": self.isolate_id, "agent_code": self.agent_code,
            "agent": self.agent, "antimicrobial_class": self.antimicrobial_class,
            "zone_mm": self.zone_mm, "interpretation": self.interpretation,
            "method": "disc diffusion",
            "breakpoint_standard": "as published by the source study",
            "breakpoint_version": "unspecified in the supplement",
            "provenance": "imported_published",
            "source_doi": "10.1111/jwas.12945",
        }


def _cell_text(cell_xml: str) -> str:
    return " ".join(t.strip() for t in _TEXT_RE.findall(cell_xml)).strip()


def _table_rows(table_xml: str) -> list[list[str]]:
    return [[_cell_text(c) for c in _CELL_RE.findall(tr)]
            for tr in _ROW_RE.findall(table_xml)]


def read_tables(docx_path: str | Path) -> list[list[list[str]]]:
    xml = ZipFile(docx_path).read("word/document.xml").decode("utf-8")
    return [_table_rows(t) for t in _TBL_RE.findall(xml)]


def find_susceptibility_table(tables: list[list[list[str]]]) -> list[list[str]]:
    """The susceptibility table is the one whose header carries known agent codes."""
    best, best_hits = None, 0
    for t in tables:
        if not t:
            continue
        hits = sum(1 for h in t[0] if h.strip().upper() in AGENT_CODES)
        if hits > best_hits:
            best, best_hits = t, hits
    if best is None or best_hits < 3:
        raise ValueError("no table with recognisable antibiotic codes was found")
    return best


def extract(docx_path: str | Path) -> tuple[list[SusceptibilityRow], dict[str, Any]]:
    tables = read_tables(docx_path)
    table = find_susceptibility_table(tables)
    header = [h.strip() for h in table[0]]
    agent_cols = {i: h.upper() for i, h in enumerate(header) if h.upper() in AGENT_CODES}
    unmapped = [h for h in header[1:] if h.upper() not in AGENT_CODES and h]

    rows: list[SusceptibilityRow] = []
    unparsed: list[dict[str, Any]] = []
    for r in table[1:]:
        if not r or not r[0].strip():
            continue
        isolate = r[0].strip()
        for i, code in agent_cols.items():
            if i >= len(r):
                continue
            raw = r[i].strip()
            m = _ZONE_RE.match(raw)
            if not m:
                if raw:
                    unparsed.append({"isolate_id": isolate, "agent_code": code, "raw": raw})
                continue
            name, cls = AGENT_CODES[code]
            rows.append(SusceptibilityRow(
                isolate_id=isolate, agent_code=code, agent=name,
                antimicrobial_class=cls, zone_mm=float(m.group(1)),
                interpretation=m.group(2)))

    report = {
        "source_doi": "10.1111/jwas.12945",
        "source_file": Path(docx_path).name,
        "tables_in_document": len(tables),
        "susceptibility_table_shape": [len(table), max(len(x) for x in table)],
        "isolates": len({r.isolate_id for r in rows}),
        "agents": sorted({r.agent for r in rows}),
        "antimicrobial_classes": sorted({r.antimicrobial_class for r in rows}),
        "isolate_agent_rows": len(rows),
        "unmapped_header_columns": unmapped,
        "unparsed_cells": unparsed,
        "limitations": [
            "Isolates are from grow-out ponds, not a hatchery.",
            "Shrimp were already symptomatic; there is no pre-onset interval.",
            "No infection endpoint is linked to these isolates, so they cannot "
            "support any early-warning analysis.",
            "The supplement does not state the breakpoint standard or its version, "
            "so interpretations are reported as published and not recomputed.",
            "Agent-to-class assignment is standard but was applied by this pipeline, "
            "not by the source study.",
        ],
    }
    return rows, report


# --- validation against the published abstract -----------------------------

# Figures as stated in the source abstract. The extraction is checked against
# these; a mismatch means the extraction is wrong, not that the paper is.
PUBLISHED_CLAIMS = {
    "isolates": 34,
    "resistant_pct": {"ceftazidime": 100.0, "amoxicillin": 97.06,
                      "colistin": 74.0, "erythromycin": 65.0},
    "susceptible_pct": {"doxycycline": 94.0, "florfenicol": 74.0,
                        "flumequine": 71.0},
    "distinct_resistance_phenotypes": 27,
}


def validate_against_publication(rows: list[SusceptibilityRow],
                                 tolerance_pp: float = 1.5) -> dict[str, Any]:
    """Recompute the abstract's percentages from the extracted cells."""
    isolates = sorted({r.isolate_id for r in rows})
    by_agent: dict[str, list[SusceptibilityRow]] = {}
    for r in rows:
        by_agent.setdefault(r.agent, []).append(r)

    checks: list[dict[str, Any]] = []

    checks.append({"claim": "isolates", "published": PUBLISHED_CLAIMS["isolates"],
                   "extracted": len(isolates),
                   "match": len(isolates) == PUBLISHED_CLAIMS["isolates"]})

    for agent, pub in PUBLISHED_CLAIMS["resistant_pct"].items():
        rs = by_agent.get(agent, [])
        got = 100.0 * sum(1 for r in rs if r.interpretation == "R") / len(rs) if rs else float("nan")
        checks.append({"claim": f"{agent} %R", "published": pub,
                       "extracted": round(got, 2),
                       "match": abs(got - pub) <= tolerance_pp})

    for agent, pub in PUBLISHED_CLAIMS["susceptible_pct"].items():
        rs = by_agent.get(agent, [])
        got = 100.0 * sum(1 for r in rs if r.interpretation == "S") / len(rs) if rs else float("nan")
        checks.append({"claim": f"{agent} %S", "published": pub,
                       "extracted": round(got, 2),
                       "match": abs(got - pub) <= tolerance_pp})

    # Distinct resistance phenotypes: the set of agents an isolate resists.
    phenotypes = {
        iso: frozenset(r.agent for r in rows
                       if r.isolate_id == iso and r.interpretation == "R")
        for iso in isolates
    }
    distinct = len(set(phenotypes.values()))
    checks.append({"claim": "distinct resistance phenotypes",
                   "published": PUBLISHED_CLAIMS["distinct_resistance_phenotypes"],
                   "extracted": distinct,
                   "match": distinct == PUBLISHED_CLAIMS["distinct_resistance_phenotypes"]})

    return {
        "checks": checks,
        "passed": sum(1 for c in checks if c["match"]),
        "total": len(checks),
        "all_passed": all(c["match"] for c in checks),
        "tolerance_pp": tolerance_pp,
        "note": ("Percentages in the abstract are rounded, so a tolerance is applied. "
                 "The phenotype count is exact and is the strongest single check: it "
                 "depends on every cell in the table being read correctly."),
    }
