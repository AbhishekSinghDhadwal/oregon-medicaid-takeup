"""estimation and analysis stages for the oregon medicaid take-up paper.

everything the paper reports is produced here. the workflows match the original
replication package: design-cell adjusted weighted least squares, just-identified
2sls with lottery selection as the instrument, household-clustered cr1 standard
errors, and a frozen household split for the learner comparison.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import linalg, stats

# ---------------------------------------------------------------- repo layout

def _root():
    """where the data and the outputs live.

    the working directory if the data sits there, which is the normal case for
    a clone and for the prebuilt binary, otherwise the checkout this file came
    from. --data, --results and --figures override it either way.
    """
    here = Path.cwd()
    if (here / "data" / "ohie").is_dir():
        return here
    return Path(__file__).resolve().parents[2]


ROOT = _root()
DATA = ROOT / "data" / "ohie"
FROZEN = ROOT / "frozen"
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

# the fifteen baseline predictors. all of them come from the january-february
# 2008 lottery list or from snap/tanf records that close on 10 march 2008, the
# first notification date, so none of them can respond to the draw.
PREDICTORS = [
    "age_2008", "female_list", "english_list", "have_phone_list",
    "first_day_list", "last_day_list", "pobox_list", "self_list",
    "week_list", "zip_msa_list", "numhh_list", "snap_ever_presurvey12m",
    "snap_tot_hh_presurvey12m", "tanf_ever_presurvey12m",
    "tanf_tot_hh_presurvey12m",
]

# the four out-of-pocket components the survey asks about separately
OOP_PARTS = ["cost_doc_oop_12m", "cost_er_oop_12m",
             "cost_rx_oop_12m", "cost_oth_oop_12m"]

# the two primary outcomes, with the short labels used in output files
PRIMARY = {"doc": "doc_num_mod_12m", "oop": "oop_clean"}

# household allocations used by the learner comparison. a is the primary split
# reported in the paper; b and c are the two sensitivity allocations.
SPLIT_SEEDS = {"A": 20261128, "B": 20261129, "C": 20261130}

SELECTION_SEED = 20261129
SIMULATION_SEED = 20261129
SIMULATION_REPS = 1000


# ------------------------------------------------------------------ estimation


def stata_percentile(values, p):
    """percentile the way stata's summarize, detail reports it.

    stata averages the two adjacent order statistics when n*p lands exactly on
    an integer. numpy's default would interpolate instead, which moves the
    out-of-pocket cutoff off the $9,480 used by the original code.
    """
    x = np.sort(np.asarray(pd.Series(values).dropna(), dtype=float))
    h = len(x) * p
    k = int(np.floor(h))
    if np.isclose(h, k, atol=1e-10, rtol=0) and 0 < k < len(x):
        return float((x[k - 1] + x[k]) / 2)
    return float(x[min(k, len(x) - 1)])


def independent_columns(x):
    """column indices of a maximal independent subset, in original order.

    the saturated design-cell indicators are collinear by construction. a
    pivoted qr picks a basis that spans the same space, which leaves fitted
    values and the treatment coefficient unchanged and gives the rank that the
    cr1 degrees-of-freedom correction needs.
    """
    x = np.asarray(x, dtype=float)
    _, r, pivot = linalg.qr(x, mode="economic", pivoting=True)
    rank = int(np.sum(np.abs(np.diag(r)) > 1e-9))
    return np.sort(pivot[:rank])


def design_cells(frame, groups=None):
    """occupied survey-wave by household-list-count indicators.

    the original code wrote i.wave*i.numhh and let stata drop the four empty
    wave 4-7 by three-person cells. indicators for the cells that are actually
    occupied span the same control space. when groups is given, the cells are
    interacted with the group indicators, which reproduces separate per-group
    regressions while keeping one joint covariance matrix.
    """
    cell = (frame.wave_survey12m.astype(int).astype(str) + "_"
            + frame.numhh_list.astype(int).astype(str))
    cells = pd.get_dummies(cell, dtype=float).to_numpy()
    if groups is None:
        return cells
    blocks = [cells * groups[:, [j]] for j in range(groups.shape[1])]
    stacked = np.column_stack(blocks)
    return stacked[:, independent_columns(stacked)]


def group_indicators(frame, column):
    """one column per level of column, in sorted level order."""
    levels = sorted(frame[column].dropna().unique())
    matrix = np.column_stack([(frame[column] == v).to_numpy(float) for v in levels])
    return levels, matrix


@dataclass
class Fit:
    """weighted least squares or just-identified 2sls with cr1 clustering.

    pass instruments to get 2sls. the sandwich uses the projected regressors
    times the structural residual, with the usual cr1 correction
    g/(g-1) * (n-1)/(n-k) where k is the rank of the design.
    """

    coef: np.ndarray
    cov: np.ndarray
    n: int
    clusters: int
    rank: int
    keep: np.ndarray

    def effect(self, index, normal=False):
        """point estimate, standard error, interval and p-value for one column.

        normal=True uses normal critical values, which is what the original
        code did for every 2sls estimate; ordinary least squares uses t with
        g-1 degrees of freedom.
        """
        position = np.flatnonzero(self.keep == index)
        if len(position) != 1:
            return dict(estimate=np.nan, se=np.nan, ci_low=np.nan,
                        ci_high=np.nan, p_value=np.nan)
        j = int(position[0])
        b = float(self.coef[j])
        se = float(np.sqrt(max(self.cov[j, j], 0)))
        if normal:
            crit, p = stats.norm.ppf(.975), 2 * stats.norm.sf(abs(b / se))
        else:
            crit = stats.t.ppf(.975, self.clusters - 1)
            p = 2 * stats.t.sf(abs(b / se), self.clusters - 1)
        return dict(estimate=b, se=se, ci_low=b - crit * se,
                    ci_high=b + crit * se, p_value=float(p))

    def contrast(self, high, low):
        """difference between two columns, clustered across the whole fit."""
        positions = [int(np.flatnonzero(self.keep == c)[0]) for c in (low, high)]
        d = np.zeros(len(self.coef))
        d[positions[1]], d[positions[0]] = 1, -1
        b = float(d @ self.coef)
        se = float(np.sqrt(d @ self.cov @ d))
        crit = stats.t.ppf(.975, self.clusters - 1)
        return dict(estimate=b, se=se, ci_low=b - crit * se, ci_high=b + crit * se,
                    p_value=float(2 * stats.t.sf(abs(b / se), self.clusters - 1)))

    def equality(self, indices, use_f=False):
        """joint test that the listed columns are all equal.

        the subgroup tables report a chi-square wald test; the learner
        comparison reports the same statistic divided by its numerator degrees
        of freedom and referred to an f distribution, as in the original code.
        """
        positions = [int(np.flatnonzero(self.keep == c)[0]) for c in indices]
        k = len(positions)
        r = np.zeros((k - 1, len(self.coef)))
        for i in range(1, k):
            r[i - 1, positions[i]] = 1
            r[i - 1, positions[0]] = -1
        diff = r @ self.coef
        var = r @ self.cov @ r.T
        stat = float(diff @ np.linalg.pinv(var) @ diff)
        if use_f:
            f = stat / (k - 1)
            return dict(statistic=f, df1=k - 1, df2=self.clusters - 1,
                        p_value=float(stats.f.sf(f, k - 1, self.clusters - 1)))
        return dict(statistic=stat, df1=k - 1, df2=np.nan,
                    p_value=float(stats.chi2.sf(stat, k - 1)))


def fit(y, x, weights, household, instruments=None):
    """estimate a Fit. x may be rank deficient; redundant columns are dropped."""
    y = np.asarray(y, dtype=float)
    x = np.asarray(x, dtype=float)
    w = np.asarray(weights, dtype=float)
    w = w / w.mean()
    keep = independent_columns(x * np.sqrt(w)[:, None])
    xr = x[:, keep]
    if instruments is None:
        projected = xr
    else:
        z = np.asarray(instruments, dtype=float)
        z = z[:, independent_columns(z * np.sqrt(w)[:, None])]
        # project the regressors onto the instrument space under the weights
        projected = z @ np.linalg.lstsq(z * np.sqrt(w)[:, None],
                                        xr * np.sqrt(w)[:, None], rcond=None)[0]
    bread = np.linalg.inv(projected.T @ (w[:, None] * xr))
    coef = bread @ (projected.T @ (w * y))
    residual = y - xr @ coef
    codes, groups = pd.factorize(np.asarray(household), sort=True)
    scores = np.zeros((len(groups), xr.shape[1]))
    np.add.at(scores, codes, projected * (w * residual)[:, None])
    n, g, k = len(y), len(groups), xr.shape[1]
    cov = bread @ (scores.T @ scores) @ bread.T * (g / (g - 1)) * ((n - 1) / (n - k))
    return Fit(coef=coef, cov=(cov + cov.T) / 2, n=n, clusters=g, rank=k, keep=keep)


def holm(pvalues):
    """holm step-down adjustment, returned in the input order."""
    p = np.asarray(pvalues, dtype=float)
    order = np.argsort(p)
    adjusted = np.minimum(1, np.maximum.accumulate(p[order] * (len(p) - np.arange(len(p)))))
    out = np.empty_like(adjusted)
    out[order] = adjusted
    return out


def weighted_mean(values, weights):
    values, weights = np.asarray(values, float), np.asarray(weights, float)
    return float(np.average(values, weights=weights))


# ------------------------------------------------------------------- the data


@dataclass
class Ohie:
    """the public-use files and the analysis samples built from them.

    the mail-survey roster, the positive-weight respondent sample and the
    portland-area in-person sample are all derived here so that every stage
    starts from the same definitions.
    """

    directory: Path = DATA
    roster: pd.DataFrame = field(default=None, repr=False)
    respondents: pd.DataFrame = field(default=None, repr=False)
    inperson: pd.DataFrame = field(default=None, repr=False)
    oop_cutoff: float = 0.0

    def __post_init__(self):
        if self.roster is None:
            self.load()

    def _read(self, stub, columns=None):
        path = self.directory / f"oregonhie_{stub}_vars.dta"
        if not path.is_file():
            raise SystemExit(
                f"missing {path.name}. the four public-use files belong in "
                f"{self.directory}; see the readme for the dataverse doi."
            )
        return pd.read_stata(path, columns=columns, convert_categoricals=False)

    def load(self):
        """build the roster, the respondent sample and the in-person sample."""
        roster = self._read("descriptive")
        for stub in ["survey12m", "stateprograms"]:
            roster = roster.merge(self._read(stub), on="person_id",
                                  validate="one_to_one")
        raw = roster.cost_tot_oop_12m
        # the original code sets totals above twice the 99th percentile of the
        # full released distribution to missing. that cutoff is $9,480 and it
        # excludes 87 respondents.
        self.oop_cutoff = 2 * stata_percentile(raw, .99)
        cut = self.oop_cutoff
        roster["oop_clean"] = raw.where(raw.between(0, cut))
        # coding sensitivities. missing amounts read as zero, respondents with
        # all four components answered, and totals capped rather than dropped.
        roster["oop_missing_zero"] = raw.fillna(0).where(raw.fillna(0).between(0, cut))
        roster["oop_components_complete"] = roster.oop_clean.where(
            roster[OOP_PARTS].notna().all(axis=1))
        roster["oop_winsor"] = raw.clip(lower=0, upper=cut)
        roster["D"] = roster.ohp_all_ever_firstn_30sep2009.astype(float)
        roster["age_2008"] = 2008 - roster.birthyear_list
        roster["age_group"] = np.where(roster.age_2008 >= 50, "50_64", "19_49")
        roster["sex_group"] = roster.female_list.map({0: "male", 1: "female"})
        roster["snap_group"] = roster.snap_ever_presurvey12m.map(
            {0: "no_prior_SNAP", 1: "prior_SNAP"})
        roster["design_cell"] = (roster.wave_survey12m.astype("Int64").astype(str)
                                 + "_" + roster.numhh_list.astype(int).astype(str))
        self.roster = roster
        self.respondents = roster.loc[roster.sample_12m_resp.eq(1)
                                      & roster.weight_12m.gt(0)].copy()
        self.inperson = self._build_inperson()
        return self

    def sampled(self):
        """the positive-weight survey sample, respondents and nonrespondents."""
        return self.roster.loc[self.roster.weight_12m.gt(0)].copy()

    def _build_inperson(self):
        """the portland-area in-person follow-up sample with trimmed outcomes."""
        frame = self._read("inperson")
        for stub in ["descriptive", "stateprograms"]:
            frame = frame.merge(self._read(stub), on="person_id",
                                validate="one_to_one")
        sample = frame.loc[frame.sample_resp_inp.eq(1)
                           & frame.weight_total_inp.gt(0)].copy()
        diagnoses = [c for c in sample if c.endswith("dx_pre_lottery_inp")]
        sample["documented_dx_count"] = sample[diagnoses].sum(axis=1)
        # zero, one, or two or more diagnoses recorded as predating the lottery
        sample["documented_dx_group"] = sample.documented_dx_count.clip(upper=2).astype(int)
        sample["snap_pre"] = sample.snap_ever_prenotify07.astype(int)
        sample.attrs["diagnoses"] = diagnoses
        sample.attrs["cutoffs"] = {}
        for source, target in [("doc_num_incl_probe_inp", "doc_num_trim_inp"),
                               ("tot_med_spend_other_inp", "oop_dollars_trim_inp")]:
            cut = 2 * stata_percentile(frame[source], .99)
            sample.attrs["cutoffs"][target] = cut
            sample[target] = sample[source].where(sample[source] <= cut)
        return sample


# ------------------------------------------------------- stage: average effects


def _mail_design(frame, groups=None):
    """design matrix for the mail survey: occupied cells, then the treatment."""
    cells = design_cells(frame, groups)
    z = frame.treatment.to_numpy(float)
    d = frame.D.to_numpy(float)
    if groups is None:
        return cells, np.column_stack([cells, z]), np.column_stack([cells, d]), 1
    return (cells,
            np.column_stack([cells, groups * z[:, None]]),
            np.column_stack([cells, groups * d[:, None]]),
            groups.shape[1])


def average_effects(data: Ohie, outcomes):
    """first stage, intention to treat and 2sls for each outcome.

    each outcome uses its own observed sample, as in the original code. the
    three fits share observations and controls, so the 2sls coefficient is
    exactly the reduced form divided by the first stage.
    """
    rows = []
    for outcome in outcomes:
        s = data.respondents.loc[data.respondents[outcome].notna()
                                 & data.respondents.D.notna()].copy()
        cells, x_itt, x_iv, _ = _mail_design(s)
        y = s[outcome].to_numpy(float)
        w = s.weight_12m.to_numpy(float)
        hh = s.household_id.to_numpy()
        z = s.treatment.to_numpy(float)
        first = fit(s.D.to_numpy(float), x_itt, w, hh)
        itt = fit(y, x_itt, w, hh)
        iv = fit(y, x_iv, w, hh, instruments=x_itt)
        last = x_itt.shape[1] - 1
        assert abs(iv.coef[-1] - itt.coef[-1] / first.coef[-1]) < 1e-7
        base = dict(outcome=outcome, n=len(s),
                    households=int(s.household_id.nunique()),
                    control_mean=weighted_mean(y[z == 0], w[z == 0]),
                    treated_mean=weighted_mean(y[z == 1], w[z == 1]))
        for label, f in [("FS", first), ("ITT", itt), ("IV", iv)]:
            if outcome == "D" and label != "FS":
                continue
            rows.append(dict(base, estimand=label,
                             **f.effect(last, normal=label == "IV")))
    return pd.DataFrame(rows)


def subgroup_effects(data: Ohie, outcome, group, frame=None):
    """effects by group, with design controls and treatment fully interacted.

    equality is tested from the joint household-clustered covariance, so the
    comparison keeps the correlation between groups that share households.
    """
    source = data.respondents if frame is None else frame
    s = source.loc[source[outcome].notna() & source[group].notna()
                   & source.D.notna()].copy()
    levels, groups = group_indicators(s, group)
    cells, x_itt, x_iv, k = _mail_design(s, groups)
    y = s[outcome].to_numpy(float)
    w = s.weight_12m.to_numpy(float)
    hh = s.household_id.to_numpy()
    first = fit(s.D.to_numpy(float), x_itt, w, hh)
    itt = fit(y, x_itt, w, hh)
    iv = fit(y, x_iv, w, hh, instruments=x_itt)
    columns = list(range(x_itt.shape[1] - k, x_itt.shape[1]))
    for j in range(k):
        assert abs(iv.effect(columns[j])["estimate"]
                   - itt.effect(columns[j])["estimate"]
                   / first.effect(columns[j])["estimate"]) < 1e-7
    rows, tests = [], []
    for label, f in [("FS", first), ("ITT", itt), ("IV", iv)]:
        if outcome == "D" and label != "FS":
            continue
        tests.append(dict(outcome=outcome, group_variable=group, estimand=label,
                          **f.equality(columns)))
        for j, level in enumerate(levels):
            hit = s[group] == level
            yy = y[hit.to_numpy()]
            ww = w[hit.to_numpy()]
            zz = s.treatment.to_numpy(float)[hit.to_numpy()]
            rows.append(dict(outcome=outcome, group_variable=group, group=level,
                             n=int(hit.sum()),
                             households=int(s.loc[hit, "household_id"].nunique()),
                             estimand=label,
                             control_mean=weighted_mean(yy[zz == 0], ww[zz == 0]),
                             **f.effect(columns[j], normal=label == "IV")))
    return rows, tests


# -------------------------------------------------------------- stage: audit


def audit_counts(data: Ohie):
    """unweighted sample counts and the out-of-pocket coding diagnostics.

    these are the numbers quoted in the data section and appendix table a1:
    how many people are in each sample, how many spending totals are missing
    or built from only some of the four components, and how many extreme
    reports the original cutoff removes.
    """
    roster, a = data.roster, data.respondents.copy()
    cut = data.oop_cutoff
    a["n_parts"] = a[OOP_PARTS].notna().sum(axis=1)
    common = a.loc[a[["doc_num_mod_12m", "oop_clean", "D"]].notna().all(axis=1)]
    clean = a.loc[~a.cost_tot_oop_12m.gt(cut)]
    counts = {
        "public_use_roster": len(roster),
        "mailed_12m_survey": int(roster.sample_12m.eq(1).sum()),
        "returned_survey": int(roster.returned_12m.eq(1).sum()),
        "respondents_positive_weight": len(a),
        "respondent_households": int(a.household_id.nunique()),
        "returned_zero_weight": int((roster.returned_12m.eq(1)
                                     & roster.weight_12m.eq(0)).sum()),
        "selected": int(a.treatment.eq(1).sum()),
        "controls": int(a.treatment.eq(0).sum()),
        "office_visit_sample": int(a.doc_num_mod_12m.notna().sum()),
        "processed_spending_sample": int(a.oop_clean.notna().sum()),
        "common_learner_sample": len(common),
        "common_learner_households": int(common.household_id.nunique()),
        "positive_weight_survey_sample": int(roster.sample_12m_nonzeroweight.eq(1).sum()),
        "oop_cutoff": cut,
        "oop_above_cutoff": int(a.cost_tot_oop_12m.gt(cut).sum()),
        "oop_total_missing": int(a.cost_tot_oop_12m.isna().sum()),
        # people who said they spent something but left all four amounts blank
        "oop_missing_but_reported_spending": int((a.cost_tot_oop_12m.isna()
                                                  & a.cost_any_oop_12m.eq(1)).sum()),
        "oop_partial_components": int(a.n_parts.between(1, 3).sum()),
        "oop_partial_components_after_exclusion": int(
            clean[OOP_PARTS].notna().sum(axis=1).between(1, 3).sum()),
        "oop_unanswered_components_after_exclusion": int(
            (4 - clean[OOP_PARTS].notna().sum(axis=1))[
                clean[OOP_PARTS].notna().sum(axis=1).between(1, 3)].sum()),
        "oop_reported_spending_with_zero_total": int((a.cost_any_oop_12m.eq(1)
                                                      & a.cost_tot_oop_12m.eq(0)).sum()),
        "oop_reported_spending_zero_total_partial": int(
            (a.cost_any_oop_12m.eq(1) & a.cost_tot_oop_12m.eq(0)
             & a.n_parts.between(1, 3)).sum()),
        "oop_max_raw_report": float(a.cost_tot_oop_12m.max()),
    }
    return counts


def audit_missingness(data: Ohie):
    """is missingness itself related to winning the lottery?

    each flag is regressed on selection with the same design controls as the
    main estimates. the last two rows ask whether selection changed the
    probability of returning the survey at all.
    """
    a = data.respondents.copy()
    cut = data.oop_cutoff
    a["n_parts"] = a[OOP_PARTS].notna().sum(axis=1)
    a["oop_total_missing"] = a.cost_tot_oop_12m.isna().astype(float)
    a["oop_any_missing"] = a.cost_any_oop_12m.isna().astype(float)
    a["oop_partial"] = a.n_parts.between(1, 3).astype(float)
    a["oop_reported_zero_total"] = (a.cost_any_oop_12m.eq(1)
                                    & a.cost_tot_oop_12m.eq(0)).astype(float)
    a["oop_extreme"] = a.cost_tot_oop_12m.gt(cut).astype(float)
    a["visits_missing"] = a.doc_num_mod_12m.isna().astype(float)
    flags = ["oop_total_missing", "oop_any_missing", "oop_partial",
             "oop_reported_zero_total", "oop_extreme", "visits_missing"]
    rows = []
    for flag in flags:
        rows.append(dict(outcome=flag, sample="respondents", weighted=True,
                         **_flag_effect(a, flag, True)))
    mailed = data.roster.loc[data.roster.sample_12m.eq(1)].copy()
    for weighted in [False, True]:
        rows.append(dict(outcome="returned_12m", sample="mailed", weighted=weighted,
                         **_flag_effect(mailed, "returned_12m", weighted)))
    return pd.DataFrame(rows)


def _flag_effect(frame, outcome, weighted):
    s = frame.loc[frame[outcome].notna() & frame.wave_survey12m.notna()
                  & frame.numhh_list.notna()].copy()
    if weighted:
        s = s.loc[s.weight_12m.gt(0) & s.weight_12m.notna()].copy()
    w = s.weight_12m.to_numpy(float) if weighted else np.ones(len(s))
    cells = design_cells(s)
    x = np.column_stack([cells, s.treatment.to_numpy(float)])
    f = fit(s[outcome].to_numpy(float), x, w, s.household_id.to_numpy())
    return dict(n=len(s), households=f.clusters, **f.effect(x.shape[1] - 1))


# ---------------------------------------------------- stage: prior diagnoses


def _inperson_design(frame, groups=None):
    """in-person design: household-list-size cells, then the treatment term.

    the in-person file has no survey wave, so the original code adjusted for
    household list size only.
    """
    cells = pd.get_dummies(frame.numhh_list, dtype=float).to_numpy()
    if groups is not None:
        cells = np.column_stack([cells * groups[:, [j]]
                                 for j in range(groups.shape[1])])
        cells = cells[:, np.any(cells != 0, axis=0)]
    z = frame.treatment.to_numpy(float)
    d = frame.ohp_all_ever_inperson.to_numpy(float)
    if groups is None:
        return (np.column_stack([cells, z]), np.column_stack([cells, d]), 1)
    return (np.column_stack([cells, groups * z[:, None]]),
            np.column_stack([cells, groups * d[:, None]]),
            groups.shape[1])


def chronic_effects(data: Ohie):
    """annual effects in the portland-area in-person sample, by prior diagnoses.

    diagnosis dates were recalled at the follow-up interview, so the zero group
    holds people with no recorded date as well as people with no diagnosis. it
    describes recorded history, not the absence of illness.
    """
    sample = data.inperson
    outcomes = ["doc_num_trim_inp", "any_oop_spending_inp", "oop_dollars_trim_inp",
                "borrow_inp", "needmet_med_inp", "catastrophic_exp_inp"]
    estimates, tests, summaries = [], [], []
    for column in [None, "documented_dx_group", "snap_pre"]:
        grouping = column or "all"
        if column is None:
            levels, groups = ["all"], None
        else:
            levels, groups = group_indicators(sample, column)
        x_itt, _, k = _inperson_design(sample, groups)
        first = fit(sample.ohp_all_ever_inperson, x_itt,
                    sample.weight_total_inp, sample.household_id)
        columns = list(range(x_itt.shape[1] - k, x_itt.shape[1]))
        for j, level in enumerate(levels):
            hit = (np.ones(len(sample), bool) if groups is None
                   else groups[:, j].astype(bool))
            subset = sample.loc[hit]
            estimates.append(dict(
                grouping=grouping, group=str(level), outcome="medicaid_ever",
                estimand="first_stage", n=int(hit.sum()),
                clusters=int(subset.household_id.nunique()),
                **first.effect(columns[j], normal=True)))
            summaries.append(dict(
                grouping=grouping, group=str(level), n=int(hit.sum()),
                weighted_share=weighted_mean(hit, sample.weight_total_inp),
                selected_n=int(subset.treatment.sum()),
                control_n=int((1 - subset.treatment).sum())))
        if k > 1:
            tests.append(dict(grouping=grouping, outcome="medicaid_ever",
                              estimand="first_stage", **first.equality(columns)))
        for outcome in outcomes:
            d = sample.dropna(subset=[outcome, "ohp_all_ever_inperson"])
            if column is None:
                levels, groups = ["all"], None
            else:
                levels, groups = group_indicators(d, column)
            x_itt, x_iv, k = _inperson_design(d, groups)
            args = (d.weight_total_inp, d.household_id)
            itt = fit(d[outcome], x_itt, *args)
            stage = fit(d.ohp_all_ever_inperson, x_itt, *args)
            iv = fit(d[outcome], x_iv, *args, instruments=x_itt)
            columns = list(range(x_itt.shape[1] - k, x_itt.shape[1]))
            for j, level in enumerate(levels):
                hit = (np.ones(len(d), bool) if groups is None
                       else groups[:, j].astype(bool))
                s = d.loc[hit]
                control = s.loc[s.treatment.eq(0)]
                fs = stage.effect(columns[j])
                meta = dict(grouping=grouping, group=str(level), outcome=outcome,
                            n=int(hit.sum()),
                            clusters=int(s.household_id.nunique()),
                            control_mean=weighted_mean(control[outcome],
                                                       control.weight_total_inp),
                            outcome_sample_first_stage=fs["estimate"],
                            first_stage_f=(fs["estimate"] / fs["se"]) ** 2)
                estimates.append(dict(meta, estimand="ITT",
                                      **itt.effect(columns[j], normal=True)))
                estimates.append(dict(meta, estimand="IV",
                                      **iv.effect(columns[j], normal=True)))
            if k > 1:
                for name, f in [("ITT", itt), ("IV", iv)]:
                    tests.append(dict(grouping=grouping, outcome=outcome,
                                      estimand=name, **f.equality(columns)))
    estimates = pd.DataFrame(estimates)
    tests = pd.DataFrame(tests)
    # holm over the six outcome tests, separately for each grouping and estimand
    tests["p_holm_six_outcomes"] = np.nan
    for (_, estimand), index in tests.groupby(["grouping", "estimand"]).groups.items():
        if estimand != "first_stage":
            tests.loc[index, "p_holm_six_outcomes"] = holm(tests.loc[index, "p_value"])
    # balance: were the recalled prior diagnoses themselves related to winning?
    balance = []
    x_itt, _, _ = _inperson_design(sample)
    for outcome in sample.attrs["diagnoses"] + ["documented_dx_count"]:
        f = fit(sample[outcome], x_itt, sample.weight_total_inp, sample.household_id)
        balance.append(dict(outcome=outcome, n=f.n, clusters=f.clusters,
                            **f.effect(x_itt.shape[1] - 1, normal=True)))
    balance = pd.DataFrame(balance)
    balance.loc[:9, "p_holm_ten_diagnoses"] = holm(balance.loc[:9, "p_value"])
    return estimates, tests, balance, pd.DataFrame(summaries)


# ---------------------------------------------- stage: predicting differences

METHODS = {"interaction": "Interaction regression",
           "causal_forest": "Causal forest",
           "dr_learner": "Doubly robust learner"}

# three further learners, kept apart from the published comparison so that the
# multiplicity adjustment behind table 3 is not disturbed by adding to it
EXTRA_METHODS = {"lasso": "Lasso on the doubly robust scores",
                 "bayesian_forest": "Bayesian forest",
                 "ensemble": "Ensemble of five learners"}


def _imputer(frame, rows, columns):
    """median imputer fitted on the development rows only, with an indicator.

    one person in the common sample has no recorded sex, so the imputer adds a
    single missingness indicator and the sixteen-column feature matrix follows.
    """
    from sklearn.impute import SimpleImputer
    imputer = SimpleImputer(strategy="median", add_indicator=True)
    imputer.fit(frame.loc[rows, columns])
    names = ["x_" + str(v) for v in imputer.get_feature_names_out(columns)]
    return imputer, names


def propensity(train, predict):
    """probability of selection, from weighted design-cell shares.

    the lottery was run within survey-wave by household-list-count cells, so
    the assignment probability is a cell share. a one-observation prior pulls
    the sparse three-person cells toward the overall share, and the result is
    clipped to keep inverse weights finite.
    """
    work = pd.DataFrame({
        "cell": train.design_cell.to_numpy(),
        "w": train.weight_12m.to_numpy(float),
        "wz": train.weight_12m.to_numpy(float) * train.treatment.to_numpy(float)})
    table = work.groupby("cell")[["w", "wz"]].sum()
    overall = float(work.wz.sum() / work.w.sum())
    smoothed = ((table.wz + overall) / (table.w + 1)).to_dict()
    values = predict.design_cell.map(smoothed).fillna(overall).to_numpy(float)
    return np.clip(values, .05, .95)


def nuisance(train, predict, outcome, seed):
    """arm-specific outcome regressions plus the selection probability.

    survey wave enters here as a design variable. it is never offered to the
    effect learners as something to split on.
    """
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.impute import SimpleImputer
    columns = PREDICTORS + ["wave_survey12m"]
    imputer = SimpleImputer(strategy="median", add_indicator=True)
    xt = imputer.fit_transform(train[columns])
    xp = imputer.transform(predict[columns])
    z = train.treatment.to_numpy(int)
    y = train[outcome].to_numpy(float)
    w = train.weight_12m.to_numpy(float)
    predicted = []
    for arm in [0, 1]:
        model = HistGradientBoostingRegressor(
            max_iter=120, max_leaf_nodes=12, min_samples_leaf=100,
            learning_rate=.05, l2_regularization=10, early_stopping=False,
            random_state=seed + arm)
        model.fit(xt[z == arm], y[z == arm], sample_weight=w[z == arm])
        predicted.append(model.predict(xp))
    return predicted[0], predicted[1], propensity(train, predict)


def dr_score(frame, outcome, m0, m1, e):
    """the doubly robust pseudo-outcome of equation a1."""
    z = frame.treatment.to_numpy(float)
    y = frame[outcome].to_numpy(float)
    return m1 - m0 + z * (y - m1) / e - (1 - z) * (y - m0) / (1 - e)


@dataclass
class Learners:
    """one household allocation: fit on development, evaluate on the other half.

    the three methods receive the same people, the same fifteen predictors and
    the same cross-fitted nuisance estimates, so differences between them come
    from the method and not from the information they were given.
    """

    data: Ohie
    label: str = "A"
    seed: int = SPLIT_SEEDS["A"]
    sample: pd.DataFrame = field(default=None, repr=False)
    features: list = field(default_factory=list, repr=False)

    def prepare(self):
        """split households, then restrict to people with both outcomes.

        households are permuted before the intersection is taken, exactly as
        in the original code, so the allocation does not depend on which
        outcomes a person happens to report. all household members stay
        together on the same side of the split.
        """
        b = self.data.respondents.copy()
        households = np.sort(b.household_id.unique())
        permuted = np.random.default_rng(self.seed).permutation(households)
        development = set(permuted[:len(households) // 2])
        b["split"] = np.where(b.household_id.isin(development),
                              "development", "validation")
        b = b.loc[b[list(PRIMARY.values()) + ["D"]].notna().all(axis=1)]
        b = b.copy().reset_index(drop=True)
        b["row_id"] = np.arange(len(b))
        rows = b.split.eq("development").to_numpy()
        imputer, names = _imputer(b, rows, PREDICTORS)
        matrix = imputer.transform(b[PREDICTORS])
        keep = ["row_id", "person_id", "household_id", "split", "weight_12m",
                "treatment", "D", "doc_num_mod_12m", "oop_clean", "design_cell",
                "wave_survey12m"]
        sample = b[keep + PREDICTORS].copy()
        for j, name in enumerate(names):
            sample[name] = matrix[:, j]
        assert set(b.loc[rows, "household_id"]).isdisjoint(b.loc[~rows, "household_id"])
        self.sample, self.features = sample, names
        self._frame = b
        return self

    def nuisances(self):
        """cross-fitted outcome and coverage predictions.

        development rows are predicted out of fold by five household folds;
        validation rows are predicted by models fitted on all of development.
        """
        from sklearn.model_selection import GroupKFold
        b, sample = self._frame, self.sample
        dev = np.flatnonzero(b.split.eq("development"))
        val = np.flatnonzero(b.split.eq("validation"))
        train, test = b.iloc[dev].reset_index(drop=True), b.iloc[val].reset_index(drop=True)
        folds = GroupKFold(n_splits=5, shuffle=True, random_state=self.seed)
        for label, outcome in list(PRIMARY.items()) + [("D", "D")]:
            m0, m1, e = (np.zeros(len(b)) for _ in range(3))
            for k, (inside, held) in enumerate(folds.split(train, groups=train.household_id)):
                p0, p1, pe = nuisance(train.iloc[inside], train.iloc[held],
                                      outcome, self.seed + k * 10)
                m0[dev[held]], m1[dev[held]], e[dev[held]] = p0, p1, pe
            p0, p1, pe = nuisance(train, test, outcome, self.seed + 200)
            m0[val], m1[val], e[val] = p0, p1, pe
            if label == "D":
                # coverage is a probability, so hold the predictions in range
                m0, m1 = np.clip(m0, 0, 1), np.clip(m1, 0, 1)
            sample[f"{label}_m0"], sample[f"{label}_m1"] = m0, m1
            sample[f"{label}_yhat"] = (1 - e) * m0 + e * m1
            sample[f"{label}_dr"] = dr_score(b, outcome, m0, m1, e)
            sample["e"] = e
        return self

    def train(self):
        """the two python learners: a linear interaction model and a dr learner."""
        from sklearn.ensemble import RandomForestRegressor
        sample = self.sample
        dev = sample.split.eq("development").to_numpy()
        val = ~dev
        x = sample[self.features].to_numpy(float)
        w = sample.weight_12m.to_numpy(float)
        z = sample.treatment.to_numpy(float)
        # standardising on the development half only conditions the linear
        # algebra. it leaves the fitted function itself unchanged.
        mean = np.average(x[dev], weights=w[dev], axis=0)
        sd = np.sqrt(np.average((x[dev] - mean) ** 2, weights=w[dev], axis=0))
        sd[sd < 1e-10] = 1
        xs = (x - mean) / sd
        cells = pd.get_dummies(sample.design_cell, dtype=float).to_numpy()
        predictions = sample.loc[val, ["row_id", "person_id", "household_id"]].copy()
        coefficients = []
        for label, outcome in PRIMARY.items():
            y = sample[outcome].to_numpy(float)
            forest = RandomForestRegressor(n_estimators=500, min_samples_leaf=150,
                                           max_depth=6, max_features=.7,
                                           n_jobs=2, random_state=self.seed)
            forest.fit(x[dev], sample.loc[dev, f"{label}_dr"], sample_weight=w[dev])
            predictions[f"{label}_dr_learner"] = forest.predict(x[val])
            # lottery effect allowed to vary linearly with the predictors
            design = np.column_stack([cells, xs, z, z[:, None] * xs])
            f = fit(y[dev], design[dev], w[dev], sample.loc[dev, "household_id"])
            beta = np.zeros(design.shape[1])
            beta[f.keep] = f.coef
            start = cells.shape[1] + xs.shape[1]
            predictions[f"{label}_interaction"] = beta[start] + xs[val] @ beta[start + 1:]
            for j, name in enumerate(self.features):
                coefficients.append(dict(outcome=label, feature=name,
                                         per_development_sd=float(beta[start + 1 + j])))
        self.predictions = predictions
        self.coefficients = pd.DataFrame(coefficients)
        return self

    def add_forests(self, directory):
        """attach the saved grf causal and instrumental forest predictions."""
        path = Path(directory) / "forest_predictions.csv"
        if not path.is_file():
            return self
        saved = pd.read_csv(path)
        shared = ["row_id", "person_id", "household_id"]
        self.predictions = self.predictions.merge(saved, on=shared, validate="1:1")
        return self

    def extras(self):
        """three more ways to predict the effect, fitted on the same half.

        the lasso is the python answer to the r glmnet step in the original
        pipeline. the bayesian forest is the dirichlet-weighted tree ensemble of
        taddy and others, which gives a posterior mean of the effect function
        without a second engine to install. the ensemble standardises all five
        learners, averages them and puts the result back on the doubly robust
        learner's scale, so its gate table reads in visits and dollars.
        """
        from sklearn.linear_model import LassoCV
        from sklearn.tree import DecisionTreeRegressor
        sample, predictions = self.sample, self.predictions
        dev = sample.split.eq("development").to_numpy()
        val = ~dev
        x = sample[self.features].to_numpy(float)
        w = sample.weight_12m.to_numpy(float)
        mean = np.average(x[dev], weights=w[dev], axis=0)
        sd = np.sqrt(np.average((x[dev] - mean) ** 2, weights=w[dev], axis=0))
        sd[sd < 1e-10] = 1
        xs = (x - mean) / sd
        households = sample.loc[dev, "household_id"].to_numpy()
        codes, groups = pd.factorize(households, sort=True)
        rng = np.random.default_rng(self.seed)

        for label in PRIMARY:
            target = sample[f"{label}_dr"].to_numpy(float)
            lasso = LassoCV(cv=5, random_state=self.seed, max_iter=20000,
                            alphas=60)
            lasso.fit(xs[dev], target[dev], sample_weight=w[dev])
            predictions[f"{label}_lasso"] = lasso.predict(xs[val])

            # households, not people, get the dirichlet weight, because the
            # lottery drew households
            total = np.zeros(int(val.sum()))
            trees = 500
            for b in range(trees):
                draw = rng.dirichlet(np.ones(len(groups))) * len(groups)
                tree = DecisionTreeRegressor(min_samples_leaf=150, max_depth=6,
                                             max_features=0.7,
                                             random_state=self.seed + b)
                tree.fit(x[dev], target[dev], sample_weight=w[dev] * draw[codes])
                total += tree.predict(x[val])
            predictions[f"{label}_bayesian_forest"] = total / trees

            members = [f"{label}_{m}" for m in
                       ["interaction", "dr_learner", "causal_forest",
                        "lasso", "bayesian_forest"]]
            present = [c for c in members if c in predictions]
            standard = np.column_stack([
                (predictions[c].to_numpy() - predictions[c].mean())
                / (predictions[c].std() or 1) for c in present])
            combined = standard.mean(axis=1)
            # put the average back on the doubly robust learner's scale so the
            # gate table and the calibration slope stay in visits and dollars
            anchor = predictions[f"{label}_dr_learner"]
            predictions[f"{label}_ensemble"] = (
                anchor.mean() + combined * anchor.std())
        self.predictions = predictions
        return self

    def evaluate(self, methods=None):
        """estimate the real lottery effect inside each predicted-effect quartile.

        quartiles come from the development-sample predictions alone, so the
        evaluation outcomes play no part in forming the groups. each quartile
        gets its own design-cell controls and treatment term inside one
        regression, which keeps a single household-clustered covariance matrix
        across the four groups.
        """
        test = self.sample[self.sample.split.eq("validation")].copy().reset_index(drop=True)
        test = test.merge(self.predictions, on=["row_id", "person_id", "household_id"],
                          validate="1:1")
        w = test.weight_12m.to_numpy(float)
        z = test.treatment.to_numpy(float)
        hh = test.household_id.to_numpy()
        cells = pd.get_dummies(test.design_cell, dtype=float).to_numpy()
        summaries, gates = [], []
        for label, outcome in PRIMARY.items():
            y = test[outcome].to_numpy(float)
            available = [m for m in (methods or METHODS) if f"{label}_{m}" in test]
            for method in available:
                tau = test[f"{label}_{method}"].to_numpy(float)
                spread = len(np.unique(tau)) >= 4
                if spread:
                    bins = np.asarray(pd.qcut(tau, q=4, labels=False,
                                              duplicates="drop"))
                    spread = len(np.unique(bins)) == 4
                if not spread:
                    # the method gives too few distinct predictions to cut into
                    # quartiles, usually because it shrank every coefficient
                    # away. that is an answer about the method, not a failure,
                    # but on the published comparison it would be a bug.
                    if methods is None:
                        raise ValueError(
                            f"{label}_{method} does not split into four groups")
                    summaries.append(dict(
                        outcome=label, method=method, split=self.label,
                        n_validation=len(test), households=int(test.household_id.nunique()),
                        gates_p=np.nan, gates_f=np.nan,
                        q4_minus_q1=0.0, q4_minus_q1_se=np.nan,
                        q4_minus_q1_ci_low=np.nan, q4_minus_q1_ci_high=np.nan,
                        q4_minus_q1_p=np.nan,
                        calibration_slope=np.nan, calibration_slope_se=np.nan,
                        aipw_slope=np.nan, aipw_slope_p=np.nan,
                        predicted_mean=weighted_mean(tau, w),
                        predicted_sd=float(np.sqrt(
                            np.average((tau - weighted_mean(tau, w)) ** 2, weights=w)))))
                    continue
                base = np.column_stack([cells, z])
                design = np.column_stack([base * (bins == j)[:, None] for j in range(4)])
                f = fit(y, design, w, hh)
                columns = [(j + 1) * base.shape[1] - 1 for j in range(4)]
                equality = f.equality(columns, use_f=True)
                for j in range(4):
                    hit = bins == j
                    gates.append(dict(
                        outcome=label, method=method, quartile=j + 1,
                        n=int(hit.sum()),
                        predicted_mean=weighted_mean(tau[hit], w[hit]),
                        control_mean=weighted_mean(y[hit & (z == 0)], w[hit & (z == 0)]),
                        **f.effect(columns[j])))
                gap = f.contrast(columns[3], columns[0])
                centred = tau - weighted_mean(tau, w)
                # calibration against the independent doubly robust scores
                aipw = fit(test[f"{label}_dr"],
                           np.column_stack([np.ones(len(test)), centred]), w, hh)
                # and the direct outcome projection, with selection residualised
                residual_z = z - propensity(test, test)
                projection = np.column_stack([cells, test[f"{label}_yhat"], centred,
                                              residual_z, residual_z * centred])
                blp = fit(y, projection, w, hh)
                slope = blp.effect(projection.shape[1] - 1)
                summaries.append(dict(
                    outcome=label, method=method, split=self.label,
                    n_validation=len(test), households=f.clusters,
                    gates_p=equality["p_value"], gates_f=equality["statistic"],
                    q4_minus_q1=gap["estimate"], q4_minus_q1_se=gap["se"],
                    q4_minus_q1_ci_low=gap["ci_low"], q4_minus_q1_ci_high=gap["ci_high"],
                    q4_minus_q1_p=gap["p_value"],
                    calibration_slope=slope["estimate"], calibration_slope_se=slope["se"],
                    aipw_slope=aipw.effect(1)["estimate"],
                    aipw_slope_p=aipw.effect(1)["p_value"],
                    predicted_mean=weighted_mean(tau, w),
                    predicted_sd=float(np.sqrt(np.average(centred ** 2, weights=w)))))
                test[f"{label}_{method}_quartile"] = bins + 1
        summary = pd.DataFrame(summaries)
        # holm over the method-by-outcome equality tests in this allocation
        tested = summary.gates_p.notna()
        summary["gates_p_holm"] = np.nan
        summary.loc[tested, "gates_p_holm"] = holm(summary.loc[tested, "gates_p"])
        self.validation = test
        return summary, pd.DataFrame(gates)

    def run(self, forest_directory=None):
        self.prepare().nuisances().train()
        if forest_directory is not None:
            self.add_forests(forest_directory)
        return self.evaluate()


def instrumental_forest_groups(learners: Learners):
    """conventional grouped 2sls inside quartiles of the iv forest predictions.

    the forest predicts a conditional effect of coverage. grouping evaluation
    respondents by that prediction and running ordinary 2sls in each group
    gives an estimate that does not depend on the forest's own inference, and
    the group first stages show how much enrollment response each group has.
    """
    test = learners.validation
    rows, tests, support = [], [], []
    for label, outcome in PRIMARY.items():
        column = f"{label}_instrumental_forest"
        if column not in test:
            continue
        score = test[column].to_numpy(float)
        test["iv_rank_group"] = (np.asarray(pd.qcut(score, 4, labels=False)) + 1).astype(str)
        group_rows, group_tests = subgroup_effects(
            learners.data, outcome, "iv_rank_group", frame=test)
        for row in group_rows:
            hit = test.iv_rank_group.eq(row["group"]).to_numpy()
            row["predicted_iv_mean"] = weighted_mean(score[hit], test.loc[hit, "weight_12m"])
            row["outcome_label"] = label
            row["method"] = "instrumental_forest"
            if row["estimand"] == "FS":
                row["first_stage_t_squared"] = (row["estimate"] / row["se"]) ** 2
        rows += group_rows
        tests += group_tests
        local = f"{label}_iv_kernel_firststage"
        if local in test:
            v = test[local].to_numpy(float)
            support.append(dict(outcome=label, minimum=float(v.min()),
                                p01=float(np.quantile(v, .01)),
                                p05=float(np.quantile(v, .05)),
                                median=float(np.median(v)),
                                maximum=float(v.max()),
                                share_below_010=float(np.mean(v < .1)),
                                share_nonpositive=float(np.mean(v <= 0))))
    rows, tests = pd.DataFrame(rows), pd.DataFrame(tests)
    # the two instrumental-forest outcomes form their own holm family
    tests["p_holm_two_outcomes"] = np.nan
    for estimand in ["ITT", "IV", "FS"]:
        hit = tests.estimand.eq(estimand)
        tests.loc[hit, "p_holm_two_outcomes"] = holm(tests.loc[hit, "p_value"])
    return rows, tests, pd.DataFrame(support)


# --------------------------------------------- stage: missing outcomes


def _adjustment_features(frame):
    """baseline predictors plus one-hot design cells, for the nuisance models."""
    cell = (frame.wave_survey12m.astype("Int64").astype(str) + "_"
            + frame.numhh_list.astype(int).astype(str))
    cells = pd.get_dummies(cell, prefix="cell", dtype=float)
    return pd.concat([frame[PREDICTORS].reset_index(drop=True),
                      cells.reset_index(drop=True)], axis=1)


def _design_effect(frame, values, weights=None):
    """the paper's design-adjusted lottery effect, applied to any outcome vector."""
    w = frame.weight_12m.to_numpy(float) if weights is None else np.asarray(weights, float)
    cells = design_cells(frame)
    x = np.column_stack([cells, frame.treatment.to_numpy(float)])
    f = fit(values, x, w, frame.household_id.to_numpy())
    return dict(n=len(frame), households=f.clusters,
                **f.effect(x.shape[1] - 1))


