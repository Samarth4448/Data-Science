"""Standalone evidence dashboard: export once, inspect without a live service."""
from pathlib import Path
from html import escape
from io import BytesIO
import base64
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from .data import TENOR_YEARS

BG="#102032"; FG="#f2f7fa"; GRID="#283c51"; COLORS=["#47d9c4","#ffc46b","#8ab6ef","#dd91ed"]
plt.rcParams.update({"figure.facecolor":BG,"axes.facecolor":BG,"axes.edgecolor":GRID,
    "axes.labelcolor":FG,"xtick.color":FG,"ytick.color":FG,"text.color":FG,
    "font.family":"DejaVu Sans","axes.titlesize":13,"font.size":9})

def chart(title,plot)->str:
    fig,ax=plt.subplots(figsize=(9,3.5),constrained_layout=True)
    plot(ax); ax.set_title(title,loc="left",fontweight="bold",pad=12)
    ax.grid(alpha=.25,color="#aec5d6")
    buf=BytesIO();fig.savefig(buf,format="png",dpi=130,bbox_inches="tight",facecolor=BG);plt.close(fig)
    b64=base64.b64encode(buf.getvalue()).decode()
    return f'<img loading="lazy" alt="{escape(title)}" src="data:image/png;base64,{b64}">'

def rounded(frame):
    return frame.round(3).to_html(index=False,border=0,na_rep="—",escape=True,classes="data")

