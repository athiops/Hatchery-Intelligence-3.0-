"""Research figures for the endogenous-inspection investigation.

Figure 22: where onset sits inside an observed bracket, as the inspection regime
           changes from non-informative to strongly suspicion-driven.
Figure 23: uniform-within-bracket imputation against the tilt correction, with
           the simulated truth, across the nine tested configurations.
"""
from __future__ import annotations

import json
import pathlib
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import tilt  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIGDIR = ROOT / "figures"
FIGDIR.mkdir(exist_ok=True)

INK, GREY, LIGHT = "#16212B", "#5A6B7A", "#93A3B1"
ACCENT, WARN, AMBER = "#0D5C7D", "#B4472F", "#9A6A1F"
FULL_W = 6.9

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans"],
    "axes.edgecolor": LIGHT, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": GREY, "ytick.color": GREY, "axes.linewidth": 0.8,
})


def figure_22() -> pathlib.Path:
    """Conditional onset distribution inside one observed bracket."""
    f = tilt.onset_pmf("flat")
    L, U = 4, 14
    regimes = [((0.25, 0.25), "non-informative  a = b = 0.25", LIGHT),
               ((0.10, 0.60), "suspicion-driven  a = 0.10, b = 0.60", AMBER),
               ((0.05, 0.85), "strongly suspicion-driven  a = 0.05, b = 0.85", ACCENT)]

    fig, ax = plt.subplots(figsize=(FULL_W, 2.7))
    width = 0.26
    for i, ((a, b), label, colour) in enumerate(regimes):
        ks, w = tilt.conditional_onset(L, U, f, a, b)
        ax.bar(ks + (i - 1) * width, w, width, color=colour, label=label, zorder=2)

    ax.axvline(L + 0.5, color=WARN, linewidth=1.0, linestyle="--", zorder=3)
    ax.axvline(U + 0.5, color=WARN, linewidth=1.0, linestyle="--", zorder=3)
    top = ax.get_ylim()[1]
    ax.set_ylim(0, top * 1.06)
    ax.text(L + 0.62, top * 0.46, "last negative (L)", fontsize=6.3, color=WARN)
    ax.text(U + 0.42, top * 0.46, "first positive (U)", fontsize=6.3, color=WARN,
            ha="right")
    ax.set_xlabel("Onset time within the observed bracket", fontsize=7.4)
    ax.set_ylabel("Conditional probability", fontsize=7.4)
    ax.set_xticks(range(L + 1, U + 1))
    ax.tick_params(labelsize=6.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=6.4, frameon=False, loc="upper left", handlelength=1.2)
    fig.tight_layout(pad=0.5)
    out = FIGDIR / "fig22_bracket_tilt.png"
    fig.savefig(out, dpi=400)
    plt.close(fig)
    return out


def figure_23() -> pathlib.Path:
    """Uniform imputation against the tilt correction, across configurations."""
    rows = json.loads((ROOT / "results" / "tilt.json").read_text())["rows"]
    labels = [f"{r['law']}\n{r['a']:.2f} / {r['b']:.2f}" for r in rows]
    truth = np.array([r["truth"] for r in rows])
    unif = np.array([r["uniform_within_bracket"] for r in rows])
    tiltv = np.array([r["model_implied"] for r in rows])
    lo = np.array([r["published_lower"] for r in rows])
    hi = np.array([r["published_upper"] for r in rows])
    x = np.arange(len(rows))

    fig, ax = plt.subplots(figsize=(FULL_W, 3.0))
    ax.vlines(x, lo, hi, color=LIGHT, linewidth=7, alpha=0.5, zorder=1,
              label="published assumption-free bound")
    ax.plot(x, truth, "o", color=INK, markersize=5, zorder=4, label="simulated truth")
    ax.plot(x, tiltv, "^", color=ACCENT, markersize=5, zorder=3,
            label="tilt-corrected expectation")
    ax.plot(x, unif, "v", color=WARN, markersize=5, zorder=3,
            label="uniform within the bracket")
    for xi, t, u in zip(x, truth, unif):
        ax.annotate("", xy=(xi + 0.17, t), xytext=(xi + 0.17, u),
                    arrowprops=dict(arrowstyle="<->", color=WARN, lw=0.7,
                                    shrinkA=0, shrinkB=0))
        ax.text(xi + 0.24, (t + u) / 2, f"{u - t:+.2f}", fontsize=5.9,
                color=WARN, va="center")

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=6.4, linespacing=1.3)
    ax.set_xlabel("onset law  /  inspection rates a / b", fontsize=7.0)
    ax.set_ylabel("Lead-window sensitivity", fontsize=7.4)
    ax.set_ylim(0, 1.05)
    ax.tick_params(labelsize=6.6)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.legend(fontsize=6.3, frameon=False, ncol=2, loc="lower left",
              handlelength=1.4, columnspacing=1.6)
    fig.tight_layout(pad=0.5)
    out = FIGDIR / "fig23_uniform_vs_tilt.png"
    fig.savefig(out, dpi=400)
    plt.close(fig)
    return out


if __name__ == "__main__":
    for p in (figure_22(), figure_23()):
        print("wrote", p.name)
