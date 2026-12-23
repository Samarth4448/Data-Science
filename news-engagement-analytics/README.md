# News Engagement Analytics | SQL + Python + Excel

**Portfolio case study: editorial prioritization using public historical news data.**

![Chronological benchmark dashboard](outputs/dashboard.png)

## Business question

An editorial team has capacity to prioritize 20% of new articles for further promotion. Can a reproducible ranking identify a larger fraction of high-share articles than selection at random, and is it worth deploying a model rather than a simple category-based heuristic?

This is an offline analytics exercise, not an AGRAMUS or other employer project. It does not use confidential data and does not establish an actual change in engagement, clicks, readership or revenue.

## Data and preparation

The licensed [Online News Popularity dataset](https://archive.ics.uci.edu/dataset/332/online%2Bnews%2Bpopularity) from the UCI Machine Learning Repository summarizes historic Mashable articles. The downloaded CSV contains **39,644 unique article rows** and 61 columns; the repository metadata reports a different instance count, so the project uses the actual CSV count. Dates run from 7 January 2013 to 31 December 2014, reconstructed from `timedelta` relative to 8 January 2015. The output tracks shares rather than impressions or engagement rates.

- Unique URLs and valid, nonnegative share counts were checked; three out-of-range textual rate values were set to missing.
- Forty candidate metadata/text features were used. Article URL, acquisition age, the shares target, keyword share statistics, self-reference share statistics and LDA features were excluded in order to limit potential look-ahead leakage.
- Continuous counts were log-transformed; numerical medians and scaling were learned on training data only.
- Publication days were split chronologically: training 25,902 articles, validation 6,788 and final holdout 6,954. Dates never overlap and no URL appears across splits.
- A high-share article means at least **2,900 shares**, the training-only 75th-percentile threshold. This is not necessarily the top quarter of later articles.

## Benchmark methodology

The editorial capacity is fixed at 20% (rounded up). Compare a class-weighted logistic regression against two baselines:

1. **Expected random selection:** the holdout proportion of high-share articles, i.e. expected precision if the same number were selected randomly.
2. **Training channel-rate heuristic:** rank articles by their channel's high-share rate from training data; ties resolved in publication-date and URL order.
3. **Logistic regression:** rank articles by classifier score, trained solely on the older training set. The score is useful for ranking and is not presented as a calibrated probability.

Model hyperparameters and the selection capacity were fixed before the validation and holdout calculations. No holdout tuning was performed. SQLite aggregates the channel, month and ranking summaries and the script reconciles counts with Pandas.

## Held-out results

| Method | High-share precision @ 20% | High-share articles in selection | ROC-AUC | Average precision |
| --- | ---: | ---: | ---: | ---: |
| Expected random selection | 20.52% | Approximately 285 expected | 0.500 | 0.205 |
| Training channel-rate heuristic | 36.38% | 506 of 1,391 | 0.639 | 0.293 |
| Logistic regression | 36.16% | 503 of 1,391 | 0.670 | 0.339 |

**Relative precision lift versus expected random selection** = (36.16% − 20.52%) / 20.52% = **76.2%** (15.64 percentage points). This measures the concentration of observed high-share articles in a ranked offline shortlist, not a causal increase in shares or engagement.

**Important business finding:** the logistic model's overall ranking metrics (ROC-AUC and average precision) improved over the simple channel heuristic, but it did **not** beat that heuristic at the chosen 20% editorial capacity: 36.16% versus 36.38%, or three fewer high-share articles. A responsible recommendation is to retain and monitor the simple heuristic rather than deploy added complexity on the basis of this holdout alone. Assess different capacities prospectively and verify confidence intervals before operational adoption.

See [model comparison](outputs/model_metrics.csv), [data split](outputs/split_summary.csv), [channel summary](outputs/channel_summary.csv), [monthly summary](outputs/monthly_summary.csv), [ranking reconciliation](outputs/ranking_summary.csv), [model coefficients](outputs/model_coefficients.csv), and [full evaluation receipt](outputs/evaluation_summary.json). The [Excel workbook](outputs/analytics_workbook.xlsx) contains editable analysis tables.

## Reproduce

Python 3.11+ recommended. The raw archive is not committed; the script downloads the public ZIP from UCI on first run, or accepts an existing ZIP with `--data`.

```bash
python -m venv .venv
# Activate environment (Windows PowerShell: .venv\Scripts\Activate.ps1)
pip install -r requirements.txt
python src/analyze.py
```

The run must end with `PASS: chronological splits, disjoint URLs, feature leakage exclusions and SQL reconciliation verified.` Output metrics may vary slightly across library releases; inspect the dataset SHA-256 and installed library versions if they differ. All inputs are historical, the results are not current readership predictions, shares are a proxy rather than revenue, article exposure time can differ and neither strategy has been tested in a live controlled experiment. No publisher credentials, private employer data or personal reader information are included.

## Data license and citation

Fernandes, K., Vinagre, P., Cortez, P., & Sernadela, P. (2015). *Online News Popularity* [Dataset]. UCI Machine Learning Repository. [DOI 10.24432/C5NS3V](https://doi.org/10.24432/C5NS3V). Licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Data-derived summaries in this project are adapted from that dataset. Original article text is not distributed.
