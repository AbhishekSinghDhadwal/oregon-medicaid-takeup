# Oregon Medicaid take-up: results

Rebuilt by `oregon`. Every number below is read back from the CSV
files in this folder, so this file and those tables cannot disagree.

## Samples

| Sample | Number |
| --- | --- |
| Public-use analytic roster | 74,922 |
| Mailed twelve-month survey | 58,405 |
| Returned survey | 23,777 |
| Respondents with positive weights | 23,741 |
| Office-visit sample | 23,441 |
| Processed-spending sample | 22,644 |
| Common learner sample | 22,380 |
| Development sample | 11,154 |
| Evaluation sample | 11,226 |

Spending totals above twice the 99th percentile ($9,480) are set to missing, which excludes 87 respondents. 1,010 respondents left all four amounts blank, including 743 who said they had spent something.

## Average effects

| Outcome | Control mean | Lottery ITT | Medicaid 2SLS | N |
| --- | --- | --- | --- | --- |
| Office visits | 1.914 | 0.314 (0.054) | 1.083 (0.182) | 23,441 |
| Out-of-pocket spending ($) | 307.33 | -35.57 (12.61) | -121.83 (42.92) | 22,644 |
| Any out-of-pocket spending | 55.45 | -5.80 (0.77) | -19.95 (2.62) | 23,426 |
| Borrowing or delayed bill payment | 36.41 | -4.47 (0.73) | -15.43 (2.52) | 23,410 |
| Medical debt | 59.66 | -5.23 (0.76) | -17.98 (2.65) | 23,451 |
| Medical needs met | 58.82 | 7.50 (0.75) | 25.90 (2.59) | 22,904 |

Household-clustered standard errors in parentheses. Binary outcomes are in percentage points. Visits and spending cover six months. The enrollment first stage among all respondents is 29.02 percentage points (standard error 0.66).

## Prior SNAP participation

| Outcome and estimand | No prior SNAP | Prior SNAP | Equality p | Holm p |
| --- | --- | --- | --- | --- |
| Medicaid enrollment (pp) | 19.61 (0.86) | 36.49 (0.93) | 0.0000 | 0.0000 |
| Office visits: ITT | 0.147 (0.066) | 0.447 (0.080) | 0.0039 | 0.0427 |
| Office visits: 2SLS | 0.749 (0.335) | 1.224 (0.217) | 0.2335 | 1.0000 |
| Borrowing: ITT (pp) | -1.86 (1.09) | -6.61 (0.99) | 0.0012 | 0.0143 |
| Borrowing: 2SLS (pp) | -9.53 (5.53) | -18.14 (2.69) | 0.1613 | 1.0000 |

Equality tests use the joint household-clustered covariance across groups. Holm adjustment covers twelve subgroup tests within each estimand. Subgroup 2SLS estimates refer to different complier populations.

## Predicted-effect groups, primary split

| Outcome | Method | Equality p | Holm p | Calibration slope | Q4 minus Q1 |
| --- | --- | --- | --- | --- | --- |
| Office visits | Interaction regression | 0.0044 | 0.0264 | 0.808 (0.214) | 0.644 (0.210) |
| Office visits | Causal forest | 0.4670 | 1.0000 | 0.486 (0.371) | 0.099 (0.226) |
| Office visits | Doubly robust learner | 0.2860 | 1.0000 | 0.257 (0.211) | 0.261 (0.222) |
| Spending ($) | Interaction regression | 0.7882 | 1.0000 | -0.213 (0.260) | -44.34 (46.95) |
| Spending ($) | Causal forest | 0.9285 | 1.0000 | -0.009 (0.386) | -32.37 (50.87) |
| Spending ($) | Doubly robust learner | 0.5226 | 1.0000 | 0.084 (0.242) | 3.88 (48.46) |

### Equality p-values under all three household allocations

| Outcome | Method | Split A | Split B | Split C |
| --- | --- | --- | --- | --- |
| Office visits | Interaction regression | 0.004 (0.026) | 0.798 (1.000) | 0.403 (1.000) |
| Office visits | Causal forest | 0.467 (1.000) | 0.442 (1.000) | 0.387 (1.000) |
| Office visits | Doubly robust learner | 0.286 (1.000) | 0.714 (1.000) | 0.063 (0.313) |
| Spending | Interaction regression | 0.788 (1.000) | 0.818 (1.000) | 0.935 (1.000) |
| Spending | Causal forest | 0.928 (1.000) | 0.237 (1.000) | 0.039 (0.233) |
| Spending | Doubly robust learner | 0.523 (1.000) | 0.437 (1.000) | 0.654 (1.000) |

