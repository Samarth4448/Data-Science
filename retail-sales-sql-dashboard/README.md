# Retail sales analysis | SQL + Python + Excel

![Retail performance dashboard](outputs/dashboard.png)

## Business question

A retail manager wants a consistent monthly revenue report and a clearer view of product and regional performance. Which categories and regions contribute most, how frequently are transactions returned, and how many newly acquired customers purchase again the following month?

This reproducible learning project uses **10,000 synthetic transactions**, 750 synthetic customers and nine products in four Indian regions. No employer or real customer data is used. This is a portfolio case study, not a professional client engagement.

## Approach

1. Generate repeatable, simulated order, customer and product tables.
2. Join three tables in SQLite and calculate net revenue after discounts and complete returns.
3. Aggregate KPIs by month and region; rank products overall and within their categories with a window function.
4. Calculate month-one repeat purchase using CTEs and customer acquisition cohorts.
5. Export an Excel workbook, analytical CSV files and a three-panel visualization.
6. Reconcile SQL revenue against an independent Pandas calculation and verify foreign keys and retention bounds.

## Results (simulated data)

| KPI | Result |
| --- | ---: |
| Net merchandise revenue | INR 15,081,320 |
| Recorded orders (including returns) | 10,000 |
| Customers with a completed order | 750 |
| Order return rate | 6.50% |
| Average completed order value | INR 1,612.98 |

- **West** leads regional net revenue at INR 4,050,452.50, while East is close behind and has a higher average order value (INR 1,682.43). Investigate volume versus basket value rather than assume one region outperforms in every way.
- **Headphones** rank first for net revenue (INR 4,177,145). A merchant could check stock and margin before deciding whether to increase promotion.
- March and October are the strongest months by net revenue in this simulated year. A single random year does not establish seasonality.
- January's acquisition cohort contains 477 customers, of whom 293 buy again in February (61.43%). Smaller cohorts are unstable; December is excluded because January 2026 is not observed.

## Metric definitions

- Net merchandise revenue: quantity × unit price × (1 − discount percent) × (1 − returned flag). It excludes tax, shipping, cost and partial refunds; therefore revenue is not profit.
- Return rate: completely returned order records divided by all order records.
- Average order value: average net value among nonreturned orders.
- Month-one retention: proportion of a month's first-time completed purchasers who place a completed order in the next calendar month. “First-time” means first within the available 2025 dataset.

## Reproduce

Python 3.11+ recommended. SQLite ships with Python.

```bash
python -m venv .venv
# Activate environment (Windows PowerShell: .venv\Scripts\Activate.ps1)
pip install -r requirements.txt
python src/analyze.py
```

Expected terminal message: `PASS: relational integrity, reconciliation, retention bounds`. The script overwrites the data and output artifacts deterministically. Open [retail_dashboard.xlsx](outputs/retail_dashboard.xlsx) for editable Excel overview, chart and five analytical sheets. SQL definitions are in [analysis.sql](src/analysis.sql).

## Limitations and next steps

The data generator is not calibrated to actual retail history. The simple returns logic assumes complete returns, and the cohort window cannot observe customer behavior before 2025. A production version would separate orders from line items, include costs and partial refunds, verify metrics with finance and add an interactive Power BI report using these exported tables. No Power BI .pbix is included.
