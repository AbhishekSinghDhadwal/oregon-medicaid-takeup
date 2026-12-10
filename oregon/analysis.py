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

ROOT = Path(__file__).resolve().parents[1]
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
