from pathlib import Path
import json, hashlib, argparse
from datetime import datetime, timezone
from matplotlib.lines import Line2D
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from PIL import Image

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser(description='Reproduce the Figure 7 layout from archived screenshots and live values.')
parser.add_argument('--source-dir',type=Path,default=ROOT/'source')
parser.add_argument('--output-dir',type=Path,default=ROOT/'figures')
args=parser.parse_args()
SRC=args.source_dir.resolve(); OUT=args.output_dir.resolve(); OUT.mkdir(parents=True,exist_ok=True)
if (OUT/'Figure_07_Freeze.json').exists() or (OUT.parent/'Figure_07_Freeze.json').exists():
    raise SystemExit('Frozen output directory: use a separate reproduction directory.')
V=json.loads((SRC/'Figure_07_Live_Values.json').read_text())
A=json.loads((SRC/'Final_Web_Acceptance.json').read_text())
for path in ['Live_Presentation/Figure_07_Live_Values.json','Live_Presentation/Figure_07_Presentation_QC.json','Layout_Regression/Visual_Regression.json']:
    assert hashlib.sha256((SRC/Path(path).name).read_bytes()).hexdigest()==A['outputs_sha256'][path]
assert V['recal']['target']=='KR2024' and V['capacity']['strategy']=='S5_LOCAL' and V['capacity']['fraction']==0.2
assert V['us']['display']=='11.18%' and V['kr']['display']=='1.76%'
plt.rcParams.update({'font.family':'sans-serif','font.sans-serif':['Arimo','Arial','Liberation Sans','DejaVu Sans'],'pdf.fonttype':42,'ps.fonttype':42,'svg.fonttype':'none'})
W,H=170,106
fig=plt.figure(figsize=(W/25.4,H/25.4),facecolor='white')
ink='#17343a'; muted='#465e62'; teal='#146a73'
manifest=[]
def txt(x,y,s,fs=7,weight='normal',color=ink,ha='left'):
    fig.text(x/W,1-y/H,s,fontsize=fs,weight=weight,color=color,ha=ha,va='top')
def crop(name,box,x,y,w):
    im=Image.open(SRC/name).convert('RGB').crop(box)
    h=w*im.height/im.width
    ax=fig.add_axes([x/W,1-(y+h)/H,w/W,h/H]); ax.imshow(im,interpolation='none');ax.axis('off')
    manifest.append({'file':name,'crop_xyxy':list(box),'placement_mm':[x,y,w,h],'effective_ppi':round(im.width/(w/25.4),1)})
    return h

def head(x,y,letter):
    txt(x,y,letter,12,'bold')

def profile(x,y,key):
    u=V[key]['inputs']
    vals=[('Age (years)',u['I5_age_years']),('Recorded sex','Female' if u['I5_female'] else 'Male'),('BMI (kg/m²)',u['I5_bmi_kg_m2']),('Waist (cm)',u['I5_waist_cm']),('Current smoking','Yes' if u['I5_current_smoker'] else 'No')]
    for i,(lab,val) in enumerate(vals):
        yy=y+i*6.1
        txt(x,yy,lab,6.1,color=muted)
        txt(x+24.5,yy-0.15,str(val),7.0,'bold',ha='right')
        if i<4:
            fig.add_artist(Line2D([x/W,(x+24.5)/W],[1-(yy+4.2)/H]*2,transform=fig.transFigure,color='#dce3e3',linewidth=0.4))

head(2,1.3,'A')
head(87,1.3,'B')
profile(2,10,'us'); profile(87,10,'kr')
crop('US_Live_Calculator.webp',(785,542,1448,1158),29,6.5,54)
crop('KR_Live_Calculator.webp',(885,684,1635,1275),114,6.5,54)
# C and D retain the original browser-rendered live presentation crops.
head(2,58.4,'C')
head(87,58.4,'D')
crop('Figure_07_Live_Presentation.webp',(39,751,1002,1213),2,64.5,81)
crop('Figure_07_Live_Presentation.webp',(1045,751,2006,1192),87,64.5,81)
# The unified figure legend is supplied separately in Caption.txt.
fig.savefig(OUT/'Figure7_live.pdf',dpi=600,facecolor='white',metadata={'CreationDate':datetime(2026,12,7,tzinfo=timezone.utc),'ModDate':datetime(2026,12,7,tzinfo=timezone.utc)})
fig.savefig(OUT/'Figure7_live.png',dpi=600,facecolor='white')
with Image.open(OUT/'Figure7_live.png') as im:
    im.convert('RGB').save(OUT/'Figure7_live.tiff',compression='tiff_lzw',dpi=(600,600))
plt.close(fig)
(OUT/'crop_manifest.json').write_text(json.dumps({'figure_mm':[W,H],'source_crops':manifest,'note':'Cropped browser screenshots; all non-image labels typeset separately. Export resolution does not increase native screenshot detail.'},indent=2))
