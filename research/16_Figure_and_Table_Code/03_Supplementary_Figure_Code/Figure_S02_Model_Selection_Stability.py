#!/usr/bin/env python3
"""Supplementary Figure S2: conditional model-selection stability. No model fitting or raw-data modification."""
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

NAME='Figure_S02'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S02_Model_Selection_Stability.py')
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

def load_rank(root,inspect=False):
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

def publish(root,mapping):
 with tempfile.TemporaryDirectory(prefix='.figs02_commit_',dir=root/BASE) as temp:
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

STABILITY={
 'KR':(KR/'Stage16_20261117T083025745168Z/Winner_Stability.csv','556a45ef80446ee79efa0b4680a0ff61053cc2140126a332b7a2d320f4a88587'),
 'US':(US/'Stage23_20261118T114530_223474Z/US_PSU_Rank_Stability.csv','ae2bc3e638a0850336e31423ade387e227fcb8e8fb735384337985f3291a69da'),
 'US_summary':(US/'Stage23_20261118T114530_223474Z/US_Winner_Stability.csv','1271031467dde387cb550e384f13eb26af6b2bda0dc133a5c2904430a1f28a66'),
 'US_draws':(US/'Stage23_20261118T114530_223474Z/US_PSU_Bootstrap_Winner_Draws.csv','447bc1960972de87f0e79daaa16ec50f022256df37afede1ab76bf408409528d')}
CAPTION=('Supplementary Figure S2. Conditional stability of development algorithm selection. '
 'Panels show the frequency with which each of the five highest-ranked candidates in the original survey-weighted out-of-fold Brier ranking attained rank 1 over primary sampling unit resamples, separately by development country and information set. Left column (A, C, E): Korea, 2022–2023; right column (B, D, F): United States, 2011–2014. Rows correspond to five, seven and ten predictors. The five candidates are fixed by their original full-precision Brier ranking and are displayed in descending order of rank-1 frequency, with ties resolved by original rank. The remaining 25 candidates are pooled as Other algorithms and always displayed last. Coloured bars identify the algorithm independently selected using the original development out-of-fold Brier scores; grey bars denote the other candidates and the pooled category. Frequencies are based on 1,000 primary sampling unit bootstrap resamples in each group (all 1,000 valid). '
 'Resampling was conditional on the frozen out-of-fold predictions, without repeating training or hyperparameter selection. Frequencies quantify conditional selection stability, not the probability of external superiority. The full candidate-level records and original rankings accompany this figure.')
KEYS=['country','information_set','method_id']
EXPECTED={('KR','I5'):810,('KR','I7'):500,('KR','I10'):582,('US','I5'):470,('US','I7'):432,('US','I10'):568}
# Verified from the electronic supplement; calculated independently of the original CSVs.
FREQUENCY_DIGEST='c93dbe19f6263c7278d85edea0c2b3056944ad84ccbf1f57b72d8412ffa76a67'