def _crossfit_observation(frame, outcome, fold_of_household, seed):
    """arm-specific models for being observed and for the observed outcome.

    the score m + r/p * (y - m) estimates the mean the outcome would have had
    if everyone were observed, provided outcomes are missing at random given
    lottery status, design cell and the baseline predictors. it stays valid if
    either the observation model or the outcome model is right. folds never
    split a household.
    """
    from sklearn.ensemble import (HistGradientBoostingClassifier,
                                  HistGradientBoostingRegressor)
    from sklearn.impute import SimpleImputer
    frame = frame.reset_index(drop=True)
    x = _adjustment_features(frame)
    z = frame.treatment.to_numpy(int)
    y = frame[outcome].to_numpy(float)
    observed = np.isfinite(y)
    w = frame.weight_12m.to_numpy(float)
    folds = frame.household_id.map(fold_of_household).to_numpy(int)
    p_hat = np.full(len(frame), np.nan)
    m_hat = np.full(len(frame), np.nan)
    for k in range(5):
        inside = folds != k
        held = ~inside
        xt = SimpleImputer(strategy="median", add_indicator=True)
        train_x = xt.fit_transform(x.loc[inside])
        held_x = xt.transform(x.loc[held])
        for arm in [0, 1]:
            in_arm = z[inside] == arm
            held_arm = z[held] == arm
            observation = HistGradientBoostingClassifier(
                max_iter=100, max_leaf_nodes=8, min_samples_leaf=150,
                learning_rate=.05, l2_regularization=10, early_stopping=False,
                random_state=seed + k * 10 + arm)
            observation.fit(train_x[in_arm], observed[inside][in_arm].astype(int),
                            sample_weight=w[inside][in_arm])
            keep = in_arm & observed[inside]
            outcome_model = HistGradientBoostingRegressor(
                max_iter=120, max_leaf_nodes=12, min_samples_leaf=100,
                learning_rate=.05, l2_regularization=10, early_stopping=False,
                random_state=seed + 100 + k * 10 + arm)
            outcome_model.fit(train_x[keep], y[inside][keep], sample_weight=w[inside][keep])
            target = np.flatnonzero(held)[held_arm]
            p_hat[target] = observation.predict_proba(held_x[held_arm])[:, 1]
            m_hat[target] = outcome_model.predict(held_x[held_arm])
    raw = p_hat.copy()
    p_hat = np.clip(p_hat, .05, .995)
    score = m_hat.copy()
    score[observed] += (y[observed] - m_hat[observed]) / p_hat[observed]
    diagnostics = dict(n=len(frame), n_observed=int(observed.sum()),
                       n_missing=int((~observed).sum()),
                       probability_min=float(raw.min()),
                       probability_max=float(raw.max()),
                       n_clipped=int(np.sum(raw != p_hat)))
    return frame, observed, p_hat, score, diagnostics


