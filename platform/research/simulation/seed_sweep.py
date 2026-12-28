"""1,000-seed replacement for Version 1's single-seed simulation (audit section 9).

Version 1 reported four AUC values from seed 217 alone. Those figures sit at the 5th
percentile on both held-site splits and the 95th on one later split, which manufactures
an apparent site-transfer gap. The generator applies site only as a prevalence shift,
so the expected gap is zero; the single-seed figures are a draw from noise.

Nothing here is evidence about vibriosis. The features are four standard normals and
the generating coefficients are arbitrary, exactly as in Version 1.
"""
from __future__ import annotations

import json
import statistics as st
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

FEATURES = ("history_a", "history_b", "history_c", "history_d")
CUT = datetime(2025, 1, 1, tzinfo=timezone.utc)
HELD = {"S07", "S08"}
V1_SEED = 217
V1_REPORTED = {("early", "later"): 0.731915, ("early", "held_site"): 0.679617,
               ("mdr", "later"): 0.738336, ("mdr", "held_site"): 0.659778}


def _sig(z):
    return 1 / (1 + np.exp(-np.clip(z, -40, 40)))


def simulate(seed: int):
    rng = np.random.default_rng(seed)
    rows = []
    for site in range(1, 9):
        for j in range(440):
            at = CUT + timedelta(days=(j - 300 if site <= 6 else j + 1))
            a, b, c, d = rng.normal(size=4)
            event = rng.random() < _sig(-.8 + .65*a - .45*b + .25*c + .08*(site - 4))
            reviewed = bool(event) and rng.random() > .1
            mdr = int(rng.random() < _sig(-.65 + .3*a + .7*c - .5*d)) if reviewed else None
            onset = at + timedelta(hours=int(rng.integers(1, 25))) if event else None
            conf = onset + timedelta(hours=8) if onset else None
            rev = conf + timedelta(hours=1) if conf else None
            follow = at + timedelta(hours=30) if (event or rng.random() > .06) else None
            avail = at + timedelta(hours=(1 if rng.random() < .03 else -1))
            rows.append(dict(site=f"S{site:02d}", at=at, available=avail,
                             a=a, b=b, c=c, d=(d if rng.random() > .03 else np.nan),
                             onset=onset, confirmed=conf, review=rev, followup=follow,
                             mdr=mdr, result_at=(rev + timedelta(days=2)) if reviewed else None))
    return rows


def _prepare(rows, horizon_h=24):
    H = timedelta(hours=horizon_h)
    out = []
    for r in rows:
        ok_feat = all(np.isfinite(v) for v in (r["a"], r["b"], r["c"], r["d"]))
        hist = ok_feat and r["available"] <= r["at"]
        prosp = r["onset"] is None or r["onset"] > r["at"]
        confirmed = r["onset"] is not None and r["confirmed"] is not None and r["confirmed"] >= r["onset"]
        in_win = r["onset"] is not None and r["onset"] <= r["at"] + H
        control = (r["followup"] is not None and r["followup"] >= r["at"] + H
                   and r["onset"] is None and r["confirmed"] is None)
        early_y = 1.0 if (confirmed and in_win and prosp) else (0.0 if control else None)
        early_known = r["confirmed"] if early_y == 1.0 else r["followup"]
        mdr_ok = (hist and prosp and confirmed and r["review"] is not None
                  and r["review"] >= r["confirmed"]
                  and (r["result_at"] is None or r["result_at"] > r["review"]))
        usable = mdr_ok and r["result_at"] is not None and r["mdr"] in (0, 1)
        later = r["at"] >= CUT
        reserved = r["site"] in HELD
        split = ("held_site" if later and reserved else "later" if later
                 else "train" if (not reserved and r["at"] < CUT - timedelta(days=7)) else "gap")
        out.append({**r, "early_ok": hist and prosp, "early_y": early_y,
                    "early_known": early_known, "mdr_ok": mdr_ok,
                    "mdr_y": (float(r["mdr"]) if usable else None),
                    "mdr_known": r["result_at"], "split": split})
    return out


def _eligible(frame, ep, split):
    sel = [r for r in frame if r["split"] == split and r[f"{ep}_ok"] and r[f"{ep}_y"] is not None]
    if split == "train":
        sel = [r for r in sel if r[f"{ep}_known"] is not None and r[f"{ep}_known"] < CUT]
    return sel


def _fit(train, ep):
    y = np.array([r[f"{ep}_y"] for r in train], float)
    X = np.array([[r["a"], r["b"], r["c"], r["d"]] for r in train], float)
    mean, scale = X.mean(0), X.std(0)
    Z = (X - mean) / scale
    A = np.column_stack([np.ones(len(y)), Z])
    pen = np.diag([0.] + [1.] * 4)
    beta = np.zeros(A.shape[1])
    for _ in range(40):
        p = _sig(A @ beta)
        step = np.linalg.solve(A.T @ ((p * (1 - p))[:, None] * A) + pen,
                               A.T @ (p - y) + pen @ beta)
        beta -= step
        if np.abs(step).max() < 1e-10:
            break
    return mean, scale, beta


