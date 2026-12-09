#!/usr/bin/env python3
"""Supplementary Figure S5: incremental decision net benefit across validation populations.
Read-only frozen-source verification; transactional figure and script publication.
"""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image

NAME='Figure_S05'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S05_Decision_Curves_Across_Validation_Populations.py')
SOURCES={
 'historical':('07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/DCA_Data.csv','8557b223be075a4cda3e75564b2d6ab94cf911b5b1373b3f151b0a5d015c8d9b'),
 'corrected':('07_Statistical_Results/Stage39/Current/Approved/Stage35_Corrected_US_DCA_Data.csv','280f10439eb20ae37e4bedb9958507e4527545e1f4a0f1b36829e246e1fdb499')}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
TITLES=['Korea\n2024','United States\n2015–2016','United States\n2017–March 2020','United States\n2021–2023']
N=dict(zip(TARGETS,[4369,3993,5887,4572]))
STRATEGIES=['S5_LOCAL','S7_LOCAL','S10_LOCAL'];COLORS=['#6286C9','#9380BF','#CC83A1']
GRID=np.arange(1,17)/20;KEYS=['target','strategy','threshold'];FIELDS=KEYS+['net_benefit','treat_all','treat_none','n_f4','evidence']
DIGEST='04dad68c7ff79c6d246abc41f21b86c23e6b92f2d8298550af49b66505e2fdd5'
FIG_MM=(180,136); Y_B=(-15,12)
CAPTION=("Supplementary Figure S5. Incremental decision net benefit across temporal validation populations. "
 "Panels A–D correspond to Korea 2024, United States 2015–2016, United States 2017–March 2020, and United States 2021–2023, respectively. Purple and rose bars show 1,000 times the survey-weighted net benefit difference between the seven- and five-predictor native strategies (NB7 − NB5), and between the ten- and five-predictor native strategies (NB10 − NB5), respectively, at each of the 16 absolute probability thresholds from 0.05 to 0.80 in increments of 0.05. Positive values favour the larger information set; negative values favour the five-predictor strategy. The horizontal zero line denotes equal observed net benefit. The vertical dotted line marks the illustrative absolute probability threshold of 0.20 used to exemplify the net benefit comparison; it does not denote a primary confirmatory threshold or a 20% testing-capacity constraint. All panels share the same vertical scale and display all 16 evaluated probability thresholds. Bars are placed side by side within each threshold for visibility; no interpolation between evaluated thresholds is implied. "
 "Net benefit at threshold p is the survey-weighted true-positive proportion minus the survey-weighted false-positive proportion multiplied by p/(1−p), using the common complete-information evaluation domain (F4) as the denominator. Absolute net benefit estimates for all three native strategies and both default strategies (testing everyone and testing no one) are provided in the source data and electronic supplementary data. "
 "Differences are descriptive point estimates conditional on the frozen strategies; no unestimated confidence intervals are shown. The latest United States period uses the corrected survey-weighting results. The outcome is concurrent HbA1c ≥5.7% in nonpregnant adults without previously diagnosed diabetes.")

