"""Fixed-hyperparameter, purged monthly walk-forward evaluation."""
import numpy as np
import pandas as pd
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from .features import features, PREDICTORS

def fit_predict(train: pd.DataFrame, test: pd.DataFrame) -> dict[str,np.ndarray]:
    algorithms = {
        "no_change": None,
        "trailing_mean": None,
        "ridge": make_pipeline(StandardScaler(),Ridge(alpha=10.0)),
        "hist_gradient_boost": HistGradientBoostingRegressor(max_iter=100,max_leaf_nodes=12,
            learning_rate=.05,l2_regularization=10,min_samples_leaf=30,random_state=42)
    }
    predictions = {}
    for name, estimator in algorithms.items():
        if name=="no_change":
            predictions[name] = np.zeros(len(test))
        elif name=="trailing_mean":
            predictions[name] = np.full(len(test),train.target_bp.tail(252).mean())
        else:
            estimator.fit(train[PREDICTORS],train.target_bp)
            predictions[name]=estimator.predict(test[PREDICTORS])
    return predictions

def walk_forward(panel: pd.DataFrame, test_start: str="2017-01-01", horizon: int=21,
                 min_train:int=756) -> tuple[pd.DataFrame,pd.DataFrame]:
    x=features(panel,horizon).dropna(subset=[*PREDICTORS,"target_bp","target_end"])
    candidates=x.loc[test_start:]
    rows=[]; folds=[]
    for month,test in candidates.groupby(candidates.index.to_period("M"),sort=True):
        # Train as-of first test observation; labels ending on that date are deliberately excluded.
        cutoff=test.index.min()
        train=x.loc[(x.index<cutoff)&(x.target_end<cutoff)]
        if len(train)<min_train:
            continue
        assert train.target_end.max()<test.index.min(), "Unpurged label"
        all_preds=fit_predict(train,test)
        for name,pred in all_preds.items():
            rows.extend({"date":date,"target_end":end,"fold":str(month),
                "model":name,"actual_bp":float(actual),"prediction_bp":float(p),
                "high_vol":int(vol)} for date,end,actual,p,vol in zip(
                    test.index,test.target_end,test.target_bp,pred,test.high_vol))
        folds.append({"fold":str(month),"train_rows":len(train),
            "max_training_label_date":train.target_end.max(),"first_test_date":test.index.min(),
            "last_test_date":test.index.max(),"test_rows":len(test)})
    if not rows:
        raise ValueError("No test predictions; adjust start date or supply more observations")
    return pd.DataFrame(rows),pd.DataFrame(folds)

def _score(g: pd.DataFrame) -> dict:
    e=g.prediction_bp-g.actual_bp
    direction=(np.sign(g.prediction_bp)==np.sign(g.actual_bp))
    return {"n":len(g),"mae_bp":float(e.abs().mean()),
            "rmse_bp":float(np.sqrt(np.mean(e**2))),
            "bias_bp":float(e.mean()),"direction_accuracy":float(direction.mean())}

def paired_block_interval(pred: pd.DataFrame, model: str, block:int=21, n_draws:int=1500) -> tuple[float,float]:
    """Circular moving-block bootstrap of paired daily absolute-loss differences.
    Positive difference means model MAE is worse than no-change baseline.
    Overlapping horizons induce serial dependence; intervals remain approximate.
    """
    actual = pred.pivot(index="date",columns="model",values="actual_bp")["no_change"]
    fitted = pred.pivot(index="date",columns="model",values="prediction_bp")
    d = (fitted[model]-actual).abs()-(fitted["no_change"]-actual).abs()
    values=d.to_numpy(); n=len(values); rng=np.random.default_rng(2025)
    offsets=np.arange(block); draws=[]
    for _ in range(n_draws):
        start=rng.integers(0,n,size=int(np.ceil(n/block)))
        idx=((start[:,None]+offsets[None,:])%n).ravel()[:n]
        draws.append(values[idx].mean())
    return tuple(float(v) for v in np.quantile(draws,[.025,.975]))

def evaluate(pred: pd.DataFrame) -> tuple[pd.DataFrame,pd.DataFrame,pd.DataFrame]:
    scores=pd.DataFrame([{"model":m,**_score(g)} for m,g in pred.groupby("model")])
    base=float(scores.loc[scores.model=="no_change","mae_bp"].iloc[0])
    scores["mae_vs_baseline_bp"]=scores.mae_bp-base
    intervals={m:(0.,0.) if m=="no_change" else paired_block_interval(pred,m) for m in scores.model}
    scores["loss_delta_ci_low"]=[intervals[m][0] for m in scores.model]
    scores["loss_delta_ci_high"]=[intervals[m][1] for m in scores.model]
    # No-change predicts zero movement; directional accuracy is not a meaningful benchmark.
    scores.loc[scores.model=="no_change","direction_accuracy"]=np.nan
    yr=pred.assign(year=pd.to_datetime(pred.date).dt.year)
    yearly=pd.DataFrame([{"year":y,"model":m,**_score(g)} for (y,m),g in yr.groupby(["year","model"])])
    regime=pd.DataFrame([{"high_vol":int(v),"model":m,**_score(g)} for (v,m),g in pred.groupby(["high_vol","model"])])
    yearly.loc[yearly.model=="no_change","direction_accuracy"]=np.nan
    regime.loc[regime.model=="no_change","direction_accuracy"]=np.nan
    return scores.sort_values("mae_bp"),yearly,regime
