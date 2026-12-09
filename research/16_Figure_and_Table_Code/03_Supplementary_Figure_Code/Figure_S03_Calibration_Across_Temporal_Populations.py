#!/usr/bin/env python3
"""Supplementary Figure S3: weighted risk-decile calibration, native strategies only."""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from PIL import Image

NAME='Figure_S03'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S03_Calibration_Across_Temporal_Populations.py')
SOURCES={
 'historical':('07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/Risk_Stratification.csv','bb8c13de88b383c8a71ced9149f0efd5fee5ec9c86d6df359a1cf7456a195057'),
 'corrected':('07_Statistical_Results/Stage39/Current/Approved/Stage35_Corrected_US_Risk_Stratification.csv','e05940ca41789e6fdaa2805dc52ce78c8615843483efe851bf450950678f10ae')}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
TITLES=['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']
N=dict(zip(TARGETS,[4369,3993,5887,4572]))
STRATEGIES=['S5_LOCAL','S7_LOCAL','S10_LOCAL']
COLORS=['#6286C9','#9380BF','#CC83A1']; MARKERS=['o','^','s']; FIG_MM=(180,159)
KEYS=['target','strategy','risk_decile_high_to_low']
FIELDS=KEYS+['weighted_fraction','mean_prediction','observed_event_fraction','n_f4','evidence']
DIGEST='daf560745b5c8fca98f0b8a153bf30df7f00d808f505dfdb02909b9dc4d36614'
CAPTION=("Supplementary Figure S3. Calibration deviations across temporal validation populations. "
 "Panels A–D show Korea 2024, United States 2015–2016, United States 2017–March 2020 and United States 2021–2023, respectively. Blue circles, purple triangles and rose squares identify independently selected native strategies using five, seven and ten predictors, respectively. Each point represents the signed calibration deviation in percentage points, calculated as 100 × (survey-weighted observed event proportion minus survey-weighted mean predicted probability) for concurrent HbA1c ≥5.7%. Negative values indicate overprediction, positive values indicate underprediction, and the vertical dashed zero line indicates exact agreement. All panels share the same horizontal scale. "
 "Risk deciles are ordered from the highest (1) to the lowest (10) predicted probability, constructed separately within each population and strategy using weighted fractional allocation across exact score ties at boundaries. Equal decile numbers indicate comparable relative risk ranks, not necessarily identical individuals or absolute probability thresholds. Markers within each decile are vertically offset solely to separate the strategies; horizontal deviation coordinates are unchanged. Points are not connected. The original predicted probabilities, observed event proportions and weighted group fractions are retained in the figure source data. Estimates are descriptive; design-based confidence intervals for these grouped coordinates were not available. The latest United States period uses the corrected survey-weighting results. Analyses use the common complete-information evaluation domain (F4). The outcome is contemporaneous HbA1c elevation, not future diabetes incidence.")

