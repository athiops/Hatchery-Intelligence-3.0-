# External dependencies and what is still missing

## Runtime dependencies

| Dependency | Version used | Why |
|---|---|---|
| Python | 3.13 | service and research code |
| FastAPI + Starlette | current | HTTP layer |
| Pydantic | v2 | schema and validation; the engine's only third-party surface |
| SQLAlchemy | 2.0 | ORM and Core |
| PostgreSQL | 16.16 (tested) | production database |
| psycopg | 3.3.11 | PostgreSQL driver |
| Alembic | 1.20.1 | migrations |
| Node | current | frontend build |
| Next.js / React | 16.5.3 / 19.3.1 | frontend |
| Recharts | current | charts |
| numpy, scipy, scikit-learn | current | research modules only — never imported by the eligibility engine |

## What is missing, and who has to supply it

These are not engineering tasks. None can be resolved from this side.

| Missing | Why it blocks | Who supplies it |
|---|---|---|
| **Availability timestamps** | Without them the first leakage assertion is uncheckable and no record can be shown to be admissible. | A partner hatchery, prospectively. Cannot be reconstructed. |
| **Onset, confirmation and review times** | No outcome can be defined, so no model can be trained or evaluated. | A partner hatchery, with clinical input. |
| **Batches with no episode** | Without controls, a predictor cannot be distinguished from a description. | A partner hatchery. |
| **114–175 confirmed episodes** | Below this, the interval on AUC is too wide to act on. | Time and scale; roughly 6–12 months of prospective recording. |
| **At least five hatcheries** | Below five, a cluster bootstrap is anti-conservative and no honest interval can be reported. | Four or more additional partners. |
| **Access to the Ha 2023 main text** | Two extracted values (flumequine %S, phenotype count) remain unresolved against the publication. | The publisher or a library. |
| **An identity provider** | The token issuer is a development stub. | The deploying organisation. |
| **A security assessment** | None has been carried out; no claim of security is made without one. | An external assessor. |
| **A gateway rate limit** | The application limiter counts per process; with N replicas it allows N× the limit. | Deployment infrastructure. |
| **Ethics or institutional approval** | Required before any prospective collection involving a commercial partner's data. | The host institution. |

## Deliberately absent

- No model artefact. Shipping an untrained or weakly-validated model would
  defeat the gate that currently protects the user.
- No treatment recommendation engine. Out of scope by design, not by schedule.
- No telemetry or analytics calling out from the service.
