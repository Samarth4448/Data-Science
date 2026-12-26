# Semiconductor manufacturing yield risk — reproducible case study

**Question:** Can sensor data help a production quality team prioritize manual review without treating model predictions as release decisions?

This is an independent portfolio demonstration using the public SECOM dataset, not any employer's actual data. No production model, cost savings, trading returns or employer achievements are claimed. Use the code to reproduce the experiment and discuss the methodology and limitations.

## Data
McCann & Johnston (2008), SECOM, UCI Machine Learning Repository, DOI [10.24432/C54305](https://doi.org/10.24432/C54305), CC BY 4.0. Download the archive directly from [UCI](https://archive.ics.uci.edu/dataset/179/secom), extract secom.data and secom_labels.data alongside analyze.py. Metadata lists 591 attributes; the downloaded feature matrix actually contains 590 sensor columns, plus a separate target/timestamp file. The run validates row and label counts rather than assuming metadata is correct.

## Method
- Sort by actual observation timestamp; 60/20/20 chronological train, validation, holdout.
- Fit missingness filter on initial training period only, then fit median imputation, constant-column removal, scaling, univariate feature selection and weighted logistic regression inside training pipeline.
- Choose feature count and regularization using validation average precision, not the holdout. Refit on training + validation and evaluate holdout once.
- Compare average precision to holdout prevalence; score the top approximately 10% for inspection. Random-selection expectation assumes flags independent of outcomes.
- No causal interpretation or production recommendation. Some sensors are anonymized; only 17 test failures; performance and baseline vary over time. A production evaluation needs repeated time splits, operational cost/false-positive constraints and domain review.

## Reproduce
Python 3, pandas, numpy, scikit-learn. From this folder run: python analyze.py
The numeric output is in metrics.json. The capacity script generates the visual briefing.

## Held-out results
| Metric | Value |
|---|---:|
| Test cases / failures | 314 / 17 |
| Baseline average precision (failure prevalence) | 5.4% |
| Model average precision | 23.4% |
| ROC AUC | 0.681 |
| Review candidates (about 10% of holdout) | 32 |
| Actual failures captured | 5 |
| Failure recall / precision among review flags | 29.4% / 15.6% |
| Expected failures captured by random review | 1.7 |
| Failures missed | 12 |

The result supports further exploration as a *review-prioritization* tool, not a production release decision. Feature identifiers are anonymous, and a single small chronological holdout is not sufficient for operational claims.

## V0.2: Review capacity and uncertainty audit

Run `python review_capacity.py` after extracting the original UCI data. The script reproduces the fixed train/validation-selected model and exports `review_capacity.csv` and `Review_Capacity_Sensitivity.png`. Five invariant checks verify consistency, monotonicity of captured cases, and agreement with the original 10% scenario.

At a pre-specified approximate 10% review budget (32 of 314 observations), 5 of 17 failures are captured, compared with an expectation of 1.73 under uniform random review. A 20% budget captures 9 and a 30% budget also captures 9; the extra review volume does not improve this particular retrospective holdout. The other capacity points are exploratory, not tuned production thresholds. A hypergeometric tail probability is computed against a fixed uniform-random review of the same holdout; this is not an inference across future process conditions. Exact binomial recall intervals are descriptive under independent trials and may be optimistic for time-correlated failures. The 10% scenario's 95% interval is approximately 10.3%–56.0%, reflecting only 17 failures.

### Interview discussion
1. Why prefer average precision to accuracy for a rare-failure problem? Because ranking useful positive cases matters more than predicting the overwhelmingly common class.
2. Why use consecutive timestamps rather than a random split? To test forward generalization and reduce leakage across process periods; model tuning must not use holdout.
3. Why not recommend a 20% review policy from this curve? The additional points are post-hoc on one small holdout; selection requires future validation, cost of missed failures, inspection capacity, and human quality review.
