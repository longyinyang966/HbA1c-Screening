#!/usr/bin/env python3
"""Supplementary Figure S6. Audited predictor contributions and sensitivity analyses."""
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
NAME='Figure_S06'
BASE=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S06_Predictor_Contributions_and_Sensitivity_Analyses.py')
SOURCES={
 'shap':('07_Statistical_Results/Stage38A/Stage38A_20261121T004949_644299Z/SHAP_Global_Probability_Contribution.csv','11fc0d512b78c8a92246396345879c81ae562290a5a9a629f65a178c51512048'),
 'permutation':('07_Statistical_Results/Stage38A/Stage38A_20261121T004949_644299Z/Grouped_Permutation_Importance.csv','4567c40f260391328c37af7ef98c203cfe6487b517bc7774113acf00b0416943'),
 'subgroup':('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Health_Equity_Subgroup_Metrics.csv','438006f41c499596416f0766069d1f29222e99415768b3909c4fdf60eeb4ba34'),
 'matched':('07_Statistical_Results/Stage38B/Evaluation_Recovery_R4/Stage38B_R4_20261121T060618_258933Z/I3_and_Original_Performance_F4.csv','f508f8e80e96e622990826cb78cf5f239f9e237df4422b8883c0696c58bc353b')}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
TITLES=['Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']
N=dict(zip(TARGETS,[4369,3993,5887,4572]))
PAIR=[TARGETS[0],TARGETS[-1]]
LEVELS=[5,7,10];COLORS=['#6286C9','#9380BF','#CC83A1'];MARKERS=['o','^','s'];FIG_MM=(180,142)
FEATURES={'I5_age_years':'Age','I5_female':'Sex','I5_bmi_kg_m2':'Body mass index','I5_waist_cm':'Waist circumference','I5_current_smoker':'Current smoking','I7_education_3level':'Education','I7_hypertension_history':'Hypertension history','I10_sbp_mmHg':'Systolic blood pressure','I10_dbp_mmHg':'Diastolic blood pressure','I10_sedentary_min_day':'Sedentary time'}
GROUPS={'age':'Age','sex':'Sex','adiposity_BMI_waist':'Adiposity','smoking':'Current smoking','education':'Education','hypertension_history':'Hypertension history','measured_BP_SBP_DBP':'Blood pressure','sedentary':'Sedentary time'}
SH='mean_abs_SHAP_probability_weighted_F4';PE='mean_delta_weighted_brier';AGE='global20_selection_share';AGE_GROUPS=['<40','40-59','>=60']
CAPTION='Supplementary Figure S6. Core predictor attribution and incremental Brier performance. (A) Relative composition of survey-weighted mean absolute Shapley additive explanations (SHAP) on the final frozen positive-class probability scale, for the native five-, seven- and ten-predictor strategies in Korea 2024 and the United States 2021–2023. Each feature magnitude is divided by the sum of magnitudes within its strategy; the four components are age, body mass index, waist circumference, and all other included predictors. Core share is the sum of the first three components. (B) Five largest mean absolute SHAP magnitudes for the native ten-predictor strategy in the same two populations, expressed as a percentage of its total mean absolute SHAP magnitude and ranked within each population. Colours in A and B identify the same features and other predictors. The Korean strategies use AutoGluon (five and ten predictors) and Feature Tokenizer + Transformer (seven predictors); the United States strategies use elastic net logistic regression. (C) Observed paired Brier differences, multiplied by 1,000, calculated as the Brier score of the same-algorithm three-predictor refit minus that of the original five-, seven- or ten-predictor strategy in each of the four temporal evaluation populations on the same F4 domain. Positive values favour the original expanded strategy. All 12 comparisons are descriptive point estimates; design-based confidence intervals were not estimated. Attribution was evaluated in the two populations shown in A and B; no attribution estimates from other periods are implied. Relative SHAP magnitudes describe model attribution, not explained variance, unique information or causal effects. Full SHAP and grouped permutation estimates, age-specific testing allocation, and matched performance estimates remain in the accompanying source data. Outcome: concurrent HbA1c ≥5.7%.'
def require(ok,msg):
 if not ok: raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()

