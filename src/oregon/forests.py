"""the causal and instrumental forests, kept apart from the rest on purpose.

the paper's forests are the original grf c++ engine, reached through skgrf
0.3.0. skgrf only ever published wheels for python 3.7 to 3.9 on x86_64, so on
anything newer it has to be compiled from the source release in frozen/. that
needs a c++ compiler and a python 3.12 interpreter of its own.

so the forest predictions are committed instead. `oregon all` reads them and
reproduces every forest number in the paper with no compiler involved. this
module is only for refitting them from scratch:

    oregon forests --refit

it is the one module that imports skgrf, which is why it lives on its own. it
is never imported unless a refit is asked for.
"""

from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from oregon.analysis import FROZEN, PRIMARY, ROOT, SPLIT_SEEDS

# the forest settings used for the published results. honest trees, sampling by
# household, and the shared cross-fitted nuisance estimates.
SETTINGS = dict(n_estimators=2000, equalize_cluster_weights=False,
                sample_fraction=.5, min_node_size=20, honesty=True,
                honesty_fraction=.5, honesty_prune_leaves=True, alpha=.05,
                imbalance_penalty=0, ci_group_size=2, stabilize_splits=True,
                n_jobs=4, enable_tree_details=False)


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build_engine(venv=None):
    """compile the unchanged skgrf source release into its own environment.

    nothing in the c++ or the estimator code is altered. the explicit extension
    build only works around a packaging omission in the source release, which
    leaves the compiled module out of the wheel.
    """
    venv = Path(venv or ROOT / ".venv_grf")
    python = venv / "bin" / "python"
    tarball = FROZEN / "skgrf-0.3.0.tar.gz"
    if not tarball.is_file():
        raise SystemExit(f"missing {tarball}")
    work = ROOT / "dumps" / "forest_build"
    work.mkdir(parents=True, exist_ok=True)
    pins = ["numpy==1.26.4", "scipy==1.13.1", "scikit-learn==1.3.2",
            "pandas==2.2.3", "setuptools==80.9.0", "wheel==0.45.1",
            "Cython==3.0.11", "poetry-core==1.9.1", "joblib==1.4.2",
            "threadpoolctl==3.5.0"]
    print("building the grf engine. this needs a c++ compiler and a few minutes.")
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-q", *pins], check=True)
    subprocess.run(["tar", "-xzf", str(tarball), "-C", str(work)], check=True)
    source = work / "skgrf-0.3.0"
    subprocess.run([str(python), "build.py", "build_ext", "--inplace",
                    "--parallel", "4"], cwd=source, check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-q", "--no-deps",
                    "--no-build-isolation", str(tarball)], check=True)
    # poetry's build hook can leave the compiled extension out of the wheel,
    # so copy the one just built next to the installed python wrappers
    copy = ("import shutil, sysconfig, pathlib, sys;"
            "src=list(pathlib.Path(sys.argv[1]).glob('skgrf/grf*.so'));"
            "assert len(src)==1, src;"
            "dst=pathlib.Path(sysconfig.get_paths()['purelib'])/'skgrf'/src[0].name;"
            "shutil.copy2(src[0], dst);"
            "import skgrf.grf as g; assert hasattr(g,'instrumental_train');"
            "print('grf engine ready')")
    subprocess.run([str(python), "-c", copy, str(source)], check=True)
    return python


def local_moment_ratio(forest, x, indices):
    """read a different local covariance ratio off the same fitted forest.

    grf stores seven weighted leaf moments. reindexing those summaries gives
    the local first stage and the local reduced form without touching the
    trees, the leaf membership or the weights. it is a diagnostic of the forest
    that was fitted, not a refit.
    """
    from skgrf import grf
    state = forest.grf_forest_.copy()
    state["pv_values"] = [[[node[j] for j in indices] if node else []
                           for node in tree] for tree in state["pv_values"]]
    answer = grf.instrumental_predict(
        grf.GRFForest(state), np.asfortranarray([[]]), forest.outcome_index_,
        forest.treatment_index_, forest.instrument_index_,
        np.asfortranarray(x.astype("float64")), forest.n_jobs, False)
    return np.asarray(answer["predictions"], float).reshape(-1)


