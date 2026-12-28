-- Hatchery Intelligence v2 — core schema.
-- Mirrors packages/schema/models.py. Audit section 16.2.
-- Constraints are declared here, not in application code, so a missing
-- filter or a forgotten check in a query cannot bypass them.

CREATE TYPE provenance_t      AS ENUM ('real', 'synthetic', 'imported_published');
CREATE TYPE interpretation_t  AS ENUM ('R', 'I', 'S');
CREATE TYPE endpoint_t        AS ENUM ('early', 'mdr');
CREATE TYPE split_t           AS ENUM ('train', 'gap', 'later', 'held_site');

CREATE TABLE hatchery (
    hatchery_id   TEXT PRIMARY KEY,
    region        TEXT,
    provenance    provenance_t NOT NULL
);

CREATE TABLE batch (
    batch_id             TEXT PRIMARY KEY,
    hatchery_id          TEXT NOT NULL REFERENCES hatchery(hatchery_id),
    tank_id              TEXT NOT NULL,
    stock_date           TIMESTAMPTZ,
    stock_source         TEXT,
    pl_source_spf        BOOLEAN,
    harvest_survival_pct DOUBLE PRECISION
        CHECK (harvest_survival_pct IS NULL
               OR harvest_survival_pct BETWEEN 0 AND 100),
    provenance           provenance_t NOT NULL,
    UNIQUE (hatchery_id, tank_id, stock_date)
);

-- The two timestamps. Collapsing these into one column makes leakage
-- assertion L1 unverifiable and invalidates the study (audit 16.2).
CREATE TABLE observation (
    observation_id  TEXT PRIMARY KEY,
    batch_id        TEXT NOT NULL REFERENCES batch(batch_id),
    variable        TEXT NOT NULL,
    value           DOUBLE PRECISION,
    unit            TEXT,
    measured_at     TIMESTAMPTZ NOT NULL,
    available_at    TIMESTAMPTZ NOT NULL,
    below_detection BOOLEAN NOT NULL DEFAULT FALSE,
    method          TEXT,
    source_file     TEXT,
    provenance      provenance_t NOT NULL,
    CONSTRAINT obs_timestamps_ordered CHECK (measured_at <= available_at),
    -- a null value must be explained, never silently imputed downstream
    CONSTRAINT obs_null_value_explained CHECK (value IS NOT NULL OR below_detection)
);
CREATE INDEX observation_batch_available ON observation (batch_id, available_at);

CREATE TABLE clinical_episode (
    episode_id           TEXT PRIMARY KEY,
    batch_id             TEXT NOT NULL REFERENCES batch(batch_id),
    first_sign_at        TIMESTAMPTZ NOT NULL,   -- onset: the sign time, not confirmation
    confirmed_at         TIMESTAMPTZ,
    review_at            TIMESTAMPTZ,
    diagnosis            TEXT,
    diagnostic_method    TEXT,
    adjudicator_blinded  BOOLEAN NOT NULL,       -- required by audit 14.2
    provenance           provenance_t NOT NULL,
    CONSTRAINT ep_confirm_after_onset CHECK (confirmed_at IS NULL OR confirmed_at >= first_sign_at),
    CONSTRAINT ep_review_after_confirm CHECK (review_at IS NULL OR confirmed_at IS NULL
                                              OR review_at >= confirmed_at)
);

-- One row per isolate-agent pair. Storing counts makes MDR unassignable (audit 11).
CREATE TABLE isolate_susceptibility (
    isolate_id           TEXT NOT NULL,
    episode_id           TEXT NOT NULL REFERENCES clinical_episode(episode_id),
    agent                TEXT NOT NULL,
    antimicrobial_class  TEXT NOT NULL REFERENCES antimicrobial_class_map(antimicrobial_class),
    interpretation       interpretation_t NOT NULL,
    mic_value            DOUBLE PRECISION,
    zone_mm              DOUBLE PRECISION,
    method               TEXT,
    breakpoint_standard  TEXT NOT NULL,
    breakpoint_version   TEXT NOT NULL,
    qc_strain_pass       BOOLEAN,
    result_available_at  TIMESTAMPTZ NOT NULL,   -- required by assertion L5
    provenance           provenance_t NOT NULL,
    PRIMARY KEY (isolate_id, agent),
    -- a raw measurement keeps the result re-interpretable when breakpoints change
    CONSTRAINT iso_raw_measurement CHECK (mic_value IS NOT NULL OR zone_mm IS NOT NULL)
);