def fields(d,cols):
 require(set(cols)<=set(d),f'Missing columns {set(cols)-set(d)}; observed {list(d.columns)}')
def numeric(d,cols):
 for c in cols:
  d[c]=pd.to_numeric(d[c],errors='raise');require(np.isfinite(d[c]).all(),f'Nonfinite {c}')
def strategy(t,k):return f'S{k}_'+('KR' if t=='KR2024' else 'US')
def validate(frames):
 s,p,g,m=[frames[k].copy() for k in ('shap','permutation','subgroup','matched')]
 fields(s,['target','strategy','feature','n_target_F4',SH]);fields(p,['target','strategy','construct','n_F4','permutations',PE]);fields(g,['target','strategy','dimension','group','status','n_f4','weighted_population_share',AGE]);fields(m,['target','original_strategy','variant','method_id','task_id','feature_count','n','brier'])
 numeric(s,[SH,'n_target_F4']);numeric(p,[PE,'n_F4','permutations']);numeric(m,['n','brier','feature_count'])
 require(len(s)==44 and len(p)==36 and len(g)==168 and len(m)==24,'Unexpected source row counts')
 require((s[SH]>=0).all() and (s[SH]<=1).all(),'Invalid SHAP magnitude');require(p.permutations.eq(8).all(),'Unexpected permutation count');require(m.brier.between(0,1).all(),'Invalid Brier')
 require(not s.duplicated(['target','strategy','feature']).any() and not p.duplicated(['target','strategy','construct']).any(),'Duplicate contribution records')
 for t in PAIR:
  for k in LEVELS:
   a=s[(s.target==t)&(s.strategy==strategy(t,k))];b=p[(p.target==t)&(p.strategy==strategy(t,k))]
   require(set(a.feature)==set(list(FEATURES)[:k]) and a.n_target_F4.eq(N[t]).all(),'SHAP feature or population mismatch')
   require(set(b.construct)==set(list(GROUPS)[:{5:4,7:6,10:8}[k]]) and b.n_F4.eq(N[t]).all(),'Permutation construct or population mismatch')
 age=g[g.target.isin(PAIR)&g.strategy.eq('S5_LOCAL')&g.dimension.eq('age')].copy();numeric(age,[AGE,'weighted_population_share','n_f4']);require(len(age)==6 and age[AGE].between(0,1).all(),'Invalid age allocation');require(age.status.eq('REPORTABLE_DESCRIPTIVE').all(),'Unreportable age group')
 for t in PAIR:
  a=age[age.target==t];require(set(a.group)==set(AGE_GROUPS) and a.n_f4.sum()==N[t],'Age group mismatch');require(abs(a.weighted_population_share.sum()-1)<1e-10 and abs((a[AGE]*a.weighted_population_share).sum()-.2)<1e-10,'Capacity identity fails')
 out=[]
 for t in TARGETS:
  for k in LEVELS:
   a=m[(m.target==t)&(m.original_strategy==strategy(t,k))];require(len(a)==2 and set(a.variant)=={'ORIGINAL','I3_REFIT'} and a.n.eq(N[t]).all(),'Matched pair mismatch');a=a.set_index('variant');o=a.loc['ORIGINAL'];i=a.loc['I3_REFIT'];expected={5:'M29',7:'M24',10:'M29'}[k] if t=='KR2024' else 'M03';require(o.method_id==i.method_id==expected and o.task_id==i.task_id and o.feature_count==k and i.feature_count==3,'Matched algorithm identity fails');out.append(dict(target=t,original_strategy=strategy(t,k),predictors=k,method_id=expected,n=N[t],brier_original=o.brier,brier_i3=i.brier,delta_brier_i3_minus_original=i.brier-o.brier,delta_brier_x1000=1000*(i.brier-o.brier)))
 return s,p,g,m,age,pd.DataFrame(out)
