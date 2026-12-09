#!/usr/bin/env python3
"""Supplementary Figure S1: audited development rankings. No model fitting or raw-data modification."""
import argparse, hashlib, json, os, shutil, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.patches import Rectangle
from PIL import Image

NAME='Figure_S01'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S01_Development_Performance_of_Candidate_Algorithms.py')
KR=Path('05_Modeling_and_Validation/01_Korea_Experiments')
US=Path('05_Modeling_and_Validation/02_US_Experiments')
SOURCES={
 'registry':(KR/'Stage12_20261116T103638_549956Z/KR_Model_Registry.csv','1c956a8aef9315cc6693060629a95dcd01f778672cb271e87ef5337b050017ab'),
 'I5':(KR/'Stage13_20261116T124559_774436Z/KR_I5_Thirty_Model_Status.csv','53508bed5a184363ae4f22b374a2c6827d2bb8fb82430bd93d45bdda906d606f'),
 'I7':(KR/'Stage14_20261116T160727_292441Z/KR_I7_Thirty_Model_Status.csv','40d0341a853462bb599358a27a30e7c9789b402410c5be6ed686b93431dae730'),
 'I10':(KR/'Stage15_20261117T044605_373246Z/KR_I10_Thirty_Model_Status.csv','f0f64ab4395d5d15d60956d4b63782c3f042c818ac6085538ea05c12c722da5a'),
 'US':(US/'Stage23_20261118T114530_223474Z/US_All_90_Methods_Scores.csv','b829bb6569711697665acd85ecd946140bf47039d436a203f04a134f1c286dea')}
LEVELS=['I5','I7','I10']; COUNTRIES=['KR','US']; IDS=[f'M{i:02d}' for i in range(1,31)]
# Rank-key digest is independently derived from the final electronic supplementary data (M02).
# This is an audit reference, NOT the source used to populate the figure.
RANK_DIGEST='88c76d3ca34b518da2652864684129b915e69990cb1dcacf27cb63364c159fd7'
WINNERS={('KR','I5'):'M29',('KR','I7'):'M24',('KR','I10'):'M29',**{('US',x):'M03' for x in LEVELS}}
# Readable, unambiguous display forms of registry algorithm names; IDs retain exact identities.
LABELS=['Logistic regression','Ridge logistic regression','Elastic net logistic regression','Restricted cubic spline logistic regression','Generalized additive model','Explainable boosting machine','Classification and regression tree','Bagging','Random forest','Extremely randomized trees','AdaBoost','Histogram gradient boosting','XGBoost','LightGBM','CatBoost','NGBoost','Linear support vector machine','Radial basis function support vector machine','K-nearest neighbors','Linear discriminant analysis','Small multilayer perceptron','RealMLP','TabM','Feature Tokenizer + Transformer','LASSO logistic regression (L1)','Weighted Gaussian naive Bayes','Shrinkage quadratic discriminant analysis','TabR','AutoGluon','FLAML']
CAPTION=('Supplementary Figure S1. Development performance of candidate algorithms. '
 'Ranks of 30 candidate algorithms based on survey-weighted out-of-fold Brier scores in the Korean (A; 2022–2023) and United States (B; 2011–2014) development populations, separately for information sets containing five, seven and ten predictors. '
 'Rank 1 denotes the lowest development Brier score within the respective country and information set. Cells show ranks, not absolute Brier scores; the common colour scale therefore represents relative within-set ordering. Dark outlines identify the six independently selected strategies; adjacent selected cells within a country are enclosed by one continuous outline. Gray cells denote ineligible candidates if present; they are not assigned worst ranks. All 180 tasks in the audited release were eligible. '
 'The registry identifiers M01–M30 identify the same candidate algorithms across panels. Rankings use the original full-precision scores; no ranking is based on rounded values. '
 'These development rankings describe model selection and do not establish statistically superior algorithms or external screening performance. Full-precision scores and training-weight information are retained in the accompanying electronic source data.')

