"""Regenerate the manuscript's results figures from the archived probe CSVs."""

import csv
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Rectangle

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent / "Validation" / "results"
SLOTS = [f"{row}{col:02}" for row in "ABCD" for col in range(1, 9)]
PLACEMENTS = ("C01", "B05", "D02")
SCENARIOS = ("Full cooling", "CRAC-1 off", "CRAC-3 off")
CASE_LABEL = {"": SCENARIOS[0], "CRAC-1": SCENARIOS[1], "CRAC-3": SCENARIOS[2]}
COLORS = ("#3F5975", "#A64A1D", "#08786F")
STYLES = ("-", "--", "-.")


def read_cases(path, scenarios=SCENARIOS, placements=PLACEMENTS):
    cases = {(condition, placement): np.full((181, 32), np.nan)
             for condition in scenarios for placement in placements}
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["scenario"] == "Normal" or row["offline_crac"] not in CASE_LABEL:
                continue
            key = CASE_LABEL[row["offline_crac"]], row["peak_load_slot"]
            if key not in cases:
                continue
            index = int(row["time_s"]), SLOTS.index(row["rack_slot"])
            if not np.isnan(cases[key][index]):
                raise ValueError(f"{path}: duplicate sample {key} {index}")
            cases[key][index] = float(row["inlet_c"])
    if not all(np.isfinite(case).all() for case in cases.values()):
        raise ValueError(f"{path}: incomplete temperatures")
    return cases


def save(fig, name):
    fig.savefig(HERE / f"{name}.pdf", facecolor="white")
    plt.close(fig)


def style_grid(ax, axis="both"):
    ax.grid(axis=axis, linewidth=.45, color="#dbe1e7")
    ax.set_axisbelow(True)
    ax.tick_params(length=2.5, pad=3)


def plot_transients(models):
    fig, axes = plt.subplots(2, 3, figsize=(7.15, 3.7), sharex=True,
                             sharey="row", layout="constrained")
    for i, (model, cases) in enumerate(models.items()):
        for j, scenario in enumerate(SCENARIOS):
            ax = axes[i, j]
            for slot, color, line in zip(PLACEMENTS, COLORS, STYLES, strict=True):
                peak = cases[scenario, slot].max(axis=1)
                ax.plot(np.arange(181), peak, color=color, ls=line, label=slot)
            ax.set_title(f"({chr(97+3*i+j)}) {scenario}", loc="left")
            ax.set(xlim=(0, 180), xticks=(0, 60, 120, 180))
            if i == 1:
                ax.set_xlabel("Elapsed time (s)")
            style_grid(ax)
        axes[i, 0].set_ylabel(f"{model}\nMaximum inlet (°C)")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=3, frameon=False)
    save(fig, "scenario-transients")


def plot_agreement(models):
    fig, axes = plt.subplots(1, 3, figsize=(7.15, 2.35), sharey=True,
                             layout="constrained")
    two_d, cfd = models.values()
    for i, (ax, scenario) in enumerate(zip(axes, SCENARIOS, strict=True)):
        for slot, color, line in zip(PLACEMENTS, COLORS, STYLES, strict=True):
            error = np.abs(two_d[scenario, slot] - cfd[scenario, slot]).ravel()
            x = np.r_[0, np.sort(error)]
            ax.step(x, np.arange(len(x)) / len(error), where="post", color=color,
                    ls=line, label=slot)
        ax.set_title(f"({chr(97+i)}) {scenario}", loc="left")
        ax.set(xlim=(0, 12), ylim=(0, 1.025), xticks=(0, 3, 6, 9, 12),
               xlabel="Absolute difference (°C)")
        style_grid(ax)
    axes[0].set(ylabel="Fraction of matched samples", yticks=(0, .25, .5, .75, 1))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="outside upper center", ncols=3, frameon=False)
    save(fig, "agreement-ecdf")