def check_household_honesty(forest, household):
    """confirm every member of a household lands in an estimation leaf together.

    the c++ trainer subsamples household clusters before the honest split. this
    reads the realised estimation samples of the first twenty trees and checks
    that no household was broken up.
    """
    names, sizes = np.unique(household, return_counts=True)
    expected = dict(zip(names, sizes))
    trees = min(20, len(forest.grf_forest_["leaf_samples"]))
    for tree in forest.grf_forest_["leaf_samples"][:trees]:
        rows = np.asarray([i for node in tree for i in node], dtype=int)
        assert len(rows) == len(np.unique(rows))
        _, first, counts = np.unique(household[rows], return_index=True,
                                     return_counts=True)
        for position, count in zip(first, counts):
            assert count == expected[household[rows[position]]]
    return {"trees_checked": trees, "households_kept_together": True}


def check_iv_moments(forest, x, y_residual, d_residual, z_residual, weights,
                     prediction, first_stage, reduced_form):
    """rebuild the forest's iv predictions from explicit kernel weights."""
    k = min(16, len(x))
    alpha = forest.get_kernel_weights(x[:k])
    n = alpha.shape[1]
    g = weights[:n]
    ys, ds, zs = y_residual[:n], d_residual[:n], z_residual[:n]
    total = np.asarray(alpha @ g).ravel()
    mean = lambda v: np.asarray(alpha @ (g * v)).ravel() / total
    ez, ed, ey = mean(zs), mean(ds), mean(ys)
    cov_dz = mean(ds * zs) - ed * ez
    cov_yz = mean(ys * zs) - ey * ez
    var_z = mean(zs * zs) - ez * ez
    errors = {
        "iv": float(np.max(np.abs(cov_yz / cov_dz - prediction[:k]))),
        "first_stage": float(np.max(np.abs(cov_dz / var_z - first_stage[:k]))),
        "reduced_form": float(np.max(np.abs(cov_yz / var_z - reduced_form[:k]))),
        "ratio_identity": float(np.max(np.abs(reduced_form / first_stage - prediction))),
        "points": k}
    assert max(v for key, v in errors.items() if key != "points") < 1e-7
    return errors