def stability_frames(rank,kr,us,summary,draws):
 require(len(kr)==90 and len(us)==90 and len(summary)==3 and len(draws)==3000,'Unexpected stability record counts')
 for f in (kr,us):
  require(not f.duplicated(['information_set','method_id']).any(),'Duplicate candidate stability keys')
 require(set(summary.information_set)==set(LEVELS) and not summary.information_set.duplicated().any(),'Invalid United States summary keys')
 require(pd.to_numeric(kr.attempted_replicates).eq(1000).all() and pd.to_numeric(kr.valid_replicates).eq(1000).all(),'Korea valid/attempted denominator changed')
 require(pd.to_numeric(summary.bootstrap_repetitions).eq(1000).all(),'United States attempted denominator changed')
 require(parse_eligible(us.resampling_conditional_on_fixed_oof).all(),'United States resampling scope changed')
 require(draws.winner_method_id.isin(IDS).all() and draws.runner_up_method_id.isin(IDS).all(),'Invalid United States bootstrap winner identifiers')
 require(draws.winner_method_id.ne(draws.runner_up_method_id).all(),'Winner and runner-up match')
 require(not draws.duplicated(['information_set','replicate']).any(),'Duplicate United States bootstrap draws')
 for lev in LEVELS:
  g=draws[draws.information_set.eq(lev)];require(len(g)==1000 and set(pd.to_numeric(g.replicate))==set(range(1,1001)),f'Missing United States valid resamples: {lev}')
 a=kr.copy();a['country']='KR';a['frequency']=pd.to_numeric(a.winner_frequency_valid_only);a['count']=pd.to_numeric(a.winner_count);a['valid_replicates']=pd.to_numeric(a.valid_replicates);a['attempted_replicates']=pd.to_numeric(a.attempted_replicates)
 require(np.allclose(a.frequency,a['count']/a.valid_replicates,rtol=0,atol=1e-12),'Korea counts/frequencies mismatch')
 require(np.allclose(a.winner_frequency_all_attempted,a['count']/a.attempted_replicates,rtol=0,atol=1e-12),'Korea attempted frequency mismatch')
 b=us.copy();b['country']='US';b['frequency']=pd.to_numeric(b.psu_resample_winner_frequency);b['valid_replicates']=1000;b['attempted_replicates']=1000
 counts=draws.groupby(['information_set','winner_method_id']).size().to_dict();b['count']=[counts.get((r.information_set,r.method_id),0) for r in b.itertuples()]
 require(np.allclose(b.frequency,b['count']/1000,rtol=0,atol=1e-12),'United States draw frequencies mismatch')
 a['top2_count']=pd.to_numeric(a.top2_count); a['top2_frequency']=a.top2_count/1000
 require(np.allclose(a.top2_frequency,a.top2_frequency_valid_only,rtol=0,atol=1e-12),'Korea top-two frequencies mismatch')
 runners=draws.groupby(['information_set','runner_up_method_id']).size().to_dict();b['top2_count']=[int(r.count)+runners.get((r.information_set,r.method_id),0) for r in b.itertuples()];b['top2_frequency']=b.top2_count/1000
 require(a.groupby('information_set').top2_count.sum().eq(2000).all() and b.groupby('information_set').top2_count.sum().eq(2000).all(),'Top-two counts must total 2,000 per group')
 a['stability_source']=str(STABILITY['KR'][0]);b['stability_source']=str(STABILITY['US'][0]);a['stability_sha256']=STABILITY['KR'][1];b['stability_sha256']=STABILITY['US'][1]
 require(set(a[KEYS].itertuples(index=False,name=None))==set(rank[rank.country.eq('KR')][KEYS].itertuples(index=False,name=None)),'Korea stability keys mismatch')
 require(set(b[KEYS].itertuples(index=False,name=None))==set(rank[rank.country.eq('US')][KEYS].itertuples(index=False,name=None)),'United States stability keys mismatch')
 d=rank.merge(pd.concat([a,b],ignore_index=True),on=KEYS,validate='one_to_one',suffixes=('','_stability'))
 require(len(d)==180,'Incomplete stability join')
 require(np.array_equal(parse_eligible(d.loc[d.country.eq('KR'),'is_original_winner']).to_numpy(),d.loc[d.country.eq('KR'),'selected'].to_numpy()),'Korea original selection mismatch')
 mask=d.country.eq('US');require(np.array_equal(pd.to_numeric(d.loc[mask,'primary_point_estimate_rank']).to_numpy(),d.loc[mask,'rank'].to_numpy()),'United States original rank mismatch')
 for r in summary.itertuples():
  require(r.primary_winner_method_id==WINNERS['US',r.information_set] and abs(float(r.conditional_psu_winner_frequency)-EXPECTED['US',r.information_set]/1000)<1e-12,'United States summary mismatch')
 require(d.frequency.between(0,1).all() and np.allclose(d['count'],np.round(d['count'])),'Invalid frequencies or counts')
 require(d.groupby(['country','information_set'])['count'].sum().eq(1000).all(),'Group counts do not total 1,000')
 require(all(int(r.count)==EXPECTED[r.country,r.information_set] for r in d[d.selected].itertuples()),'Original winner count mismatch')
 digest=hashlib.sha256('\n'.join(f'{r.country},{r.information_set},{r.method_id},{int(r.count)}' for r in d.sort_values(KEYS).itertuples()).encode()).hexdigest()
 require(digest==FREQUENCY_DIGEST,'Winner-frequency digest differs from electronic supplement')
 return d,digest

def aggregate(d):
 rows=[]
 for c in COUNTRIES:
  for l in LEVELS:
   g=d[d.country.eq(c)&d.information_set.eq(l)].sort_values('rank')
   require(len(g)==30 and g['rank'].tolist()==list(range(1,31)),'Invalid ranking for plot')
   top=g.iloc[:5].sort_values(['count','rank'],ascending=[False,True])
   for pos,r in enumerate(top.itertuples(),1):rows.append(dict(country=c,information_set=l,method_id=r.method_id,rank=int(r.rank),display_order=pos,label=LABELS[IDS.index(r.method_id)],count=int(r.count),frequency=float(r.frequency),selected=bool(r.selected),valid_replicates=1000))
   n=int(g.iloc[5:]['count'].sum());rows.append(dict(country=c,information_set=l,method_id='OTHER_25',rank=6,display_order=6,label='Other algorithms (25)',count=n,frequency=n/1000,selected=False,valid_replicates=1000))
 out=pd.DataFrame(rows);require(len(out)==36 and out.groupby(['country','information_set'])['count'].sum().eq(1000).all(),'Displayed frequency totals fail')
 for (c,l),g in out.groupby(['country','information_set'],sort=False):
  require(g.display_order.tolist()==list(range(1,7)) and g.iloc[-1].method_id=='OTHER_25','Others must appear last')
  require(set(g.iloc[:5]['rank'])==set(range(1,6)),'Original top-five membership changed')
  require((np.diff(g.iloc[:5]['count'].to_numpy())<=0).all(),'Individual frequencies not descending')
  require(g.iloc[:5].selected.sum()==1,'Original selected algorithm missing')
 return out