def _pattern_mixture(frame, score, flag, label, scope):
    """what if the people we cannot see spent more than the model predicts?

    the shift is an assumption, not an estimate. because the adjusted effect is
    linear in it, one regression per arm gives the whole curve, and the
    threshold where the effect or its upper confidence limit reaches zero
    follows in closed form.
    """
    from scipy.optimize import brentq
    z = frame.treatment.to_numpy(int)
    flag = np.asarray(flag, bool)
    arms = {0: flag & (z == 0), 1: flag & (z == 1)}
    slope = {arm: _design_effect(frame, arms[arm].astype(float))["estimate"]
             for arm in [0, 1]}
    base = _design_effect(frame, score)
    rows = []
    for mode in ["selected_only", "control_only", "both_arms"]:
        for delta in [0, 100, 250, 500, 1000, 1500]:
            d0 = delta if mode in ("control_only", "both_arms") else 0
            d1 = delta if mode in ("selected_only", "both_arms") else 0
            shifted = _design_effect(frame, score + d0 * arms[0] + d1 * arms[1])
            assert abs(shifted["estimate"] - (base["estimate"] + d0 * slope[0]
                                              + d1 * slope[1])) < 1e-7
            rows.append(dict(scope=scope, missing_subset=label, mode=mode,
                             delta_control=d0, delta_selected=d1, **shifted))
    upper = lambda d: _design_effect(frame, score + d * arms[1])["ci_high"]
    reaches = (float(brentq(upper, 0, 50000))
               if upper(0) < 0 and upper(50000) > 0 else None)
    tipping = dict(
        scope=scope, missing_subset=label, base_itt=base["estimate"],
        slope_per_control_dollar=slope[0], slope_per_selected_dollar=slope[1],
        selected_delta_for_zero_point=float(-base["estimate"] / slope[1]),
        selected_delta_for_zero_upper_ci=reaches,
        selected_missing_n=int(arms[1].sum()),
        control_missing_n=int(arms[0].sum()))
    return rows, tipping


