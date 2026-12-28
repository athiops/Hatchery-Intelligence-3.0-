"""Corrected Version 1 survival benchmark (audit section 8).

Version 1 reported persistence at 8.91 pp macro MAE against ridge at 9.94 and read
that as a result. Two things were missing: any uncertainty on the comparison, and a
trend-aware baseline. Both are added here, and the Version 1 numbers are reproduced
first so the correction is visibly a correction and not a different experiment.

Why the drift baseline wins. The six tanks are two treatment regimes: three given
antibiotic decline about 3 pp a day, three without lose their whole population by
day 9, about 11 pp a day. Persistence predicts no change, so it is near-perfect on
the slow tanks and badly wrong on the fast ones; ridge, fitted across a pool of both,
splits the difference and is worse than either. Drift carries the last observed
change forward, which is the dominant signal, and is the only rule that works in
both regimes.
"""
from __future__ import annotations

import json
from math import comb
from pathlib import Path

import numpy as np

ALPHA = 10.0
V1_REPORTED = {"persistence_macro_mae": 8.905, "ridge_macro_mae": 9.936,
               "eligible": 45, "paired": 39, "baseline_only": 6, "excluded": 3}


def load(jsonl: str) -> list[dict]:
    return [json.loads(l) for l in Path(jsonl).open()]


def build_cases(rows: list[dict]) -> tuple[list[dict], dict]:
    by_tank: dict[str, dict[int, dict]] = {}
    for r in rows:
        by_tank.setdefault(r["tank"], {})[r["day"]] = r
    exc = {"invalid_target": 0, "invalid_history": 0, "missing_history": 0}
    cases = []
    for tank, days in by_tank.items():
        for origin in range(1, 9):
            tgt = days[origin + 1]
            if tgt["outside_0_100"]:
                exc["invalid_target"] += 1; continue
            hist = [days[origin], days[origin - 1]]
            if any(h["outside_0_100"] for h in hist):
                exc["invalid_history"] += 1; continue
            if any(not np.isfinite(float(h["survival_pct"])) for h in hist):
                exc["missing_history"] += 1; continue
            cases.append({
                "tank": tank, "origin_day": origin, "target_day": origin + 1,
                "latest": float(hist[0]["survival_pct"]),
                "previous": float(hist[1]["survival_pct"]),
                "observed": float(tgt["survival_pct"]),
                # recorded covariate, present in the tank name and never used by V1
                "regime": "with_antibiotic" if tank.startswith("With ") else "without_antibiotic",
            })
    return cases, exc


def _ridge(train: list[dict], cols: list[str], x: list[float]) -> float:
    X = np.array([[c[k] for k in cols] for c in train], float)
    y = np.array([c["observed"] for c in train], float)
    mu, sc = X.mean(0), X.std(0)
    sc = np.where(sc == 0, 1.0, sc)
    Z = (X - mu) / sc
    ym = y.mean()
    beta = np.linalg.solve(Z.T @ Z + ALPHA * np.eye(Z.shape[1]), Z.T @ (y - ym))
    return float(ym + ((np.asarray(x, float) - mu) / sc) @ beta)


def evaluate(cases: list[dict]) -> tuple[list[dict], int]:
    preds, no_train = [], 0
    for held in sorted({c["tank"] for c in cases}):
        for c in [x for x in cases if x["tank"] == held]:
            train = [t for t in cases
                     if t["tank"] != held and t["target_day"] <= c["origin_day"]]
            preds.append({**c, "model": "persistence",
                          "pred": float(np.clip(c["latest"], 0, 100))})
            if not train:
                no_train += 1; continue
            p = _ridge(train, ["origin_day", "latest", "previous"],
                       [c["origin_day"], c["latest"], c["previous"]])
            preds.append({**c, "model": "ridge_fixed", "pred": float(np.clip(p, 0, 100))})
            drift = c["latest"] + (c["latest"] - c["previous"])
            preds.append({**c, "model": "drift_last_step",
                          "pred": float(np.clip(drift, 0, 100))})
            tr2 = [{**t, "g": float(t["regime"] == "without_antibiotic")} for t in train]
            p2 = _ridge(tr2, ["origin_day", "latest", "previous", "g"],
                        [c["origin_day"], c["latest"], c["previous"],
                         float(c["regime"] == "without_antibiotic")])
            preds.append({**c, "model": "ridge_plus_regime", "pred": float(np.clip(p2, 0, 100))})
    for p in preds:
        p["abs_err"] = abs(p["pred"] - p["observed"])
        p["signed_err"] = p["pred"] - p["observed"]
    return preds, no_train


def _macro(preds, model, keys):
    rows = [p for p in preds if p["model"] == model and (p["tank"], p["target_day"]) in keys]
    tanks = sorted({p["tank"] for p in rows})
    per = {t: np.mean([p["abs_err"] for p in rows if p["tank"] == t]) for t in tanks}
    return float(np.mean(list(per.values()))), per, rows


