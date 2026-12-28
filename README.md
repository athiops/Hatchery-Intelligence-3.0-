# Hatchery Intelligence 3.0 — complete package

Everything in one place: the frozen product, the manuscript and its build
source, the research code, and all documentation.

```
HI3_COMPLETE/
  platform/        the HI 3.0 product — FROZEN, byte-identical to the baseline
  manuscript/      the paper: build source, data, scripts, verification, corpus,
                   modelling, figures, results, and deliverables/ (earlier-round
                   record — see its README; the current paper is in documentation/)
  research/        the Section 12.7–12.8 investigation: simulation, verifier, figures
  documentation/   19 reports, audits, guides and the paper in DOCX and PDF
  baseline/        freeze evidence: checksum manifest and test logs
```

## Start here

| If you want | Open |
|---|---|
| The paper | `documentation/HI3_FINAL_RESEARCH_PAPER.pdf` — 49 pages |
| What is and isn't claimed | `documentation/HI3_LIMITATIONS_AND_VALIDATION_STATUS.md` |
| What's left before submission | `documentation/HI3_PUBLICATION_READINESS_CHECKLIST.md` and `HI3_OUTSTANDING_AUTHOR_FIELDS.md` |
| To run the product | `platform/README.md` |
| To rebuild the paper | `manuscript/reproduce.sh` |
| Why a claim was rejected as non-novel | `manuscript/deliverables/INVENTION_ATTEMPT.md` |
| To re-verify the research | `research/experiments/verify_tilt.py` |
| Proof that nothing was touched | `baseline/` and `documentation/HI3_INTEGRITY_AND_CHECKSUM_REPORT.md` |

## Product — frozen

`platform/` is byte-identical to the frozen baseline: **118 of 118 product
source files**, verified against both the checksum manifest and an
independently created archive. **182 of 182 tests pass.**

Two generated artefacts were left out of this copy because they are build
output, not source: `__pycache__` directories and `web/tsconfig.tsbuildinfo`.
Neither is part of the 118 hashed files. `node_modules/` and `.next/` are also
excluded; `npm ci` and `npm run build` regenerate them.

### Running it

```bash
cd platform
cp .env.example .env            # set HI_JWT_SECRET; the file ships with placeholders only
pip install -r requirements.txt && alembic upgrade head
uvicorn services.api.main:app --port 8000
cd web && npm ci && npm run build && npm start
```

Set `HI_ENV=production` in production — the development token issuer returns 404
there. Tests: `python3 -m pytest -q`, then `python3 ops/journey.py` against a
running server.

## What this system does and does not do

Every decision request **abstains**, naming the gate that refused and the
evidence that is missing. That is the system working, not an error.

- **No validated vibriosis prediction model exists.** The survival candidate is
  not one: within-study R² 0.710 fell to 0.038 held out.
- No aquaculture or clinical validation has been performed.
- The AMR module reports MDR and MAR over published isolate data under both
  conventions. It makes no prevalence claim and recommends no antimicrobial or
  dose.
- No production-readiness or security certification is claimed.

## Research position

**Outcome B — correct but non-novel.** No new theorem, sharp bound or estimator
is claimed. Proposition 1 (Equations 6 and 7) is a conditional-probability
derivation under a specified observation model, and is **not implemented
anywhere in the platform**.

The original hypothesis — that endogenous inspection moves lead-window extrema
interior and invalidates existing interval procedures — was **not supported and
is withdrawn**. Findings are simulation on synthetic units.

## Outstanding

Author names, affiliations, ORCID, CRediT, funding and competing interests are
marked placeholders. The abstract is 632 words against a typical 250–350 cap and
has not been cut pending journal selection. Three CLSI documents are cited as
verified bibliographic records but were not held; no breakpoint value is quoted
from any of them.
