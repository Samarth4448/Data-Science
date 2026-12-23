# Customer segmentation | Python & K-means

![Customer segmentation overview](outputs/segmentation.png)

## Business question

How could a marketing analyst organize customers into interpretable groups based on recency, frequency and spend before designing a targeted engagement experiment?

This reproducible learning project analyzes **900 synthetic customer records** using RFM-style features. The data contains no names, personal information or employer data. This is a portfolio case study, not a claim of professional results.

## Data dictionary

| Field | Meaning |
| --- | --- |
| customer_id | Synthetic identifier |
| recency_days | Number of days since the most recent purchase (smaller is more recent) |
| orders_12m | Purchase frequency over a simulated 12-month period |
| spend_12m_inr | Simulated 12-month spend in INR |

## Method

1. Generate deterministic, positive customer features. Only recency, frequency and spend are provided to the model; artificial generation groups are not used as target labels.
2. Apply log1p to reduce skew and standard scaling to make the features comparable.
3. Fit K-means with k from 2 to 6; evaluate silhouette score and inertia. Select the highest silhouette score in this range.
4. Describe groups by customer count, median recency, median frequency, median spend and expenditure totals.
5. Visualize a two-component PCA projection of the scaled features for exploratory interpretation only.
6. Reconcile customer assignments, member counts and total spend, and repeat the selected seeded model to test reproducibility.

## Results

| k | Silhouette score |
| ---: | ---: |
| 2 | 0.5843 |
| 3 | **0.6125** |
| 4 | 0.4906 |
| 5 | 0.3917 |
| 6 | 0.3673 |

The highest silhouette score is 0.6125 for k=3. Profiles sorted by median annual spend:

| Segment | Customers | Median recency | Median orders | Median spend |
| --- | ---: | ---: | ---: | ---: |
| Spend rank 1 | 351 (39.00%) | 15 days | 12 | INR 16,275.76 |
| Spend rank 2 | 298 (33.11%) | 43 days | 6 | INR 6,574.91 |
| Spend rank 3 | 251 (27.89%) | 106 days | 2 | INR 1,785.12 |

Suggested **hypotheses**, not measured outcomes:

- Rank 1: test loyalty or early-access offers while maintaining margin.
- Rank 2: test personalized product recommendations and repeat-purchase incentives.
- Rank 3: evaluate low-cost win-back messaging and compare the response against a held-out control.

The highest-spending group is not necessarily highest profit. No campaign response, churn outcome or causal lift was available. The clustering output should not be used for individual decisions without validation.

## Reproduce

Python 3.11+ recommended.

```bash
python -m venv .venv
# Activate environment (Windows PowerShell: .venv\Scripts\Activate.ps1)
pip install -r requirements.txt
python src/analyze.py
```

Expected terminal message contains `PASS: 900 customers assigned; stable seeded model; k=3`.

Review [model_comparison.csv](outputs/model_comparison.csv), [segment_profiles.csv](outputs/segment_profiles.csv) and [assigned_segments.csv](outputs/assigned_segments.csv) for the analytical outputs.

## Limitations and extensions

Synthetic customer profiles were generated to have differences in RFM values, so separation is easier than it may be in real business data. K-means assumes distance-based, roughly spherical clusters and can be sensitive to outliers and initializations. Silhouette evaluates internal geometry, not commercial outcomes; it is not classification accuracy. A real implementation would validate group stability over time, tie the groups to actual transaction histories, measure margin and test incremental campaign impact.