def render(out,panel,audit,horizon,pred,folds,scores,yearly,regime,loadings,factors,positions,stress,hist,var,discount=None,krd=None,discount_stress=None,discount_checks=None,off_krd=None):
    latest=panel.iloc[-1]
    baseline=float(scores.loc[scores.model=="no_change","mae_bp"].iloc[0])
    best=scores.iloc[0]
    learned=scores.loc[scores.model.isin(["ridge","hist_gradient_boost"])].iloc[0]
    delta=float(learned.mae_vs_baseline_bp)
    finding=(f"The strongest learned model ({learned.model}) has MAE {learned.mae_bp:.2f} bp "
             f"against {baseline:.2f} bp for no-change, a difference of {delta:+.2f} bp. "
             f"Paired block-bootstrap 95% range: [{learned.loss_delta_ci_low:.2f}, {learned.loss_delta_ci_high:.2f}] bp. "
             "Lower MAE is better. This is model comparison, not a trading return.")
    def curves(ax):
        for i,t in enumerate([pd.Timestamp("2020-03-31"),pd.Timestamp("2022-12-30"),panel.index[-1]]):
            row=panel.loc[:t].iloc[-1]; ax.plot([TENOR_YEARS[k] for k in row.index],row,
                '-o',ms=3,label=str(row.name.date()),color=COLORS[i])
        ax.set_xlabel("Maturity (years)");ax.set_ylabel("Par yield (%)");ax.legend(facecolor=BG,labelcolor=FG)
    def slope(ax):
        s=(panel["10 Yr"]-panel["2 Yr"])*100
        ax.plot(s.index,s,color=COLORS[0],lw=1)
        ax.fill_between(s.index,s,0,where=s<0,color="#e87979",alpha=.45)
        ax.axhline(0,color=FG,lw=.8);ax.set_ylabel("10Y–2Y (bp)")
    def pca(ax):
        for j,c in enumerate(loadings.columns):ax.plot(loadings.index,loadings[c],'-o',ms=3,color=COLORS[j],label=f"{c} · {factors.variance_ratio.iloc[j]:.1%}")
        ax.axhline(0,color=FG,lw=.7);ax.legend(facecolor=BG,labelcolor=FG);ax.set_ylabel("Factor loading")
    def scoreplot(ax):
        s=scores.sort_values("mae_bp"); ax.barh(s.model,s.mae_bp,color=[COLORS[0] if n=="no_change" else COLORS[2] for n in s.model]);ax.invert_yaxis()
        ax.set_xlabel("Mean absolute error (bp)");ax.axvline(baseline,color=COLORS[0],ls="--")
    def errors(ax):
        for i,(m,g) in enumerate(yearly.groupby("model")):
            ax.plot(g.year,g.mae_bp,marker="o",ms=3,color=COLORS[i],label=m)
        ax.set_ylabel("Annual MAE (bp)");ax.legend(facecolor=BG,labelcolor=FG,ncol=2)
    def stressplot(ax):
        p=stress.sort_values("pnl_usd");ax.barh(p.scenario,p.pnl_usd,color=["#ec8b8b" if x<0 else COLORS[0] for x in p.pnl_usd]);ax.invert_yaxis();ax.set_xlabel("Scenario P&L (USD)")
        ax.axvline(0,color=FG,lw=.6)
    def lossplot(ax):
        ax.hist(-hist.pnl_usd,bins=28,color=COLORS[2],alpha=.8)
        for i,row in var.iterrows():ax.axvline(row.historical_var_usd,color=COLORS[i+1],lw=2,label=f"{row.confidence:.0%} VaR")
        ax.set_xlabel("Historical one-day hypothetical loss (USD)");ax.legend(facecolor=BG,labelcolor=FG)
    imgs=[chart("Historical curve snapshots",curves),chart("Yield slope and inversion",slope),
        chart("Rolling-window PCA loadings",pca),chart("Purged walk-forward forecast comparison",scoreplot),
        chart("Performance by forecast-date year",errors),chart("Portfolio stress repricing",stressplot),
        chart("Historical scenario loss distribution",lossplot)]
    # Also export an image for a repository banner or recruiter-facing evidence.
    (out/"forecast-comparison.png").write_bytes(base64.b64decode(imgs[3].split("base64,")[1].split('"')[0]))
    run_summary={"raw_rows":audit.raw_rows,"panel_rows":audit.clean_rows,"panel_start":audit.panel_start,
                 "panel_end":audit.panel_end,"folds":len(folds),"predictions_per_model":int(pred.date.nunique()),
                 "best_model":str(best.model),"best_mae_bp":float(best.mae_bp),"baseline_mae_bp":baseline,
                 "best_learned_model":str(learned.model),"best_learned_mae_bp":float(learned.mae_bp),
                 "sum_pca_variance":float(factors.variance_ratio.sum()),"portfolio_dv01_usd":float(positions.dv01_usd.sum()),
                 "var95_usd":float(var.loc[var.confidence==.95,"historical_var_usd"].iloc[0]),
                 "stress_up100bp":float(stress.loc[stress.scenario=="parallel_up_100bp","pnl_usd"].iloc[0]),
                 "all_folds_purge_pass":bool((folds.max_training_label_date<folds.first_test_date).all())}
    (out/"summary.json").write_text(json.dumps(run_summary,indent=2)+"\n")
    style="""*{box-sizing:border-box}body{margin:0;background:#081421;color:#edf6fb;font:15px/1.55 system-ui,sans-serif}header{padding:55px max(4vw,calc((100vw - 1100px)/2));background:linear-gradient(120deg,#142c43,#165957)}h1{margin:0;font-size:clamp(30px,5vw,49px)}.sub{color:#b8d5dd;max-width:800px}main{max-width:1150px;margin:auto;padding:25px}section{margin:32px 0}h2{color:#5ae4cf}h3{color:#e9f4ff;margin-top:8px}.kpis,.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:15px}.card{padding:18px;background:#102032;border:1px solid #243d52;border-radius:12px;min-width:0}.metric{font-size:27px;font-weight:700;color:#47d9c4}.label{color:#b7c8d6}.callout{border-left:4px solid #ffc46b;padding:16px;background:#182b3b;border-radius:6px}.table-scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:13px}td,th{padding:8px;text-align:right;border-bottom:1px solid #31485e;white-space:nowrap}th{color:#8fe1d4}td:first-child,th:first-child{text-align:left}img{width:100%;height:auto;display:block;border-radius:7px}a{color:#65e3ce}code{color:#e8ba83}nav a{display:inline-block;margin:6px 14px 6px 0}small{color:#b8cad8}"""
    cards=[("Complete observations",f"{audit.clean_rows:,}"),("Out-of-sample dates",f"{pred.date.nunique():,}"),("Forecast folds",str(len(folds))),("Curve variance · 3 PCs",f"{factors.variance_ratio.sum():.1%}"),("Hypothetical DV01",f"${positions.dv01_usd.sum():,.0f}/bp"),("Latest archive date",audit.panel_end)]
    kpi="".join(f'<div class="card"><div class="label">{a}</div><div class="metric">{b}</div></div>' for a,b in cards)
    extension=""
    if discount_checks is not None:
        extension=f"""<section id="discount"><h2>05 · Bootstrapped discount curve and key-rate risk</h2>
        <p>Illustrative semiannual discount curve inferred from interpolated CMT par rates, not an observed market spot curve. The original risk proxy remains available for comparison.</p>
        <div class="callout">Parallel DV01: {discount_checks["parallel_dv01_usd"]:,.2f} USD/bp; summed key-rate DV01: {discount_checks["sum_key_rate_dv01_usd"]:,.2f} USD/bp. Independent bump residual: {discount_checks["central_difference_residual_usd"]:.6f} USD/bp.</div>
        <h3>Par-bond key-rate sensitivities</h3><div class="table-scroll">{rounded(krd)}</div>
        <h3>3% off-par coupon sensitivity case</h3><div class="table-scroll">{rounded(off_krd)}</div>
        <h3>Exact curve repricing vs linear approximation</h3><div class="table-scroll">{rounded(discount_stress)}</div>
        <p>Positive residuals under large shocks reflect nonlinear repricing, not realized gains. Model methodology and limitations: docs/discount_curve.md.</p></section>"""
    html=f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>RateLab · Yield curve risk and forecast research</title><style>{style}</style></head>
    <body><header><p>PORTFOLIO CASE STUDY · FIXED-INCOME ANALYTICS</p><h1>RateLab</h1><h3>U.S. Treasury curve, walk-forward forecasting &amp; portfolio stress</h3><p class="sub">Historical archive through {audit.panel_end}; research analytics, not a live trading signal. A complete reproducible Python / SQLite pipeline.</p></header><main>
    <nav aria-label="Sections"><a href="#curve">Curve</a><a href="#forecast">Model validation</a><a href="#risk">Risk</a><a href="#audit">Audit &amp; limits</a></nav><div class="kpis">{kpi}</div>
    <section id="curve"><h2>01 · Curve shape &amp; factor diagnostics</h2><div class="grid"><div class="card">{imgs[0]}</div><div class="card">{imgs[1]}</div></div><div class="card">{imgs[2]}<div class="table-scroll">{rounded(factors)}</div><p>Three principal components are estimated on the latest 252 daily yield change vectors, in basis points. Component signs are arbitrary and fixed deterministically; this is retrospective risk, not a predictive feature.</p></div></section>
    <section id="forecast"><h2>02 · Honest out-of-sample validation</h2><p class="callout">{escape(finding)}</p><div class="grid"><div class="card">{imgs[3]}</div><div class="card">{imgs[4]}</div></div><h3>Forecast horizon: {horizon} complete observations</h3><div class="table-scroll">{rounded(scores)}</div><p>Models refit monthly using an expanding window. Training labels must have ended strictly before the first test date. No random split or post-test tuning. The no-change baseline predicts zero basis-point movement; direction accuracy for this baseline is intentionally omitted.</p><h3>Volatility-regime breakdown</h3><div class="table-scroll">{rounded(regime)}</div></section>
    <section id="risk"><h2>03 · Hypothetical fixed-income book</h2><p>Four equally sized par bonds, not actual positions. Reprice semiannual cash flows using the maturity-specific CMT yield. Yield curve rates are not directly tradable prices or a discount curve; intra-curve exposure is a simplified approximation.</p><div class="table-scroll">{rounded(positions)}</div><div class="grid"><div class="card">{imgs[5]}</div><div class="card">{imgs[6]}</div></div><h3>Historical one-day VaR and expected shortfall</h3><div class="table-scroll">{rounded(var)}</div><p>One-day historical yield shocks from 252 observations applied to the archive-end hypothetical book. 99% expected shortfall is based on few extreme observations; it is particularly uncertain.</p></section>
    <section id="audit"><h2>04 · Data and validation audit</h2><div class="card"><ul><li>Official source: <a href="{audit.source}">U.S. Treasury CSV archive (1990–2024)</a>.</li><li>Archive rows: {audit.raw_rows:,}; analysis from {audit.panel_start} to {audit.panel_end}; excluded {audit.missing_core_rows} incomplete rows from the eligible date range, no interpolation.</li><li>SHA-256: <code>{audit.sha256}</code></li><li>Purged training labels: {len(folds)} folds, all strictly pre-test.</li><li>Observation dates do not represent true vintage data. Historical files can contain revisions; Treasury rates are typically published by 6 PM ET, so no same-day execution is assumed.</li><li>2021 Treasury interpolation methodology change and historical missing tenor coverage constrain comparability; model risks and uncertainty remain.</li><li>No trades, transaction costs, carry, rebalancing, market liquidity, realized investment gains or promises of returns are represented.</li></ul></div></section>{extension}<footer><small>Portfolio research · reproducible snapshot · data attribution and methodology in repository README.</small></footer></main></body></html>"""
    (out/"dashboard.html").write_text(html,encoding="utf-8")