-- MDR is computed from these rows at analysis time, never stored as a field,
-- so a breakpoint revision re-derives it instead of invalidating it.
CREATE TABLE antimicrobial_class_map (
    agent               TEXT NOT NULL,
    antimicrobial_class TEXT NOT NULL,
    mapping_version     TEXT NOT NULL,
    PRIMARY KEY (agent, mapping_version)
);

CREATE TABLE followup_window (
    batch_id       TEXT NOT NULL REFERENCES batch(batch_id),
    window_start   TIMESTAMPTZ NOT NULL,
    window_end     TIMESTAMPTZ NOT NULL,
    signs_observed BOOLEAN NOT NULL,
    provenance     provenance_t NOT NULL,
    PRIMARY KEY (batch_id, window_start),
    CONSTRAINT fu_ordered CHECK (window_end >= window_start)
);

-- Materialised, not a view: a verdict that moves is not an audit trail.
CREATE TABLE decision_opportunity (
    opportunity_id    TEXT PRIMARY KEY,
    hatchery_id       TEXT NOT NULL REFERENCES hatchery(hatchery_id),
    batch_id          TEXT NOT NULL REFERENCES batch(batch_id),
    decision_instant  TIMESTAMPTZ NOT NULL,
    horizon_hours     INTEGER NOT NULL DEFAULT 48,
    provenance        provenance_t NOT NULL,
    UNIQUE (batch_id, decision_instant, horizon_hours)
);

CREATE TABLE eligibility_result (
    opportunity_id  TEXT NOT NULL REFERENCES decision_opportunity(opportunity_id),
    endpoint        endpoint_t NOT NULL,
    evaluation_id   TEXT NOT NULL,     -- a correction creates a new evaluation
    eligible        BOOLEAN NOT NULL,
    verdict         TEXT NOT NULL,
    label           DOUBLE PRECISION,
    label_known_at  TIMESTAMPTZ,
    split           split_t,
    evaluated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (opportunity_id, endpoint, evaluation_id)
);

CREATE TABLE experiment_run (
    run_id          TEXT PRIMARY KEY,
    config_id       TEXT NOT NULL,
    seed            BIGINT NOT NULL,       -- seed is part of model identity (audit 16.4)
    input_hashes    JSONB NOT NULL,
    environment     JSONB NOT NULL,
    model_version   TEXT,
    metrics         JSONB,
    started_at      TIMESTAMPTZ NOT NULL,
    finished_at     TIMESTAMPTZ
);

-- Append-only. No UPDATE or DELETE grant to the application role.
CREATE TABLE audit_event (
    event_id    BIGSERIAL PRIMARY KEY,
    actor       TEXT NOT NULL,
    action      TEXT NOT NULL,
    entity      TEXT NOT NULL,
    entity_id   TEXT,
    before      JSONB,
    after       JSONB,
    occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
REVOKE UPDATE, DELETE ON audit_event FROM PUBLIC;

-- Tenant isolation is enforced in the application layer (auth.assert_tenant),
-- not in the database. An earlier version of this file enabled row-level
-- security on batch and observation under a comment claiming the opposite.
-- Enabling RLS without defining any policy does not isolate tenants: Postgres
-- then denies the table to every non-owner role, so the claim was false and the
-- configuration was a latent production hazard rather than a control.
--
-- Doing this properly needs a per-connection tenant setting, policies that read
-- it, and the application setting it inside each request's transaction. That is
-- a deliberate piece of work, recorded in docs/OPERATIONS.md as not done. Until
-- it is, the honest statement is that tenant isolation rests on the application
-- and on the tests that cover it, and this file claims nothing further.