def require(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def field(df, options, name):
 hits=[x for x in options if x in df.columns]
 require(len(hits)>0,f'Missing {name}; observed columns: {list(df.columns)}')
 # If more than one explicitly supported field exists, require agreement before choosing.
 if len(hits)>1:
  for x in hits[1:]:
   a,b=df[hits[0]],df[x]
   try: same=np.allclose(pd.to_numeric(a),pd.to_numeric(b),rtol=0,atol=1e-12,equal_nan=True)
   except (ValueError,TypeError): same=a.astype(str).str.strip().equals(b.astype(str).str.strip())
   require(same,f'Ambiguous {name} columns: {hits}')
 return hits[0]
def parse_eligible(v):
 s=v.astype(str).str.strip().str.lower(); require(s.isin(['true','false','1','0','yes','no']).all(),'Unrecognized eligibility flag');return s.isin(['true','1','yes'])
def normalize(raw,country,level,src,hashval):
 idcol=field(raw,['method_id','algorithm_id'],'method identifier')
 # Korean Stage13–15 status tables use an information-set-specific score field.
 # Only accept the field corresponding to the expected information set.
 score_options=['weighted_oof_brier','best_weighted_oof_brier','oof_weighted_brier','oof_brier_weighted','weighted_oof_brier_full_precision','best_oof_weighted_brier','weighted_brier_oof','brier_weighted_oof']
 if country=='KR':
  require(level in LEVELS,'Missing expected Korean information set')
  score_options.insert(0,f'{level}_oof_weighted_brier')
 scorecol=field(raw,score_options,'weighted out-of-fold Brier score')
 print(f'[SCHEMA PASS] {country} {level or "all sets"}: {scorecol}')
 eligcol=field(raw,['selection_eligible','eligible_for_selection','selection_eligibility','eligible_for_stage16','eligible_for_stage23'],'selection eligibility')
 r=pd.DataFrame({'country':country,'information_set':level if level else raw[field(raw,['information_set'],'information set')], 'method_id':raw[idcol].astype(str),'weighted_oof_brier':pd.to_numeric(raw[scorecol],errors='coerce'),'selection_eligible':parse_eligible(raw[eligcol]),'source_relative_path':str(src),'source_sha256':hashval,'score_field':scorecol,'eligibility_field':eligcol})
 for c in ['status','training_weight_modes','training_weight_mode','official_method_name','method_name']:
  if c in raw: r[c]=raw[c]
 return r

def validate(d):
 from itertools import product
 keys=['country','information_set','method_id']
 require(len(d)==180 and len(d.drop_duplicates(keys))==180 and set(d[keys].itertuples(index=False,name=None))==set(product(COUNTRIES,LEVELS,IDS)),'Expected all 180 unique candidate keys')
 d=d.copy(); d['rank']=np.nan; d['selected']=False
 for (c,l),g in d.groupby(['country','information_set']):
  eligible=g[g.selection_eligible]
  require(len(eligible)==30,'Frozen release expected 30 eligible candidates per country/information set')
  v=eligible.weighted_oof_brier.to_numpy();require(np.isfinite(v).all() and ((v>=0)&(v<=1)).all(),'Invalid eligible score')
  order=eligible.sort_values('weighted_oof_brier');require((np.diff(order.weighted_oof_brier.to_numpy())>1e-12).all(),'Near tie: consult original selection tie protocol; no automatic ranking')
  d.loc[order.index,'rank']=np.arange(1,31);d.loc[order.index[0],'selected']=True
  require(order.iloc[0].method_id==WINNERS[c,l],f'Unexpected selected algorithm {c} {l}')
 d=d.sort_values(keys).reset_index(drop=True);d['rank']=d['rank'].astype(int)
 digest=hashlib.sha256('\n'.join(f'{r.country},{r.information_set},{r.method_id},{int(r.rank)}' for r in d.itertuples()).encode()).hexdigest()
 require(digest==RANK_DIGEST,'180-rank digest differs from final electronic supplement; stop before publishing')
 return d,digest

def load(root,inspect=False):
 frames={}; hashes={}
 for key,(rel,expected) in SOURCES.items():
  p=root/rel;require(p.is_file(),f'Missing audited source: {rel}');h=sha(p);require(h==expected,f'Source hash mismatch {rel}: {h}');raw=pd.read_csv(p,float_precision='round_trip');require(sha(p)==h,'Source changed during read');frames[key]=raw;hashes[str(rel)]=h
  print(f'[SOURCE] {rel} {h}')
  if inspect: print(f'[SCHEMA] {key}: {list(raw.columns)}')
 if inspect: return None,None,hashes
 registry=frames['registry']; idcol=field(registry,['method_id','algorithm_id'],'registry ID'); namecol=field(registry,['official_method_name','algorithm_name','method_name'],'registry name')
 require(len(registry)==30 and set(registry[idcol])==set(IDS),'Registry does not match 30 candidate identifiers')
 names=registry.set_index(idcol)[namecol].to_dict()
 d=pd.concat([normalize(frames[k],'KR',k,*SOURCES[k]) for k in LEVELS]+[normalize(frames['US'],'US',None,*SOURCES['US'])],ignore_index=True)
 d,digest=validate(d);d['registry_name']=d.method_id.map(names);d['display_name']=d.method_id.map(dict(zip(IDS,LABELS)))
 return d,digest,hashes

def draw(d,folder,preview=False):
 available={f.name for f in font_manager.fontManager.ttflist};font=next((x for x in ['Arial','Helvetica','Liberation Sans','DejaVu Sans'] if x in available),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':8.3,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white'})
 dark='#303439'; cmap=LinearSegmentedColormap.from_list('rank',['#486BAA','#8199CF','#B4B1D9','#DDD4E5','#F6EDF0']);norm=Normalize(1,30)
 fig=plt.figure(figsize=(180/25.4,209/25.4),facecolor='white')
 # Shared registry column prevents repetition; identical aligned heatmap rows in both panels.
 label=fig.add_axes([.023,.112,.385,.79]); a=fig.add_axes([.425,.112,.264,.79]); b=fig.add_axes([.708,.112,.264,.79]); label.set_xlim(0,1);label.set_ylim(29.5,-.5);label.axis('off')
 for i,(mid,n) in enumerate(zip(IDS,LABELS)):
  label.text(.015,i,mid,va='center',ha='left',fontsize=7.7,color='#65707D')
  label.text(.17,i,n,va='center',ha='left',fontsize=7.7,color=dark)
 label.text(.015,1.075,'Algorithm',transform=label.transAxes,ha='left',va='center',weight='bold',fontsize=9,color=dark)
 for ax,c,title,panel in [(a,'KR','Korea','A'),(b,'US','United States','B')]:
  matrix=d[d.country.eq(c)].pivot(index='method_id',columns='information_set',values='rank').loc[IDS,LEVELS].to_numpy(float)
  ax.imshow(matrix,aspect='auto',cmap=cmap,norm=norm,interpolation='none')
  ax.set_xticks([0,1,2],['5 predictors','7 predictors','10 predictors'],fontsize=7.4);ax.xaxis.tick_top();ax.tick_params(axis='x',length=0,pad=5);ax.set_yticks([])
  ax.set_xticks(np.arange(-.5,3,1),minor=True);ax.set_yticks(np.arange(-.5,30,1),minor=True);ax.grid(which='minor',color='white',lw=.65);ax.tick_params(which='minor',length=0)
  for sp in ax.spines.values():sp.set_visible(False)
  selected=d[d.country.eq(c)].pivot(index='method_id',columns='information_set',values='selected').loc[IDS,LEVELS].to_numpy(bool)
  require(np.array_equal(selected,matrix==1),'Selected cells do not match audited rank-one cells')
  covered=np.zeros_like(selected); numeric_text=[]
  def luminance(rgb):
   q=np.asarray(rgb[:3]); q=np.where(q<=.04045,q/12.92,((q+.055)/1.055)**2.4)
   return float(q@np.array([.2126,.7152,.0722]))
  for i in range(30):
   for j in range(3):
    v=matrix[i,j]; lum=luminance(cmap(norm(v)))
    # Keep bold white labels on the dark-blue band; switch to near-black
    # on lighter blue/lavender cells where white becomes difficult to read.
    contrast_white=1.05/(lum+.05)
    use_white=contrast_white>=3.0
    col='white' if use_white else '#1F1F1F'
    numeric_text.append(ax.text(j,i,f'{int(v)}',ha='center',va='center',fontsize=8.2 if use_white else 8.0,color=col,weight='bold' if use_white else 'normal'))
   # Merge contiguous selections only within the same country and algorithm row.
   js=np.flatnonzero(selected[i]); runs=np.split(js,np.where(np.diff(js)>1)[0]+1) if len(js) else []
   for run in runs:
    left,right=int(run[0]),int(run[-1]); covered[i,left:right+1]=True
    ax.add_patch(Rectangle((left-.46,i-.46),right-left+.92,.92,fill=False,edgecolor='#27364D',linewidth=1.55,zorder=5))
  panel_label=ax.text(.0,1.075,panel,transform=ax.transAxes,ha='left',va='center',weight='bold',fontsize=11,color=dark)
  # The title has its own anchor, independent of the panel letter and column labels.
  country_title=ax.text(.5,1.075,title,transform=ax.transAxes,ha='center',va='center',weight='bold',fontsize=9.8,color=dark)
  require(np.array_equal(matrix,ax.images[0].get_array()),'Rank rendering mismatch')
  require(np.array_equal(covered,selected) and covered.sum()==3,'Selected-cell outline coverage mismatch')
  require(len(ax.patches)==(3 if c=='KR' else 1),'Unexpected number of contiguous selection outlines')
  fig.canvas.draw(); renderer=fig.canvas.get_renderer()
  box=ax.get_window_extent(renderer); tb=country_title.get_window_extent(renderer)
  require(abs((tb.x0+tb.x1)/2-(box.x0+box.x1)/2)<.5,'Country title not centred over its three columns')
  require(all(t.get_fontweight()=='bold' for t in numeric_text if t.get_color()=='white'),'White rank labels must be bold')
  require(all(t.get_ha()=='center' and t.get_va()=='center' for t in numeric_text),'Rank label alignment mismatch')
 cax=fig.add_axes([.425,.067,.42,.014]);cb=fig.colorbar(matplotlib.cm.ScalarMappable(norm=norm,cmap=cmap),cax=cax,orientation='horizontal',ticks=[1,5,10,15,20,25,30]);cb.outline.set_visible(False);cb.ax.tick_params(labelsize=7.5,length=2,pad=2);cb.set_label('Within-information-set Brier rank',fontsize=8.2,labelpad=3)
 fig.add_artist(Rectangle((.025,.058),.021,.018,transform=fig.transFigure,fill=False,edgecolor='#27364D',linewidth=1.4));fig.text(.054,.067,'Selected algorithm',va='center',fontsize=8,color=dark)
 fig.canvas.draw(); renderer=fig.canvas.get_renderer(); # ensure row names stay in the reserved shared label column
 right=max(t.get_window_extent(renderer).x1 for t in label.texts);require(right<a.get_window_extent(renderer).x0,'Algorithm labels overlap heatmap')
 if preview:fig.savefig(folder/f'{NAME}_Layout.png',dpi=200)
 else:
  for ext in ('svg','pdf','png','tiff'):
   kw={'dpi':600} if ext in ('png','tiff') else {}
   if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
   fig.savefig(folder/f'{NAME}.{ext}',**kw)
  for ext in ('png','tiff'):
   with Image.open(folder/f'{NAME}.{ext}') as im:
    require(abs(im.width-4252)<=2 and abs(im.height-4937)<=2,'Unexpected raster size');require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Invalid DPI');im.verify()
 plt.close(fig);return font

