from pathlib import Path
import json, math
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler
from sklearn.feature_selection import VarianceThreshold, SelectKBest, f_classif
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.dummy import DummyClassifier
from sklearn.metrics import average_precision_score, roc_auc_score, balanced_accuracy_score
P=Path(__file__).parent
x=pd.read_csv(P/'secom.data', sep=r'\s+', header=None)
labels=pd.read_csv(P/'secom_labels.data', sep=r'\s+',header=None,names=['label','time'])
labels['time']=pd.to_datetime(labels.time,format='%d/%m/%Y %H:%M:%S')
assert x.shape==(1567,590) and len(labels)==len(x) and set(labels.label)=={-1,1}
idx=np.argsort(labels.time.to_numpy(),kind='stable')
x=x.iloc[idx].reset_index(drop=True); labels=labels.iloc[idx].reset_index(drop=True); y=(labels.label==1).astype(int)
a,b=int(len(x)*.60),int(len(x)*.80)
# Drop high-missing columns using training only, to avoid future information.
keep=x.iloc[:a].isna().mean()<.45
x=x.loc[:,keep]
def make(k,C):
    return Pipeline([('impute',SimpleImputer(strategy='median')),('variance',VarianceThreshold()),('scale',StandardScaler()),('select',SelectKBest(f_classif,k=k)),('model',LogisticRegression(C=C,class_weight='balanced',max_iter=2000,random_state=42))])
candidates=[]
for k in [10,25,50]:
    for c in [.01,.1,1]:
        clf=make(k,c).fit(x.iloc[:a],y.iloc[:a])
        p=clf.predict_proba(x.iloc[a:b])[:,1]
        candidates.append((average_precision_score(y.iloc[a:b],p),k,c))
vap,k,c=max(candidates)
model=make(k,c).fit(x.iloc[:b],y.iloc[:b])
pt=model.predict_proba(x.iloc[b:])[:,1]
yt=y.iloc[b:].to_numpy(); n=math.ceil(.10*len(yt)); flagged=np.argsort(-pt,kind='stable')[:n]; caught=int(yt[flagged].sum())
raw=pd.read_csv(P/'secom.data',sep=r'\s+',header=None)
out={
 'records':len(raw),'sensor_columns':raw.shape[1],'data_missing_cells':int(raw.isna().sum().sum()),
 'missing_pct':round(raw.isna().to_numpy().mean()*100,3),'fail_count':int(y.sum()),'fail_pct':round(y.mean()*100,3),
 'train':{'rows':a,'fails':int(y.iloc[:a].sum()),'end':str(labels.time.iloc[a-1])},
 'validation':{'rows':b-a,'fails':int(y.iloc[a:b].sum()),'end':str(labels.time.iloc[b-1]),'best_average_precision':float(vap)},
 'test':{'rows':len(x)-b,'fails':int(yt.sum()),'start':str(labels.time.iloc[b]),'end':str(labels.time.iloc[-1]),'average_precision':float(average_precision_score(yt,pt)),'baseline_average_precision':float(yt.mean()),'roc_auc':float(roc_auc_score(yt,pt)),'flagged':n,'caught':caught,'precision':caught/n,'recall':caught/yt.sum(),'random_expected_caught':float(n*yt.mean())},
 'selected_k':k,'selected_C':c,'retained_sensors':int(keep.sum()),
 'split_method':'60/20/20 timestamp ordering; thresholds/model selected on validation only; final training train+validation, fixed feature screening from initial train; test untouched until final scoring',
 'source':'McCann & Johnston (2008), SECOM, UCI Machine Learning Repository, DOI 10.24432/C54305; CC BY 4.0'
}
assert labels.time.iloc[a-1]<=labels.time.iloc[a] and labels.time.iloc[b-1]<=labels.time.iloc[b]
(P/'metrics.json').write_text(json.dumps(out,indent=2)); print(json.dumps(out,indent=2))