def require(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def normalize(d):
 require(set(FIELDS)<=set(d.columns),f'Missing DCA fields {set(FIELDS)-set(d.columns)}; observed {list(d.columns)}')
 d=d.copy()
 for k in ['threshold','net_benefit','treat_all','treat_none','n_f4']:
  d[k]=pd.to_numeric(d[k],errors='raise');require(np.isfinite(d[k]).all(),f'Nonfinite {k}')
 require((d.n_f4%1==0).all(),'Noninteger sample sizes');d.n_f4=d.n_f4.astype(int)
 rounded=d.threshold.round(2);require(np.max(abs(rounded-d.threshold))<1e-10,'Unexpected threshold precision');d.threshold=rounded
 require(not d.duplicated(KEYS).any(),'Duplicate DCA keys')
 return d

def digest(d):
 a=d.sort_values(KEYS)
 s='\n'.join(f'{r.target},{r.strategy},{r.threshold:.2f},{r.net_benefit:.9f},{r.treat_all:.9f},{r.treat_none:.9f},{r.n_f4},{r.evidence}' for r in a.itertuples())
 return hashlib.sha256(s.encode()).hexdigest()
def validate(d,check_digest=True):
 d=normalize(d)
 require(len(d)==480 and d.groupby('target').size().to_dict()==dict(zip(TARGETS,[192,48,48,192])),'Expected 480 integrated DCA rows with period counts 192/48/48/192')
 require(d.evidence.eq('DESCRIPTIVE_NO_CI_FIXED_RISK_THRESHOLD').all(),'Unexpected evidence grade')
 require(d.treat_none.eq(0).all(),'Test-none reference not zero')
 require(all(g.n_f4.eq(N[t]).all() for t,g in d.groupby('target')),'Sample size mismatch')
 for (t,s),g in d.groupby(['target','strategy']):
  require(len(g)==16 and np.allclose(np.sort(g.threshold),GRID,atol=1e-12,rtol=0),f'Threshold grid mismatch {t}/{s}')
 for t,g in d.groupby('target'):
  require(g.groupby('threshold').treat_all.agg(lambda x:x.max()-x.min()).max()<1e-10,'Test-all baseline differs among strategies')
  prevalence=g.treat_all*(1-g.threshold)+g.threshold
  require(prevalence.between(0,1).all() and prevalence.max()-prevalence.min()<1e-10,'Test-all reference fails prevalence identity')
  require((g.net_benefit<=prevalence+1e-10).all(),'Net benefit exceeds prevalence')
 require(not check_digest or digest(d)==DIGEST,f'Supplementary-data digest mismatch: {digest(d)}')
 v=d[d.strategy.isin(STRATEGIES)].copy();require(len(v)==192,'Expected 192 native DCA coordinates')
 a=v.pivot(index=['target','threshold'],columns='strategy',values='net_benefit').reset_index()
 require(len(a)==64 and a[STRATEGIES].notna().all().all(),'Incomplete native DCA grid')
 a['strategy_min']=a[STRATEGIES].min(axis=1);a['strategy_max']=a[STRATEGIES].max(axis=1)
 a['delta_7_minus_5_x1000']=1000*(a.S7_LOCAL-a.S5_LOCAL);a['delta_10_minus_5_x1000']=1000*(a.S10_LOCAL-a.S5_LOCAL)
 a=a.merge(v[v.strategy.eq('S5_LOCAL')][['target','threshold','treat_all','treat_none','n_f4']],on=['target','threshold'],validate='one_to_one')
 require(a[['delta_7_minus_5_x1000','delta_10_minus_5_x1000']].min().min()>Y_B[0] and a[['delta_7_minus_5_x1000','delta_10_minus_5_x1000']].max().max()<Y_B[1],'Difference outside plotting range')
 return d,v,a

def load(root,inspect=False):
 frames={};hashes={}
 for k,(rel,expected) in SOURCES.items():
  p=root/rel;require(p.is_file(),f'Missing frozen source {rel}');h=sha(p);require(h==expected,f'Frozen hash mismatch {rel}: {h}');hashes[rel]=h
  raw=pd.read_csv(p,float_precision='round_trip');print(f'[SOURCE] {rel} {h}');print(f'[SCHEMA] {k}: {list(raw.columns)}')
  if not inspect:
   a=normalize(raw);a['source_relative_path']=rel;a['source_sha256']=h;frames[k]=a
 if inspect:return None,None,None,hashes
 old,new=frames['historical'],frames['corrected'];require(len(old)==480 and len(new)==192,'Expected 480 historical and 192 corrected rows')
 require(new.target.eq('US2021_2023').all(),'Correction contains unexpected period')
 require(set(old[old.target.eq('US2021_2023')][KEYS].itertuples(index=False,name=None))==set(new[KEYS].itertuples(index=False,name=None)),'Corrected keys mismatch historical latest US')
 d,v,a=validate(pd.concat([old[~old.target.eq('US2021_2023')],new],ignore_index=True));return d,v,a,hashes

def draw(a,folder,preview=False):
 available={f.name for f in font_manager.fontManager.ttflist};font=next((x for x in ['Arial','Liberation Sans','Arimo','DejaVu Sans'] if x in available),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':8,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#87919D','axes.linewidth':.6,'axes.labelcolor':'#303439','xtick.color':'#303439','ytick.color':'#303439','text.color':'#303439','legend.frameon':False})
 fig,axes=plt.subplots(2,2,figsize=tuple(x/25.4 for x in FIG_MM),sharex=True,sharey=True,facecolor='white')
 fig.subplots_adjust(left=.105,right=.982,top=.92,bottom=.215,wspace=.16,hspace=.43)
 titles=[t.replace('\n',' ') for t in TITLES];nd=0
 for j,(t,ax) in enumerate(zip(TARGETS,axes.flat)):
  g=a[a.target.eq(t)].sort_values('threshold');x=g.threshold.to_numpy();require(len(g)==16 and np.allclose(x,GRID,atol=1e-12,rtol=0),'Missing plotting threshold')
  ax.set_title(titles[j],fontsize=8.3,fontweight='bold',pad=8)
  ax.text(-.13,1.10,chr(65+j),transform=ax.transAxes,fontsize=11,weight='bold',va='center')
  ax.axhline(0,color='#687482',lw=.8,zorder=2);ax.grid(axis='y',lw=.5,color='#E3E7ED');ax.set_axisbelow(True)
  ax.axvline(.20,color='#B6BFCC',lw=.65,ls=(0,(1,2)),zorder=1)
  for k,col in enumerate(['delta_7_minus_5_x1000','delta_10_minus_5_x1000']):
   y=g[col].to_numpy();offset=[-.0095,.0095][k]
   bars=ax.bar(x+offset,y,width=.017,color=COLORS[k+1],edgecolor='none',zorder=3)
   require(np.array_equal(np.array([b.get_height() for b in bars]),y),'Bar heights differ from source')
   require(np.allclose([b.get_x()+b.get_width()/2-offset for b in bars],x,atol=1e-12,rtol=0),'Bar thresholds differ from source');nd+=len(y)
  ax.set_xlim(.0225,.8275);ax.set_ylim(*Y_B);ax.set_yticks([-15,-10,-5,0,5,10]);ax.set_xticks(GRID,[f'{p:.2f}' for p in GRID]);ax.tick_params(length=2.5,labelsize=7.5,pad=2)
  ax.tick_params(axis='x',labelbottom=True,labelsize=6.6,pad=2)
  for tick in ax.get_xticklabels():
   tick.set_rotation(60);tick.set_ha('center');tick.set_va('top')
   if tick.get_text()=='0.20':tick.set_fontweight('bold')
 fig.text(.022,.565,'Net benefit difference (×1,000)',rotation=90,ha='center',va='center',fontsize=8.6)
 fig.text(.544,.113,'Threshold probability',ha='center',fontsize=8.7)
 fig.legend(handles=[Patch(facecolor=c,label=l) for c,l in zip(COLORS[1:],['7 − 5 predictors','10 − 5 predictors'])]+[Line2D([],[],color='#929EAD',lw=.8,ls=(0,(1,2)),label='Illustrative threshold (0.20)')],loc='center',bbox_to_anchor=(.544,.049),ncol=3,fontsize=7.5,handlelength=1.8,columnspacing=1.4)
 require(nd==128,'Incorrect number of bars')
 fig.canvas.draw();renderer=fig.canvas.get_renderer()
 for txt in [*fig.texts,*[t for ax in axes.flat for t in [ax.title,*ax.texts,*ax.get_xticklabels(),*ax.get_yticklabels()]]]:
  if txt.get_visible() and txt.get_text():
   bb=txt.get_window_extent(renderer);require(bb.x0>=-1 and bb.x1<=fig.bbox.width+1 and bb.y0>=-1 and bb.y1<=fig.bbox.height+1,f'Clipped text: {txt.get_text()}')
 for ax in axes.flat:
  ticks=ax.get_xticklabels();require(len(ticks)==16 and [t.get_text() for t in ticks]==[f'{p:.2f}' for p in GRID],'Missing threshold labels')
  require(np.allclose(ax.get_xticks(),GRID,atol=1e-12,rtol=0),'Threshold tick mismatch')
  bounds=[t.get_window_extent(renderer) for t in ticks];require(all(not b.overlaps(c) for b,c in zip(bounds,bounds[1:])),'Threshold labels overlap')
 for legend in fig.legends:
  bb=legend.get_window_extent(renderer);require(bb.x0>=0 and bb.x1<=fig.bbox.width and bb.y0>=0 and bb.y1<=fig.bbox.height,'Legend clipped')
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
 with tempfile.TemporaryDirectory(prefix='.figs05_commit_',dir=root/BASE) as temp:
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
 d,v,a,hashes=load(root,args.inspect)
 if args.inspect:return
 print('[PASS] 480 integrated DCA records; 192 native estimates; 64 threshold-population groups; 128 descriptive net-benefit differences; source hashes, reference strategies and supplementary digest agree.')
 for r in a[a.threshold.eq(.2)].itertuples():print(f'{r.target}: net benefit at 0.20 = {r.S5_LOCAL:.8f}, {r.S7_LOCAL:.8f}, {r.S10_LOCAL:.8f}; test all {r.treat_all:.8f}')
 if args.check:print('[PASS] Read-only check; no outputs changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ('pdf','svg','png','tiff')}
 output.update({f'{NAME}_All_DCA.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_All_DCA.csv',f'{NAME}_Native_DCA.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Native_DCA.csv',f'{NAME}_Net_Benefit_Differences.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Net_Benefit_Differences.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
 require(args.replace or not any((root/r).exists() for r in output.values()),'Existing outputs; use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs05_render_',dir=root/BASE) as tmp:
  f=Path(tmp);font=draw(a,f);d.sort_values(KEYS).to_csv(f/f'{NAME}_All_DCA.csv',index=False,float_format='%.17g');v.sort_values(KEYS).to_csv(f/f'{NAME}_Native_DCA.csv',index=False,float_format='%.17g');a.sort_values(['target','threshold']).to_csv(f/f'{NAME}_Net_Benefit_Differences.csv',index=False,float_format='%.17g');(f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
  qc={'status':'PASS','integrated_rows':len(d),'native_rows':len(v),'threshold_population_groups':len(a),'displayed_differences':2*len(a),'layout':'2 × 2; diverging grouped bars; 128 descriptive differences','absolute_dca_displayed':False,'absolute_dca_retained_in_source_data':True,'thresholds':GRID.tolist(),'threshold_illustration':.2,'threshold_illustration_role':'illustrative absolute probability threshold; not a primary confirmatory threshold or testing capacity','all_16_threshold_labels_per_panel':True,'threshold_label_rotation_degrees':60,'threshold_label_overlap_checked':True,'difference_scale':1000,'difference_definition':['S7 minus S5','S10 minus S5'],'bar_offsets_probability':[-.0095,.0095],'bar_width_probability':.017,'difference_y_limits':list(Y_B),'figure_mm':list(FIG_MM),'latest_us_corrected':True,'test_all_prevalence_identity_checked':True,'no_unestimated_ci_displayed':True,'supplementary_data_digest':digest(d),'source_hashes':hashes,'font':font,'publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'};(f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{'path':str(r),'sha256':sha(f/k)} for k,r in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during render')
  mapping=[(f/k,root/r) for k,r in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S5 published; audited sources unchanged.')
 for r in output.values():print(r)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
