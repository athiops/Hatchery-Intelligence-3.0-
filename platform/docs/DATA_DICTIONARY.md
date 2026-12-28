# Data dictionary

## Provenance — the field that is never inferred

Every row carries one of three values, declared at entry and never guessed:

| Value | Meaning |
|---|---|
| `real` | supplied by a partner from their own operation |
| `synthetic` | generated; may not be reported as evidence about hatcheries |
| `imported_published` | from a publication by others; cited, not claimed |

A figure derived from rows of mixed provenance carries the mix, not the majority.

## `observation`

| Column | Type | Rule |
|---|---|---|
| `measured_at` | timestamptz | when the sample was taken |
| `available_at` | timestamptz | when a decision-maker could first have seen it |
| `value` | float, nullable | null only when `below_detection` is true |
| `below_detection` | bool | the explanation for a null value |
| `unit` | varchar, nullable | conflicts are reported, never converted silently |

`CHECK (measured_at <= available_at)` and
`CHECK (value IS NOT NULL OR below_detection)` are enforced by the database.

**Why two timestamps.** A culture plated on day 3 and read on day 5 was not
available on day 3. Storing only `measured_at` makes the first leakage assertion
uncheckable, and a model trained on such data predicts an outbreak from a result
that did not yet exist.

**Why a below-detection value stays null.** Substituting zero asserts absence;
substituting the detection limit asserts a value at the limit. Both are
inventions. The null plus the flag says what was actually observed: a
measurement was taken and the quantity was under what the method could see.

## `clinical_episode`

`first_sign_at`, `confirmed_at`, `review_at` — ordered onset ≤ confirmation ≤
review. An episode with confirmation before onset is a data error, not a fast
diagnosis, and eligibility excludes it.

## `isolate_susceptibility`

Stores `interpretation` (R/I/S) **and** a raw measurement (`mic_value` or
`zone_mm`), with `breakpoint_standard` and `breakpoint_version`. The raw value is
required so a result stays re-interpretable when breakpoints change; an
interpretation alone is a frozen reading of a standard that moves.

`I` is a distinct category, never folded into `R` except where a reported
statistic declares that it does.

## `audit_event`

`actor`, `action`, `entity`, `entity_id`, `before`, `after`, `occurred_at`.
Append-only. `UPDATE` and `DELETE` are revoked from `PUBLIC` in the DDL and no
service function performs either.

## Variables

`temperature_c`, `salinity_ppt`, `ph`, `dissolved_oxygen_mg_l` are the four
features the eligibility engine requires. `total_vibrio_cfu_ml`,
`green_vibrio_cfu_ml` and `survival_pct` are recorded but are not model inputs,
since no model exists.