def observation_adjustment(data: Ohie):
    """effects after adjusting for who is observed, and how fragile they are.

    two targets are reported: respondents only, where the missingness is a
    blank amount, and the whole positive-weight survey sample, where survey
    nonresponse is added. the two have different covariate distributions, so
    they are different estimands rather than better and worse versions of one.
    """
    sampled = data.sampled()
    households = np.sort(sampled.household_id.unique())
    permuted = np.random.default_rng(SELECTION_SEED).permutation(households)
    fold_of_household = {hh: int(k % 5) for k, hh in enumerate(permuted)}
    rows, diagnostics, grid, tipping, partial = [], [], [], [], []
    for outcome in ["doc_num_mod_12m", "oop_clean"]:
        for scope, source in [("respondents", data.respondents),
                              ("positive_weight_sample", sampled)]:
            a = source.copy()
            # the 87 identified extreme reports stay excluded. they are never
            # quietly relabelled as zero or as ordinary item missingness.
            excluded = int(a.cost_tot_oop_12m.gt(data.oop_cutoff).sum()) if outcome == "oop_clean" else 0
            if outcome == "oop_clean":
                a = a.loc[~a.cost_tot_oop_12m.gt(data.oop_cutoff)].copy()
            a, observed, p_hat, score, diag = _crossfit_observation(
                a, outcome, fold_of_household, SELECTION_SEED)
            diag.update(outcome=outcome, scope=scope, excluded_extremes=excluded)
            diagnostics.append(diag)
            available = a.loc[observed].copy()
            rows.append(dict(outcome=outcome, scope=scope, method="available_case",
                             **_design_effect(available, available[outcome])))
            rows.append(dict(outcome=outcome, scope=scope, method="observation_ipw",
                             **_design_effect(available, available[outcome],
                                              available.weight_12m.to_numpy(float) / p_hat[observed])))
            rows.append(dict(outcome=outcome, scope=scope, method="augmented_observation_ipw",
                             **_design_effect(a, score)))
            if outcome != "oop_clean":
                continue
            blank_amount = a.sample_12m_resp.eq(1).to_numpy() & (~observed)
            g, t = _pattern_mixture(a, score, blank_amount,
                                    "respondent_total_amount_missing", scope)
            grid += g
            tipping.append(t)
            if scope == "positive_weight_sample":
                g, t = _pattern_mixture(a, score, a.sample_12m_resp.ne(1).to_numpy(),
                                        "survey_nonresponse", scope)
                grid += g
                tipping.append(t)
            else:
                answered = a[OOP_PARTS].notna().sum(axis=1).to_numpy()
                some = (answered >= 1) & (answered <= 3) & observed
                unanswered = (4 - answered) * some
                per_dollar = _design_effect(a, unanswered)["estimate"]
                for kappa in [0, 25, 50, 100, 250, 500]:
                    partial.append(dict(
                        scope=scope, dollars_per_unanswered_component=kappa,
                        n_partial=int(some.sum()),
                        unanswered_components=int(unanswered.sum()),
                        shift_per_dollar=per_dollar,
                        **_design_effect(a, score + kappa * unanswered)))
    return (pd.DataFrame(rows), pd.DataFrame(grid), pd.DataFrame(tipping),
            pd.DataFrame(partial), pd.DataFrame(diagnostics))


