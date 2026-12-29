"""Draw the synthetic schema preflight matrix; migration results are separate."""
import json
from pathlib import Path
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parents[1]
def main(output):
    data=json.loads((ROOT/'reports/schema_drift_drill.json').read_text())
    labels=['Identical input','Optional field added','Fields reordered','Numeric width changed',
            'Required field removed','Numeric field to text','Timezone added','Duplicate field']
    colors={'UNCHANGED':'#1a6251','COMPATIBLE_DRIFT':'#417c88','REVIEW':'#a46817','BLOCK':'#ac3e3b'}
    fig,ax=plt.subplots(figsize=(10.5,6.2),facecolor='#f5f3ed')
    ax.set_facecolor('#f5f3ed'); ax.set_xlim(0,10);ax.set_ylim(-1.1,9.1);ax.axis('off')
    ax.text(.3,8.72,'METROPULSE / RELEASE 0.4.1',fontsize=11,color='#42675c',weight='bold')
    ax.text(.3,8.15,'A matching schema is not a matching dataset.',fontsize=20,weight='bold',color='#172c2b')
    ax.text(.3,7.62,'Synthetic compatibility preflight   |   8 controlled cases',fontsize=12,color='#42514d')
    for i,(label,record) in enumerate(zip(labels,data.values())):
        y=6.8-i*.85; st=record['status']
        ax.text(.35,y,label,fontsize=13,color='#172c2b',va='center')
        ax.add_patch(plt.Rectangle((6.4,y-.29),3.15,.58,color=colors[st]))
        ax.text(7.975,y,st.replace('_',' '),color='white',size=10.5,weight='bold',ha='center',va='center')
        ax.plot([.35,9.55],[y-.44,y-.44],color='#d6d9d2',lw=.8)
    ax.text(.35,-.35,'REVIEW is a preflight warning, not a claim that business semantics are safe.',fontsize=10,color='#42514d')
    ax.text(.35,-.68,'Separate warehouse migration: 3 months, 167,585 source rows; 50 local tests passed.',fontsize=10,color='#42514d')
    fig.savefig(output,dpi=160,bbox_inches='tight',facecolor=fig.get_facecolor())
if __name__=='__main__':
    import sys
    main(sys.argv[1])