def analyse(preds, seed: int = 20261226, boot: int = 20000) -> dict:
    keys = {(p["tank"], p["target_day"]) for p in preds if p["model"] == "ridge_fixed"}
    models = ["persistence", "ridge_fixed", "drift_last_step", "ridge_plus_regime"]
    tanks = sorted({p["tank"] for p in preds})
    rng = np.random.default_rng(seed)

    summary, per_tank = {}, {}
    for m in models:
        macro, per, rows = _macro(preds, m, keys)
        summary[m] = {
            "macro_mae_pp": round(macro, 3),
            "pooled_mae_pp": round(float(np.mean([r["abs_err"] for r in rows])), 3),
            "mean_bias_pp": round(float(np.mean([r["signed_err"] for r in rows])), 3),
            "n": len(rows),
            "mae_by_regime": {
                g: round(float(np.mean([r["abs_err"] for r in rows if r["regime"] == g])), 3)
                for g in ("with_antibiotic", "without_antibiotic")},
        }
        per_tank[m] = {t: round(v, 3) for t, v in per.items()}

    def compare(a, b):
        diff = np.array([
            np.mean([p["abs_err"] for p in preds if p["model"] == a and p["tank"] == t
                     and (p["tank"], p["target_day"]) in keys])
            - np.mean([p["abs_err"] for p in preds if p["model"] == b and p["tank"] == t
                       and (p["tank"], p["target_day"]) in keys])
            for t in tanks])
        bs = diff[rng.integers(0, len(tanks), size=(boot, len(tanks)))].mean(1)
        wins = int((diff < 0).sum()); n = len(tanks)
        sign_p = min(sum(comb(n, k) for k in range(0, min(wins, n - wins) + 1)) / 2 ** n * 2, 1.0)
        return {"diff_pp": round(float(diff.mean()), 3),
                "ci95": [round(float(np.percentile(bs, 2.5)), 3),
                         round(float(np.percentile(bs, 97.5)), 3)],
                "bootstrap_p": round(float(2 * min((bs <= 0).mean(), (bs >= 0).mean())), 4),
                "tanks_favouring_first": f"{wins}/{n}",
                "exact_sign_p": round(sign_p, 4)}

    comparisons = {f"{a} - {b}": compare(a, b) for a, b in [
        ("ridge_fixed", "persistence"), ("drift_last_step", "persistence"),
        ("drift_last_step", "ridge_fixed"), ("ridge_plus_regime", "ridge_fixed")]}

    return {"summary": summary, "per_tank_macro_mae": per_tank,
            "comparisons": comparisons, "clusters": len(tanks),
            "note": ("Intervals are a cluster bootstrap over 6 tanks. Audit 14.5 found "
                     "that below about 5 clusters such an interval is not trustworthy and "
                     "below 8 it is indicative only; 6 tanks sits in that regime, so the "
                     "exact sign test across tanks is the more reliable statement here.")}


def main(jsonl: str, outdir: str = "experiments/results") -> dict:
    cases, exc = build_cases(load(jsonl))
    preds, no_train = evaluate(cases)
    res = analyse(preds)
    res["version_1_reproduction"] = {
        "eligible_cases": len(cases), "exclusions": exc,
        "baseline_only_windows": no_train,
        "paired_windows": len({(p["tank"], p["target_day"]) for p in preds
                               if p["model"] == "ridge_fixed"}),
        "v1_reported": V1_REPORTED,
        "reproduced": (len(cases) == V1_REPORTED["eligible"]
                       and no_train == V1_REPORTED["baseline_only"]
                       and abs(res["summary"]["persistence"]["macro_mae_pp"]
                               - V1_REPORTED["persistence_macro_mae"]) < 0.01
                       and abs(res["summary"]["ridge_fixed"]["macro_mae_pp"]
                               - V1_REPORTED["ridge_macro_mae"]) < 0.01),
    }
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    (out / "corrected_benchmark.json").write_text(json.dumps(res, indent=1))
    return res


if __name__ == "__main__":
    import sys
    r = main(sys.argv[1] if len(sys.argv) > 1
             else "/home/claude/proj_b/data/processed/peerj_daily_survival.jsonl")
    v1 = r["version_1_reproduction"]
    print("Version 1 reproduced exactly:", v1["reproduced"])
    print(f"  {v1['eligible_cases']} eligible, {v1['paired_windows']} paired, "
          f"{v1['baseline_only_windows']} baseline-only, {sum(v1['exclusions'].values())} excluded\n")
    print(f"{'model':20s} {'macroMAE':>9} {'bias':>7} {'with-ab':>8} {'without-ab':>11}")
    for m, s in sorted(r["summary"].items(), key=lambda kv: kv[1]["macro_mae_pp"]):
        print(f"{m:20s} {s['macro_mae_pp']:>9.3f} {s['mean_bias_pp']:>7.2f} "
              f"{s['mae_by_regime']['with_antibiotic']:>8.2f} "
              f"{s['mae_by_regime']['without_antibiotic']:>11.2f}")
    print()
    for k, c in r["comparisons"].items():
        print(f"{k:38s} {c['diff_pp']:>7.3f}  CI {c['ci95']}  sign {c['tanks_favouring_first']}  p={c['exact_sign_p']}")