# ------------------------------------------- stage: how much could be detected


def detectability(learners: Learners):
    """if the true ranking were known, how often would the test find it?

    the evaluation sample's covariates, lottery assignment, survey weights and
    household membership are held fixed. an oracle is handed the true effect
    ranking and the prognostic mean, and synthetic visit outcomes are drawn
    with a stipulated spread of true effects. one rademacher multiplier per
    household keeps within-household dependence. this is a favourable
    diagnostic, not an estimate of real-world power, because a real analyst has
    to learn the ranking as well.
    """
    a = learners.sample[learners.sample.split.eq("validation")].copy()
    w = a.weight_12m.to_numpy(float)
    w = w / w.mean()
    z = a.treatment.to_numpy(float)
    y = a.doc_num_mod_12m.to_numpy(float)
    _, cluster = np.unique(np.asarray(a.household_id), return_inverse=True)
    g, n = cluster.max() + 1, len(a)
    cells = pd.get_dummies(a.design_cell, dtype=float).to_numpy()
    residual = y - ((1 - z) * a.doc_m0 + z * a.doc_m1).to_numpy()
    residual -= weighted_mean(residual, w)

    def standardise(values):
        centred = np.asarray(values, float) - weighted_mean(values, w)
        return centred / np.sqrt(np.average(centred * centred, weights=w))

    age = standardise(a.age_2008.to_numpy())
    snap = a.snap_ever_presurvey12m.to_numpy()
    # stipulated effect shapes. the spread is chosen, never estimated.
    linear = standardise(age + 0.6 * standardise(snap))
    nonlinear = standardise(np.sin(1.4 * age) * (2 * snap - 1) + 0.3 * age ** 2)
    rows = []
    for name, shape, sd in [("constant", linear, 0), ("linear", linear, .15),
                            ("nonlinear", nonlinear, .15), ("linear", linear, .30),
                            ("nonlinear", nonlinear, .30)]:
        bins = np.asarray(pd.qcut(pd.Series(shape).rank(method="first"), 4, labels=False))
        base = np.column_stack([cells, z])
        design = np.column_stack([base * (bins == j)[:, None] for j in range(4)])
        keep = independent_columns(design * np.sqrt(w)[:, None])
        design = design[:, keep]
        wanted = [(j + 1) * base.shape[1] - 1 for j in range(4)]
        index = [int(np.flatnonzero(keep == v)[0]) for v in wanted]
        rank = design.shape[1]
        bread = np.linalg.inv(design.T @ (w[:, None] * design))
        influence_matrix = bread @ (design.T * w)
        contrast = np.zeros((3, rank))
        for j in range(1, 4):
            contrast[j - 1, index[j]] = 1
            contrast[j - 1, index[0]] = -1
        gap_vector = np.zeros(rank)
        gap_vector[index[3]], gap_vector[index[0]] = 1, -1
        truth = .314084 + sd * shape
        mean_outcome = z * truth
        true_gap = float(gap_vector @ (influence_matrix @ mean_outcome))
        correction = g / (g - 1) * (n - 1) / (n - rank)
        rng = np.random.default_rng(SIMULATION_SEED)
        rejected, covered, gaps = [], [], []
        for _ in range(SIMULATION_REPS):
            signs = rng.choice([-1., 1.], size=g)
            draw = mean_outcome + residual * signs[cluster]
            beta = influence_matrix @ draw
            error = draw - design @ beta
            scores = np.zeros((g, 3))
            np.add.at(scores, cluster, ((contrast @ influence_matrix) * error).T)
            statistic = float((contrast @ beta)
                              @ np.linalg.pinv(scores.T @ scores * correction)
                              @ (contrast @ beta) / 3)
            rejected.append(stats.f.sf(statistic, 3, g - 1) < .05)
            gap_scores = np.zeros(g)
            np.add.at(gap_scores, cluster, (gap_vector @ influence_matrix) * error)
            se = np.sqrt(np.sum(gap_scores ** 2) * correction)
            gap = float(gap_vector @ beta)
            covered.append(abs(gap - true_gap) <= stats.t.ppf(.975, g - 1) * se)
            gaps.append(gap)
        rate = float(np.mean(rejected))
        rows.append(dict(effect_form=name, effect_sd=sd, repetitions=SIMULATION_REPS,
                         rejection_rate=rate,
                         rejection_mcse=float(np.sqrt(rate * (1 - rate) / SIMULATION_REPS)),
                         true_q4_minus_q1=true_gap,
                         mean_estimated_q4_minus_q1=float(np.mean(gaps)),
                         gap_ci_coverage=float(np.mean(covered))))
    return pd.DataFrame(rows)