def require(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def normalize(d):
 require(set(FIELDS)<=set(d.columns),f'Missing fields: {set(FIELDS)-set(d.columns)}; observed: {list(d.columns)}')
 d=d.copy()
 for x in ['risk_decile_high_to_low','n_f4','weighted_fraction','mean_prediction','observed_event_fraction']:
  d[x]=pd.to_numeric(d[x],errors='raise');require(np.isfinite(d[x]).all(),f'Nonfinite {x}')
 for x in ['risk_decile_high_to_low','n_f4']:
  require((d[x]%1==0).all(),f'Noninteger {x}');d[x]=d[x].astype(int)
 require(not d.duplicated(KEYS).any(),'Duplicate risk decile keys')
 return d

def digest(d):
 # Quantized audit reference derived independently from electronic supplement U08.
 # Original precision is retained in published source data.
 a=d.sort_values(KEYS)
 s='\n'.join(f'{r.target},{r.strategy},{r.risk_decile_high_to_low},{r.weighted_fraction:.9f},{r.mean_prediction:.9f},{r.observed_event_fraction:.9f},{r.n_f4}' for r in a.itertuples())
 return hashlib.sha256(s.encode()).hexdigest()

def validate(d):
 d=normalize(d)
 require(len(d)==300 and set(d.target)==set(TARGETS),'Expected 300 integrated risk-decile records')
 require(d.groupby('target').size().to_dict()==dict(zip(TARGETS,[120,30,30,120])),'Unexpected target counts')
 require(d.evidence.eq('DESCRIPTIVE_NO_CI').all(),'Risk group evidence differs from expected descriptive-only release')
 for (t,s),g in d.groupby(['target','strategy']):
  g=g.sort_values('risk_decile_high_to_low');require(list(g.risk_decile_high_to_low)==list(range(1,11)),f'Incomplete decile keys {t} {s}')
  require(g.n_f4.eq(N[t]).all(),f'Incorrect domain denominator {t} {s}')
  require(np.allclose(g.weighted_fraction,.1,rtol=0,atol=1e-8) and abs(g.weighted_fraction.sum()-1)<1e-8,f'Incorrect weighted decile fractions {t} {s}')
  for k in ['mean_prediction','observed_event_fraction']:require(g[k].between(0,1).all(),f'Probability out of bounds {t} {s} {k}')
  require((np.diff(g.mean_prediction)<=1e-12).all(),f'Risk order inconsistent {t} {s}')
 v=d[d.strategy.isin(STRATEGIES)].copy();require(len(v)==120 and v.groupby(['target','strategy']).ngroups==12,'Expected 120 native calibration coordinates')
 for t,g in v.groupby('target'):
  rates=[np.dot(h.weighted_fraction,h.observed_event_fraction) for _,h in g.groupby('strategy')]
  require(np.ptp(rates)<1e-10,f'Weighted observed event fraction differs across native strategies {t}')
 require(digest(d)==DIGEST,'Integrated risk-decile coordinates differ from independent electronic supplement audit reference')
 return d,v

def load(root,inspect=False):
 frames={};hashes={}
 for k,(rel,h) in SOURCES.items():
  f=root/rel;require(f.is_file(),f'Missing audited source: {rel}');require(sha(f)==h,f'Source hash mismatch: {rel}')
  raw=pd.read_csv(f,float_precision='round_trip');require(sha(f)==h,'Source changed during read');hashes[rel]=h
  print(f'[SOURCE] {rel} {h}');print(f'[SCHEMA] {k}: {list(raw.columns)}')
  if not inspect:
   a=normalize(raw);a['source_relative_path']=rel;a['source_sha256']=h;frames[k]=a
 if inspect:return None,None,hashes
 old,new=frames['historical'],frames['corrected'];require(len(old)==300 and len(new)==120,'Expected 300 historical and 120 corrected records')
 require(new.target.eq('US2021_2023').all(),'Correction contains unexpected target')
 require(set(old[old.target.eq('US2021_2023')][KEYS].itertuples(index=False,name=None))==set(new[KEYS].itertuples(index=False,name=None)),'Corrected keys do not exactly match historical latest US keys')
 d=pd.concat([old[~old.target.eq('US2021_2023')],new],ignore_index=True)
 d,v=validate(d);return d,v,hashes

def draw(v,folder,preview=False):
 available={f.name for f in font_manager.fontManager.ttflist};font=next((x for x in ['Arial','Liberation Sans','Arimo','DejaVu Sans'] if x in available),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':8,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False,'axes.edgecolor':'#87919D','axes.linewidth':.6,'axes.labelcolor':'#303439','xtick.color':'#303439','ytick.color':'#303439','text.color':'#303439'})
 fig,axes=plt.subplots(2,2,figsize=tuple(x/25.4 for x in FIG_MM),sharex=True,sharey=True,facecolor='white')
 fig.subplots_adjust(left=.12,right=.972,top=.908,bottom=.135,wspace=.17,hspace=.25)
 values=[];collections=[]
 for i,(ax,t) in enumerate(zip(axes.flat,TARGETS)):
  ax.set_xlim(-10.65,10.65);ax.set_ylim(10.56,.44);ax.set_yticks(range(1,11));ax.set_xticks([-10,-5,0,5,10],['−10','−5','0','+5','+10']);ax.tick_params(axis='both',length=2.5,pad=2);ax.tick_params(axis='y',length=0,labelleft=True);ax.tick_params(axis='x',labelbottom=True)
  for y in np.arange(1.5,10,1):ax.axhline(y,color='#E7EAF0',lw=.45,zorder=0)
  ax.grid(axis='x',color='#E6E9EE',lw=.5);ax.set_axisbelow(True);ax.axvline(0,color='#606D7C',lw=.9,ls=(0,(3,2)),zorder=1)
  for j,st in enumerate(STRATEGIES):
   g=v[(v.target==t)&(v.strategy==st)].sort_values('risk_decile_high_to_low')
   require(len(g)==10 and list(g.risk_decile_high_to_low)==list(range(1,11)),'Missing plotted deciles')
   y=g.risk_decile_high_to_low.to_numpy()+[-.26,0,.26][j];x=100*(g.observed_event_fraction.to_numpy()-g.mean_prediction.to_numpy())
   require(np.isfinite(x).all() and np.max(np.abs(x))<10.65,'Calibration deviation outside display range')
   scatter=ax.scatter(x,y,s=20,marker=MARKERS[j],color=COLORS[j],edgecolors='white',linewidths=.45,zorder=3)
   require(np.array_equal(np.asarray(scatter.get_offsets())[:,0],x),'Horizontal deviation coordinates changed')
   collections.append(scatter);values.extend(x)
  ax.text(-.13,1.06,chr(65+i),transform=ax.transAxes,fontsize=10.5,weight='bold',ha='left',va='bottom')
  ax.set_title(TITLES[i],fontsize=8.6,fontweight='bold',pad=10 if i<2 else 8)
 fig.text(.027,.52,'Weighted risk decile (1 = highest risk)',rotation=90,ha='center',va='center',fontsize=8.5)
 # Shared direction labels use explicit signs because each panel has its own zero line.
 fig.text(.546,.077,'Observed − predicted (percentage points)',ha='center',va='center',fontsize=8.5)
 fig.text(.18,.077,'Overprediction (−)',ha='center',va='center',fontsize=7.2,color='#64707D')
 fig.text(.912,.077,'Underprediction (+)',ha='center',va='center',fontsize=7.2,color='#64707D')
 handles=[Line2D([],[],ls='',marker=k,color=c,markeredgecolor='white',markeredgewidth=.45,markersize=5.5,label=f'{n} predictors') for k,c,n in zip(MARKERS,COLORS,[5,7,10])]
 fig.legend(handles=handles,loc='lower center',bbox_to_anchor=(.546,.012),ncol=3,frameon=False,fontsize=8,handletextpad=.4,columnspacing=2.0)
 fig.canvas.draw();require(len(values)==120 and len(collections)==12 and sum(len(c.get_offsets()) for c in collections)==120,'Expected 120 points across 12 strategy groups')
 renderer=fig.canvas.get_renderer()
 shared=[t for t in fig.texts if t.get_text() in ('Observed − predicted (percentage points)','Overprediction (−)','Underprediction (+)')]
 require(len(shared)==3,'Expected one shared axis title and two direction labels')
 bounds=sorted([t.get_window_extent(renderer) for t in shared],key=lambda b:b.x0)
 require(all(b.x0>=0 and b.x1<=fig.bbox.width for b in bounds),'Shared direction text clipped')
 require(all(a.x1+4<=b.x0 for a,b in zip(bounds,bounds[1:])),'Shared direction labels overlap axis title')
 for ax in axes.flat:
  for txt in [ax.title,*ax.texts,*ax.get_xticklabels(),*ax.get_yticklabels()]:
   if txt.get_visible():
    bb=txt.get_window_extent(renderer);require(bb.x0>=-1 and bb.x1<=fig.bbox.width+1 and bb.y0>=-1 and bb.y1<=fig.bbox.height+1,f'Clipped text: {txt.get_text()}')
 if preview:fig.savefig(folder/f'{NAME}_Layout.png',dpi=240)
 else:
  for ext in ('svg','pdf','png','tiff'):
   kw={'dpi':600} if ext in ('png','tiff') else {}
   if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
   fig.savefig(folder/f'{NAME}.{ext}',**kw)
  for ext in ('png','tiff'):
   with Image.open(folder/f'{NAME}.{ext}') as im:
    require(abs(im.width-FIG_MM[0]/25.4*600)<2 and abs(im.height-FIG_MM[1]/25.4*600)<2,'Unexpected raster size');require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Invalid DPI');im.verify()
 plt.close(fig);return font

def publish(root,mapping):
 with tempfile.TemporaryDirectory(prefix='.figs03_commit_',dir=root/BASE) as temp:
  tx=Path(temp);backups={};prepared={};changed=[]
  for i,(src,dest) in enumerate(mapping):
   require(dest.resolve().is_relative_to(root),'Unsafe destination');dest.parent.mkdir(parents=True,exist_ok=True);new=tx/f'new{i}';shutil.copy2(src,new);prepared[dest]=new
   if dest.exists():require(dest.is_file() and not dest.is_symlink(),'Unsafe existing destination');old=tx/f'old{i}';shutil.copy2(dest,old);backups[dest]=old
  try:
   for dest,new in prepared.items():os.replace(new,dest);changed.append(dest)
  except BaseException:
   for dest in reversed(changed):
    if dest in backups:os.replace(backups[dest],dest)
    else:dest.unlink(missing_ok=True)
   raise

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--inspect',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');args=p.parse_args();root=args.root.resolve()
 d,v,hashes=load(root,args.inspect)
 if args.inspect:return
 print('[PASS] 300 integrated weighted risk deciles; 120 native calibration coordinates; 12 native trajectories; corrected latest US keys and supplementary data digest agree.')
 for t,g in v.groupby('target'):
  h=g[g.strategy.eq('S5_LOCAL')];print(f'{t}: n={N[t]}, weighted observed proportion={np.dot(h.weighted_fraction,h.observed_event_fraction):.8f}')
 if args.check:print('[PASS] Read-only check; no outputs changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ('pdf','svg','png','tiff')}
 output.update({f'{NAME}_All_Risk_Deciles.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_All_Risk_Deciles.csv',f'{NAME}_Native_Calibration.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Native_Calibration.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
 require(args.replace or not any((root/r).exists() for r in output.values()),'Existing outputs; use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs03_render_',dir=root/BASE) as tmp:
  f=Path(tmp);font=draw(v,f);d.sort_values(KEYS).to_csv(f/f'{NAME}_All_Risk_Deciles.csv',index=False,float_format='%.17g');v.assign(calibration_deviation_pp=100*(v.observed_event_fraction-v.mean_prediction)).sort_values(KEYS).to_csv(f/f'{NAME}_Native_Calibration.csv',index=False,float_format='%.17g');(f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
  qc={'status':'PASS','integrated_rows':len(d),'displayed_rows':len(v),'native_trajectories':12,'layout':'2 × 2 grouped calibration deviation dot plots; 10 weighted risk deciles per panel','display_metric':'100*(observed_event_fraction - mean_prediction)','display_units':'percentage points','shared_x_limits_pp':[-10.65,10.65],'displayed_points':120,'strategy_vertical_offsets_decile_units':[-0.26,0,0.26],'horizontal_coordinates_unchanged':True,'connected_points':False,'figure_mm':list(FIG_MM),'latest_us_corrected':True,'weighted_decile_fractions_checked':True,'no_design_based_group_intervals_available':True,'supplementary_data_digest':digest(d),'source_hashes':hashes,'font':font,'publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'};(f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{'path':str(r),'sha256':sha(f/k)} for k,r in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during render')
  mapping=[(f/k,root/r) for k,r in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S3 published; audited sources unchanged.')
 for r in output.values():print(r)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
