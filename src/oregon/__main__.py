"""command line entry point.

run `oregon all` to rebuild every table and figure in the paper, or run one
stage at a time. whichever commands are used, the run ends by rewriting a
single results/SUMMARY.md from whatever tables are on disk.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from pathlib import Path

import numpy as np
import pandas as pd

from oregon.analysis import (EXTRA_METHODS, FROZEN, PRIMARY, RESULTS,
                             SPLIT_SEEDS, Learners,
                             Ohie, audit_counts, audit_missingness,
                             average_effects, chronic_effects, detectability,
                             holm, instrumental_forest_groups,
                             observation_adjustment, subgroup_effects)

SECONDARY = ["cost_any_oop_12m", "cost_borrow_12m", "cost_any_owe_12m",
             "cost_refused_12m", "needmet_med_cor_12m", "needmet_rx_cor_12m",
             "rx_num_mod_12m", "er_num_mod_12m"]
CODING = ["cost_tot_oop_12m", "oop_missing_zero", "oop_components_complete",
          "oop_winsor"]
MODIFIERS = ["snap_group", "age_group", "sex_group"]
SUBGROUP_OUTCOMES = ["D", "doc_num_mod_12m", "oop_clean", "cost_any_oop_12m",
                     "cost_borrow_12m"]


def save(frame, name, directory):
    directory.mkdir(parents=True, exist_ok=True)
    frame.to_csv(directory / name, index=False)
    print(f"  wrote {name}  ({len(frame)} rows)")
    return frame


# ------------------------------------------------------------------- stages


def run_effects(data, out):
    """table 1, table 2 and the sample and coding diagnostics."""
    print("average effects and subgroups")
    outcomes = ["D"] + list(PRIMARY.values()) + SECONDARY + CODING
    save(average_effects(data, outcomes), "average_effects.csv", out)
    rows, tests = [], []
    for modifier in MODIFIERS:
        for outcome in SUBGROUP_OUTCOMES:
            r, t = subgroup_effects(data, outcome, modifier)
            rows += r
            tests += t
    save(pd.DataFrame(rows), "subgroup_effects.csv", out)
    tests = pd.DataFrame(tests)
    # holm within each estimand across three modifiers by four outcomes; the
    # first stage forms its own three-test family
    tests["p_holm_family"] = float("nan")
    for estimand in ["ITT", "IV"]:
        hit = tests.estimand.eq(estimand) & tests.outcome.ne("D")
        tests.loc[hit, "p_holm_family"] = holm(tests.loc[hit, "p_value"])
    hit = tests.estimand.eq("FS") & tests.outcome.eq("D")
    tests.loc[hit, "p_holm_family"] = holm(tests.loc[hit, "p_value"])
    save(tests, "subgroup_tests.csv", out)
    save(audit_missingness(data), "missingness_balance.csv", out)
    counts = audit_counts(data)
    (out / "sample_counts.json").write_text(json.dumps(counts, indent=2))
    print("  wrote sample_counts.json")


def run_diagnoses(data, out):
    """the portland-area in-person follow-up."""
    print("prior diagnoses, in-person sample")
    estimates, tests, balance, samples = chronic_effects(data)
    save(estimates, "chronic_effects.csv", out)
    save(tests, "chronic_tests.csv", out)
    save(balance, "chronic_balance.csv", out)
    save(samples, "chronic_samples.csv", out)


def run_learners(data, out, frozen=FROZEN, keep_sample=False):
    """the three methods under all three household allocations, plus the iv forest."""
    print("learner comparison")
    summaries, primary = [], None
    for label, seed in SPLIT_SEEDS.items():
        directory = frozen if label == "A" else frozen / f"split_{seed}"
        learners = Learners(data, label, seed)
        summary, gates = learners.run(directory)
        print(f"  split {label} (seed {seed}): "
              f"{len(learners.sample)} people, "
              f"{learners.sample.household_id.nunique()} households")
        summaries.append(summary)
        if label == "A":
            primary = learners
            save(gates, "learner_gates.csv", out)
            save(learners.coefficients, "learner_coefficients.csv", out)
            # the sample-flow figure needs the split sizes
            counts_path = out / "sample_counts.json"
            counts = json.loads(counts_path.read_text()) if counts_path.is_file() else {}
            sample = learners.sample
            for side, name in [("development", "development"), ("validation", "evaluation")]:
                half = sample[sample.split.eq(side)]
                counts[f"{name}_people"] = int(len(half))
                counts[f"{name}_households"] = int(half.household_id.nunique())
            counts_path.write_text(json.dumps(counts, indent=2))
    if keep_sample:
        # what `oregon forests --refit` reads. the cross-fitted predictions go
        # in their own file, the way the refit expects to find them.
        ids = ["row_id", "person_id", "household_id"]
        sample = primary.sample
        fitted = [c for c in sample
                  if c.endswith(("_m0", "_m1", "_yhat", "_dr")) or c == "e"]
        save(sample.drop(columns=fitted), "common_sample.csv", out)
        save(sample[ids + fitted], "common_nuisance.csv", out)
        print("  kept common_sample.csv and common_nuisance.csv for a refit")
    save(pd.concat(summaries, ignore_index=True), "learner_splits.csv", out)
    rows, tests, support = instrumental_forest_groups(primary)
    if len(rows):
        save(rows, "iv_forest_gates.csv", out)
        save(tests, "iv_forest_tests.csv", out)
        save(support, "iv_forest_support.csv", out)
    else:
        print("  no instrumental forest predictions found; skipping appendix a2")
    return primary


def run_extensions(data, out, frozen=FROZEN):
    """three more learners, reported on their own so table 3 is untouched."""
    print("extended learner comparison")
    summaries, primary = [], None
    for label, seed in SPLIT_SEEDS.items():
        directory = frozen if label == "A" else frozen / f"split_{seed}"
        learners = Learners(data, label, seed)
        learners.prepare().nuisances().train().add_forests(directory).extras()
        summary, gates = learners.evaluate(EXTRA_METHODS)
        print(f"  split {label}: " + ", ".join(
            f"{row.outcome} {row.method} p="
            + ("flat" if pd.isna(row.gates_p) else f"{row.gates_p:.4f}")
            for row in summary.itertuples()))
        summaries.append(summary)
        if label == "A":
            primary = learners
            save(gates, "extended_gates.csv", out)
    save(pd.concat(summaries, ignore_index=True), "extended_splits.csv", out)
    return primary


def run_missingness(data, out):
    """table 4 and figure 5."""
    print("missing outcomes and survey response")
    rows, grid, tipping, partial, diagnostics = observation_adjustment(data)
    save(rows, "observation_estimates.csv", out)
    save(grid, "observation_delta_grid.csv", out)
    save(tipping, "observation_tipping_points.csv", out)
    save(partial, "observation_partial_components.csv", out)
    save(diagnostics, "observation_diagnostics.csv", out)


def run_power(data, out, frozen=FROZEN):
    """table a5, how much heterogeneity the test could find if it knew the answer."""
    print("detectability under a known ranking")
    learners = Learners(data, "A", SPLIT_SEEDS["A"]).prepare().nuisances()
    save(detectability(learners), "detectability.csv", out)


def run_figures(out, figures_dir=None):
    from oregon.figures import Figures
    print("figures")
    drawn, skipped = Figures(out, figures_dir).draw_all()
    for stem in drawn:
        print(f"  drew {stem}")
    for note in skipped:
        print(f"  skipped {note}")


# ------------------------------------------------------------------ summary


def write_summary(out):
    """one markdown summary of whatever is on disk, rebuilt on every run."""
    def read(name):
        path = out / name
        return pd.read_csv(path) if path.is_file() else None

    lines = ["# Oregon Medicaid take-up: results", "",
             "Rebuilt by `oregon`. Every number below is read back from the CSV",
             "files in this folder, so this file and those tables cannot disagree.",
             ""]

    counts_path = out / "sample_counts.json"
    if counts_path.is_file():
        counts = json.loads(counts_path.read_text())
        lines += ["## Samples", "", "| Sample | Number |", "| --- | --- |"]
        wanted = [("public_use_roster", "Public-use analytic roster"),
                  ("mailed_12m_survey", "Mailed twelve-month survey"),
                  ("returned_survey", "Returned survey"),
                  ("respondents_positive_weight", "Respondents with positive weights"),
                  ("office_visit_sample", "Office-visit sample"),
                  ("processed_spending_sample", "Processed-spending sample"),
                  ("common_learner_sample", "Common learner sample"),
                  ("development_people", "Development sample"),
                  ("evaluation_people", "Evaluation sample")]
        for key, label in wanted:
            if key in counts:
                lines.append(f"| {label} | {counts[key]:,} |")
        lines += ["", f"Spending totals above twice the 99th percentile "
                      f"(${counts['oop_cutoff']:,.0f}) are set to missing, which "
                      f"excludes {counts['oop_above_cutoff']} respondents. "
                      f"{counts['oop_total_missing']:,} respondents left all four "
                      f"amounts blank, including "
                      f"{counts['oop_missing_but_reported_spending']} who said they "
                      f"had spent something.", ""]

    effects = read("average_effects.csv")
    if effects is not None:
        lines += ["## Average effects", "",
                  "| Outcome | Control mean | Lottery ITT | Medicaid 2SLS | N |",
                  "| --- | --- | --- | --- | --- |"]
        labels = [("doc_num_mod_12m", "Office visits", 3),
                  ("oop_clean", "Out-of-pocket spending ($)", 2),
                  ("cost_any_oop_12m", "Any out-of-pocket spending", 2),
                  ("cost_borrow_12m", "Borrowing or delayed bill payment", 2),
                  ("cost_any_owe_12m", "Medical debt", 2),
                  ("needmet_med_cor_12m", "Medical needs met", 2)]
        for key, label, places in labels:
            rows = effects[effects.outcome == key]
            if rows.empty:
                continue
            binary = key not in ("doc_num_mod_12m", "oop_clean")
            scale = 100 if binary else 1
            itt = rows[rows.estimand == "ITT"].iloc[0]
            iv = rows[rows.estimand == "IV"].iloc[0]
            lines.append(
                f"| {label} | {itt.control_mean * scale:,.{places}f} "
                f"| {itt.estimate * scale:,.{places}f} ({itt.se * scale:,.{places}f}) "
                f"| {iv.estimate * scale:,.{places}f} ({iv.se * scale:,.{places}f}) "
                f"| {int(itt.n):,} |")
        first = effects[(effects.outcome == "D") & (effects.estimand == "FS")]
        if not first.empty:
            r = first.iloc[0]
            lines += ["", "Household-clustered standard errors in parentheses. "
                          "Binary outcomes are in percentage points. Visits and "
                          "spending cover six months. The enrollment first stage "
                          f"among all respondents is {r.estimate * 100:.2f} "
                          f"percentage points (standard error {r.se * 100:.2f}).", ""]

    groups = read("subgroup_effects.csv")
    tests = read("subgroup_tests.csv")
    if groups is not None and tests is not None:
        snap = groups[groups.group_variable == "snap_group"]
        lines += ["## Prior SNAP participation", "",
                  "| Outcome and estimand | No prior SNAP | Prior SNAP | Equality p | Holm p |",
                  "| --- | --- | --- | --- | --- |"]
        wanted = [("D", "FS", "Medicaid enrollment (pp)", 100, 2),
                  ("doc_num_mod_12m", "ITT", "Office visits: ITT", 1, 3),
                  ("doc_num_mod_12m", "IV", "Office visits: 2SLS", 1, 3),
                  ("cost_borrow_12m", "ITT", "Borrowing: ITT (pp)", 100, 2),
                  ("cost_borrow_12m", "IV", "Borrowing: 2SLS (pp)", 100, 2)]
        for outcome, estimand, label, scale, places in wanted:
            hit = snap[(snap.outcome == outcome) & (snap.estimand == estimand)]
            if len(hit) != 2:
                continue
            low = hit[hit.group == "no_prior_SNAP"].iloc[0]
            high = hit[hit.group == "prior_SNAP"].iloc[0]
            t = tests[(tests.outcome == outcome) & (tests.estimand == estimand)
                      & (tests.group_variable == "snap_group")].iloc[0]
            holm_value = ("" if pd.isna(t.p_holm_family) else f"{t.p_holm_family:.4f}")
            lines.append(
                f"| {label} | {low.estimate * scale:,.{places}f} ({low.se * scale:,.{places}f}) "
                f"| {high.estimate * scale:,.{places}f} ({high.se * scale:,.{places}f}) "
                f"| {t.p_value:.4f} | {holm_value} |")
        lines += ["", "Equality tests use the joint household-clustered covariance "
                      "across groups. Holm adjustment covers twelve subgroup tests "
                      "within each estimand. Subgroup 2SLS estimates refer to "
                      "different complier populations.", ""]

    splits = read("learner_splits.csv")
    if splits is not None:
        primary = splits[splits.split == "A"]
        lines += ["## Predicted-effect groups, primary split", "",
                  "| Outcome | Method | Equality p | Holm p | Calibration slope | Q4 minus Q1 |",
                  "| --- | --- | --- | --- | --- | --- |"]
        names = {"interaction": "Interaction regression",
                 "causal_forest": "Causal forest",
                 "dr_learner": "Doubly robust learner"}
        for outcome, label, places in [("doc", "Office visits", 3),
                                       ("oop", "Spending ($)", 2)]:
            for method, name in names.items():
                hit = primary[(primary.outcome == outcome) & (primary.method == method)]
                if hit.empty:
                    continue
                r = hit.iloc[0]
                lines.append(
                    f"| {label} | {name} | {r.gates_p:.4f} | {r.gates_p_holm:.4f} "
                    f"| {r.calibration_slope:.3f} ({r.calibration_slope_se:.3f}) "
                    f"| {r.q4_minus_q1:,.{places}f} ({r.q4_minus_q1_se:,.{places}f}) |")
        lines += ["", "### Equality p-values under all three household allocations", "",
                  "| Outcome | Method | Split A | Split B | Split C |",
                  "| --- | --- | --- | --- | --- |"]
        for outcome, label in [("doc", "Office visits"), ("oop", "Spending")]:
            for method, name in names.items():
                cells = []
                for split in "ABC":
                    hit = splits[(splits.outcome == outcome) & (splits.method == method)
                                 & (splits.split == split)]
                    cells.append(f"{hit.iloc[0].gates_p:.3f} ({hit.iloc[0].gates_p_holm:.3f})"
                                 if not hit.empty else "")
                if any(cells):
                    lines.append(f"| {label} | {name} | " + " | ".join(cells) + " |")
        lines += ["", "Holm p-values in parentheses, over the six method-by-outcome "
                      "tests within each allocation. The allocations reuse the same "
                      "people, so they are correlated checks rather than independent "
                      "replications.", ""]

    extended = read("extended_splits.csv")
    if extended is not None:
        lines += ["## Three further learners", "",
                  "Reported apart from the published comparison, so the Holm "
                  "adjustment behind the table above is unchanged. These share "
                  "the same splits, the same fifteen predictors and the same "
                  "gate evaluation.", "",
                  "| Outcome | Method | Split A | Split B | Split C | Q4 minus Q1, split A |",
                  "| --- | --- | --- | --- | --- | --- |"]
        for outcome, label, places in [("doc", "Office visits", 3),
                                       ("oop", "Spending ($)", 2)]:
            for method, name in EXTRA_METHODS.items():
                cells, gap = [], ""
                for split in "ABC":
                    hit = extended[(extended.outcome == outcome)
                                   & (extended.method == method)
                                   & (extended.split == split)]
                    if hit.empty:
                        cells.append("")
                        continue
                    r = hit.iloc[0]
                    flat = pd.isna(r.gates_p)
                    cells.append("no spread" if flat
                                 else f"{r.gates_p:.3f} ({r.gates_p_holm:.3f})")
                    if split == "A":
                        gap = ("" if flat else f"{r.q4_minus_q1:,.{places}f} "
                               f"({r.q4_minus_q1_se:,.{places}f})")
                if any(cells):
                    lines.append(f"| {label} | {name} | " + " | ".join(cells)
                                 + f" | {gap} |")
        lines += ["", "Holm p-values in parentheses, over the six "
                      "method-by-outcome tests among these three learners.", ""]

    iv = read("iv_forest_gates.csv")
    iv_tests = read("iv_forest_tests.csv")
    if iv is not None and iv_tests is not None:
        lines += ["## Instrumental-forest groups", "",
                  "| Outcome | Quartile | First stage (pp) | First-stage t squared | 2SLS effect |",
                  "| --- | --- | --- | --- | --- |"]
        for outcome, label, places in [("doc", "Office visits", 3),
                                       ("oop", "Spending ($)", 2)]:
            for quartile in ["1", "2", "3", "4"]:
                stage = iv[(iv.outcome_label == outcome) & (iv.estimand == "FS")
                           & (iv.group.astype(str) == quartile)]
                effect = iv[(iv.outcome_label == outcome) & (iv.estimand == "IV")
                            & (iv.group.astype(str) == quartile)]
                if stage.empty or effect.empty:
                    continue
                s, e = stage.iloc[0], effect.iloc[0]
                lines.append(
                    f"| {label} | {quartile} | {s.estimate * 100:.2f} "
                    f"| {s.first_stage_t_squared:.1f} "
                    f"| {e.estimate:,.{places}f} ({e.se:,.{places}f}) |")
        pairs = iv_tests[iv_tests.estimand == "IV"]
        if not pairs.empty:
            parts = ", ".join(f"{r.p_value:.3f} for "
                              f"{'visits' if r.outcome.startswith('doc') else 'spending'}"
                              for _, r in pairs.iterrows())
            lines += ["", f"Equality p-values are {parts}; the two-outcome Holm "
                          f"p-values are "
                          f"{', '.join(f'{v:.3f}' for v in pairs.p_holm_two_outcomes)}.", ""]

    chronic = read("chronic_effects.csv")
    chronic_tests = read("chronic_tests.csv")
    if chronic is not None:
        overall = chronic[(chronic.grouping == "all")
                          & chronic.outcome.isin(["doc_num_trim_inp", "oop_dollars_trim_inp"])]
        lines += ["## Prior diagnoses, in-person sample", "",
                  "| Outcome | ITT | Medicaid 2SLS |", "| --- | --- | --- |"]
        for key, label, places in [("doc_num_trim_inp", "Annual office visits", 3),
                                   ("oop_dollars_trim_inp", "Annual spending ($)", 2)]:
            hit = overall[overall.outcome == key]
            if hit.empty:
                continue
            itt = hit[hit.estimand == "ITT"].iloc[0]
            iv_row = hit[hit.estimand == "IV"].iloc[0]
            lines.append(f"| {label} | {itt.estimate:,.{places}f} ({itt.se:,.{places}f}) "
                         f"| {iv_row.estimate:,.{places}f} ({iv_row.se:,.{places}f}) |")
        by_count = chronic[(chronic.grouping == "documented_dx_group")
                           & (chronic.outcome == "doc_num_trim_inp")
                           & (chronic.estimand == "IV")].sort_values("group")
        if not by_count.empty and chronic_tests is not None:
            t = chronic_tests[(chronic_tests.grouping == "documented_dx_group")
                              & (chronic_tests.outcome == "doc_num_trim_inp")
                              & (chronic_tests.estimand == "IV")].iloc[0]
            values = ", ".join(f"{r.estimate:.3f}" for _, r in by_count.iterrows())
            lines += ["", f"Visit 2SLS estimates for adults with zero, one and at "
                          f"least two documented prior diagnoses are {values}. The "
                          f"equality test has p = {t.p_value:.3f}. Diagnosis dates "
                          f"were recalled at the follow-up interview, so the zero "
                          f"group describes recorded history rather than the absence "
                          f"of illness.", ""]

    observation = read("observation_estimates.csv")
    tipping = read("observation_tipping_points.csv")
    if observation is not None:
        lines += ["## Missing outcomes and survey response", "",
                  "| Analysis | Office visits | Spending ($) |", "| --- | --- | --- |"]
        wanted = [("respondents", "available_case", "Observed-outcome benchmark"),
                  ("respondents", "augmented_observation_ipw", "Adjustment among respondents"),
                  ("positive_weight_sample", "augmented_observation_ipw",
                   "Adjustment in the survey sample")]
        for scope, method, label in wanted:
            visits = observation[(observation.scope == scope) & (observation.method == method)
                                 & (observation.outcome == "doc_num_mod_12m")]
            spend = observation[(observation.scope == scope) & (observation.method == method)
                                & (observation.outcome == "oop_clean")]
            if visits.empty or spend.empty:
                continue
            v, s = visits.iloc[0], spend.iloc[0]
            lines.append(f"| {label} | {v.estimate:.3f} ({v.se:.3f}) "
                         f"| {s.estimate:,.2f} ({s.se:,.2f}) |")
        if tipping is not None:
            lines.append("")
            for _, r in tipping.iterrows():
                if r.missing_subset == "respondent_total_amount_missing" and r.scope != "respondents":
                    continue
                subject = ("selected respondents with unreported amounts"
                           if r.missing_subset == "respondent_total_amount_missing"
                           else "selected survey nonrespondents")
                upper = ("" if pd.isna(r.selected_delta_for_zero_upper_ci)
                         else f" About ${r.selected_delta_for_zero_upper_ci:,.0f} "
                              f"brings the upper confidence limit to zero.")
                lines.append(
                    f"- Holding the control missing group at its model prediction, "
                    f"{subject} would need to spend about "
                    f"${r.selected_delta_for_zero_point:,.0f} more than predicted to "
                    f"bring the point estimate to zero.{upper}")
            lines += ["", "These are stipulated departures from the assumed "
                          "conditional means, not estimates.", ""]

    power = read("detectability.csv")
    if power is not None:
        lines += ["## Detectability when the ranking is known", "",
                  "| Effect form | Effect SD | Rejection (%) | MC SE (pp) | Gap CI coverage (%) |",
                  "| --- | --- | --- | --- | --- |"]
        for _, r in power.iterrows():
            lines.append(f"| {r.effect_form.capitalize()} | {r.effect_sd:.2f} "
                         f"| {r.rejection_rate * 100:.1f} "
                         f"| {r.rejection_mcse * 100:.2f} "
                         f"| {r.gap_ci_coverage * 100:.1f} |")
        lines += ["", "Each scenario uses 1,000 replications on the fixed primary "
                      "evaluation sample, with the true ranking and the prognostic "
                      "mean supplied. A real analyst has to estimate both, so these "
                      "are favourable figures rather than an upper bound.", ""]

    lines += ["## Data", "",
              "Oregon Health Insurance Experiment public-use data and replication",
              "materials. Harvard Dataverse. https://doi.org/10.7910/DVN/SJG1ED", ""]
    (out / "SUMMARY.md").write_text("\n".join(lines))
    print("  wrote SUMMARY.md")


# ----------------------------------------------------------- verification


def verify(out):
    """recompute every number the paper prints and report anything that drifts.

    the targets live in paper_targets.json with the table or section each one
    comes from. a value passes when it rounds to the same digits the paper
    shows, so this is a check against the published text rather than against
    an earlier run of this code.
    """
    targets = json.loads((Path(__file__).parent / "paper_targets.json").read_text())
    checked = passed = 0
    problems, missing = [], []
    for block, spec in targets.items():
        if block == "note":
            continue
        path = out / spec["file"]
        if not path.is_file():
            missing.append(f"{spec['file']} (for {block}, {spec['source']})")
            continue
        if spec["file"].endswith(".json"):
            values = json.loads(path.read_text())
            for key, want in spec["expect"].items():
                checked += 1
                got = values.get(key)
                if got is None:
                    problems.append(f"{block}: {key} absent ({spec['source']})")
                elif abs(got - want) > 0.5:
                    problems.append(f"{block}: {key} is {got:,}, paper says {want:,} "
                                    f"({spec['source']})")
                else:
                    passed += 1
            continue
        frame = pd.read_csv(path)
        keys = spec["keys"]
        for row in spec["rows"]:
            scale = row.get("scale", 1)
            # "places" is how many decimals the paper prints. a column that is
            # printed differently from the rest of its row carries its own
            # entry here, and one listed in "unscaled" ignores the row's scale.
            places = row.get("places", 3)
            by_column = places if isinstance(places, dict) else {}
            default_places = by_column.get("default", 3) if by_column else places
            plain = set(row.get("unscaled", [])) | {"n"}
            hit = frame
            for key in keys:
                hit = hit[hit[key].astype(str) == str(row[key])]
            name = " ".join(str(row[k]) for k in keys)
            if hit.empty:
                problems.append(f"{block}: no row for {name} ({spec['source']})")
                continue
            found = hit.iloc[0]
            for column, want in row.items():
                if column in keys or column in ("scale", "places", "unscaled"):
                    continue
                checked += 1
                places = by_column.get(column, default_places)
                if column not in found or pd.isna(found[column]):
                    problems.append(f"{block}: {name} has no {column} ({spec['source']})")
                    continue
                got = float(found[column]) * (1 if column in plain else scale)
                tolerance = 0.5 * 10 ** -places if column != "n" else 0.5
                if abs(round(got, places) - want) > tolerance + 1e-9:
                    problems.append(
                        f"{block}: {name} {column} is {got:,.{places + 2}f}, "
                        f"paper says {want:,.{places}f} ({spec['source']})")
                else:
                    passed += 1
    print(f"checked {checked} published values against {out}")
    print(f"  {passed} match the paper to the digits it prints")
    if missing:
        print(f"  {len(missing)} table(s) not present, so their values were skipped:")
        for note in missing:
            print(f"    {note}")
    if problems:
        print(f"  {len(problems)} do not match:")
        for note in problems:
            print(f"    {note}")
        return 1
    if missing:
        print("\neverything present matches the paper. run `oregon all` for the rest.")
        return 0
    print("\nevery number in the paper reproduces.")
    return 0


# ---------------------------------------------------------------------- cli


def build_parser():
    parser = argparse.ArgumentParser(
        prog="oregon", formatter_class=argparse.RawDescriptionHelpFormatter,
        description=textwrap.dedent("""\
            rebuild the tables and figures for the oregon medicaid take-up paper.

              oregon all           everything, about ten minutes
              oregon effects       table 1, table 2 and the sample diagnostics
              oregon learners      the three methods on three household splits
              oregon figures       redraw figures from the tables already present
              oregon verify        check every number against the published paper
            """))
    parser.add_argument("command", nargs="?", default="all",
                        choices=["all", "effects", "diagnoses", "learners",
                                 "missingness", "power", "figures", "verify",
                                 "extensions", "forests"])
    parser.add_argument("--data", type=Path, default=None,
                        help="folder holding the four oregonhie_*.dta files")
    parser.add_argument("--results", type=Path, default=RESULTS,
                        help="where tables are written (default: results/)")
    parser.add_argument("--figures", type=Path, default=None,
                        help="where figures are written (default: figures/)")
    parser.add_argument("--frozen", type=Path, default=FROZEN,
                        help="folder holding the saved forest predictions")
    parser.add_argument("--keep-sample", action="store_true",
                        help="also write the learner sample and nuisances, which "
                             "'forests --refit' reads")
    parser.add_argument("--refit", action="store_true",
                        help="with 'forests', compile the vendored grf engine and refit")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    out = args.results
    out.mkdir(parents=True, exist_ok=True)

    if args.command == "verify":
        return verify(out)

    if args.command == "forests":
        from oregon.forests import refit
        return refit(args.frozen, out, compile_engine=args.refit)

    if args.command == "figures":
        run_figures(out, args.figures)
        write_summary(out)
        write_web_data(out)
        return 0

    data = Ohie(args.data) if args.data else Ohie()
    stages = {"effects": [run_effects], "diagnoses": [run_diagnoses],
              "missingness": [run_missingness]}
    if args.command == "extensions":
        run_extensions(data, out, args.frozen)
        write_summary(out)
        return 0
    if args.command == "all":
        run_effects(data, out)
        run_diagnoses(data, out)
        run_learners(data, out, args.frozen, args.keep_sample)
        run_missingness(data, out)
        run_power(data, out, args.frozen)
        run_extensions(data, out, args.frozen)
        run_figures(out, args.figures)
    elif args.command == "learners":
        run_learners(data, out, args.frozen, args.keep_sample)
        run_figures(out, args.figures)
    elif args.command == "power":
        run_power(data, out, args.frozen)
    else:
        for stage in stages[args.command]:
            stage(data, out)
        run_figures(out, args.figures)
    write_summary(out)
    write_web_data(out)
    print(f"\ndone. tables and SUMMARY.md are in {out}")
    return 0


# ------------------------------------------------------------- website data


def write_web_data(out, web=None):
    """the numbers the scrollytelling site reads, taken from the same tables.

    the site never carries its own copy of a number. everything it shows is
    written here from results/, so the page, the summary and the paper cannot
    drift apart.
    """
    web = Path(web or Path(__file__).resolve().parents[2] / "web")
    if not (out / "average_effects.csv").is_file():
        print("  no tables yet; skipping web/data.json")
        return
    read = lambda name: (pd.read_csv(out / name) if (out / name).is_file() else None)
    counts = json.loads((out / "sample_counts.json").read_text())
    effects = read("average_effects.csv")
    groups = read("subgroup_effects.csv")
    tests = read("subgroup_tests.csv")
    splits = read("learner_splits.csv")
    gates = read("learner_gates.csv")
    iv_gates = read("iv_forest_gates.csv")
    iv_tests = read("iv_forest_tests.csv")
    chronic = read("chronic_effects.csv")
    chronic_tests = read("chronic_tests.csv")
    observation = read("observation_estimates.csv")
    tipping = read("observation_tipping_points.csv")
    grid = read("observation_delta_grid.csv")
    power = read("detectability.csv")
    balance = read("missingness_balance.csv")

    def pick(frame, **filters):
        for key, value in filters.items():
            frame = frame[frame[key].astype(str) == str(value)]
        return None if frame.empty else frame.iloc[0]

    def band(row, scale=1):
        return dict(estimate=round(row.estimate * scale, 6),
                    se=round(row.se * scale, 6),
                    low=round(row.ci_low * scale, 6),
                    high=round(row.ci_high * scale, 6))

    data = {"samples": counts, "average": [], "snap": [], "snap_tests": {},
            "gates": [], "learner": [], "iv_forest": [], "iv_tests": {},
            "diagnoses": [], "coding": [], "observation": [], "tipping": [],
            "delta_slope": {}, "power": []}

    labels = [("doc_num_mod_12m", "Office visits", "visits", 1),
              ("oop_clean", "Out-of-pocket spending", "dollars", 1),
              ("cost_any_oop_12m", "Any out-of-pocket spending", "points", 100),
              ("cost_borrow_12m", "Borrowed or fell behind on bills", "points", 100),
              ("cost_any_owe_12m", "Owes money for medical care", "points", 100),
              ("needmet_med_cor_12m", "Medical needs met", "points", 100)]
    for key, label, unit, scale in labels:
        itt = pick(effects, outcome=key, estimand="ITT")
        iv = pick(effects, outcome=key, estimand="IV")
        if itt is None or iv is None:
            continue
        data["average"].append(dict(
            outcome=key, label=label, unit=unit, n=int(itt.n),
            control_mean=round(itt.control_mean * scale, 6),
            itt=band(itt, scale), iv=band(iv, scale)))
    first = pick(effects, outcome="D", estimand="FS")
    if first is not None:
        data["first_stage"] = band(first, 100)

    for outcome, estimand, scale in [("D", "FS", 100),
                                     ("doc_num_mod_12m", "FS", 100),
                                     ("doc_num_mod_12m", "ITT", 1),
                                     ("doc_num_mod_12m", "IV", 1),
                                     ("cost_borrow_12m", "ITT", 100),
                                     ("cost_borrow_12m", "IV", 100)]:
        for group in ["no_prior_SNAP", "prior_SNAP"]:
            row = pick(groups, outcome=outcome, group_variable="snap_group",
                       group=group, estimand=estimand)
            if row is not None:
                data["snap"].append(dict(outcome=outcome, estimand=estimand,
                                         group=group, n=int(row.n), **band(row, scale)))
        t = pick(tests, outcome=outcome, group_variable="snap_group", estimand=estimand)
        if t is not None:
            data["snap_tests"][f"{outcome}_{estimand}"] = dict(
                p=round(float(t.p_value), 6),
                holm=None if pd.isna(t.p_holm_family) else round(float(t.p_holm_family), 6))

    if gates is not None:
        for _, r in gates.iterrows():
            data["gates"].append(dict(outcome=r.outcome, method=r.method,
                                      quartile=int(r.quartile), n=int(r.n),
                                      predicted=round(float(r.predicted_mean), 6),
                                      **band(r)))
    if splits is not None:
        for _, r in splits.iterrows():
            data["learner"].append(dict(
                outcome=r.outcome, method=r.method, split=r.split,
                gates_p=round(float(r.gates_p), 6),
                holm=round(float(r.gates_p_holm), 6),
                slope=round(float(r.calibration_slope), 6),
                slope_se=round(float(r.calibration_slope_se), 6),
                gap=round(float(r.q4_minus_q1), 6),
                gap_low=round(float(r.q4_minus_q1_ci_low), 6),
                gap_high=round(float(r.q4_minus_q1_ci_high), 6)))
    if iv_gates is not None:
        for outcome in ["doc", "oop"]:
            for quartile in ["1", "2", "3", "4"]:
                stage = pick(iv_gates, outcome_label=outcome, estimand="FS", group=quartile)
                effect = pick(iv_gates, outcome_label=outcome, estimand="IV", group=quartile)
                if stage is None or effect is None:
                    continue
                data["iv_forest"].append(dict(
                    outcome=outcome, quartile=int(quartile),
                    first_stage=round(stage.estimate * 100, 6),
                    t_squared=round(float(stage.first_stage_t_squared), 3),
                    predicted=round(float(effect.predicted_iv_mean), 6), **band(effect)))
        if iv_tests is not None:
            for _, r in iv_tests[iv_tests.estimand == "IV"].iterrows():
                key = "doc" if r.outcome.startswith("doc") else "oop"
                data["iv_tests"][key] = dict(p=round(float(r.p_value), 6),
                                             holm=round(float(r.p_holm_two_outcomes), 6))
    if chronic is not None:
        for group, label in [("0", "None"), ("1", "One"), ("2", "Two or more")]:
            row = pick(chronic, grouping="documented_dx_group", group=group,
                       outcome="doc_num_trim_inp", estimand="IV")
            if row is not None:
                data["diagnoses"].append(dict(group=label, n=int(row.n), **band(row)))
        t = pick(chronic_tests, grouping="documented_dx_group",
                 outcome="doc_num_trim_inp", estimand="IV")
        if t is not None:
            data["diagnoses_p"] = round(float(t.p_value), 6)
    for key, label in [("oop_clean", "The original rule"),
                       ("oop_components_complete", "Only people who answered all four"),
                       ("oop_winsor", "Large totals capped, not dropped"),
                       ("oop_missing_zero", "Blank amounts read as zero")]:
        row = pick(effects, outcome=key, estimand="ITT")
        if row is not None:
            data["coding"].append(dict(rule=label, n=int(row.n), **band(row)))
    if observation is not None:
        wanted = [("respondents", "available_case", "Only people we observe"),
                  ("respondents", "augmented_observation_ipw", "Adjusted, respondents"),
                  ("positive_weight_sample", "augmented_observation_ipw",
                   "Adjusted, whole survey sample")]
        for scope, method, label in wanted:
            for outcome in ["doc_num_mod_12m", "oop_clean"]:
                row = pick(observation, scope=scope, method=method, outcome=outcome)
                if row is not None:
                    data["observation"].append(dict(label=label, outcome=outcome,
                                                    n=int(row.n), **band(row)))
    if tipping is not None:
        for _, r in tipping.iterrows():
            if r.missing_subset == "respondent_total_amount_missing" and r.scope != "respondents":
                continue
            data["tipping"].append(dict(
                subset=r.missing_subset, scope=r.scope,
                base=round(float(r.base_itt), 6),
                slope=round(float(r.slope_per_selected_dollar), 9),
                zero_point=round(float(r.selected_delta_for_zero_point), 2),
                zero_upper=(None if pd.isna(r.selected_delta_for_zero_upper_ci)
                            else round(float(r.selected_delta_for_zero_upper_ci), 2)),
                selected_n=int(r.selected_missing_n),
                control_n=int(r.control_missing_n)))
    if grid is not None:
        # the adjusted effect is exactly linear in the assumed departure, so the
        # site draws the whole curve from the intercept and slope of each arm
        for subset in grid.missing_subset.unique():
            for scope in grid[grid.missing_subset == subset].scope.unique():
                d = grid[(grid.missing_subset == subset) & (grid.scope == scope)
                         & (grid["mode"] == "selected_only")].sort_values("delta_selected")
                if len(d) < 2:
                    continue
                fit = np.polyfit(d.delta_selected, d.estimate, 1)
                low = np.polyfit(d.delta_selected, d.ci_low, 1)
                high = np.polyfit(d.delta_selected, d.ci_high, 1)
                data["delta_slope"][f"{subset}|{scope}"] = dict(
                    estimate=[round(float(v), 9) for v in fit],
                    low=[round(float(v), 9) for v in low],
                    high=[round(float(v), 9) for v in high])
    if power is not None:
        for _, r in power.iterrows():
            data["power"].append(dict(form=r.effect_form, sd=round(float(r.effect_sd), 3),
                                      rejection=round(float(r.rejection_rate) * 100, 2),
                                      mcse=round(float(r.rejection_mcse) * 100, 3),
                                      true_gap=round(float(r.true_q4_minus_q1), 4),
                                      coverage=round(float(r.gap_ci_coverage) * 100, 2)))
    if balance is not None:
        row = pick(balance, outcome="returned_12m", sample="mailed", weighted="True")
        if row is not None:
            data["response"] = band(row, 100)
    web.mkdir(parents=True, exist_ok=True)
    (web / "data.json").write_text(json.dumps(data, indent=1))
    print(f"  wrote {web / 'data.json'}")


if __name__ == "__main__":
    sys.exit(main())