def draw(d,folder,preview=False):
 available={f.name for f in font_manager.fontManager.ttflist};font=next((x for x in ['Arial','Helvetica','Liberation Sans','DejaVu Sans'] if x in available),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':8,'pdf.fonttype':42,'svg.fonttype':'none','savefig.facecolor':'white','axes.spines.top':False,'axes.spines.right':False,'axes.spines.left':False})
 fig=plt.figure(figsize=(180/25.4,155/25.4),facecolor='white');dark='#303439';colors={'I5':'#6286C9','I7':'#9380BF','I10':'#CC83A1'}
 # Two countries side by side, one information set per row. Each panel has an aligned label and plot column.
 lefts=[.035,.53]; ybottoms=[.673,.39,.107]; height=.221
 labelmap={'Restricted cubic spline logistic regression':'Restricted cubic spline\nlogistic regression','Feature Tokenizer + Transformer':'Feature Tokenizer +\nTransformer','Elastic net logistic regression':'Elastic net logistic\nregression','LASSO logistic regression (L1)':'LASSO logistic regression','Ridge logistic regression':'Ridge logistic regression','Small multilayer perceptron':'Small multilayer perceptron'}
 for col,c in enumerate(COUNTRIES):
  fig.text(lefts[col]+.216,.965,'Korea' if c=='KR' else 'United States',ha='center',va='center',weight='bold',fontsize=10,color=dark)
 for i,l in enumerate(LEVELS):
  for j,c in enumerate(COUNTRIES):
   x=lefts[j];y=ybottoms[i]; lab=fig.add_axes([x,y,.232,height]);ax=fig.add_axes([x+.235,y,.221,height]);lab.set_xlim(0,1);lab.set_ylim(5.62,-.62);lab.axis('off')
   g=d[d.country.eq(c)&d.information_set.eq(l)].sort_values('display_order');ax.set_xlim(0,100);ax.set_ylim(5.62,-.62);ax.set_yticks([]);ax.set_xticks([0,25,50,75,100]);ax.tick_params(axis='x',labelsize=6.6,length=2.5,color='#87919D',pad=2);ax.spines['bottom'].set_color('#87919D');ax.spines['bottom'].set_linewidth(.6);ax.grid(axis='x',color='#E6EAF0',linewidth=.45,zorder=0);ax.set_axisbelow(True)
   fig.text(x,y+height+.023,chr(65+i*2+j),ha='left',va='center',weight='bold',fontsize=11,color=dark)
   fig.text(x+.228,y+height+.023,l[1:]+' predictors',ha='center',va='center',fontsize=8.5,weight='bold',color=dark)
   for k,r in enumerate(g.itertuples()):
    label=labelmap.get(r.label,r.label);lab.text(.98,k,label,ha='right',va='center',fontsize=7.0,color=dark,weight='bold' if r.selected else 'normal',linespacing=.88,multialignment='right')
    value=100*r.frequency;colr=colors[l] if r.selected else '#B8C1CC';ax.barh(k,value,height=.52,color=colr,edgecolor='none',zorder=2)
    ax.text(value+1.8,k,f'{value:.1f}',va='center',ha='left',fontsize=7,color=dark,weight='bold' if r.selected else 'normal')
   if i<2:ax.tick_params(labelbottom=False)
   require(g.iloc[-1].method_id=='OTHER_25' and (np.diff(g.iloc[:5]['count'].to_numpy())<=0).all(),'Invalid visual order')
   require(len(ax.patches)==6 and np.allclose([q.get_width() for q in ax.patches],g.frequency*100),'Rendered bar mismatch')
 fig.text(.5,.057,'Resamples ranked first (%)',ha='center',va='center',fontsize=8.6,color=dark)
 from matplotlib.patches import Patch
 handles=[Patch(facecolor=colors[l],label=l[1:]+' predictors: selected') for l in LEVELS]+[Patch(facecolor='#B8C1CC',label='Other candidates')]
 fig.legend(handles=handles,loc='center',bbox_to_anchor=(.5,.021),ncol=4,fontsize=6.8,frameon=False,handlelength=1.25,handletextpad=.35,columnspacing=.8)
 fig.canvas.draw();renderer=fig.canvas.get_renderer()
 for ax in fig.axes:
  for t in ax.texts:
   bb=t.get_window_extent(renderer);require(bb.x0>=0 and bb.x1<=fig.bbox.x1 and bb.y0>=0 and bb.y1<=fig.bbox.y1,'Text outside figure')
  # Compare the label bounding-box centre with its matching bar centre in display coordinates.
 for lab,ax in zip(fig.axes[::2],fig.axes[1::2]):
  for k,(t,bar) in enumerate(zip(lab.texts,ax.patches)):
   bb=t.get_window_extent(renderer);cy=ax.transData.transform((0,bar.get_y()+bar.get_height()/2))[1]
   require(abs((bb.y0+bb.y1)/2-cy)<1.0,'Label/bar vertical centres differ')
 if preview:fig.savefig(folder/f'{NAME}_Layout.png',dpi=200)
 else:
  for ext in ('svg','pdf','png','tiff'):
   kw={'dpi':600} if ext in ('png','tiff') else {}
   if ext=='tiff':kw['pil_kwargs']={'compression':'tiff_lzw'}
   fig.savefig(folder/f'{NAME}.{ext}',**kw)
  for ext in ('png','tiff'):
   with Image.open(folder/f'{NAME}.{ext}') as im:
    require(abs(im.width-180/25.4*600)<2 and abs(im.height-155/25.4*600)<2,'Unexpected raster size');require(all(abs(x-600)<1 for x in im.info.get('dpi',(0,0))),'Invalid DPI');im.verify()
 plt.close(fig);return font

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--inspect',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');args=p.parse_args();root=args.root.resolve()
 rank,rd,hashes=load_rank(root,args.inspect);frames={}
 for k,(rel,h) in STABILITY.items():
  f=root/rel;require(f.is_file(),f'Missing audited stability file: {rel}');require(sha(f)==h,f'Stability source hash mismatch: {rel}');frames[k]=pd.read_csv(f,float_precision='round_trip');require(sha(f)==h,'Source changed while reading');hashes[str(rel)]=h;print(f'[SOURCE] {rel} {h}')
  if args.inspect:print(f'[SCHEMA] {k}: {list(frames[k].columns)}')
 if args.inspect:return
 d,fd=stability_frames(rank,frames['KR'],frames['US'],frames['US_summary'],frames['US_draws']);v=aggregate(d)
 print('[PASS] 180 original ranks and conditional winner frequencies; 3,000 US bootstrap draws; 6 groups of 1,000 valid resamples; 36 displayed bars; complete frequency and rank digests agree.')
 for r in d[d.selected].itertuples():print(r.country,r.information_set,r.method_id,f'{100*r.frequency:.1f}%')
 if args.check:print('[PASS] Read-only check; no outputs changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ('pdf','svg','png','tiff')}
 output.update({f'{NAME}_Candidate_Stability.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Candidate_Stability.csv',f'{NAME}_Displayed_Frequencies.csv':BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_Displayed_Frequencies.csv',f'{NAME}_Caption.txt':BASE/'06_Figure_Legends'/f'{NAME}_Caption.txt',f'{NAME}_QC_Report.json':BASE/'07_Figure_Quality_Reports'/f'{NAME}_QC_Report.json',f'{NAME}_Manifest.json':BASE/'08_Figure_Table_Manifest'/f'{NAME}_Manifest.json'})
 require(args.replace or not any((root/r).exists() for r in output.values()),'Existing outputs; use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing script; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs02_render_',dir=root/BASE) as tmp:
  f=Path(tmp);font=draw(v,f);d.to_csv(f/f'{NAME}_Candidate_Stability.csv',index=False,float_format='%.17g');v.to_csv(f/f'{NAME}_Displayed_Frequencies.csv',index=False,float_format='%.17g');(f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8')
  qc={'status':'PASS','n_candidates':180,'n_displayed_bars':36,'top_two_counts_verified':True,'display_order':'descending rank-1 frequency among original top five; ties by original rank; pooled others last','label_vertical_alignment_verified':True,'us_draws':3000,'valid_resamples_per_group':1000,'rank_digest':rd,'frequency_digest':fd,'source_hashes':hashes,'font':font,'publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'};(f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{'path':str(r),'sha256':sha(f/k)} for k,r in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during render')
  mapping=[(f/k,root/r) for k,r in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S2 published; audited sources unchanged.')
 for r in output.values():print(r)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as e:raise SystemExit('[STOP] '+str(e))