Holm p-values in parentheses, over the six method-by-outcome tests within each allocation. The allocations reuse the same people, so they are correlated checks rather than independent replications.

## Three further learners

Reported apart from the published comparison, so the Holm adjustment behind the table above is unchanged. These share the same splits, the same fifteen predictors and the same gate evaluation.

| Outcome | Method | Split A | Split B | Split C | Q4 minus Q1, split A |
| --- | --- | --- | --- | --- | --- |
| Office visits | Lasso on the doubly robust scores | 0.005 (0.023) | 0.659 (1.000) | 0.417 (1.000) | 0.531 (0.213) |
| Office visits | Bayesian forest | 0.732 (1.000) | 0.901 (1.000) | 0.297 (1.000) | 0.232 (0.225) |
| Office visits | Ensemble of five learners | 0.056 (0.222) | 0.130 (0.651) | 0.395 (1.000) | 0.467 (0.219) |
| Spending ($) | Lasso on the doubly robust scores | no spread | no spread | no spread |  |
| Spending ($) | Bayesian forest | 0.355 (1.000) | 0.397 (1.000) | 0.734 (1.000) | 5.51 (50.41) |
| Spending ($) | Ensemble of five learners | 0.475 (1.000) | 0.398 (1.000) | 0.244 (1.000) | -7.81 (49.94) |

Holm p-values in parentheses, over the six method-by-outcome tests among these three learners.

## Instrumental-forest groups

| Outcome | Quartile | First stage (pp) | First-stage t squared | 2SLS effect |
| --- | --- | --- | --- | --- |
| Office visits | 1 | 24.01 | 170.2 | 1.673 (0.599) |
| Office visits | 2 | 30.09 | 261.6 | 0.998 (0.441) |
| Office visits | 3 | 30.71 | 271.2 | 0.847 (0.505) |
| Office visits | 4 | 33.39 | 294.9 | 1.628 (0.490) |
| Spending ($) | 1 | 28.23 | 216.4 | -206.31 (123.25) |
| Spending ($) | 2 | 30.79 | 241.7 | -172.11 (115.30) |
| Spending ($) | 3 | 33.14 | 309.5 | -21.47 (102.76) |
| Spending ($) | 4 | 25.42 | 215.5 | -296.54 (150.55) |

Equality p-values are 0.557 for visits, 0.420 for spending; the two-outcome Holm p-values are 0.841, 0.841.

## Prior diagnoses, in-person sample

| Outcome | ITT | Medicaid 2SLS |
| --- | --- | --- |
| Annual office visits | 0.649 (0.222) | 2.700 (0.915) |
| Annual spending ($) | -52.13 (23.98) | -215.35 (98.69) |

Visit 2SLS estimates for adults with zero, one and at least two documented prior diagnoses are 1.944, 2.383, 4.604. The equality test has p = 0.525. Diagnosis dates were recalled at the follow-up interview, so the zero group describes recorded history rather than the absence of illness.

## Missing outcomes and survey response

| Analysis | Office visits | Spending ($) |
| --- | --- | --- |
| Observed-outcome benchmark | 0.314 (0.054) | -35.57 (12.61) |
| Adjustment among respondents | 0.317 (0.054) | -34.56 (12.61) |
| Adjustment in the survey sample | 0.278 (0.053) | -33.26 (12.53) |

- Holding the control missing group at its model prediction, selected respondents with unreported amounts would need to spend about $968 more than predicted to bring the point estimate to zero. About $275 brings the upper confidence limit to zero.
- Holding the control missing group at its model prediction, selected survey nonrespondents would need to spend about $65 more than predicted to bring the point estimate to zero. About $17 brings the upper confidence limit to zero.

These are stipulated departures from the assumed conditional means, not estimates.

## Detectability when the ranking is known

| Effect form | Effect SD | Rejection (%) | MC SE (pp) | Gap CI coverage (%) |
| --- | --- | --- | --- | --- |
| Constant | 0.00 | 5.8 | 0.74 | 94.0 |
| Linear | 0.15 | 38.5 | 1.54 | 94.0 |
| Nonlinear | 0.15 | 39.7 | 1.55 | 94.3 |
| Linear | 0.30 | 93.3 | 0.79 | 94.0 |
| Nonlinear | 0.30 | 94.4 | 0.73 | 94.3 |

Each scenario uses 1,000 replications on the fixed primary evaluation sample, with the true ranking and the prognostic mean supplied. A real analyst has to estimate both, so these are favourable figures rather than an upper bound.

## Data

Oregon Health Insurance Experiment public-use data and replication
materials. Harvard Dataverse. https://doi.org/10.7910/DVN/SJG1ED