def load(root,inspect=False):
 frames={};hashes={}
 for k,(rel,expected) in SOURCES.items():
  f=root/rel;h=sha(f);require(h==expected,f'Source hash mismatch: {rel}');hashes[rel]=h;print('[SOURCE]',rel,h);frames[k]=pd.read_csv(f);print('[SCHEMA]',k,list(frames[k].columns)) if inspect else None
 return (None,hashes) if inspect else (validate(frames),hashes)
CORE=['I5_age_years','I5_bmi_kg_m2','I5_waist_cm']
CORE_COL=['#4D6588','#9380BF','#CC83A1','#D9DEE5']
CORE_LABEL=['Age','Body mass index','Waist circumference','Other predictors']
def dashboard_data(v):
 s,p,g,m,age,d=v; shares=[];top=[]
 for t in PAIR:
  for k in LEVELS:
   z=s[(s.target==t)&(s.strategy==strategy(t,k))].set_index('feature')[SH]
   require(z.sum()>0,'Zero total attribution'); vals=100*z/z.sum()
   parts=[vals[c] for c in CORE]+[vals.drop(CORE).sum()]
   require(abs(sum(parts)-100)<1e-10,'Attribution share sum mismatch')
   shares.append(dict(target=t,predictors=k,age_share=parts[0],bmi_share=parts[1],waist_share=parts[2],other_share=parts[3],core_share=sum(parts[:3])))
   if k==10:
    for rank,(feature,value) in enumerate(vals.sort_values(ascending=False,kind='stable').head(5).items(),1):
     top.append(dict(target=t,predictors=k,rank=rank,feature=feature,feature_name=FEATURES[feature],mean_abs_SHAP=z[feature],relative_share=value))
 require(len(shares)==6 and len(top)==10,'Dashboard counts mismatch')
 return pd.DataFrame(shares),pd.DataFrame(top)

