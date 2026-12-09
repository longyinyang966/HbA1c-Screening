#!/usr/bin/env python3
"""Supplementary Figure S4: extended discrimination and calibration trajectories.
Read frozen approved estimates; no refitting. --check is read-only.
--replace --install publishes only after validation and successful rendering.
"""
import argparse, hashlib, json, os, shutil, tempfile
from itertools import product
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter
from PIL import Image

NAME='Figure_S04'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S04_Extended_Discrimination_and_Calibration_Trajectories.py')
CURRENT=Path('07_Statistical_Results/Stage39/Current')
SOURCES={
 'cells':(CURRENT/'Approved/Stage38G_Cell_Estimates_CI.csv','0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de'),
 'calibration':(CURRENT/'Exploratory/Stage38G_Brier_Decomposition_Calibration.csv','0b38f8e9a4d7046bfba8173b6c773a846d58938398c1c155aa70cc694dc1f213')}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABELS=['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']
DFS=dict(zip(TARGETS,[165,15,25,15]))
ROLES=['local','cross']; ALGORITHMS=['M03','M24','M29']; LEVELS=['I3','I5','I7','I9','I10']
KEYS=['target','role','algorithm','information_set']
METRICS=['brier','auroc','capture_10','capture_20','capture_30','capture_40']
GRADE='POST_HOC_EXPLORATORY_CONDITIONAL_ON_FROZEN_MODELS'
STYLES={'M03':('Elastic Net','#6286C9','o'),'M24':('Feature Tokenizer + Transformer','#9380BF','^'),'M29':('AutoGluon','#CC83A1','s')}
FIG_MM=(180,119); DARK='#303439'; GREY='#87919D'
CAPTION=('Supplementary Figure S4. Changes in discrimination and calibration slope proximity after direct model transport across nested information sets. '
 'Panel A shows 1,000 times the difference between the survey-weighted area under the receiver operating characteristic curve (AUROC) of directly transported and native models. Panel B shows the difference in absolute deviations from an ideal calibration slope of 1, calculated as |native slope − 1| − |transported slope − 1|. Positive values indicate higher AUROC or a slope closer to 1 for transported models; negative values indicate the opposite. Zero denotes no change in the respective metric. '
 'Columns represent four temporal evaluation populations; each includes five nested non-laboratory information sets (3, 5, 7, 9 and 10 predictors) and three fixed algorithm families. Colours and shapes identify algorithm families. Symbols are offset horizontally within each information set for visibility, with their vertical values unchanged. For Korea 2024, directly transported models were developed in the United States; for the three United States populations, they were developed in Korea. Direct transport is without recalibration. '
 'All 60 matched native–transported comparisons per metric are displayed as descriptive point estimates conditional on frozen model fits. The absolute estimates and nominal design-based 95% confidence intervals for individual AUROC estimates are retained in the accompanying source data. No confidence intervals for the displayed differences or calibration slopes are shown. Proximity of the slope to 1 alone does not establish overall calibration. The latest United States estimates use the approved corrected evaluation results.')

def require(ok,msg):
 if not bool(ok): raise ValueError(msg)