def publish(root,mapping):
 with tempfile.TemporaryDirectory(prefix='.figs01_commit_',dir=root/BASE) as temp:
  tx=Path(temp); backups={}; prepared={}; changed=[]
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
 d,digest,hashes=load(root,args.inspect)
 if args.inspect:return
 print('[PASS] 180 candidate tasks; 6 complete rankings; 6 selected strategies; full-precision rank digest matches electronic supplement.')
 for c,l in WINNERS:print(c,l,WINNERS[c,l])
 if args.check:print('[PASS] Read-only check; no outputs changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ('pdf','svg','png','tiff')}
 output.update({f'{NAME}_Source_Data.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Source_Data.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
 require(args.replace or not any((root/p).exists() for p in output.values()),'Existing outputs; use --replace')
 require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs01_render_',dir=root/BASE) as tmp:
  folder=Path(tmp);font=draw(d,folder);d.to_csv(folder/f'{NAME}_Source_Data.csv',index=False,float_format='%.17g');(folder/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
  qc={'status':'PASS','n_candidates':180,'n_selected':6,'rank_digest':digest,'source_hashes':hashes,'font':font,'checks':['complete candidate keys','full-precision ranking','no near ties','selected strategy identities','rank digest','rendered rank matrix and exact selected-cell coverage','contiguous selected outlines (three Korea, one United States)','country heading geometric centre','bold white rank labels','label bounds','600 DPI'],'publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'}
  (folder/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{ 'path':str(v),'sha256':sha(folder/k)} for k,v in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (folder/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
  require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during render')
  mapping=[(folder/k,root/v) for k,v in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S1 published; audited sources unchanged.')
 for v in output.values():print(v)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
