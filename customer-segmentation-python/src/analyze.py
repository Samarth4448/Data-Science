"""Demonstration of customer segmentation using simulated RFM features."""
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.metrics import silhouette_score
import matplotlib.pyplot as plt
from sklearn.decomposition import PCA

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT = ROOT / "data", ROOT / "outputs"
DATA.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
rng = np.random.default_rng(2026)
# Synthetic segments create a useful practice dataset. Labels are never passed to the model.
rows = []
for n, recency, frequency, spend in [(350, 15, 12, 16000), (300, 45, 6, 6500), (250, 110, 2, 1800)]:
    for _ in range(n):
        rows.append([max(1, round(rng.normal(recency, recency*.28))),
                     max(1, round(rng.normal(frequency, frequency*.25))),
                     max(150, round(rng.normal(spend, spend*.25), 2))])
rng.shuffle(rows)
df = pd.DataFrame(rows, columns=["recency_days", "orders_12m", "spend_12m_inr"])
df.insert(0, "customer_id", [f"C{i:04d}" for i in range(1, len(df)+1)])
df.to_csv(DATA / "synthetic_customers.csv", index=False)

features = ["recency_days", "orders_12m", "spend_12m_inr"]
assert df.customer_id.is_unique and df[features].notna().all().all() and (df[features] > 0).all().all()
# Log transform reduces skew. Scale features to avoid spending dominating distance.
X = StandardScaler().fit_transform(np.log1p(df[features]))
metrics = []
models = {}
for k in range(2, 7):
    model = KMeans(n_clusters=k, random_state=2026, n_init=20).fit(X)
    models[k] = model
    metrics.append({"k": k, "silhouette": round(silhouette_score(X, model.labels_), 4), "inertia": round(model.inertia_, 2)})
scores = pd.DataFrame(metrics)
scores.to_csv(OUT / "model_comparison.csv", index=False)
best_k = int(scores.sort_values(["silhouette","k"], ascending=[False, True]).iloc[0].k)
df["cluster"] = models[best_k].labels_
summary = (df.groupby("cluster", as_index=False).agg(
    customers=("customer_id","count"), median_recency_days=("recency_days","median"),
    median_orders=("orders_12m","median"), median_spend_inr=("spend_12m_inr","median"),
    total_spend_inr=("spend_12m_inr","sum")).sort_values("median_spend_inr", ascending=False))
# Labels describe observed centroid ranking, not causal predictions.
summary["segment"] = [f"Spend rank {i}" for i in range(1,best_k+1)]
summary["share_of_customers_pct"] = (100*summary.customers / len(df)).round(2)
df = df.merge(summary[["cluster","segment"]], on="cluster", validate="many_to_one")
df.to_csv(OUT / "assigned_segments.csv", index=False)
summary.to_csv(OUT / "segment_profiles.csv", index=False)
assert summary.customers.sum() == len(df)
assert df.segment.notna().all() and df.cluster.nunique() == best_k
assert np.isclose(summary.total_spend_inr.sum(),df.spend_12m_inr.sum())
assert scores.silhouette.between(-1,1).all()
assert np.array_equal(models[best_k].labels_, KMeans(n_clusters=best_k, random_state=2026, n_init=20).fit(X).labels_)

coords = PCA(n_components=2).fit_transform(X)
plt.style.use("seaborn-v0_8-whitegrid")
fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
fig.suptitle("Customer segmentation | RFM practice dataset", fontsize=20, fontweight="bold", color="#163a55")
axes[0].plot(scores.k, scores.silhouette, marker="o", color="#0d9488")
axes[0].set(title="Silhouette score by k", xlabel="Clusters", ylabel="Score")
for cluster, group in df.groupby("cluster"):
    idx = (df.cluster == cluster).to_numpy()
    axes[1].scatter(coords[idx,0], coords[idx,1], s=12, alpha=.55, label=group.segment.iloc[0])
axes[1].set(title="Cluster distribution (PCA projection)", xlabel="PC1", ylabel="PC2")
axes[1].legend(fontsize=8)
axes[2].bar(summary.segment, summary.median_spend_inr, color="#3a6ea5")
axes[2].set(title="Median annual spend", ylabel="INR")
axes[2].tick_params(axis="x", rotation=25)
fig.text(.5,.02,"Synthetic features only • unsupervised grouping, not validated customer targeting lift",ha="center",color="#4b5563")
fig.tight_layout(rect=[0,.06,1,.90])
fig.savefig(OUT/"segmentation.png",dpi=150,bbox_inches="tight")
print(f"PASS: {len(df)} customers assigned; stable seeded model; k={best_k}")
print(scores.to_string(index=False))
print(summary.to_string(index=False))
