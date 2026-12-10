# Medicaid take-up, medical care and financial protection: evidence from Oregon

Ahmed Farhan Abubakr, Zhixin Cao, Abhishek Dhadwal, Kowkam Zhang

In 2008 Oregon had a longer Medicaid waiting list than it could cover, so it
drew names. Winning the lottery did not hand anyone coverage. It gave the
winner, and eligible members of their household, the right to apply. This
repository rebuilds every table and figure in the paper from the public-use
data, and it checks each number against what the paper prints.

The headline results: lottery selection raised office visits by 0.314 over six
months and cut out-of-pocket spending by $35.57. Instrumenting coverage with
selection gives 1.083 extra visits and $121.83 less spending among the adults
whose enrollment responded to the draw. Adults who had been on SNAP before the
lottery responded about three times as much in visits, and most of that gap is
take-up rather than a larger effect of coverage.

## Run it

```bash
./oregon
```

That is the whole setup. The first run builds a private environment under
`.venv`, installs the pinned packages and then rebuilds everything, which takes
about ten minutes. Later runs start straight away. On Windows use `oregon.cmd`
instead. If [uv](https://docs.astral.sh/uv) is on your path it gets used, since
it is much faster; otherwise Python's own `venv` and `pip` do the same job. You
need Python 3.12 or newer and nothing else.

Prebuilt executables for macOS, Linux and Windows are attached to each
[release](../../releases), for anyone who would rather not have Python at all.
Put one next to `data/ohie` and run it the same way as the script above. They
are around 56 MB each because they carry a Python interpreter along with the
compiled NumPy, SciPy and scikit-learn libraries, which are native to one
operating system and one processor. That is also why there is one per platform
rather than a single file that runs everywhere.

## The commands

| Command | What it does |
| --- | --- |
| `./oregon` | everything below, then the figures and the summary |
| `./oregon effects` | Table 1, Table 2, the sample counts and the coding checks |
| `./oregon diagnoses` | the Portland-area in-person follow-up |
| `./oregon learners` | the three methods under all three household splits, and Appendix A2 |
| `./oregon missingness` | Table 4 and Figure 5 |
| `./oregon power` | Table A5 |
| `./oregon extensions` | three further learners, reported on their own |
| `./oregon figures` | redraw the figures from the tables already on disk |
| `./oregon verify` | recompute every published number and report anything that drifts |

Every run ends by rewriting a single `results/SUMMARY.md`, no matter which
command was used. Tables land in `results/` as CSV and figures in `figures/` as
PDF, PNG and SVG.

### Checking the numbers

`./oregon verify` is the real test. It reads the paper's published values out of
[`src/oregon/paper_targets.json`](src/oregon/paper_targets.json), where each one
is recorded with the table or section it appears in, recomputes it from the
data, and reports any value that does not round to the digits the paper shows.
Run it after `./oregon` and it should say that every number reproduces.

One difference from the original pipeline is worth recording. That version wrote
the cross-fitted nuisances to a CSV and read them back before fitting the doubly
robust learner. The survey weight is stored as a 32-bit float in the Stata file,
so the round trip through text truncated it at about eight significant digits.
A difference that small changes which side of a near-tie split a few rows land
on in a 500-tree forest, which moves the doubly robust predictions by up to
about half a dollar. This version keeps the weights in memory at full precision
instead, so its predictions differ from the saved CSVs by that much. Every
value the paper prints is unaffected, and `./oregon verify` covers all of them.

## What is in here

```
oregon, oregon.cmd          the one-command entry points
src/oregon/analysis.py      the estimators and every analysis stage
src/oregon/figures.py       every figure, drawn from the saved tables
src/oregon/__main__.py      the command line and the summary writer
src/oregon/forests.py       optional: refit the grf forests from source
src/oregon/paper_targets.json  the paper's published numbers, for verify
data/ohie/                  the four public-use files the analysis reads
frozen/                     the saved forest predictions, and the skgrf source
results/                    tables and SUMMARY.md
figures/                    the manuscript figures
web/                        the scrollytelling version of the paper
```

## How the analysis works

Every estimate adjusts for the cells the lottery was actually run within:
survey wave crossed with the number of household members on the lottery list.
Bigger households had better odds, so this is not optional. Standard errors
cluster by household throughout, with the usual CR1 correction. Each outcome
uses its own observed sample, exactly as the original replication code does.

Intention-to-treat effects regress the outcome on selection. The effect of
coverage comes from just-identified two-stage least squares with selection as
the instrument, so the IV coefficient is the reduced form divided by the first
stage. Spending totals above twice the 99th percentile of the released
distribution ($9,480) are set to missing, which drops 87 respondents.

For the prediction exercise, households are split in half. Three methods get
the same 22,380 people, the same fifteen baseline predictors and the same
cross-fitted nuisance estimates: a linear interaction model, a causal forest and
a doubly robust learner. Each is fitted on one half, ranks the other half, and
the real lottery effect is estimated inside each predicted-effect quartile.
Everything is repeated on two more household allocations, because the first
result turned out to depend on which households went where.

### The forests

The causal and instrumental forests are the original grf C++ engine, reached
through skgrf 0.3.0. That package only ever published wheels for Python 3.7 to
3.9 on x86_64, so on anything current it has to be compiled from source with a
C++ toolchain. Rather than make every reader do that, the forest predictions for
all three splits are committed under `frozen/`, and the pipeline reads them.
Every forest number in the paper reproduces with no compiler involved.

To refit them from scratch anyway:

```bash
./oregon forests --refit
```

That compiles the unchanged source release in `frozen/skgrf-0.3.0.tar.gz` into
its own environment and refits. Nothing in the C++ or the estimator code is
touched.

## The website

`web/` holds a scrolling version of the paper, built with d3 and no build step.
It is published at
<https://abhisheksinghdhadwal.github.io/oregon-medicaid-takeup/> by the Pages
workflow whenever anything under `web/` changes.

The page reads `web/data.json`, which the pipeline writes from the same tables
in `results/` that produce `SUMMARY.md`. The page therefore cannot show a number
that disagrees with the paper. To preview it locally, run the pipeline once and
then serve the folder:

```
python -m http.server --directory web 8000
```

## The data

Oregon Health Insurance Experiment public-use data and replication materials.
Harvard Dataverse. <https://doi.org/10.7910/DVN/SJG1ED>

The four files the analysis reads are in `data/ohie/`, unmodified, with their
SHA-256 digests matching the original archive. The reuse terms the distributor
sets are in [`data/ohie/REUSE_TERMS.txt`](data/ohie/REUSE_TERMS.txt); in short,
no commercial use, no attempt to identify or contact subjects, and cite the data
in anything published from it. The other four files in the public archive, the
emergency-department, patterns, and zero- and six-month survey files, are not
used here and are not included; get them from the DOI above if you want them.

To point the pipeline at your own copy instead:

```bash
./oregon --data /path/to/OHIE_Data
```

## Reading the results

The paper's own answer is that this experiment says much more about who enrolls
than about who benefits. The take-up gap between prior SNAP participants and
everyone else is large and precisely estimated. The gap in the effect of
coverage is not. No method found a ranking of who benefits most that held up
when the households were split a different way, and when the ranking is handed
to the test for free, a realistic amount of variation in true effects is still
missed more than half the time. The spending result is solid among survey
respondents and fragile beyond them: if selected people who never returned the
survey spent about $65 more than the model predicts, the saving disappears.