def draw(v,folder,preview=False):
 s,p,g,m,age,d=v;shares,top=dashboard_data(v)
 font=next((x for x in ['Arial','Liberation Sans','Arimo','DejaVu Sans'] if x in {f.name for f in font_manager.fontManager.ttflist}),'DejaVu Sans')
 plt.rcParams.update({'font.family':font,'font.size':7.5,'pdf.fonttype':42,'svg.fonttype':'none','axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#87919D','axes.linewidth':.6,'axes.labelcolor':'#303439','xtick.color':'#303439','ytick.color':'#303439','text.color':'#303439','legend.frameon':False})
 fig=plt.figure(figsize=tuple(x/25.4 for x in FIG_MM),facecolor='white');axes=[]
 # The attribution block has exactly two evaluated populations, independently of the sensitivity block.
 for x,l,t in [(.025,'A','Core predictor share'),(.54,'B','Leading predictors')]:
  fig.text(x,.965,l,fontsize=11,weight='bold',va='center');fig.text(x+.038,.965,t,fontsize=8.8,weight='bold',va='center')
 fig.text(.325,.920,'Share of mean absolute SHAP (%)',ha='center',fontsize=7.2)
 fig.text(.84,.920,'SHAP share (%), 10 predictors',ha='center',fontsize=7.2)
 fig.text(.175,.892,'Predictors',ha='right',fontsize=6.8)
 fig.text(.505,.892,'Core %',ha='center',fontsize=6.8,weight='bold',color=CORE_COL[0])
 for idx,(t,y) in enumerate(zip(PAIR,[.70,.50])):
  fig.text(.025,y+.09,('Korea\n2024' if idx==0 else 'United States\n2021–2023'),ha='left',va='center',fontsize=7.5,weight='bold',linespacing=1.12)
  A=fig.add_axes([.188,y+.012,.28,.165]);B=fig.add_axes([.765,y+.012,.205,.165]);axes.extend([A,B])
  for ax in (A,B):
   ax.spines['left'].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='x',color='#E5E9EF',lw=.45);ax.tick_params(axis='x',length=2.2,labelsize=7,pad=2);ax.tick_params(axis='y',length=0,labelsize=7,pad=3)
  A.set_xlim(0,100);A.set_xticks([0,25,50,75,100]);A.set_ylim(2.5,-.5);A.set_yticks([0,1,2],['5','7','10'])
  B.set_xlim(0,60);B.set_xticks([0,20,40,60]);B.set_ylim(4.6,-.6);B.set_yticks([])
  for j,k in enumerate(LEVELS):
   z=shares[(shares.target==t)&(shares.predictors==k)].iloc[0];left=0
   for key,color in zip(['age_share','bmi_share','waist_share','other_share'],CORE_COL):
    val=z[key];bars=A.barh(j,val,left=left,height=.53,color=color,edgecolor='white',linewidth=.4,zorder=3);require(np.isclose(bars[0].get_width(),val),'Attribution bar mismatch');left+=val
   A.text(113,j,f'{z.core_share:.1f}',ha='center',va='center',fontsize=7,weight='bold',clip_on=False,color=CORE_COL[0])
  for j,(_,z) in enumerate(top[top.target==t].sort_values('rank').iterrows()):
   col=CORE_COL[CORE.index(z.feature)] if z.feature in CORE else '#A1AAB5';x=z.relative_share
   B.hlines(j,0,x,color=col,lw=1.25,zorder=3);point=B.scatter(x,j,color=col,s=18,edgecolor='white',linewidth=.35,zorder=4);require(np.isclose(point.get_offsets()[0,0],x),'SHAP plotting mismatch')
   B.text(-3,j,z.feature_name,ha='right',va='center',fontsize=7,clip_on=False)
  if idx==0:
   A.tick_params(labelbottom=False);B.tick_params(labelbottom=False)
 fig.legend(handles=[Patch(facecolor=c,label=l) for c,l in zip(CORE_COL,CORE_LABEL)],loc='center',bbox_to_anchor=(.5,.438),ncol=4,fontsize=7,handlelength=1.3,columnspacing=1.35)
 fig.add_artist(Line2D([.025,.97],[.407,.407],transform=fig.transFigure,color='#D9DFE7',lw=.7))
 # Four evaluation populations only where matched sensitivity estimates actually exist.
 fig.text(.025,.378,'C',fontsize=11,weight='bold',va='center');fig.text(.063,.378,'Incremental Brier gain',fontsize=8.8,weight='bold',va='center')
 for j,(k,c,mk) in enumerate(zip(LEVELS,COLORS,MARKERS)):
  ax=fig.add_axes([.27+j*.235,.087,.21,.235]);axes.append(ax)
  ax.set_xlim(-.20,4.6);ax.set_xticks([0,1,2,3,4]);ax.set_ylim(3.5,-.5);ax.set_yticks(range(4));ax.set_yticklabels(TITLES if j==0 else ['']*4);ax.tick_params(axis='y',length=0,labelsize=7.3,pad=5);ax.tick_params(axis='x',length=2.3,labelsize=7,pad=2);ax.spines['left'].set_visible(False);ax.set_axisbelow(True);ax.grid(axis='x',color='#E5E9EF',lw=.5);ax.axvline(0,color='#8993A0',lw=.8,ls=(0,(3,3)));ax.set_title(f'{k} predictors',color=c,fontsize=8,weight='bold',pad=5)
  for i,t in enumerate(TARGETS):
   val=d[(d.target==t)&(d.predictors==k)].iloc[0].delta_brier_x1000
   point=ax.scatter(val,i,c=c,marker=mk,s=23,edgecolor='white',linewidth=.4,zorder=4);require(np.isclose(point.get_offsets()[0,0],val),'Brier plotting mismatch');ax.annotate(f'{val:.2f}',(val,i),xytext=(4,0),textcoords='offset points',ha='left',va='center',fontsize=7)
 fig.text(.61,.033,'Brier difference (×1,000)',ha='center',fontsize=7.8)
 fig.canvas.draw();r=fig.canvas.get_renderer()
 for ax in axes:
  for txt in [ax.title,ax.xaxis.label,ax.yaxis.label,*ax.texts,*ax.get_xticklabels(),*ax.get_yticklabels()]:
   if txt.get_visible() and txt.get_text():
    bb=txt.get_window_extent(r);require(bb.x0>=-1 and bb.y0>=-1 and bb.x1<=fig.bbox.width+1 and bb.y1<=fig.bbox.height+1,f'Clipped label: {txt.get_text()}')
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
 with tempfile.TemporaryDirectory(prefix='.figs06_commit_',dir=root/BASE) as temp:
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
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=Path,default=Path.cwd());parser.add_argument('--check',action='store_true');parser.add_argument('--inspect',action='store_true');parser.add_argument('--replace',action='store_true');parser.add_argument('--install',action='store_true');args=parser.parse_args();root=args.root.resolve();v,hashes=load(root,args.inspect)
 if args.inspect:return
 print('[PASS] 44 SHAP contributions, 36 permutation estimates, 168 subgroup records, 6 age-group allocations, 24 matched performance estimates, 12 paired Brier differences.')
 if args.check:print('[PASS] Read-only check; no files changed.');return
 require((root/BASE).is_dir() and (root/'16_Figure_and_Table_Code').is_dir(),'Project directories missing')
 output={f'{NAME}.{ext}':BASE/'02_Supplementary_Figures'/NAME/f'{NAME}.{ext}' for ext in ('pdf','svg','png','tiff')}
 names=['SHAP_Contributions','Permutation_Importance','Subgroup_Metrics','Matched_Performance','Age_Allocation','Matched_Brier_Differences','Core_Attribution_Shares','Leading_Predictors']
 for n in names:output[f'{NAME}_{n}.csv']=BASE/'05_Figure_Source_Data'/NAME/f'{NAME}_{n}.csv'
 for sub,suffix in [('06_Figure_Legends','Caption.txt'),('07_Figure_Quality_Reports','QC_Report.json'),('08_Figure_Table_Manifest','Manifest.json')]:output[f'{NAME}_{suffix}']=BASE/sub/f'{NAME}_{suffix}'
 require(args.replace or not any((root/r).exists() for r in output.values()),'Existing outputs; use --replace');require(not args.install or args.replace or not (root/CODE).exists(),'Existing code; use --replace --install')
 with tempfile.TemporaryDirectory(prefix='.figs06_render_',dir=root/BASE) as tmp:
  f=Path(tmp);font=draw(v,f)
  all_data=(*v,*dashboard_data(v))
  for n,df in zip(names,all_data):df.to_csv(f/f'{NAME}_{n}.csv',index=False,float_format='%.17g')
  (f/f'{NAME}_Caption.txt').write_text(CAPTION+'\n',encoding='utf-8');qc={'status':'PASS','rows':dict(zip(names,map(len,all_data))),'figure_mm':FIG_MM,'source_hashes':hashes,'font':font,'permutation_repetitions':8,'age_capacity':.2,'matched_difference':'I3 minus original Brier','no_unestimated_ci_displayed':True,'attribution_targets':PAIR,'attribution_display_targets':PAIR,'sensitivity_display_targets':TARGETS,'layout':'two-population attribution dashboard and four-population matched sensitivity block','publication_release':'AUTHOR_VISUAL_APPROVAL_REQUIRED'};(f/f'{NAME}_QC_Report.json').write_text(json.dumps(qc,indent=2)+'\n')
  manifest={'figure':NAME,'source_hashes':hashes,'script_sha256':sha(Path(__file__)),'files':[{'path':str(r),'sha256':sha(f/k)} for k,r in output.items() if not k.endswith('_Manifest.json')]}
  if args.install:manifest['script_path']=str(CODE)
  (f/f'{NAME}_Manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');require(all(sha(root/rel)==h for rel,h in hashes.items()),'Source changed during render');mapping=[(f/k,root/r) for k,r in output.items()]
  if args.install and Path(__file__).resolve()!=(root/CODE).resolve():mapping.append((Path(__file__).resolve(),root/CODE))
  publish(root,mapping)
 print('[PASS] Supplementary Figure S6 published; frozen sources unchanged.')
 for r in output.values():print(r)
 if args.install:print(CODE)
if __name__=='__main__':
 try:main()
 except (ValueError,OSError,KeyError,TypeError) as ex:raise SystemExit('[STOP] '+str(ex))
