"""Create the prepublication review evidence graphic from controlled test results."""
import json
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT=Path(__file__).resolve().parents[1]
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
BOLD='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def main(path):
    result=json.loads((ROOT/'reports/prepublication_review.json').read_text())
    matrix=json.loads((ROOT/'reports/schema_drift_drill.json').read_text())
    img=Image.new('RGB',(1500,1050),'#f5f3ed'); d=ImageDraw.Draw(img)
    ink='#19322d'; muted='#45635b'; card='#ffffff'; line='#d7dad2'; red='#a84540'; green='#1a6555'
    def t(x,y,s,size=26,bold=False,color=ink):
        d.text((x,y),str(s),font=ImageFont.truetype(BOLD if bold else FONT,size),fill=color)
    t(70,48,'METROPULSE   /   PREPUBLICATION REVIEW',20,True,muted)
    t(70,88,'The totals match. The records do not.',49,True)
    t(70,153,'Controlled integrity drill  |  v0.4.1',25,color=muted)
    d.rounded_rectangle((70,216,1430,566),radius=20,fill=card,outline=line,width=2)
    t(110,250,'SYNTHETIC 10-ROW PARTITION (TWO EDITED ROWS SHOWN)',19,True,muted)
    t(110,292,'Before',24,True);t(420,292,'After two edits',24,True)
    t(110,339,'$22.34',38,True);t(420,339,'$23.34',38,True,red)
    t(110,393,'$22.34',38,True);t(420,393,'$21.34',38,True,red)
    t(110,465,'Total $223.40',29,True);t(420,465,'Total $223.40',29,True)
    d.line((780,250,780,527),fill=line,width=2)
    t(820,255,'Aggregate check',23,True);t(820,296,'PASS',37,True,green)
    t(820,365,'Ordered row digest',23,True);t(820,405,'FAIL',37,True,red)
    t(820,482,'Equal and opposite edits are detected.',23,color=muted)
    t(70,612,'SCHEMA DRIFT  /  8 CONTROLLED CASES',19,True,muted)
    statuses=[('UNCHANGED',1,'#2b6859'),('COMPATIBLE',2,'#467c85'),('REVIEW',1,'#a26417'),('BLOCK',4,red)]
    for i,(label,n,color) in enumerate(statuses):
        actual=sum(1 for row in matrix.values() if row['status']==('COMPATIBLE_DRIFT' if label=='COMPATIBLE' else label))
        assert actual==n
        x=70+i*345;d.rounded_rectangle((x,654,x+325,774),radius=12,fill=color)
        t(x+25,669,str(n),44,True,'white');t(x+25,730,label,19,True,'white')
    total=result['final_rerun']['raw_rows']
    t(70,827,f"{result['unit_regression_tests_passed']} tests passed",32,True)
    t(550,827,f'{total:,} official source records replayed',32,True)
    t(70,884,'Copied migration and fresh rebuild matched every logical table and evidence digest.',25,color=muted)
    t(70,936,'Local research only. Digests detect accidental edits; they do not certify tamper-proof storage.',23,color=muted)
    img.save(path)

if __name__=='__main__':
    import sys;main(sys.argv[1])
