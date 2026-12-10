"""the paper's figures, drawn from the saved result tables.

nothing here estimates anything. every figure reads the csv files the analysis
stages wrote, so a figure can never disagree with a table. the style follows
the manuscript: latin modern if it is installed, a serif fallback otherwise,
no gridlines, outward ticks, capped 95 percent intervals.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import FancyBboxPatch, Rectangle
from matplotlib.ticker import FuncFormatter, MaxNLocator

INK = "#14213D"
GRAY = "#6B7280"
NAVY = "#1F4E8C"
STEEL = "#9AA4B2"
LIGHT = "#DCE5F2"
ZERO = "#A9B1BD"
FAINT = "#F3F5F8"
MINUS = "−"

METHOD_STYLE = {"interaction": (NAVY, "o", True),
                "causal_forest": (STEEL, "s", True),
                "dr_learner": (INK, "^", False)}
METHOD_NAME = {"interaction": "Interaction regression",
               "causal_forest": "Causal forest",
               "dr_learner": "DR learner"}
GROUP_STYLE = {"no_prior_SNAP": (STEEL, "o"), "prior_SNAP": (NAVY, "o")}

SIZE = 9
MARKER = 4.4
LINE = .6
BAR = .95
CAP = 2.2
NOTE = 8


def _serif():
    """latin modern if available, otherwise a serif that is always present."""
    installed = {f.name for f in matplotlib.font_manager.fontManager.ttflist}
    for name in ["Latin Modern Roman", "CMU Serif", "DejaVu Serif"]:
        if name in installed:
            return name
    return "serif"


def use_paper_style():
    plt.rcParams.update(plt.rcParamsDefault)
    plt.rcParams.update({
        "font.family": _serif(), "mathtext.fontset": "cm", "font.size": SIZE,
        "axes.titlesize": SIZE, "axes.labelsize": SIZE,
        "xtick.labelsize": SIZE * .93, "ytick.labelsize": SIZE * .93,
        "legend.fontsize": SIZE * .93, "axes.linewidth": LINE,
        "axes.edgecolor": INK, "axes.spines.top": False,
        "axes.spines.right": False, "axes.grid": False,
        "xtick.direction": "out", "ytick.direction": "out",
        "xtick.major.size": 3, "ytick.major.size": 3,
        "xtick.major.width": LINE, "ytick.major.width": LINE,
        "xtick.color": INK, "ytick.color": INK, "axes.labelcolor": INK,
        "text.color": INK, "legend.frameon": False, "axes.unicode_minus": True,
        "pdf.fonttype": 3, "svg.fonttype": "path", "figure.facecolor": "white",
        "savefig.facecolor": "white", "axes.titlelocation": "left",
        "axes.titlepad": 6,
    })


def dollars(value, _=None):
    return (MINUS if value < 0 else "") + "$" + f"{abs(value):,.0f}"


def plain_number(value, _=None):
    return f"{value:,.0f}".replace("-", MINUS)


def _panel(ax, letter, title):
    ax.set_title(f"({letter}) {title}", loc="left", fontsize=SIZE, pad=SIZE * .6)


def _interval(ax, position, estimate, low, high, colour, marker="o",
              filled=True, horizontal=False, size=None):
    """one point with a capped 95 percent interval."""
    style = dict(fmt=marker, color=colour, ms=size or MARKER,
                 mfc=colour if filled else "white", mec=colour,
                 mew=BAR * .9, elinewidth=BAR, capsize=CAP, capthick=BAR, zorder=3)
    if horizontal:
        ax.errorbar(estimate, position,
                    xerr=[[estimate - low], [high - estimate]], **style)
    else:
        ax.errorbar(position, estimate,
                    yerr=[[estimate - low], [high - estimate]], **style)


def _zero(ax, horizontal=True):
    line = ax.axhline if horizontal else ax.axvline
    line(0, color=ZERO, lw=LINE, ls=(0, (4, 3)), zorder=1)


def _quartile_axis(ax, frame, colour, marker, filled):
    """predicted means as a dashed line, estimated effects with intervals."""
    ax.plot(frame.quartile - .12, frame.predicted_mean, color=GRAY, lw=LINE,
            ls=(0, (2.5, 2)), zorder=2)
    ax.plot(frame.quartile - .12, frame.predicted_mean, "D", ms=MARKER * .8,
            mfc="white", mec=GRAY, mew=BAR * .8, zorder=3)
    for _, r in frame.iterrows():
        _interval(ax, r.quartile + .12, r.estimate, r.ci_low, r.ci_high,
                  colour, marker, filled)
    _zero(ax)
    ax.set_xticks([1, 2, 3, 4], ["Q1", "Q2", "Q3", "Q4"])
    ax.set_xlim(.4, 4.6)


class Figures:
    """draw every manuscript figure from one results directory."""

    def __init__(self, results=None, output=None):
        from oregon.analysis import FIGURES, RESULTS
        self.results = Path(results or RESULTS)
        self.output = Path(output or FIGURES)
        self.output.mkdir(parents=True, exist_ok=True)
        use_paper_style()

    def table(self, name):
        return pd.read_csv(self.results / name)

    def _row(self, frame, **filters):
        for key, value in filters.items():
            frame = frame[frame[key].astype(str) == str(value)]
        return frame.iloc[0]

    def save(self, fig, stem):
        for extension in ("pdf", "png", "svg"):
            fig.savefig(self.output / f"{stem}.{extension}",
                        dpi=400 if extension == "png" else None,
                        bbox_inches="tight", pad_inches=.03)
        plt.close(fig)
        return stem

    # ------------------------------------------------- figure 1, the design

    def causal_diagram(self):
        """how the lottery identifies the effect of coverage.

        the edge labels carry the first stage and the office-visit 2sls
        estimate, read from the average-effect table, so the diagram cannot
        drift away from the numbers in table 1.
        """
        estimates = self.table("average_effects.csv")
        first = self._row(estimates, outcome="doc_num_mod_12m", estimand="FS")
        iv = self._row(estimates, outcome="doc_num_mod_12m", estimand="IV")
        fig, ax = plt.subplots(figsize=(4.65, 2.75))
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 62)
        ax.axis("off")

        def node(x, y, text, radius=7.0, face="white", edge=INK):
            ax.add_patch(plt.Circle((x, y), radius, fc=face, ec=edge, lw=.8, zorder=3))
            ax.text(x, y, text, ha="center", va="center", fontsize=SIZE + 1,
                    zorder=4, style="italic")

        def edge(x0, y0, x1, y1, label=None, dashed=False, rad=0.0):
            ax.annotate("", (x1, y1), (x0, y0), zorder=2, arrowprops=dict(
                arrowstyle="-|>", color=GRAY if dashed else INK, lw=.8,
                mutation_scale=8, shrinkA=8, shrinkB=8,
                linestyle=(0, (3, 2)) if dashed else "solid",
                connectionstyle=f"arc3,rad={rad}"))
            if label:
                ax.text((x0 + x1) / 2, (y0 + y1) / 2 + 4.2, label, ha="center",
                        va="bottom", fontsize=NOTE - .6, color=INK)

        # the shaded box marks what every regression conditions on
        ax.add_patch(FancyBboxPatch((6, 6), 88, 34, boxstyle="round,pad=1.2",
                                    fc=FAINT, ec=STEEL, lw=.6, zorder=0))
        ax.text(94, 9.5, "conditioning on $s(i)$", ha="right", va="bottom",
                fontsize=NOTE - .6, color=GRAY)
        node(17, 23, "Z")
        node(50, 23, "D")
        node(83, 23, "Y")
        node(66, 51, "U", face=FAINT, edge=STEEL)
        edge(17, 23, 50, 23, f"{first.estimate * 100:.2f} pp ({first.se * 100:.2f})")
        edge(50, 23, 83, 23, f"{iv.estimate:.3f} ({iv.se:.3f})")
        edge(66, 51, 50, 23, dashed=True)
        edge(66, 51, 83, 23, dashed=True)
        labels = [(33, 14, "1"), (62, 32, "2"), (41, 30, "3"), (24, 30, "4")]
        for x, y, text in labels:
            ax.add_patch(plt.Circle((x, y), 2.6, fc="white", ec=INK, lw=.5, zorder=5))
            ax.text(x, y, text, ha="center", va="center", fontsize=NOTE - 1.4, zorder=6)
        ax.text(17, 12, "lottery\nselection", ha="center", va="top",
                fontsize=NOTE - .6, color=GRAY)
        ax.text(50, 12, "Medicaid\ncoverage", ha="center", va="top",
                fontsize=NOTE - .6, color=GRAY)
        ax.text(83, 12, "visits or\nspending", ha="center", va="top",
                fontsize=NOTE - .6, color=GRAY)
        ax.text(66, 59, "unobserved health,\nneed and income", ha="center",
                va="top", fontsize=NOTE - .6, color=GRAY)
        fig.subplots_adjust(0, 0, 1, 1)
        return self.save(fig, "Figure_1_DAG")

    # ------------------------------------------------- figure 2, prior snap

    def snap(self):
        """enrollment, visit itt and visit 2sls by prior snap participation.

        all three panels use the same office-visit sample, so the first stage
        shown here is the one estimated on that sample rather than on all
        respondents.
        """
        groups = self.table("subgroup_effects.csv")
        panels = [("FS", 100, "First stage", "Enrollment effect (pp)", (0, 42), 2),
                  ("ITT", 1, "Lottery effect (ITT)", "Office visits, 6 months", (0, .7), 3),
                  ("IV", 1, "Medicaid effect (2SLS)", "Office visits, 6 months", (0, 1.8), 3)]
        fig, axes = plt.subplots(1, 3, figsize=(6.5, 2.3))
        for ax, letter, (estimand, scale, title, label, limits, places) in zip(axes, "abc", panels):
            for i, group in enumerate(["no_prior_SNAP", "prior_SNAP"]):
                r = self._row(groups, outcome="doc_num_mod_12m", estimand=estimand,
                              group_variable="snap_group", group=group)
                colour, marker = GROUP_STYLE[group]
                _interval(ax, i, r.estimate * scale, r.ci_low * scale,
                          r.ci_high * scale, colour, marker)
                ax.annotate(f"{r.estimate * scale:.{places}f}", (i, r.estimate * scale),
                            xytext=(MARKER + 3, 0), textcoords="offset points",
                            va="center", fontsize=NOTE, color=INK)
            ax.set_xticks([0, 1], ["No prior\nSNAP", "Prior\nSNAP"])
            ax.set_xlim(-.5, 1.7)
            ax.set_ylim(*limits)
            ax.yaxis.set_major_locator(MaxNLocator(4))
            ax.set_ylabel(label)
            ax.tick_params(axis="x", length=0)
            _panel(ax, letter, title)
        fig.tight_layout(w_pad=1.6)
        return self.save(fig, "Figure_2_SNAP")

    # --------------------------------------- figure 3, predicted-effect groups

    def predicted_effects(self):
        """what each method predicted against what the quartiles actually show."""
        gates = self.table("learner_gates.csv")
        rows = [("doc", "Office visits"), ("oop", "OOP spending ($)")]
        fig, axes = plt.subplots(2, 3, figsize=(6.5, 4.1), sharey="row", squeeze=False)
        letters = iter("abcdef")
        for i, (outcome, label) in enumerate(rows):
            for j, method in enumerate(METHOD_NAME):
                ax = axes[i, j]
                colour, marker, filled = METHOD_STYLE[method]
                frame = gates[(gates.outcome == outcome) & (gates.method == method)]
                _quartile_axis(ax, frame.sort_values("quartile"), colour, marker, filled)
                _panel(ax, next(letters), METHOD_NAME[method])
                if j == 0:
                    ax.set_ylabel(f"{label}\nlottery effect")
                if outcome == "oop":
                    ax.yaxis.set_major_formatter(FuncFormatter(plain_number))
        axes[0, 0].set_ylim(-.35, 1.3)
        axes[1, 0].set_ylim(-175, 110)
        handles = [
            Line2D([], [], color=GRAY, ls=(0, (2.5, 2)), marker="D", mfc="white",
                   mec=GRAY, ms=MARKER * .8, lw=LINE, label="Mean predicted effect"),
            Line2D([], [], color=INK, marker="o", ms=MARKER, lw=BAR,
                   label="Validation estimate (95% CI)")]
        fig.supxlabel("Quartile of predicted lottery effect", fontsize=SIZE, y=.1)
        fig.legend(handles=handles, loc="lower center", ncol=2,
                   bbox_to_anchor=(.5, 0), handlelength=2.2)
        fig.tight_layout(rect=(0, .1, 1, 1), w_pad=.5, h_pad=1.0)
        return self.save(fig, "Figure_3_Predicted_Effects")

    # ------------------------------------------- figure 4, the three splits

    def household_splits(self):
        """the top-minus-bottom quartile gap under all three allocations.

        the three allocations reuse the same people, so these are correlated
        checks on one result rather than three independent replications.
        """
        splits = self.table("learner_splits.csv")
        fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.6))
        panels = [(axes[0], "a", "doc", "Office visits",
                   f"Q4 {MINUS} Q1 lottery effect (visits)"),
                  (axes[1], "b", "oop", "Out-of-pocket spending",
                   f"Q4 {MINUS} Q1 lottery effect ($)")]
        for ax, letter, outcome, title, label in panels:
            ax.axvspan(-.45, .45, color=FAINT, lw=0, zorder=0)
            for k, method in enumerate(METHOD_NAME):
                colour, marker, filled = METHOD_STYLE[method]
                for i, split in enumerate("ABC"):
                    r = self._row(splits, outcome=outcome, method=method, split=split)
                    _interval(ax, i + (k - 1) * .24, r.q4_minus_q1,
                              r.q4_minus_q1_ci_low, r.q4_minus_q1_ci_high,
                              colour, marker, filled)
            _zero(ax)
            ax.set_xlim(-.5, 2.5)
            ax.tick_params(axis="x", length=0)
            ax.set_xticks([0, 1, 2], ["Primary", "Second", "Third"])
            ax.set_ylabel(label)
            ax.set_xlabel("Household split")
            _panel(ax, letter, title)
        axes[1].yaxis.set_major_formatter(FuncFormatter(plain_number))
        handles = [Line2D([], [], color=METHOD_STYLE[m][0], marker=METHOD_STYLE[m][1],
                          mfc=METHOD_STYLE[m][0] if METHOD_STYLE[m][2] else "white",
                          lw=BAR, ms=MARKER, label=METHOD_NAME[m]) for m in METHOD_NAME]
        fig.legend(handles=handles, loc="lower center", ncol=3, bbox_to_anchor=(.5, 0))
        fig.tight_layout(rect=(0, .09, 1, 1), w_pad=2.5)
        return self.save(fig, "Figure_4_Household_Splits")

    # ------------------------------------- figure 5, missing spending amounts

    def missing_spending(self):
        """how far the unobserved would have to differ to overturn the result.

        the adjusted effect is exactly linear in the assumed departure, so the
        line is drawn from the two fitted endpoints of the saved grid.
        """
        grid = self.table("observation_delta_grid.csv")
        tips = self.table("observation_tipping_points.csv")
        fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.55), sharey=True)
        panels = [("respondents", "respondent_total_amount_missing", 1200,
                   "Unreported amounts"),
                  ("positive_weight_sample", "survey_nonresponse", 120,
                   "Survey nonresponse")]
        for ax, letter, (scope, subset, top, title) in zip(axes, "ab", panels):
            d = grid[(grid.scope == scope) & (grid.missing_subset == subset)
                     & (grid["mode"] == "selected_only")]
            x = np.linspace(0, top, 200)
            straight = lambda column: np.polyval(
                np.polyfit(d.delta_selected, d[column], 1), x)
            ax.fill_between(x, straight("ci_low"), straight("ci_high"),
                            color=LIGHT, lw=0, zorder=1)
            _zero(ax)
            ax.plot(x, straight("estimate"), color=NAVY, lw=BAR * 1.3, zorder=3)
            t = self._row(tips, scope=scope, missing_subset=subset)
            marks = [(t.selected_delta_for_zero_upper_ci, GRAY, (0, (1.5, 1.5))),
                     (t.selected_delta_for_zero_point, INK, (0, (4, 2)))]
            for value, colour, dash in marks:
                ax.axvline(value, color=colour, lw=LINE * 1.2, ls=dash, zorder=2)
                ax.annotate(f"${value:,.0f}", (value, 1),
                            xycoords=("data", "axes fraction"), xytext=(3, -2),
                            textcoords="offset points", va="top",
                            fontsize=NOTE, color=colour)
            ax.set_xlim(0, top)
            ax.set_ylim(-68, 60)
            ax.set_xticks(np.linspace(0, top, 4))
            ax.xaxis.set_major_formatter(FuncFormatter(dollars))
            ax.yaxis.set_major_formatter(FuncFormatter(dollars))
            ax.set_xlabel("Selected-arm departure, δ ($)")
            _panel(ax, letter, title)
        axes[0].set_ylabel("Lottery effect on OOP ($)")
        handles = [Rectangle((0, 0), 1, 1, color=LIGHT, label="95% CI"),
                   Line2D([], [], color=NAVY, lw=BAR * 1.3, label="Estimate"),
                   Line2D([], [], color=GRAY, ls=(0, (1.5, 1.5)), lw=LINE * 1.2,
                          label="Upper CI = 0"),
                   Line2D([], [], color=INK, ls=(0, (4, 2)), lw=LINE * 1.2,
                          label="Estimate = 0")]
        fig.legend(handles=handles, loc="lower center", ncol=4,
                   bbox_to_anchor=(.5, 0), handlelength=2)
        fig.tight_layout(rect=(0, .1, 1, 1), w_pad=1.5)
        return self.save(fig, "Figure_5_Missing_Spending")

    # ------------------------------------------- figure a1, the sample flow

    def sample_flow(self):
        """from the public-use roster down to the two household halves."""
        counts = pd.read_json(self.results / "sample_counts.json", typ="series")
        fig, ax = plt.subplots(figsize=(6.5, 3.9))
        ax.set_xlim(0, 100)
        ax.set_ylim(0, 100)
        ax.axis("off")

        def box(cx, cy, w, h, text, kind="plain"):
            face, edge, lw = {"plain": ("white", INK, .6),
                              "key": (FAINT, NAVY, 1.0),
                              "split": ("white", NAVY, 1.0)}[kind]
            ax.add_patch(FancyBboxPatch((cx - w / 2, cy - h / 2), w, h,
                                        boxstyle="square,pad=0", fc=face,
                                        ec=edge, lw=lw))
            ax.text(cx, cy, text, ha="center", va="center", fontsize=SIZE,
                    linespacing=1.25)

        def arrow(x0, y0, x1, y1, colour=INK):
            ax.annotate("", (x1, y1), (x0, y0), arrowprops=dict(
                arrowstyle="-|>", color=colour, lw=LINE, mutation_scale=7,
                shrinkA=0, shrinkB=0))

        width, height = 52, 7.4
        n = lambda key: f"{counts[key]:,}"
        ladder = [(95, f"Public-use roster  n = {n('public_use_roster')}"),
                  (84, f"Mailed survey  n = {n('mailed_12m_survey')}"),
                  (73, f"Returned survey  n = {n('returned_survey')}"),
                  (62, f"Positive survey weight  n = {n('respondents_positive_weight')}")]
        for y, text in ladder:
            box(50, y, width, height, text, "key" if y == 62 else "plain")
        for (top, _), (below, _) in zip(ladder[:-1], ladder[1:]):
            arrow(50, top - height / 2, 50, below + height / 2)
        arrow(50, 67.5, 77, 67.5, GRAY)
        ax.text(78, 67.5, f"Zero weight  n = {n('returned_zero_weight')}",
                fontsize=SIZE * .9, color=GRAY, va="center")
        box(23, 46, 42, 10, f"Observed office visits\nn = {n('office_visit_sample')}")
        box(77, 46, 42, 10, f"Processed OOP spending\nn = {n('processed_spending_sample')}")
        arrow(40, 62 - height / 2, 25, 51)
        arrow(60, 62 - height / 2, 75, 51)
        box(50, 29.5, 52, 10, f"Common sample  n = {n('common_learner_sample')}\n"
                              f"{n('common_learner_households')} households", "key")
        arrow(23, 41, 40, 34.5)
        arrow(77, 41, 60, 34.5)
        box(23, 8, 42, 10, f"Development  n = {n('development_people')}\n"
                           f"{n('development_households')} households", "split")
        box(77, 8, 42, 10, f"Validation  n = {n('evaluation_people')}\n"
                           f"{n('evaluation_households')} households", "split")
        arrow(42, 24.5, 27, 13)
        arrow(58, 24.5, 73, 13)
        fig.subplots_adjust(0, 0, 1, 1)
        return self.save(fig, "Figure_A1_Study_Sample")

    # --------------------------------------- figure a2, instrumental forest

    def instrumental_forest(self):
        """the iv forest's predicted ordering against grouped 2sls estimates."""
        groups = self.table("iv_forest_gates.csv")
        fig, axes = plt.subplots(1, 2, figsize=(6.5, 2.55))
        panels = [(axes[0], "a", "doc", "Office visits", "Medicaid effect (visits)"),
                  (axes[1], "b", "oop", "Out-of-pocket spending", "Medicaid effect ($)")]
        for ax, letter, outcome, title, label in panels:
            d = groups[(groups.outcome_label == outcome)
                       & (groups.estimand == "IV")].copy()
            d["quartile"] = d.group.astype(int)
            d["predicted_mean"] = d.predicted_iv_mean
            _quartile_axis(ax, d.sort_values("quartile"), NAVY, "o", True)
            ax.set_ylabel(label)
            ax.set_xlabel("Quartile of predicted Medicaid effect")
            _panel(ax, letter, title)
        axes[1].yaxis.set_major_formatter(FuncFormatter(plain_number))
        handles = [
            Line2D([], [], color=GRAY, ls=(0, (2.5, 2)), marker="D", mfc="white",
                   mec=GRAY, ms=MARKER * .8, lw=LINE, label="Mean forest prediction"),
            Line2D([], [], color=NAVY, marker="o", ms=MARKER, lw=BAR,
                   label="Validation 2SLS (95% CI)")]
        fig.legend(handles=handles, loc="lower center", ncol=2, bbox_to_anchor=(.5, 0))
        fig.tight_layout(rect=(0, .09, 1, 1), w_pad=2.5)
        return self.save(fig, "Figure_A2_Instrumental_Forest")

    # ------------------------------------- supplement, documented diagnoses

    def prior_diagnoses(self):
        """annual visit effects by the number of documented prior diagnoses."""
        chronic = self.table("chronic_effects.csv")
        d = chronic[(chronic.grouping == "documented_dx_group")
                    & (chronic.outcome == "doc_num_trim_inp")
                    & (chronic.estimand == "IV")].copy()
        d = d.assign(order=d.group.astype(int)).sort_values("order")
        fig, ax = plt.subplots(figsize=(4.2, 2.6))
        for i, (_, r) in enumerate(d.iterrows()):
            _interval(ax, i, r.estimate, r.ci_low, r.ci_high, NAVY)
            ax.annotate(f"{r.estimate:.2f}", (i, r.estimate),
                        xytext=(MARKER + 3, 0), textcoords="offset points",
                        va="center", fontsize=NOTE)
        _zero(ax)
        ax.set_xticks([0, 1, 2], [f"{name}\nn = {int(count):,}" for name, count
                                  in zip(["None", "One", "Two or more"], d.n)])
        ax.tick_params(axis="x", length=0)
        ax.set_xlim(-.5, 2.6)
        ax.set_ylim(-2.6, 10)
        ax.set_xlabel("Documented prior diagnoses")
        ax.set_ylabel("Medicaid effect on office visits,\n12 months (2SLS)")
        fig.tight_layout()
        return self.save(fig, "Supplement_Prior_Diagnoses")

    def draw_all(self):
        """every figure the manuscript uses, skipping any whose table is absent."""
        drawn, skipped = [], []
        for name in ["causal_diagram", "snap", "predicted_effects",
                     "household_splits", "missing_spending", "sample_flow",
                     "instrumental_forest", "prior_diagnoses"]:
            try:
                drawn.append(getattr(self, name)())
            except FileNotFoundError as missing:
                skipped.append(f"{name}: {Path(str(missing.filename)).name} not written yet")
            except (KeyError, IndexError) as missing:
                skipped.append(f"{name}: {missing} not available yet")
        return drawn, skipped