def sha(path):
 h=hashlib.sha256()
 with open(path,'rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def cols(d,columns):
 require(set(columns)<=set(d.columns),f'Missing fields: {sorted(set(columns)-set(d.columns))}; observed: {list(d.columns)}')
def exact(d,keys,expected):
 require(len(d)==len(expected) and set(d[keys].itertuples(index=False,name=None))==set(expected),f'Missing/duplicate/unexpected keys: {keys}')
def numeric(d,columns):
 for c in columns:d[c]=pd.to_numeric(d[c],errors='raise')
 require(np.isfinite(d[columns].to_numpy()).all(),f'Non-finite values in {columns}')
def validate(c,d):
 c=c.copy();d=d.copy();keys=list(product(TARGETS,ROLES,ALGORITHMS,LEVELS))
 cols(c,KEYS+['metric','grade','estimate','se','df','lower95','upper95','status']);exact(c,KEYS+['metric'],[(*k,m) for k in keys for m in METRICS])
 a=c[c.metric.eq('auroc')].copy();exact(a,KEYS,keys);require(a.grade.eq(GRADE).all() and a.status.eq('ESTIMABLE').all(),'Unexpected AUROC grade or status')
 numeric(a,['estimate','se','df','lower95','upper95']);require(a.estimate.between(0,1).all() and a.se.gt(0).all() and a.lower95.le(a.estimate).all() and a.upper95.ge(a.estimate).all(),'Invalid AUROC estimate or confidence limits');require(a.df.eq(a.target.map(DFS)).all(),'Design degrees of freedom differ')
 cols(d,KEYS+['grade','brier','calibration_slope','calibration_status']);exact(d,KEYS,keys);numeric(d,['brier','calibration_slope']);require(d.grade.eq(GRADE).all() and d.calibration_status.eq('DESCRIPTIVE').all(),'Unexpected calibration grade/status')
 b=c[c.metric.eq('brier')][KEYS+['estimate']].merge(d[KEYS+['brier']],on=KEYS,validate='one_to_one');require(np.allclose(b.estimate,b.brier,atol=2e-10,rtol=0),'Decomposition Brier values differ from approved cells')
 v=a.rename(columns={'estimate':'auroc','se':'auroc_se','df':'auroc_df','lower95':'auroc_lower95','upper95':'auroc_upper95','status':'auroc_status','grade':'auroc_grade'}).drop(columns='metric').merge(d[KEYS+['calibration_slope','calibration_status','grade']].rename(columns={'grade':'calibration_grade'}),on=KEYS,validate='one_to_one')
 exact(v,KEYS,keys);v['source_country']=np.where(v.role.eq('local'),np.where(v.target.eq('KR2024'),'KR','US'),np.where(v.target.eq('KR2024'),'US','KR'))
 return v

def load(root):
 frames={};hashes={}
 for key,(rel,expected) in SOURCES.items():
  p=root/rel;require(p.is_file(),f'Missing source: {p}');h=sha(p);require(h==expected,f'Hash mismatch: {rel}; expected {expected}; actual {h}');frames[key]=pd.read_csv(p);require(sha(p)==h,'Source changed while reading');hashes[str(rel)]=h;print(f'[SOURCE] {rel} {h}')
 v=validate(frames['cells'],frames['calibration']);v['auroc_source_path']=str(SOURCES['cells'][0]);v['auroc_source_sha256']=SOURCES['cells'][1];v['calibration_source_path']=str(SOURCES['calibration'][0]);v['calibration_source_sha256']=SOURCES['calibration'][1]
 return v,hashes

def derive(v):
 keys=['target','algorithm','information_set']
 exact(v,KEYS,list(product(TARGETS,ROLES,ALGORITHMS,LEVELS)))
 fields=['auroc','auroc_se','auroc_df','auroc_lower95','auroc_upper95','calibration_slope']
 local=v.loc[v.role.eq('local'),keys+fields].rename(columns={k:k+'_native' for k in fields})
 cross=v.loc[v.role.eq('cross'),keys+fields].rename(columns={k:k+'_transported' for k in fields})
 out=local.merge(cross,on=keys,validate='one_to_one')
 exact(out,keys,list(product(TARGETS,ALGORITHMS,LEVELS)))
 out['auroc_change']=out.auroc_transported-out.auroc_native
 out['auroc_change_x1000']=1000*out.auroc_change
 out['native_slope_absolute_deviation']=abs(out.calibration_slope_native-1)
 out['transported_slope_absolute_deviation']=abs(out.calibration_slope_transported-1)
 out['slope_proximity_gain']=out.native_slope_absolute_deviation-out.transported_slope_absolute_deviation
 numeric(out,['auroc_change_x1000','slope_proximity_gain'])
 return out.sort_values(keys).reset_index(drop=True)

def draw(v,folder,preview=False):
 for p in [Path('/System/Library/Fonts/Supplemental/Arial.ttf'),Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf')]:
  if p.is_file():font_manager.fontManager.addfont(str(p))
 fonts={f.name for f in font_manager.fontManager.ttflist};font=next((x for x in ['Arial','Liberation Sans','Arimo','DejaVu Sans'] if x in fonts),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':7.5,'text.color':DARK,'axes.labelcolor':DARK,'xtick.color':DARK,'ytick.color':DARK,'axes.unicode_minus':True,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','axes.linewidth':.65,'axes.spines.top':False,'axes.spines.right':False})
 wide=derive(v).set_index(['target','algorithm','information_set']);fig,ax=plt.subplots(2,4,figsize=tuple(s/25.4 for s in FIG_MM),sharey='row',sharex=True)
 fig.subplots_adjust(left=.115,right=.98,bottom=.18,top=.86,wspace=.17,hspace=.43)
 labels=['Korea\n2024','United States\n2015–2016','United States\n2017–March 2020','United States\n2021–2023']
 plotted=[]
 for j,t in enumerate(TARGETS):
  for i,(metric,lim,ticks) in enumerate([('auroc_change_x1000',(-33,9),[-30,-20,-10,0]),('slope_proximity_gain',(-.35,.17),[-.3,-.2,-.1,0,.1])]):
   a=ax[i,j];a.set_ylim(*lim);a.set_xlim(-.5,4.5);a.set_yticks(ticks);a.set_xticks(range(5),['3','5','7','9','10']);a.grid(axis='y',color='#E6E9EE',lw=.45,zorder=0);a.axhline(0,color='#687482',lw=.85,ls=(0,(4,3)),zorder=1);a.spines['left'].set_visible(j==0);a.spines['left'].set_color('#939BA7');a.spines['bottom'].set_color('#939BA7');a.tick_params(axis='both',length=2.5,width=.55,pad=2);a.tick_params(axis='y',left=j==0,labelleft=j==0);a.tick_params(axis='x',labelbottom=True)
   for k,alg in enumerate(ALGORITHMS):
    lab,col,marker=STYLES[alg];g=wide.loc[(t,alg),metric].reindex(LEVELS);y=g.to_numpy();require(len(y)==5 and np.isfinite(y).all() and min(y)>=lim[0] and max(y)<=lim[1],f'Invalid or clipped values: {t} {metric} {alg}')
    points=a.scatter(np.arange(5)+(k-1)*.19,y,s=23,c=col,marker=marker,edgecolors='white',linewidths=.4,zorder=3)
    require(np.array_equal(np.asarray(points.get_offsets())[:,1],y),'Plotted estimate changed');plotted.extend(y)
   if i==0:a.set_title(labels[j],fontsize=8.6,weight='bold',pad=8,linespacing=1.08)
   if i==1:a.yaxis.set_major_formatter(FuncFormatter(lambda x,pos:f'{x:.1f}'.replace('-','−') if x else '0'))
 fig.text(.017,.89,'A',weight='bold',fontsize=11);fig.text(.017,.482,'B',weight='bold',fontsize=11)
 fig.text(.025,.70,'AUROC change (×1,000)',ha='center',va='center',rotation=90,fontsize=8)
 fig.text(.025,.333,'Gain in proximity to slope 1',ha='center',va='center',rotation=90,fontsize=7.5)
 fig.text(.548,.115,'Number of predictors',ha='center',fontsize=8.5)
 handles=[Line2D([],[],color=col,marker=marker,linestyle='none',ms=5,label=lab,markeredgecolor='white',markeredgewidth=.35) for lab,col,marker in STYLES.values()]
 fig.legend(handles=handles,ncol=3,loc='lower center',bbox_to_anchor=(.55,.046),frameon=False,fontsize=7.4,handletextpad=.2,columnspacing=1.25)
 fig.text(.55,.022,'Positive values indicate higher AUROC or a slope closer to 1 after transport.',ha='center',fontsize=7,color='#59636F')
 fig.canvas.draw();require(len(plotted)==120,'Expected 120 plotted differences')
 renderer=fig.canvas.get_renderer()
 for txt in fig.findobj(matplotlib.text.Text):
  if not txt.get_visible() or not txt.get_text():continue
  b=txt.get_window_extent(renderer);require(b.x0>=-1 and b.y0>=-1 and b.x1<=fig.bbox.width+1 and b.y1<=fig.bbox.height+1,f'Clipped label: {txt.get_text()}')
 folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
 if preview:fig.savefig(folder/f'{NAME}_Layout.png',dpi=250)
 else:
  for ext in ['pdf','svg','png','tiff']:
   kw={'dpi':600} if ext in ['png','tiff'] else {}
   if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
   fig.savefig(folder/f'{NAME}.{ext}',**kw)
  for ext in ['png','tiff']:
   with Image.open(folder/f'{NAME}.{ext}') as im:
    require(abs(im.width-FIG_MM[0]/25.4*600)<2 and abs(im.height-FIG_MM[1]/25.4*600)<2,'Raster dimensions differ');require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Incorrect DPI');im.verify()
 plt.close(fig);return font

def publish(root,mapping):
 with tempfile.TemporaryDirectory(prefix='.figs04_commit_',dir=root/BASE) as tmp:
  tx=Path(tmp);backups={};prepared={};changed=[]
  for i,(src,dest) in enumerate(mapping):
   require(dest.resolve().is_relative_to(root),'Unsafe destination');dest.parent.mkdir(parents=True,exist_ok=True);new=tx/f'new{i}';shutil.copy2(src,new);prepared[dest]=new
   if dest.exists():
    require(dest.is_file() and not dest.is_symlink(),'Unsafe existing destination');old=tx/f'old{i}';shutil.copy2(dest,old);backups[dest]=old
  try:
   for dest,new in prepared.items():os.replace(new,dest);changed.append(dest)
  except BaseException:
   for dest in reversed(changed):
    if dest in backups:os.replace(backups[dest],dest)
    else:dest.unlink(missing_ok=True)
   raise

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');args=p.parse_args();root=args.root.resolve()
 v,hashes=load(root);delta=derive(v);print('[PASS] 60 matched comparisons per metric; 120 derived point estimates.');print('[PASS] 720 approved metric records; 120 AUROC estimates with nominal intervals; 120 descriptive slopes; exact keys and 120 Brier cross-checks.')
 for t,g in v.groupby('target'):print(f'{t}: AUROC {g.auroc.min():.6f}–{g.auroc.max():.6f}; slope {g.calibration_slope.min():.6f}–{g.calibration_slope.max():.6f}')
 if args.check:print('[PASS] Read-only check; no outputs changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ['pdf','svg','png','tiff']}
 output.update({f'{NAME}_Transport_Changes.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Transport_Changes.csv',f'{NAME}_Discrimination_and_Calibration.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Discrimination_and_Calibration.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
 require(args.replace or not any((root/r).exists() for r in output.values()),'Existing outputs; use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs04_render_',dir=root/BASE) as tmp:
  f=Path(tmp);font=draw(v,f);delta.to_csv(f/f'{NAME}_Transport_Changes.csv',index=False,float_format='%.17g');v.sort_values(KEYS).to_csv(f/f'{NAME}_Discrimination_and_Calibration.csv',index=False,float_format='%.17g');(f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
  qc={'status':'PASS','approved_metric_records':720,'matched_cells':len(v),'auroc_estimates':120,'calibration_slopes':120,'absolute_estimates_retained':240,'plotted_differences':120,'matched_pairs_per_metric':60,'figure_mm':list(FIG_MM),'layout':'2 rows x 4 columns; grouped transport-change dots','auroc_change_x1000_limits':[-33,9],'slope_proximity_gain_limits':[-.35,.17],'nominal_auroc_intervals_in_source_data_not_plotted':True,'calibration_slopes_descriptive_no_intervals':True,'point_estimates_verified':True,'no_difference_intervals_plotted':True,'horizontal_marker_offset_only':True,'font':font,'source_hashes':hashes,'publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'};(f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{'path':str(r),'sha256':sha(f/k)} for k,r in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during rendering')
  mapping=[(f/k,root/r) for k,r in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S4 published; audited sources unchanged.')
 for r in output.values():print(r)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
