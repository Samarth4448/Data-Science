"""Curve-factor diagnostics and exact cash-flow repricing of hypothetical par bonds."""
from dataclasses import dataclass
import numpy as np
import pandas as pd
from sklearn.decomposition import PCA

def curve_factors(panel:pd.DataFrame, window:int=252) -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    changes=panel.diff().dropna().tail(window)*100
    pca=PCA(n_components=3,svd_solver="full")
    z=pca.fit_transform(changes)
    loadings=pca.components_.copy()
    # Orient components deterministically; names are hypotheses, not imposed factors.
    for i,row in enumerate(loadings):
        sign=1 if row[np.argmax(np.abs(row))]>=0 else -1
        loadings[i]*=sign; z[:,i]*=sign
    names=["PC1","PC2","PC3"]
    return (pd.DataFrame(loadings.T,index=panel.columns,columns=names),
        pd.DataFrame({"factor":names,"variance_ratio":pca.explained_variance_ratio_,
                      "daily_score_sd_bp":np.sqrt(pca.explained_variance_)}),
        pd.DataFrame(z,index=changes.index,columns=names))

@dataclass(frozen=True)
class Bond:
    tenor: str
    maturity_years: int
    face: float
    coupon_pct: float

def price(bond:Bond,yield_pct:float) -> float:
    """Semiannual coupon, settlement exactly on coupon date, annual yield in percent."""
    rate=yield_pct/200
    if rate<=-1:
        raise ValueError("Invalid discount rate")
    n=2*bond.maturity_years
    t=np.arange(1,n+1)
    return float((bond.face*bond.coupon_pct/200/(1+rate)**t).sum()
                 +bond.face/(1+rate)**n)

def portfolio(panel:pd.DataFrame) -> list[Bond]:
    latest=panel.iloc[-1]
    return [Bond(f"{y} Yr",y,250_000,float(latest[f"{y} Yr"])) for y in (2,5,10,30)]

def reprice(bonds:list[Bond], base:pd.Series, shocks_bp:pd.Series) -> float:
    return sum(price(b,float(base[b.tenor]+shocks_bp[b.tenor]/100))
        -price(b,float(base[b.tenor])) for b in bonds)

def risk_report(panel:pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    base=panel.iloc[-1]; bonds=portfolio(panel)
    diagnostics=[]
    for b in bonds:
        y=float(base[b.tenor]); p=price(b,y); up=price(b,y+.01); down=price(b,y-.01)
        diagnostics.append({"tenor":b.tenor,"face_usd":b.face,"coupon_pct":b.coupon_pct,
                            "price_usd":p,"dv01_usd":(down-up)/2,
                            "modified_duration_years":(down-up)/(2*p*.0001),
                            "convexity":(up+down-2*p)/(p*.0001**2)})
    tenor_years=np.array([(.5 if t=="6 Mo" else int(t.split()[0])) for t in panel.columns])
    slope=np.interp(tenor_years,[.5,30],[-50,50])
    scen={"parallel_up_100bp":np.full(len(base),100.),"parallel_down_100bp":np.full(len(base),-100.),
          "bear_steepener":50+slope,"bull_flattener":-50-slope,
          "belly_up_75bp":75*np.exp(-((tenor_years-5)/4)**2)}
    loadings,variance,_=curve_factors(panel)
    for pc in loadings.columns:
        sd=float(variance.loc[variance.factor==pc,"daily_score_sd_bp"].iloc[0])
        scen[f"{pc}_plus_3sd"]=3*sd*loadings[pc].to_numpy()
        scen[f"{pc}_minus_3sd"]=-3*sd*loadings[pc].to_numpy()
    scenarios=[]
    for name,shock in scen.items():
        s=pd.Series(shock,index=base.index)
        pl=reprice(bonds,base,s)
        scenarios.append({"scenario":name,"pnl_usd":pl,
            **{f"{t.lower().replace(' ','_')}_shock_bp":float(s[t]) for t in base.index}})
    changes=panel.diff().dropna().tail(252)*100
    hist=pd.DataFrame({"date":changes.index,
        "pnl_usd":[reprice(bonds,base,row) for _,row in changes.iterrows()]})
    loss=-hist.pnl_usd
    measures=[]
    for confidence in (.95,.99):
        var=float(loss.quantile(confidence,interpolation="higher"))
        es=float(loss[loss>=var].mean())
        measures.append({"confidence":confidence,"observations":len(loss),
                         "historical_var_usd":var,"historical_es_usd":es,
                         "portfolio_market_value_usd":sum(d["price_usd"] for d in diagnostics)})
    return pd.DataFrame(diagnostics),pd.DataFrame(scenarios),hist,pd.DataFrame(measures)
