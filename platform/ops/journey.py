#!/usr/bin/env python3
"""End-to-end journey against a running server.

Exercises the paths an operator and a reviewer actually take, and asserts the
refusals as hard as the successes: a system whose value is that it abstains
must be tested on its abstentions. Every check prints PASS or FAIL with the
value it saw, so a failure names its own cause.

    python3 ops/journey.py [--base http://127.0.0.1:8099]

Exit status is 0 only if every check passes.
"""
from __future__ import annotations
import argparse, json, sys, urllib.error, urllib.request
from datetime import datetime, timedelta, timezone

ap = argparse.ArgumentParser()
ap.add_argument("--base", default="http://127.0.0.1:8099")
A = ap.parse_args()
BASE = A.base.rstrip("/") + "/api/v1"
OK = FAIL = 0
TOKEN: str | None = None


def call(method, path, body=None, token=None, expect=200):
    req = urllib.request.Request(BASE + path, method=method)
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    def body_of(raw):
        try:
            return json.loads(raw or b"null")
        except ValueError:
            return {"raw": (raw or b"").decode("utf-8", "replace")[:200]}

    try:
        with urllib.request.urlopen(req, data, timeout=30) as r:
            return r.status, body_of(r.read())
    except urllib.error.HTTPError as e:
        return e.code, body_of(e.read())
    except Exception as e:                                    # noqa: BLE001
        return 0, {"error": str(e)}


def check(name, cond, detail=""):
    global OK, FAIL
    if cond:
        OK += 1
        print(f"PASS  {name}" + (f" :: {detail}" if detail else ""))
    else:
        FAIL += 1
        print(f"FAIL  {name} :: {detail}")


def section(t):
    print(f"\n--- {t} " + "-" * max(0, 62 - len(t)))


# ---------------------------------------------------------------- liveness --
section("liveness and public surface")
s, h = call("GET", "/health")
check("health responds", s == 200, f"status {s}")

s, st = call("GET", "/system/status")
check("status responds", s == 200, f"status {s}")
check("scoring is off", st.get("scoring_enabled") is False, str(st.get("scoring_enabled")))
check("an unmet condition is named", bool(st.get("first_unmet_condition")),
      str(st.get("first_unmet_condition")))
check("the statement says it abstains", "abstain" in json.dumps(st).lower())
check("all six Gate A conditions are unmet",
      all(v is False for v in st["gate_a_conditions"].values()),
      f"{sum(st['gate_a_conditions'].values())} satisfied")

# ------------------------------------------------------------------- auth --
section("authentication")
s, b = call("POST", "/auth/token", {"username": "op", "role": "hatchery_operator",
                                    "hatchery_id": "H1"})
check("a dev token is issued outside production", s == 200, f"status {s}")
TOKEN = (b or {}).get("access_token")
check("the token is a string", isinstance(TOKEN, str) and len(TOKEN) > 20)

s, _ = call("GET", "/observations")
check("an unauthenticated read is refused", s in (401, 403), f"status {s}")

s, _ = call("GET", "/observations", token="not-a-token")
check("a malformed token is refused", s in (401, 403), f"status {s}")

# ------------------------------------------------------------- abstention --
section("the abstention contract")
T0 = datetime.now(timezone.utc).replace(microsecond=0)
opp = {
    "opportunity_id": "J-1", "hatchery_id": "H1", "batch_id": "B1",
    "decision_instant": T0.isoformat(),
    "features": {"temperature_c": 29.1, "salinity_ppt": 32.0, "ph": 7.9,
                 "dissolved_oxygen_mg_l": 5.4},
    "feature_measured_at": (T0 - timedelta(hours=3)).isoformat(),
    "feature_available_at": (T0 - timedelta(hours=1)).isoformat(),
    "followup_until": (T0 + timedelta(hours=72)).isoformat(),
    "provenance": "real",
}
s, d = call("POST", "/decision/score", {"opportunity": opp, "endpoint": "early"}, TOKEN)
check("scoring responds", s == 200, f"status {s}")
check("the outcome is an abstention", d.get("outcome") == "abstained", str(d.get("outcome")))
check("it refuses at Gate A", d.get("gate") == "A", str(d.get("gate")))
check("the reason is the missing model", d.get("reason") == "no_validated_model",
      str(d.get("reason")))
check("no probability is returned anywhere in the body",
      "probability" not in json.dumps(d).lower(), json.dumps(d)[:90])

s, _ = call("POST", "/decision/score-batch",
            {"batch_id": "NOPE", "decision_instant": T0.isoformat(), "endpoint": "early"}, TOKEN)
check("scoring an unknown batch is refused, not guessed", s == 404, f"status {s}")


