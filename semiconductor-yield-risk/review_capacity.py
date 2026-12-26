"""Audit capacity sensitivity for the fixed chronological SECOM holdout.

Do not use this retrospective table to choose the model or a threshold.
The 10% review budget is the pre-specified scenario in analyze.py.
"""
from pathlib import Path
import csv, math
import numpy as np
import matplotlib.pyplot as plt
from scipy.stats import hypergeom, beta
import analyze as a

OUTPUT=Path(__file__).resolve().parent
def intervals(k,n,alpha=.05):
    if n<=0: raise ValueError("n must be positive")
    return (0 if k==0 else beta.ppf(alpha/2,k,n-k+1),
            1 if k==n else beta.ppf(1-alpha/2,k+1,n-k))
rank=np.argsort(-a.pt,kind="stable")
N=len(rank); F=int(a.yt.sum())
budgets=[.05,.10,.15,.20,.30,.50]
rows=[]
for b in budgets:
    n=math.ceil(N*b)
    k=int(a.yt[rank[:n]].sum())
    lo,hi=intervals(k,F)
    rows.append(dict(budget_pct=b*100,reviewed=n,caught=k,missed=F-k,
        precision=k/n,recall=k/F,random_expected_caught=n*F/N,
        random_tail_probability=hypergeom.sf(k-1,N,F,n),
        recall_ci_lower=lo,recall_ci_upper=hi))
assert n==math.ceil(.50*N) and len(rows)==6
assert all(a['caught']<=b['caught'] for a,b in zip(rows,rows[1:]))
assert all(r['caught']+r['missed']==F and r['caught']<=r['reviewed'] for r in rows)
assert abs(rows[1]['caught']-a.out['test']['caught'])==0
assert all(0<=r['recall_ci_lower']<=r['recall']<=r['recall_ci_upper']<=1 for r in rows)
with (OUTPUT/'review_capacity.csv').open('w',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
fig,ax=plt.subplots(figsize=(11,6.5),facecolor='#f5f8fa')
ax.set_facecolor('#f5f8fa')
x=np.array([r['budget_pct'] for r in rows]); caught=[r['caught'] for r in rows]; base=[r['random_expected_caught'] for r in rows]
ax.plot(x,caught,'o-',lw=2.8,color='#087d83',label='Model-ranked review')
ax.plot(x,base,'--',lw=2,color='#8996a4',label='Random review (expected)')
ax.axvspan(9.0,11.0,color='#087d83',alpha=.09)
ax.scatter([10],[rows[1]['caught']],s=96,color='#087d83',zorder=5)
ax.annotate(f"10% budget: {rows[1]['caught']}/{F} failures found; {rows[1]['missed']} missed",
            xy=(10,rows[1]['caught']),xytext=(17,12.3),arrowprops=dict(arrowstyle='->',color='#526779'),fontsize=11,color='#173348')
ax.set_xlabel('Review budget (% of 314 holdout observations)');ax.set_ylabel('Failures identified (out of 17)')
ax.set_ylim(0,F+1);ax.set_xticks(x);ax.grid(axis='y',alpha=.25);ax.legend(loc='upper left',frameon=False)
fig.suptitle('Manufacturing quality: review capacity vs. failures captured',x=.09,ha='left',fontweight='bold',fontsize=18,color='#173348')
fig.text(.09,.905,'Public UCI SECOM · timestamp-ordered holdout · fixed model, exploratory budget sensitivity',fontsize=11,color='#526779')
fig.text(.09,.04,'Historical portfolio demonstration, not a production release policy. Small holdout (17 failures); no causal claims.',fontsize=10,color='#526779')
fig.subplots_adjust(left=.09,right=.97,top=.84,bottom=.16)
fig.savefig(OUTPUT/'Review_Capacity_Sensitivity.png',dpi=180,bbox_inches='tight')
print('5 invariant checks passed. 10% row:', rows[1])
