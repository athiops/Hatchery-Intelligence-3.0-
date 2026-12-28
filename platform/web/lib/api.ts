"use client";

/** Typed client for the Hatchery Intelligence API.
 *
 * Every research figure the UI shows comes through here from the backend, which
 * serves the experiment result files. Nothing in the UI hardcodes a metric.
 */
export const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export type Role =
  | "administrator"
  | "data_steward"
  | "researcher"
  | "laboratory"
  | "hatchery_operator";

export interface Principal {
  username: string;
  role: Role;
  hatcheryId: string | null;
  token: string;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function auth(): Principal | null {
  if (typeof window === "undefined") return null;
  try {
    const raw = window.localStorage.getItem("hi.principal");
    return raw ? (JSON.parse(raw) as Principal) : null;
  } catch {
    return null;
  }
}

export async function api<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const p = auth();
  const headers = new Headers(init.headers);
  if (p) headers.set("Authorization", `Bearer ${p.token}`);
  if (init.body && !(init.body instanceof FormData))
    headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiError(0, `cannot reach the API at ${API_BASE}`);
  }
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* keep statusText */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const login = async (
  username: string,
  role: Role,
  hatcheryId: string | null,
): Promise<Principal> => {
  const r = await api<{ access_token: string }>("/api/v1/auth/token", {
    method: "POST",
    body: JSON.stringify({ username, role, hatchery_id: hatcheryId }),
  });
  const p: Principal = { username, role, hatcheryId, token: r.access_token };
  window.localStorage.setItem("hi.principal", JSON.stringify(p));
  return p;
};

export const logout = () => window.localStorage.removeItem("hi.principal");
export const principal = auth;

/* ---- response shapes used by the pages ---- */

export interface SystemStatus {
  model_engine: string;
  scoring_enabled: boolean;
  gate_a_conditions: Record<string, boolean>;
  first_unmet_condition: string | null;
  statement: string;
}

export interface Abstention {
  outcome: "abstained";
  gate: string;
  reason: string;
  detail: Record<string, unknown>;
  resolves_if: string;
  model_version: string | null;
}

export interface ScoreResult {
  outcome: "scored";
  probability: number;
  model_version: string;
}

export type DecisionResult = Abstention | ScoreResult;

export interface EligibilityResult {
  opportunity_id: string;
  endpoint: string;
  eligible: boolean;
  verdict: string;
  label: number | null;
  split: string | null;
  horizon_hours: number;
}

export interface IngestResult {
  job_id: string;
  accepted: number;
  rejected: number;
  rejections: { row: number; reason: string; detail: string }[];
}

export interface QualityReport {
  hatchery_id: string;
  batches: number;
  observations: number;
  variables: {
    variable: string;
    rows: number;
    values_present: number;
    missing: number;
    completeness: number;
    below_detection: number;
    median_availability_lag_hours: number | null;
    units: string[];
  }[];
  unit_conflicts: string[];
  duplicate_measurements: unknown[];
  provenance_mix: Record<string, number>;
  notes: string[];
}