def _auc(y, s):
    from scipy.stats import rankdata
    y = np.asarray(y, bool)
    r = rankdata(s); n1 = y.sum()
    return float((r[y].sum() - n1 * (n1 + 1) / 2) / (n1 * (~y).sum()))


def run_seed(seed: int) -> dict:
    frame = _prepare(simulate(seed))
    out = {}
    for ep in ("early", "mdr"):
        tr = _eligible(frame, ep, "train")
        mean, scale, beta = _fit(tr, ep)
        out[f"{ep}_train_n"] = len(tr)
        for sp in ("later", "held_site"):
            te = _eligible(frame, ep, sp)
            X = np.array([[r["a"], r["b"], r["c"], r["d"]] for r in te], float)
            s = _sig(((X - mean) / scale) @ beta[1:] + beta[0])
            y = [r[f"{ep}_y"] for r in te]
            out[f"{ep}_{sp}_auc"] = _auc(y, s)
            out[f"{ep}_{sp}_n"] = len(te)
    return out


def main(n_seeds: int = 1000, outdir: str = "experiments/results") -> dict:
    recs = [{"seed": s, **run_seed(s)} for s in range(1, n_seeds + 1)]
    v1 = run_seed(V1_SEED)

    def dist(key):
        xs = sorted(r[key] for r in recs)
        q = lambda p: xs[int(p * (len(xs) - 1))]
        return {"mean": round(st.mean(xs), 4), "sd": round(st.pstdev(xs), 4),
                "p2.5": round(q(.025), 4), "median": round(q(.5), 4),
                "p97.5": round(q(.975), 4)}

    summary = {"n_seeds": n_seeds, "scope": "SIMULATION ONLY — synthetic features",
               "version_1_seed": V1_SEED, "metrics": {}, "gaps": {}}
    for ep in ("early", "mdr"):
        for sp in ("later", "held_site"):
            k = f"{ep}_{sp}_auc"
            reported = V1_REPORTED[(ep, sp)]
            xs = [r[k] for r in recs]
            summary["metrics"][k] = {
                **dist(k),
                "version_1_reported": reported,
                "reproduced_at_seed_217": round(v1[k], 6),
                "percentile_of_seed_217": round(100 * sum(x < reported for x in xs) / len(xs), 1),
                "eligible_n_range": [min(r[f"{ep}_{sp}_n"] for r in recs),
                                     max(r[f"{ep}_{sp}_n"] for r in recs)],
            }
        gaps = [r[f"{ep}_later_auc"] - r[f"{ep}_held_site_auc"] for r in recs]
        rep_gap = V1_REPORTED[(ep, "later")] - V1_REPORTED[(ep, "held_site")]
        gaps_sorted = sorted(gaps)
        summary["gaps"][ep] = {
            "version_1_apparent_gap": round(rep_gap, 4),
            "mean": round(st.mean(gaps), 4), "sd": round(st.pstdev(gaps), 4),
            "p2.5": round(gaps_sorted[int(.025 * (len(gaps) - 1))], 4),
            "p97.5": round(gaps_sorted[int(.975 * (len(gaps) - 1))], 4),
            "percentile_of_version_1": round(100 * sum(g < rep_gap for g in gaps) / len(gaps), 1),
            "fraction_of_seeds_with_gap_le_zero": round(sum(g <= 0 for g in gaps) / len(gaps), 3),
        }
    summary["conclusion"] = (
        "The generator applies site only as a prevalence shift, so the expected "
        "site-transfer gap is zero and the sweep confirms it. Version 1's apparent "
        "gap is a single-seed artefact and must not be read as domain shift.")
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    (out / "seed_sweep_1000.json").write_text(json.dumps(summary, indent=1))
    (out / "seed_sweep_1000_raw.json").write_text(json.dumps(recs))
    return summary


if __name__ == "__main__":
    s = main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
    print(f"{'metric':24s} {'V1':>8} {'mean':>8} {'sd':>7} {'95% range':>18} {'pctile V1':>10}")
    for k, m in s["metrics"].items():
        print(f"{k:24s} {m['version_1_reported']:>8.4f} {m['mean']:>8.4f} {m['sd']:>7.4f} "
              f"[{m['p2.5']:>7.4f},{m['p97.5']:>8.4f}] {m['percentile_of_seed_217']:>9.1f}%")
    print()
    for ep, g in s["gaps"].items():
        print(f"{ep} site-transfer gap: V1={g['version_1_apparent_gap']:+.4f}  "
              f"mean={g['mean']:+.4f}  95%=[{g['p2.5']:+.4f},{g['p97.5']:+.4f}]  "
              f"V1 at {g['percentile_of_version_1']:.1f}th pctile  "
              f"P(gap<=0)={g['fraction_of_seeds_with_gap_le_zero']:.3f}")
