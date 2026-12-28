import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

root=Path(__file__).resolve().parents[1]
r=json.loads((root/'reports/source_replay_drill.json').read_text())
states=['Original','Reviewed revision','Invalid revision\nrejected','Original restored']
values=[r['original']['accepted'],r['revised']['accepted'],r['state_after_failed_replacement']['accepted'],r['restored']['accepted']]
fig,ax=plt.subplots(figsize=(12,6.5),facecolor='#f6f1e7')
ax.set_facecolor('#f6f1e7')
colors=['#303858','#52648a','#b06b42','#303858']
bars=ax.bar(range(4),values,color=colors,width=.56)
ax.set_ylim(0,15.5);ax.set_yticks([0,5,10,15]);ax.set_ylabel('Committed accepted records',color='#25283a')
ax.set_xticks(range(4),states,fontsize=12)
ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
for b,v in zip(bars,values):ax.text(b.get_x()+b.get_width()/2,v+.4,str(v),ha='center',fontweight='bold',fontsize=18,color='#25283a')
ax.annotate('13-row candidate fails gate',xy=(2.28,12.05),xytext=(2.5,14.6),ha='center',fontsize=10,color='#a96f4f',arrowprops={'arrowstyle':'->','color':'#a96f4f'})
ax.spines[['top','right','left']].set_visible(False)
fig.text(.08,.94,'METROPULSE / SOURCE RECOVERY  v0.3',fontsize=11,color='#52648a',weight='bold')
fig.text(.08,.865,'A failed refresh leaves the last good partition intact.',fontsize=22,weight='bold',color='#22273d')
fig.text(.08,.805,'Isolated synthetic replay · 3 retained SHA-256 versions · 24 tests passed',fontsize=11,color='#454b46')
fig.text(.08,.025,'Source: tools/replay_drill.py  |  Not actual NYC trip counts. Final original hash and totals restored.',fontsize=10,color='#454b46')
fig.subplots_adjust(left=.08,right=.97,top=.73,bottom=.16)
fig.savefig(root/'reports/source_replay.png',dpi=150,bbox_inches='tight',facecolor=fig.get_facecolor())