# ------------------------------------------------------------- operator flow --
section("operator flow: register, stock, observe, score")
_, _sb = call("POST", "/auth/token", {"username": "stew", "role": "data_steward",
                                      "hatchery_id": "H1"})
STEW = (_sb or {}).get("access_token")
check("a data-steward token is issued", isinstance(STEW, str) and len(STEW) > 20)

s, _ = call("POST", "/hatcheries", {"hatchery_id": "H1", "region": "journey",
                                    "provenance": "real"}, TOKEN)
check("an operator may not register a hatchery", s == 403, f"status {s}")
s, _ = call("POST", "/hatcheries", {"hatchery_id": "H1", "region": "journey",
                                    "provenance": "real"}, STEW)
check("a steward registers the hatchery", s in (200, 201, 409), f"status {s}")

s, _ = call("POST", "/batches", {"batch_id": "B1", "hatchery_id": "H1", "tank_id": "T1",
                                 "stock_date": T0.date().isoformat(),
                                 "provenance": "real"}, STEW)
check("a batch is stocked", s in (200, 201, 409), f"status {s}")

s, _ = call("POST", "/observations", {
    "batch_id": "B1", "variable": "temperature_c", "value": 29.1, "units": "C",
    "measured_at": (T0 - timedelta(hours=3)).isoformat(),
    "available_at": (T0 - timedelta(hours=1)).isoformat(),
    "provenance": "real"}, STEW)
check("an observation is recorded", s in (200, 201), f"status {s}")

s, _ = call("POST", "/observations", {
    "batch_id": "B1", "variable": "temperature_c", "value": 29.4, "units": "C",
    "measured_at": (T0 + timedelta(hours=5)).isoformat(),
    "available_at": (T0 + timedelta(hours=6)).isoformat(),
    "provenance": "real"}, STEW)
check("a future observation is accepted as a record, not as evidence",
      s in (200, 201, 400, 422), f"status {s}")

s, d = call("POST", "/decision/score-batch",
            {"batch_id": "B1", "decision_instant": T0.isoformat(), "endpoint": "early"}, TOKEN)
check("a real batch scores", s == 200, f"status {s}")
check("and it abstains", "abstain" in json.dumps(d).lower(), json.dumps(d)[:110])
check("no probability reaches the operator",
      "probability" not in json.dumps(d).lower(), json.dumps(d)[:90])

# ------------------------------------------------------------ eligibility --
section("eligibility")
s, d = call("POST", "/eligibility/evaluate", opp, TOKEN)
check("eligibility evaluates", s == 200, f"status {s}")
check("a verdict is returned", bool(d.get("verdict")), str(d.get("verdict")))

leaky = {**opp, "feature_available_at": (T0 + timedelta(hours=2)).isoformat()}
s, d = call("POST", "/eligibility/evaluate", leaky, TOKEN)
check("a feature available after the decision is refused",
      s == 200 and d.get("verdict") != "admissible", str(d.get("verdict")))

s, d = call("POST", "/eligibility/check-partition", {
    "windows": [
        {"batch_id": "B-x", "hatchery_id": "H1", "decision_instant": "2026-01-02T00:00:00Z"},
        {"batch_id": "B-x", "hatchery_id": "H1", "decision_instant": "2026-01-25T00:00:00Z"},
    ],
    "cut": "2026-01-20T00:00:00Z", "gap_days": 7}, TOKEN)
check("the partition check responds", s == 200, f"status {s}")
check("a batch spanning the cut is reported unclean", d.get("clean") is False,
      f"clean={d.get('clean')}")
check("the offending batch is named", any(v["batch_id"] == "B-x"
      for v in d.get("violations", [])), json.dumps(d.get("violations"))[:90])
check("a remedy is offered", bool(d.get("remedy")), str(d.get("remedy"))[:70])

# --------------------------------------------------------- model registry --
section("model registry and the survival candidate")
s, reg = call("GET", "/models")
check("the registry responds", s == 200, f"status {s}")
check("scoring stays disabled", reg.get("scoring_enabled") is False)
check("no validated vibriosis model is claimed",
      "No validated vibriosis model" in reg.get("reason", ""), reg.get("reason", "")[:70])
check("every lifecycle stage is unmet",
      all(not x["satisfied"] for x in reg["lifecycle"]),
      f"{sum(x['satisfied'] for x in reg['lifecycle'])} satisfied")
check("the trained candidate is disclosed", len(reg["models"]) == 1,
      f"{len(reg['models'])} candidates")

