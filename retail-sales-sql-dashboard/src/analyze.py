"""Build deterministic synthetic retail data, run SQL analysis, export dashboard."""
from pathlib import Path
import sqlite3
import random
from datetime import date, timedelta
import pandas as pd
import matplotlib.pyplot as plt
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = ROOT / "outputs"
DATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
rng = random.Random(2026)

categories = {"Home": [("Desk lamp", 850), ("Storage box", 500), ("Mug", 250)],
              "Electronics": [("Headphones", 2300), ("Power bank", 1500), ("USB hub", 900)],
              "Fashion": [("T-shirt", 650), ("Backpack", 1200), ("Cap", 350)]}
regions = ["North", "South", "West", "East"]
customers = pd.DataFrame([(f"C{i:04d}", rng.choice(regions)) for i in range(1, 751)],
                         columns=["customer_id", "region"])
products = pd.DataFrame([(f"P{i:02d}", category, item, price)
                        for i, (category, item, price) in enumerate(
                        [(c, n, p) for c, items in categories.items() for n, p in items], 1)],
                        columns=["product_id", "category", "product", "unit_price"])
rows = []
for i in range(1, 10001):
    day = date(2025, 1, 1) + timedelta(days=rng.randrange(365))
    cust = rng.choice(customers.customer_id.tolist())
    prod = rng.choice(products.product_id.tolist())
    qty = rng.choices([1, 2, 3, 4], [7, 4, 2, 1])[0]
    discount = rng.choices([0, 5, 10, 15], [7, 4, 2, 1])[0]
    returned = int(rng.random() < .065)
    rows.append((f"O{i:05d}", day.isoformat(), cust, prod, qty, discount, returned))
orders = pd.DataFrame(rows, columns=["order_id", "order_date", "customer_id", "product_id",
                                     "quantity", "discount_pct", "returned"])
for name, df in {"customers": customers, "products": products, "orders": orders}.items():
    df.to_csv(DATA / f"{name}.csv", index=False)

con = sqlite3.connect(":memory:")
for name, df in {"customers": customers, "products": products, "orders": orders}.items():
    df.to_sql(name, con, index=False)
con.executescript((ROOT / "src" / "analysis.sql").read_text())
results = {name: pd.read_sql_query(f"SELECT * FROM {name}", con) for name in
           ["kpis", "monthly_trend", "regional_performance", "product_rank", "cohort_retention"]}
for name, df in results.items():
    df.to_csv(OUT / f"{name}.csv", index=False)

# Independent reconciliation checks: key integrity, permitted values and KPI totals.
assert orders.order_id.is_unique
assert orders.customer_id.isin(customers.customer_id).all() and orders.product_id.isin(products.product_id).all()
assert orders.quantity.gt(0).all() and orders.discount_pct.between(0, 100).all()
joined = orders.merge(products, on="product_id")
expected = (joined.quantity * joined.unit_price * (1 - joined.discount_pct / 100) * (1 - joined.returned)).sum()
assert abs(expected - results["kpis"].at[0, "net_revenue"]) < .01
assert abs(results["monthly_trend"].net_revenue.sum() - expected) < .01
assert abs(results["regional_performance"].net_revenue.sum() - expected) < .01
assert abs(results["product_rank"].net_revenue.sum() - expected) < .01
assert results["cohort_retention"].retention_pct.between(0, 100).all()

# Excel workbook: clean table sheets and summary chart (editable).
with pd.ExcelWriter(OUT / "retail_dashboard.xlsx", engine="openpyxl") as writer:
    results["kpis"].to_excel(writer, sheet_name="Overview", index=False)
    for name, df in results.items():
        if name != "kpis":
            df.to_excel(writer, sheet_name=name[:31], index=False)
    wb = writer.book
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(color="FFFFFF", bold=True)
            cell.fill = PatternFill("solid", fgColor="163A55")
        for col in ws.columns:
            max_len = max(len(str(c.value or "")) for c in col)
            ws.column_dimensions[col[0].column_letter].width = min(max(14, max_len + 3), 32)
    ws = wb["monthly_trend"]
    chart = BarChart()
    chart.title, chart.y_axis.title, chart.x_axis.title = "Monthly net revenue", "INR", "Month"
    chart.add_data(Reference(ws, min_col=2, min_row=1, max_row=ws.max_row), titles_from_data=True)
    chart.set_categories(Reference(ws, min_col=1, min_row=2, max_row=ws.max_row))
    chart.height, chart.width = 10, 24
    wb["Overview"].add_chart(chart, "A5")

m, r, p = results["monthly_trend"], results["regional_performance"], results["product_rank"]
k = results["kpis"].iloc[0]
plt.style.use("seaborn-v0_8-whitegrid")
fig, axes = plt.subplots(1, 3, figsize=(15, 5.4))
fig.suptitle("Retail performance | 2025 simulated transactions", fontsize=20, fontweight="bold", color="#163a55")
fig.text(.5, .87, f"Net revenue: INR {k.net_revenue:,.0f}   |   Orders: {k.total_orders:,}   |   Return rate: {k.return_rate_pct:.1f}%", ha="center", fontsize=12)
axes[0].plot(m.month.str[-2:], m.net_revenue/1e5, color="#0d9488", marker="o")
axes[0].set(title="Net revenue by month", xlabel="Month", ylabel="INR lakh")
axes[1].bar(r.region, r.net_revenue/1e5, color="#3a6ea5")
axes[1].set(title="Net revenue by region", ylabel="INR lakh")
top = p.head(5).sort_values("net_revenue")
axes[2].barh(top["product"], top.net_revenue/1e5, color="#0d9488")
axes[2].set(title="Top 5 products", xlabel="INR lakh")
fig.text(.5, .02, "Synthetic data only • reproducible SQL calculations", ha="center", color="#4b5563")
fig.tight_layout(rect=[0, .06, 1, .81])
fig.savefig(OUT / "dashboard.png", dpi=150, bbox_inches="tight")
print("PASS: relational integrity, reconciliation, retention bounds")
print(results["kpis"].to_string(index=False))
print("Top region:", r.iloc[0].region, "Top product:", p.iloc[0]["product"])