def plot_hotspots(models):
    fig, axes = plt.subplots(2, 2, figsize=(7.15, 3.25), sharex=True,
                             sharey=True, layout="constrained")
    for i, (model, cases) in enumerate(models.items()):
        for j, slot in enumerate(PLACEMENTS[1:]):
            ax = axes[i, j]
            values = cases[SCENARIOS[2], slot][-1].reshape(4, 8)
            image = ax.imshow(values, cmap="cividis", vmin=18, vmax=36,
                              interpolation="nearest", aspect="auto")
            row, col = np.unravel_index(values.argmax(), values.shape)
            ax.add_patch(Rectangle((col-.46, row-.46), .92, .92, lw=1.4,
                                   ec="white", fill=False))
            ax.set_title(f"({chr(97+2*i+j)}) {model} · {slot}", loc="left")
            ax.set(xticks=range(8), xticklabels=range(1, 9),
                   yticks=range(4), yticklabels=list("ABCD"))
            ax.tick_params(length=0)
            if i == 1:
                ax.set_xlabel("Rack column")
    for ax in axes[:, 0]:
        ax.set_ylabel("Rack row")
    fig.colorbar(image, ax=axes, label="Inlet temperature (°C)", ticks=[18, 22, 26, 30, 34, 36])
    save(fig, "outage-hotspots")


def plot_sensitivity(nominal):
    entries = [("Nominal", nominal)]
    for label, directory in (("Interrupted", "time-step"),
                             ("Uninterrupted", "time-step-uninterrupted"),
                             ("Finer mesh", "finer-mesh")):
        entries.append((label, read_cases(RESULTS / directory / "cfd-traces.csv",
                                          (SCENARIOS[2],), PLACEMENTS[1:])))
    fig, (ax, summary) = plt.subplots(1, 2, figsize=(7.15, 2.85),
                                     width_ratios=(1.65, 1), layout="constrained")
    colors = ("#697687", COLORS[1], "#1f5b9a", COLORS[2])
    gaps = []
    for (label, case), color, line in zip(entries, colors, (":", "--", "-", "-."), strict=True):
        b, d = [case[SCENARIOS[2], slot].max(axis=1) for slot in PLACEMENTS[1:]]
        ax.plot(np.arange(181), d - b, ls=line, color=color, label=label)
        gaps.append(d.max() - b.max())
    for second, label, delta in ((18, "B05 restart", 3), (168, "D02 restart", -3)):
        ax.axvline(second, color=COLORS[1], alpha=.48, ls=":", lw=.9)
        ax.text(second+delta, .96, label, transform=ax.get_xaxis_transform(),
                ha="left" if delta > 0 else "right", va="top", fontsize=7, color=COLORS[1])
    ax.axhline(0, color="#444", lw=.65)
    ax.set(title="(a) Difference at each sampled second", xlabel="Elapsed time (s)",
           ylabel="D02 minus B05 (°C)", xlim=(0, 180), xticks=(0, 45, 90, 135, 180))
    ax.legend(loc="lower right", ncols=2, frameon=True, fontsize=7)
    summary.hlines(range(4), 0, gaps, color=colors, linewidth=2)
    summary.scatter(gaps, range(4), color=colors, s=18, zorder=3)
    for i, gap in enumerate(gaps):
        summary.text(gap+.024, i, f"{gap:.3f}", va="center", fontsize=8)
    summary.set(title="(b) Difference between episode peaks", xlabel="D02 minus B05 (°C)",
                xlim=(0, .79), ylim=(3.55, -.55), yticks=range(4),
                yticklabels=[label for label, _ in entries], xticks=(0, .2, .4, .6))
    style_grid(ax)
    style_grid(summary, axis="x")
    save(fig, "paired-gaps")


if __name__ == "__main__":
    plt.rcParams.update({"font.family": "serif", "font.size": 8.5, "axes.titlesize": 9,
                         "axes.spines.top": False, "axes.spines.right": False,
                         "lines.linewidth": 1.45, "pdf.fonttype": 42})
    models = {"2D": read_cases(RESULTS / "nominal/unity-rack-traces.csv"),
              "Nominal CFD": read_cases(RESULTS / "nominal/cfd-traces.csv")}
    plot_transients(models)
    plot_agreement(models)
    plot_hotspots(models)
    plot_sensitivity(models["Nominal CFD"])
