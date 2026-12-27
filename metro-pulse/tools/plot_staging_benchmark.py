"""Optional recruiter-facing figure. Requires matplotlib."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path(__file__).resolve().parents[1]
d=json.loads((root/'reports/staging_benchmark.json').read_text())
fig=plt.figure(figsize=(10,8.5),facecolor='#F5F1E9')
ax=fig.add_axes([.31,.33,.62,.40],facecolor='#F5F1E9')
labels=[f"v{x['version']}  •  {x['batch_rows']//1000}k rows" for x in d['observations']]
values=[x['peak_rss_kib']/1024 for x in d['observations']]
bars=ax.barh(labels,values,color=['#8A9295','#356B76','#1B454C'],height=.54)
ax.invert_yaxis(); ax.set_xlim(0,205);ax.set_xlabel('Peak process RSS (MiB)',fontsize=12,color='#243C42');ax.set_axisbelow(True);ax.grid(axis='x',alpha=.24);ax.tick_params(axis='both',length=0,labelsize=12,colors='#243C42')
for spine in ax.spines.values():spine.set_visible(False)
for b,v in zip(bars,values):ax.text(v+3,b.get_y()+b.get_height()/2,f'{v:.1f}',va='center',fontsize=14,color='#193C42',weight='bold')
fig.text(.07,.95,'METROPULSE / ENGINEERING NOTE 02',fontweight='bold',fontsize=13,color='#386772',va='top')
fig.text(.07,.905,'Change the pipeline.\nKeep the result identical.',fontsize=26,fontweight='bold',color='#173A40',linespacing=1.1,va='top')
fig.text(.07,.78,'Three frozen NYC Green Taxi monthly partitions  |  167,585 records',fontsize=12,color='#465C60')
fig.text(.07,.24,'156,246 accepted',fontsize=17,fontweight='bold',color='#173A40')
fig.text(.52,.24,'11,339 rejected',fontsize=17,fontweight='bold',color='#173A40')
fig.text(.07,.19,'Identical ordered-content SHA-256 hashes across all three configurations.',fontsize=12,color='#243C42')
fig.text(.07,.12,'16 regression tests passed, including injected mid-batch and final-write failures.',fontsize=11.5,color='#243C42')
fig.text(.07,.066,'Single local observation per configuration; different batch sizes.\nNo production speed or memory guarantee. Source: official NYC TLC Q1 2024 data.',fontsize=10,color='#5D6769')
fig.savefig(root/'reports/staging_benchmark.png',dpi=145)
