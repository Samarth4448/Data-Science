from __future__ import annotations
import argparse
from pathlib import Path
import json
from dataclasses import asdict
import pandas as pd
from .data import fetch,load_panel
from .features import features
from .forecast import walk_forward,evaluate
from .risk import curve_factors,risk_report
from .store import build_db
from .discount_curve import discount_report

def run(data_path:Path,out:Path,test_start:str="2017-01-01",horizon:int=21):
    from .report import render
    out.mkdir(parents=True,exist_ok=True)
    panel,audit=load_panel(data_path)
    pred,folds=walk_forward(panel,test_start,horizon)
    scores,yearly,regime=evaluate(pred)
    loadings,factors,factor_scores=curve_factors(panel)
    positions,stress,hist,var=risk_report(panel)
    discount,krd,discount_stress,discount_checks,off_krd=discount_report(panel,stress)
    tables={"yield_curve":panel.reset_index().melt(id_vars="date",var_name="tenor",value_name="yield_pct"),
        "features":features(panel,horizon).reset_index(),
        "predictions":pred,"folds":folds,"metrics":scores,"metrics_yearly":yearly,"metrics_regime":regime,
        "pca_loadings":loadings.rename_axis("tenor").reset_index(),"pca_variance":factors,
        "pca_scores":factor_scores.reset_index(),"positions":positions,"stress_scenarios":stress,
        "historical_pnl":hist,"risk_metrics":var,"discount_curve":discount,
        "key_rate_dv01":krd,"discount_stress":discount_stress,"off_par_key_rate_dv01":off_krd}
    # Dates have a consistent ISO representation for SQLite temporal comparisons.
    for name,frame in tables.items():
        x=frame.copy()
        for col in x.select_dtypes(include=["datetime64[ns]"]).columns:
            x[col]=x[col].dt.strftime("%Y-%m-%d")
        tables[name]=x
        if name in {"metrics","metrics_yearly","metrics_regime","folds","positions","stress_scenarios","risk_metrics","pca_variance","pca_loadings","predictions","discount_curve","key_rate_dv01","discount_stress","off_par_key_rate_dv01"}:
            x.to_csv(out/f"{name}.csv",index=False)
    (out/"audit.json").write_text(json.dumps({**asdict(audit),"horizon_observations":horizon,
        "test_start":test_start,"forecast_folds":len(folds),"test_observations":int(pred.date.nunique()),
        "research_snapshot":True},indent=2)+"\n")
    (out/"discount_checks.json").write_text(json.dumps(discount_checks,indent=2)+"\n")
    build_db(out/"rate_risk.sqlite",tables)
    render(out,panel,audit,horizon,pred,folds,scores,yearly,regime,loadings,factors,positions,stress,hist,var,discount,krd,discount_stress,discount_checks,off_krd)
    print(scores.to_string(index=False))
    print(f"Complete: {len(panel)} rate observations; {len(folds)} folds; {pred.date.nunique()} out-of-sample forecasts/model. Report: {out/'dashboard.html'}")

def main():
    parser=argparse.ArgumentParser(description="RateLab: Treasury yield-curve research and hypothetical portfolio risk")
    sub=parser.add_subparsers(dest="cmd",required=True)
    f=sub.add_parser("fetch");f.add_argument("--data",type=Path,default=Path("data/treasury.csv"));f.add_argument("--overwrite",action="store_true")
    p=sub.add_parser("run");p.add_argument("--data",type=Path,default=Path("data/treasury.csv"));p.add_argument("--out",type=Path,default=Path("reports"));p.add_argument("--test-start",default="2017-01-01");p.add_argument("--horizon",type=int,default=21)
    args=parser.parse_args()
    if args.cmd=="fetch":fetch(args.data,args.overwrite)
    else:run(args.data,args.out,args.test_start,args.horizon)
if __name__=="__main__":main()