def fit_split(sample_path, out, seed, itt_only=False):
    """fit the forests for one household allocation and save the predictions."""
    import scipy
    import sklearn
    from skgrf.ensemble import (GRFForestCausalRegressor,
                                GRFForestInstrumentalRegressor)
    data = pd.read_csv(sample_path)
    nuisance_path = Path(sample_path).parent / "common_nuisance.csv"
    extra = pd.read_csv(nuisance_path)
    ids = ["row_id", "person_id", "household_id"]
    assert np.array_equal(data[ids].to_numpy(), extra[ids].to_numpy())
    columns = [c for c in extra if c not in data]
    data = data.merge(extra[["row_id"] + columns], on="row_id", validate="1:1")
    train = data[data.split.eq("development")].copy()
    test = data[data.split.eq("validation")].copy()
    assert set(train.household_id).isdisjoint(test.household_id)
    features = [c for c in data if c.startswith("x_")]
    xt = train[features].to_numpy(float)
    xv = test[features].to_numpy(float)
    settings = dict(SETTINGS, seed=seed,
                    mtry=min(int(np.floor(np.sqrt(xt.shape[1]) + 20)), xt.shape[1]))
    weights = train.weight_12m.to_numpy(float)
    household = train.household_id.to_numpy()
    z = train.treatment.to_numpy(float)
    d = train.D.to_numpy(float)
    e = train.e.to_numpy(float)
    result = test[ids].copy()
    meta = {"engine": "grf c++ 2.0.0 through skgrf 0.3.0",
            "versions": {"python": platform.python_version(),
                         "numpy": np.__version__, "scipy": scipy.__version__,
                         "pandas": pd.__version__, "sklearn": sklearn.__version__},
            "input_sha256": digest(sample_path), "settings": settings,
            "features": features, "itt_only": itt_only, "models": {}}
    importance = []
    for label, column in PRIMARY.items():
        y = train[column].to_numpy(float)
        yhat = train[f"{label}_yhat"].to_numpy(float)
        started = time.time()
        forest = GRFForestCausalRegressor(**settings)
        forest.fit(xt, y, z, y_hat=yhat, w_hat=e, sample_weight=weights,
                   cluster=household)
        result[f"{label}_causal_forest"] = forest.predict(xv)
        meta["models"][f"{label}_causal_forest"] = {
            "honesty": check_household_honesty(forest, household),
            "seconds": round(time.time() - started, 1)}
        for name, value in zip(features, forest.get_feature_importances()):
            importance.append({"model": f"{label}_causal_forest", "feature": name,
                               "split_importance": float(value)})
        print(f"  {label} causal forest done", flush=True)
        del forest
        if itt_only:
            continue
        started = time.time()
        dhat = train.D_yhat.to_numpy(float)
        forest = GRFForestInstrumentalRegressor(**settings, reduced_form_weight=0)
        forest.fit(xt, y, d, z, y_hat=yhat, w_hat=dhat, z_hat=e,
                   sample_weight=weights, cluster=household)
        prediction = forest.predict(xv)
        first = local_moment_ratio(forest, xv, [1, 2, 2, 4, 5, 5, 6])
        reduced = local_moment_ratio(forest, xv, [0, 2, 2, 3, 5, 5, 6])
        result[f"{label}_instrumental_forest"] = prediction
        result[f"{label}_iv_kernel_firststage"] = first
        result[f"{label}_iv_kernel_reducedform"] = reduced
        meta["models"][f"{label}_instrumental_forest"] = {
            "honesty": check_household_honesty(forest, household),
            "moment_checks": check_iv_moments(forest, xv, y - yhat, d - dhat,
                                              z - e, weights, prediction,
                                              first, reduced),
            "seconds": round(time.time() - started, 1)}
        for name, value in zip(features, forest.get_feature_importances()):
            importance.append({"model": f"{label}_instrumental_forest",
                               "feature": name, "split_importance": float(value)})
        print(f"  {label} instrumental forest done", flush=True)
        del forest
    if not itt_only:
        forest = GRFForestCausalRegressor(**settings)
        forest.fit(xt, d, z, y_hat=train.D_yhat.to_numpy(float), w_hat=e,
                   sample_weight=weights, cluster=household)
        result["firststage_causal_forest"] = forest.predict(xv)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    result.to_csv(out / "forest_predictions.csv", index=False)
    pd.DataFrame(importance).to_csv(out / "forest_split_importance.csv", index=False)
    (out / "forest_metadata.json").write_text(json.dumps(meta, indent=2))
    print(f"  saved {out / 'forest_predictions.csv'}", flush=True)


def refit(frozen, results, compile_engine=False):
    """refit the forests for all three household allocations.

    the common sample and the cross-fitted nuisances come from the ordinary
    pipeline, so run `oregon learners` first. the refit then runs under the
    separate grf interpreter.
    """
    if not compile_engine:
        print("the committed forest predictions already reproduce every forest "
              "number in the paper, so `oregon all` needs nothing here.\n"
              "pass --refit to compile the grf engine and fit them again:\n"
              "    oregon forests --refit\n"
              "that needs a c++ compiler and about half an hour.")
        return 0
    python = build_engine()
    for label, seed in SPLIT_SEEDS.items():
        directory = Path(frozen) if label == "A" else Path(frozen) / f"split_{seed}"
        sample = Path(results) / ("common_sample.csv" if label == "A"
                                  else f"split_{seed}/common_sample.csv")
        if not sample.is_file():
            raise SystemExit(f"missing {sample}. run `oregon learners --keep-sample` first.")
        print(f"split {label}, seed {seed}")
        subprocess.run([str(python), "-m", "oregon.forests", str(sample),
                        str(directory), str(seed),
                        "itt_only" if label != "A" else "full"],
                       cwd=ROOT, check=True)
    return 0


if __name__ == "__main__":
    sample, out, seed, mode = sys.argv[1:5]
    fit_split(sample, out, int(seed), itt_only=mode == "itt_only")