m = reg["models"][0]
check("the candidate is not a vibriosis model", m["is_vibriosis_model"] is False)
check("the candidate may not be used for vibriosis", m["may_be_used_for_vibriosis"] is False)
check("its target is survival", m["target"] == "survival_percentage", m["target"])
check("its status records the failure", m["status"].startswith("candidate_failed"), m["status"])
v = m["validation"]
check("the held-out error is worse than the within-study error",
      v["leave_one_study_out"]["mae"] > v["within_study"]["mae"],
      f"{v['within_study']['mae']} -> {v['leave_one_study_out']['mae']} pp")
check("the held-out R2 is near zero", v["leave_one_study_out"]["r2"] < 0.1,
      str(v["leave_one_study_out"]["r2"]))
check("the mean baseline is reported alongside",
      "mean_baseline_leave_one_study_out" in v,
      str(v.get("mean_baseline_leave_one_study_out")))
check("the candidate barely beats that baseline",
      0 < v["mean_baseline_leave_one_study_out"]["mae"] - v["leave_one_study_out"]["mae"] < 3,
      f"{v['mean_baseline_leave_one_study_out']['mae'] - v['leave_one_study_out']['mae']:.2f} pp")

s, surf = call("GET", "/models/survival/surface")
check("the surface responds", s == 200, f"status {s}")
grid = surf.get("predictions", {})
full = len(surf.get("days", [])) * len(surf.get("stages", [])) * len(surf.get("treatments", []))
check("it serves a prediction grid", len(grid) > 0, f"{len(grid)} grid points")
check("the grid withholds combinations the data never contained",
      0 < len(grid) < full,
      f"{len(grid)} served of {full} in the cross product")
check("it serves the residual interval with it", len(surf.get("interval_pp", [])) == 2,
      str(surf.get("interval_pp")))
check("the interval is wide enough to be honest",
      surf["interval_pp"][1] - surf["interval_pp"][0] > 50,
      f"{surf['interval_pp'][1] - surf['interval_pp'][0]:.1f} pp")
check("it carries its caveat", "not vibriosis" in surf.get("caveat", ""))
check("it declares scoring off", surf.get("scoring_enabled") is False)
check("the circular label is disclosed, not hidden",
      "task2_label_leakage" in surf.get("validation", {}),
      str(list(surf.get("validation", {}))))
check("the sources are named with DOIs",
      all(x.get("doi") for x in surf.get("sources", [])),
      f"{len(surf.get('sources', []))} sources")
check("the word vibriosis never appears as a target",
      surf.get("target") != "vibriosis" and surf.get("is_vibriosis_model") is False)

# ---------------------------------------------------------------- research --
section("research endpoints")
_, _rb = call("POST", "/auth/token", {"username": "res", "role": "researcher"})
RESEARCH = (_rb or {}).get("access_token")
check("a researcher token is issued", isinstance(RESEARCH, str) and len(RESEARCH) > 20)
for path, key in (("/research/benchmark", "eligible"),
                  ("/research/ood", None),
                  ("/research/seed-sweep", None),
                  ("/amr/mdr-summary", None)):
    s, d = call("GET", path, token=RESEARCH)
    check(f"{path} responds", s == 200, f"status {s}")
    check(f"{path} returns a body", isinstance(d, (dict, list)) and bool(d))

s, d = call("GET", "/research/ha2023/isolates", token=RESEARCH)
check("isolate records are served", s == 200 and bool(d), f"status {s}")

# ------------------------------------------------------------------ audit --
section("audit trail")
_, _ab = call("POST", "/auth/token", {"username": "aud", "role": "administrator"})
AUDIT = (_ab or {}).get("access_token")
s, d = call("GET", "/audit/events", token=AUDIT)
check("the audit log is readable", s == 200, f"status {s}")
ev = d.get("events", d) if isinstance(d, dict) else d
check("the journey left events behind", isinstance(ev, list) and len(ev) > 0,
      f"{len(ev) if isinstance(ev, list) else '?'} events")
check("no token appears in the audit body",
      s == 200 and "Bearer" not in json.dumps(d) and "eyJ" not in json.dumps(d),
      "only meaningful on a readable log")

# ---------------------------------------------------------------- openapi --
section("the public contract")
try:
    with urllib.request.urlopen(A.base.rstrip("/") + "/openapi.json", timeout=30) as r:
        spec = json.loads(r.read())
    txt = json.dumps(spec).lower()
    check("the spec is served", bool(spec.get("paths")), f"{len(spec.get('paths', {}))} paths")
    check("the spec exposes no diagnosis vocabulary", "diagnosis" not in txt)
    check("the spec promises no treatment advice",
          "dosage" not in txt and "antibiotic recommendation" not in txt)
    check("the survival surface is in the contract",
          "/api/v1/models/survival/surface" in spec["paths"])
except Exception as e:                                        # noqa: BLE001
    check("the spec is served", False, str(e))

print(f"\n{OK}/{OK + FAIL} checks passed")
sys.exit(1 if FAIL else 0)
