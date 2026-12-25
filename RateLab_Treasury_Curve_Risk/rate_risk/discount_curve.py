"""Illustrative par-to-discount bootstrap and key-rate risk on the CMT nodes."""
from __future__ import annotations
import numpy as np
import pandas as pd
from .data import TENOR_YEARS
from .risk import Bond, portfolio


def bootstrap(par_pct: pd.Series) -> pd.Series:
    """Interpolate annual par coupons on a 0.5y grid, then recursively solve D(t).

    This constructs a pedagogical internally consistent discount curve, not the
    official Treasury spot curve. Rates are percentages, nominal semiannual.
    """
    times=np.arange(.5,30.01,.5)
    nodes=np.array([TENOR_YEARS[t] for t in par_pct.index],dtype=float)
    if np.any(np.diff(nodes)<=0) or nodes[0] != .5 or nodes[-1] != 30:
        raise ValueError('Expected ordered CMT nodes from 6 months to 30 years')
    coupon=np.interp(times,nodes,par_pct.to_numpy(dtype=float))/200
    factors=[]
    for c in coupon:
        d=(1-c*sum(factors))/(1+c)
        if not np.isfinite(d) or d<=0:
            raise ValueError('Nonpositive or invalid discount factor')
        factors.append(d)
    return pd.Series(factors,index=times,name='discount_factor')


def pv(bond: Bond, factors: pd.Series) -> float:
    cf=factors.loc[:bond.maturity_years]
    if len(cf)!=2*bond.maturity_years: raise ValueError('Incomplete cash-flow grid')
    return float(bond.face*(bond.coupon_pct/200*cf.sum()+cf.iloc[-1]))


def book_value(bonds: list[Bond], par_pct: pd.Series) -> float:
    d=bootstrap(par_pct)
    return sum(pv(b,d) for b in bonds)


def key_rate_dv01(bonds: list[Bond], base:pd.Series,bump_bp:float=1.) -> pd.DataFrame:
    if bump_bp<=0: raise ValueError('Bump must be positive')
    rows=[]
    for key in base.index:
        shift=pd.Series(0.,index=base.index);shift[key]=bump_bp/100
        values={b.tenor:(book_value([b],base-shift)-book_value([b],base+shift))/(2*bump_bp) for b in bonds}
        rows.append({'tenor':key,**{f'bond_{k.lower().replace(" ","_")}_dv01_usd':v for k,v in values.items()},'book_dv01_usd':sum(values.values())})
    return pd.DataFrame(rows)


def discount_report(panel:pd.DataFrame, scenarios:pd.DataFrame):
    base=panel.iloc[-1]; bonds=portfolio(panel); factors=bootstrap(base)
    times=factors.index.to_numpy(); discount=pd.DataFrame({'maturity_years':times,'discount_factor':factors.to_numpy(),
          'zero_rate_pct':200*(factors.to_numpy()**(-1/(2*times))-1)})
    krd=key_rate_dv01(bonds,base); value=book_value(bonds,base)
    parallel=(book_value(bonds,base-.01)-book_value(bonds,base+.01))/2
    rows=[]
    for _,row in scenarios.iterrows():
        shocks=pd.Series({t:float(row[f"{t.lower().replace(' ','_')}_shock_bp"]) for t in base.index})
        exact=book_value(bonds,base+shocks/100)-value
        linear=-float(krd.book_dv01_usd.to_numpy()@shocks.to_numpy())
        rows.append({'scenario':row.scenario,'discount_curve_exact_pnl_usd':exact,'key_rate_linear_pnl_usd':linear,
                    'nonlinear_residual_usd':exact-linear,'original_yield_proxy_pnl_usd':row.pnl_usd})
    checks={'base_value_usd':value,'parallel_dv01_usd':parallel,'sum_key_rate_dv01_usd':float(krd.book_dv01_usd.sum()),
            'central_difference_residual_usd':float(parallel-krd.book_dv01_usd.sum())}
    # Same maturities but deliberately off-par coupons: cash-flow risk spreads
    # across the curve rather than concentrating at the four par nodes.
    off_par=[Bond(b.tenor,b.maturity_years,b.face,3.0) for b in bonds]
    off_krd=key_rate_dv01(off_par,base)
    checks['off_par_value_usd']=book_value(off_par,base)
    checks['off_par_parallel_dv01_usd']=(book_value(off_par,base-.01)-book_value(off_par,base+.01))/2
    checks['off_par_sum_key_rate_dv01_usd']=float(off_krd.book_dv01_usd.sum())
    return discount,krd,pd.DataFrame(rows),checks,off_krd
