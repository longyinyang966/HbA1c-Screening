#!/usr/bin/env python3
"""Aggregate-only supplement table; reads frozen sources without modifying them."""
import argparse,csv,hashlib,json,shutil,tempfile,math
from pathlib import Path
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
OUT=Path('09_Final_Figures_and_Tables/04_Supplementary_Tables')
CODE=Path('16_Figure_and_Table_Code/05_Supplementary_Table_Code')

import ast,itertools
from scipy.stats import t as student_t
import numpy as np
import pandas as pd
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def border(c,edge,sz='6'):
 pr=c._tc.get_or_add_tcPr();b=pr.find(qn('w:tcBorders'))
 if b is None:b=OxmlElement('w:tcBorders');pr.append(b)
 e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),sz);e.set(qn('w:color'),'000000');b.append(e)
def doc_start(portrait=False):
 d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Inches(11.69);s.page_height=Inches(8.27);s.left_margin=s.right_margin=Inches(.55);s.top_margin=s.bottom_margin=Inches(.5)
 if portrait:
  s.orientation=WD_ORIENT.PORTRAIT;s.page_width=Inches(8.27);s.page_height=Inches(11.69)
 st=d.styles['Normal'];st.font.name='Arial';st.font.size=Pt(9);st.paragraph_format.space_after=Pt(0);return d
def ctext(c,text,bold=False,left=False,size=9):
 p=c.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.04
 r=p.add_run(str(text));r.font.name='Arial';r.font.size=Pt(size);r.font.color.rgb=RGBColor(0,0,0);r.bold=bold;c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
 return p
def table(d,block,headers,rows,widths,size=9,leftcols=(0,)):
 need(len(headers)==len(widths) and sum(widths)<=float((d.sections[-1].page_width-d.sections[-1].left_margin-d.sections[-1].right_margin)/914400)+1e-6,'Table width invalid');tb=d.add_table(rows=0,cols=len(headers));tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
 for i,w in enumerate(widths):tb.columns[i].width=Inches(w)
 mar=OxmlElement('w:tblCellMar')
 for side,v in [('top',28),('bottom',28),('left',55),('right',55)]:
  e=OxmlElement('w:'+side);e.set(qn('w:w'),str(v));e.set(qn('w:type'),'dxa');mar.append(e)
 tb._tbl.tblPr.append(mar)
 def new():
  rr=tb.add_row();rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
  for c,w in zip(rr.cells,widths):c.width=Inches(w)
  return rr
 rr=new();c=rr.cells[0].merge(rr.cells[-1]);ctext(c,block,True,True,size+0.6);border(c,'top','9');rr._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
 rr=new();rr._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
 for j,(c,v) in enumerate(zip(rr.cells,headers)):ctext(c,v,True,j in leftcols,size);border(c,'bottom','6')
 for vals in rows:
  need(len(vals)==len(headers),'Row width mismatch');rr=new()
  for j,(c,v) in enumerate(zip(rr.cells,vals)):ctext(c,v,False,j in leftcols,size)
 for c in tb.rows[-1].cells:border(c,'bottom','9')
 return tb
def gap(d):
 p=d.add_paragraph();p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=Pt(7);p.add_run().font.size=Pt(1)
def note(d,text):
 p=d.add_paragraph();p.paragraph_format.space_before=Pt(4);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.05
 r=p.add_run(text);r.font.name='Arial';r.font.size=Pt(8);r.font.color.rgb=RGBColor(0,0,0)
def save(d,p):
 need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Unexpected shading/drawing');need(not any(x.text.strip() and not x.text.startswith(('Abbreviations:', 'Notes:')) for x in d.paragraphs),'Unexpected external text');d.save(p)
def csvout(folder,name,rows):
 need(bool(rows),'Empty source table');keys=list(dict.fromkeys(k for r in rows for k in r));p=folder/(NAME+'_'+name+'.csv')
 with p.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 return p

def write(data,folder,hashes,mode):
 folder.mkdir(parents=True,exist_ok=True);blocks=prepare(data);doc(blocks,folder/(NAME+'.docx'))
 for name,rows in blocks.items():csvout(folder,name,rows)
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'title not generated; table notes included'},indent=2),encoding='utf-8')
 return blocks

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');a=p.parse_args();root=a.root.resolve();data,h=read(root);blocks=prepare(data);print('[PASS]',NAME,{k:len(v) for k,v in blocks.items()});[print('[SOURCE]',k,v) for k,v in h.items()]
 if a.check:print('[PASS] Read-only check; no files changed.');return
 dest=root/OUT/NAME
 with tempfile.TemporaryDirectory(prefix='.supp_table_',dir=root) as td:
  td=Path(td);write(data,td,h,'local_frozen_sources');targets={p:dest/p.name for p in td.iterdir() if p.is_file()}
  if a.install and Path(__file__).resolve()!=(root/CODE/Path(__file__).name).resolve():targets[Path(__file__)]=root/CODE/Path(__file__).name
  need(all(p.resolve().is_relative_to(root) and not p.is_symlink() for p in targets.values()),'Unsafe destination')
  need(a.replace or not any(p.exists() for p in targets.values()),'Existing output; use --replace');need(all(sha(root/k)==v for k,v in h.items()),'Frozen source changed during build')
  backups={};done=[]
  try:
   for i,(src,dst) in enumerate(targets.items()):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():b=td/f'backup_{i}';shutil.copy2(dst,b);backups[dst]=b
    done.append(dst);tmp=dst.with_name('.'+dst.name+'.publishing');need(not tmp.exists(),'Temporary publication file already exists');shutil.copy2(src,tmp);tmp.replace(dst)
  except Exception:
   for dst in reversed(done):
    if dst in backups:shutil.copy2(backups[dst],dst)
    else:dst.unlink(missing_ok=True)
   raise
 print('[PASS]',NAME,'published; original sources unchanged');[print(str(p.relative_to(root))) for p in targets.values()]


def read(root):
 data={}; hashes={}
 for k,(rel,expected) in PIN.items():
  p=(root/rel).resolve();need(p.is_relative_to(root) and p.is_file(),f'Missing frozen source: {rel}')
  raw=p.read_bytes();actual=hashlib.sha256(raw).hexdigest()
  need(actual==expected,f'Source hash mismatch: {rel}\n  expected: {expected}\n  observed: {actual}')
  hashes[rel]=actual
  data[k]=decode(rel,raw)
 return data,hashes

def decode(rel,raw):
 import io
 if rel.endswith('.json'):return json.loads(raw)
 if rel.endswith('.py'):return raw.decode('utf-8-sig')
 return pd.read_csv(io.BytesIO(raw),float_precision='round_trip')

def compact_json(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))

TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
LABEL=dict(zip(TARGETS,['Korea 2024','US 2015–2016','US 2017–March 2020','US 2021–2023']))
DF=dict(zip(TARGETS,[165,15,25,15]))
N=dict(zip(TARGETS,[4369,3993,5887,4572]))
CUR='07_Statistical_Results/Stage39/Current/'
EV='07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/'
def close(a,b,msg='Numeric mismatch',tol=2e-9):need(np.allclose(a,b,rtol=0,atol=tol),msg)
def holm(p):
 p=np.asarray(p,float);o=np.argsort(p);r=np.empty_like(p);r[o]=np.minimum(1,np.maximum.accumulate(p[o]*np.arange(len(p),0,-1)));return r
def keys(d,cols,expected):need(len(d)==len(expected) and set(d[cols].itertuples(index=False,name=None))==set(expected),'Unexpected, missing or duplicate keys: '+str(cols))
def intervals(d):
 need(np.isfinite(d[['estimate','lower95','upper95','se','df']].to_numpy(float)).all() and d.se.gt(0).all() and d.lower95.le(d.estimate).all() and d.upper95.ge(d.estimate).all(),'Invalid interval')
 if 'target' in d:need(d.df.eq(d.target.map(DF)).all(),'Wrong df')
def nominal(d,p='p'):
 intervals(d);need(d[p].between(0,1).all(),'Invalid P');q=student_t.ppf(.975,d.df);close(d.lower95,d.estimate-q*d.se,'Lower CI');close(d.upper95,d.estimate+q*d.se,'Upper CI');close(d[p],2*student_t.sf(abs(d.estimate/d.se),d.df),'Nominal P',1e-7)
def fmt(v,d=3):return f'{float(v):.{d}f}'.replace('-','−')
def ci(r,scale=1,d=3):return f'{fmt(r["estimate"]*scale,d)} ({fmt(r["lower95"]*scale,d)} to {fmt(r["upper95"]*scale,d)})'
def pv(v):return '<0.001' if v<.001 else f'{v:.3f}'
def records(d):return d.to_dict('records')


def pct(x):return fmt(100*x,1)
def sep_groups(rows,group=0):
 old=None;out=[]
 for r in rows:
  r=list(r);x=r[group];r[group]=x if x!=old else '';old=x;out.append(r)
 return out

NAME='Table_S08'
SCOPE='Observed subgroup and sensitivity estimates only. Corrected Stage36/37 descriptive replay; original Stage34 support-domain point estimates without inherited unapproved inference. Forced-tier evaluation is on complete F4 only, not an operational fallback. No unestimated results are displayed.'
PIN={'subgroup': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Health_Equity_Subgroup_Metrics.csv', '438006f41c499596416f0766069d1f29222e99415768b3909c4fdf60eeb4ba34'), 'gaps': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Equity_Gap_Contrasts.csv', 'b2b0141f31b0ea4c6281535065a4c21467d290fd70274dd802759606353ea783'), 'precision': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Subgroup_Precision_Report.csv', '3ba9359eed8159898be9bcbca40c7640473ce3398aace3ac025b49d520816273'), 'subgroup_dca': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Subgroup_DCA.csv', '4b85992dd9e02e68670d588feb9a84338ebc4d837397ffd63151a7da51169fe0'), 'tiers': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Forced_Tier_Sensitivity.csv', '68a4bfa08b650ae585612179624ae3efc28f9be47d62280f0e519b15006f83f8'), 'measurement': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Measurement_Robustness.csv', '9a276d0f5e9a96e84235159217b46d783483c579563bad1802090b830de1e254'), 'fallback': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Fallback_Coverage.csv', '4ba89fb5e0edb3f7f5bf54255bbef070a8d34dfdba2420a6f898b3c1b2a18323'), 'education': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Education_Ablation.csv', '039fd2167cfda2ea8aead3d0625b9f86576a833a62579872619317d65d94376f'), 'phenotype': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Phenotype_Analysis.csv', '9923705ab691f01235165839b45a1f264361b7fb9cb645d1509a4afe121bf153'), 'matched': ('07_Statistical_Results/Stage38B/Evaluation_Recovery_R4/Stage38B_R4_20261121T060618_258933Z/I3_and_Original_Performance_F4.csv', 'f508f8e80e96e622990826cb78cf5f239f9e237df4422b8883c0696c58bc353b'), 'matched_contrasts': ('07_Statistical_Results/Stage38B/Evaluation_Recovery_R4/Stage38B_R4_20261121T060618_258933Z/I3_vs_Original_Six_Strategies_Paired_Contrasts.csv', 'a39a99011c57734371660ddde99e91fda22e200030b0188710c4c8f28a174bb8'), 'support': ('07_Statistical_Results/Stage29/Stage29_20261119T124845_152538Z/Overlap_Analysis.json', '9e2710474b63109977c6bd8b3bddc8d28a7de24bfe9badab1be1d03bd33d9a1c'), 'transport_support': ('07_Statistical_Results/Stage34/Stage34_20261120T045956_241879Z/Transport_Robustness.csv', '11a20127f695a27533734441db845f28d251898b02fb073cac812240664418db'), 'same_algorithm': ('07_Statistical_Results/Stage34/Stage34_20261120T045956_241879Z/Same_Algorithm_I7_I9_I10_Performance.csv', 'cad44409b91335371326af89b9cb984604cb38acf4022efed316f4f382dcd85a')}
GROUPS=[('age','<40','Age: <40'),('age','40-59','Age: 40–59'),('age','>=60','Age: ≥60'),('sex','I5_female_0','Sex: Male'),('sex','I5_female_1','Sex: Female'),('bmi','<25','BMI: <25'),('bmi','25-<30','BMI: 25–<30'),('bmi','30-<35','BMI: 30–<35'),('bmi','>=35','BMI: ≥35'),('education','EDU_RAW_1','Education: Below high school'),('education','EDU_RAW_2','Education: High school'),('education','EDU_RAW_3','Education: Post-secondary'),('hypertension','history_0','Hypertension: No'),('hypertension','history_1','Hypertension: Yes')]
STR=['S5_LOCAL','S7_LOCAL','S10_LOCAL'];T=[TARGETS[0],TARGETS[-1]]

def prepare(x):
 g=x['subgroup'].copy();q=x['gaps'];pr=x['precision'];sd=x['subgroup_dca'];f=x['tiers'];m=x['measurement'];matched=x['matched'];ct=x['matched_contrasts'];ts=x['transport_support'];sa=x['same_algorithm'];fb=x['fallback']
 keys(g,['target','strategy','dimension','group'],{(t,s,d,k) for t in TARGETS for s in STR for d,k,_ in GROUPS});need(g.status.eq('REPORTABLE_DESCRIPTIVE').all(),'Unreportable subgroup')
 need(g.event_n.between(0,g.n_f4).all() and g.n_f4.gt(0).all(),'Subgroup counts');need(np.isfinite(g.select_dtypes(include='number')).all().all(),'Missing subgroup numeric values')
 for (t,s,d),z in g.groupby(['target','strategy','dimension']):
  need(z.n_f4.sum()==N[t],'Subgroup n mismatch');close(z.weighted_population_share.sum(),1,'Population share');close(np.dot(z.weighted_population_share,z.global20_selection_share),.2,'Global capacity');close(z.within20_selection_share,.2,'Within-group capacity')
  close(z.global20_capture+z.global20_FNR,1,'Global FNR');close(z.within20_capture+z.within20_FNR,1,'Within FNR');close(z.global20_NNS,1/z.global20_PPV,'Global NNS');close(z.within20_NNS,1/z.within20_PPV,'Within NNS');close(z.global20_cases_per_1000_group,1000*z.global20_selection_share*z.global20_PPV,'Global cases per 1000');close(z.within20_cases_per_1000_group,1000*z.within20_selection_share*z.within20_PPV,'Within cases per 1000');close(z.O_over_E,z.observed_prevalence/z.mean_frozen_prediction,'Subgroup O/E')
 for (_,d,k),z in g.groupby(['target','dimension','group']):need(z.n_f4.nunique()==1 and z.event_n.nunique()==1,'Subgroup denominator drift')
 need(len(q)==240 and len(pr)==60 and len(sd)==504,'Subgroup supplementary rows');close(q.gap_max_minus_min,q.max_value-q.min_value,'Subgroup gap')
 keys(f,['target','information_set'],set(itertools.product(TARGETS,['I5','I7','I10'])));need(f.n_F4.eq(f.target.map(N)).all() and f.policy.eq('FORCED_TIER_F4_SIMULATION').all(),'Forced tier domain');close(f.weighted_minus_unweighted_brier,f.weighted_brier-f.unweighted_brier_descriptive,'Weighted sensitivity difference');close(f.top20_weighted_NNS,1/f.top20_weighted_PPV,'Forced-tier NNS');close(f.top20_weighted_cases_per_1000_F4,200*f.top20_weighted_PPV,'Forced-tier cases')
 need(len(matched)==24 and len(ct)==12 and len(m)==16 and len(fb)==16,'Sensitivity rows');need(ct.confidence_interval.eq('NOT_ESTIMATED').all() and ct.p_value.eq('NOT_ESTIMATED').all(),'Unexpected matched inference')
 rr=[]
 for t in TARGETS:
  for k in [5,7,10]:
   st=f'S{k}_'+('KR' if t==T[0] else 'US');a=matched[matched.target.eq(t)&matched.original_strategy.eq(st)];need(len(a)==2 and set(a.variant)=={'ORIGINAL','I3_REFIT'} and a.n.eq(N[t]).all(),'Matched refit keys');a=a.set_index('variant');o=a.loc['ORIGINAL'];r=a.loc['I3_REFIT'];expect={5:'M29',7:'M24',10:'M29'}[k] if t==T[0] else 'M03';need(o.method_id==r.method_id==expect and o.task_id==r.task_id and o.feature_count==k and r.feature_count==3,'Matched model identity');c=ct[ct.target.eq(t)&ct.original_strategy.eq(st)];need(len(c)==1 and c.n_paired.iloc[0]==N[t],'Paired refit count');c=c.iloc[0];close(c.delta_brier_original_minus_i3,o.brier-r.brier,'Matched Brier contrast');close(c.delta_capture20_i3_minus_original,r.capture_at_20-o.capture_at_20,'Matched capture contrast');close(c.delta_ppv20_i3_minus_original,r.ppv_at_20-o.ppv_at_20,'Matched PPV contrast');close(c.delta_auroc_i3_minus_original,r.auroc-o.auroc,'Matched AUROC contrast');rr.append(dict(target=t,strategy=f'S{k}',method_id=expect,n=N[t],brier_original=o.brier,brier_i3=r.brier,brier_gain_i3_minus_original=r.brier-o.brier,auroc_original=o.auroc,auroc_i3=r.auroc,capture_original=o.capture_at_20,capture_i3=r.capture_at_20,capture_gain_original_minus_i3=o.capture_at_20-r.capture_at_20,ppv_gain_original_minus_i3=o.ppv_at_20-r.ppv_at_20))
 sup=[];raw=x['support']['information_set_joint_marginal_support'];need(set(raw)==set(T),'Support populations')
 for t in T:
  need(raw[t]['n']==N[t],'Support n')
  for k in ['I5','I7','I9','I10']:
   r=raw[t][k];n=r['all_features_in_marginal_shared_support_n'];p=r['all_features_in_marginal_shared_support_weighted_fraction'];u=r['all_features_in_marginal_shared_support_unweighted_fraction'];close(u,n/N[t],'Support fraction');need(0<=p<=1 and 0<n<=N[t],'Support bounds');sup.append(dict(target=t,information_set=k,total_n=N[t],shared_support_n=n,unweighted_fraction=u,weighted_fraction=p))
 keys(ts,['target','support_domain','strategy'],set(itertools.product(T,['I9','I10'],['I5','I7','I10'])));lookup=pd.DataFrame(sup).set_index(['target','information_set']);
 for r in ts.itertuples():
  z=lookup.loc[r.target,r.support_domain];need(r.support_n==z.shared_support_n,'Support transport denominator');close(r.weighted_support_fraction,z.weighted_fraction,'Support transport fraction')
  a=m[m.target.eq(r.target)&m.metric.eq(r.support_domain+'_'+r.strategy)];need(len(a)==1,'Support recheck record');close(a.value.astype(float).iloc[0],r.weighted_support_fraction,'Support recheck fraction')
 mm=m[m.metric.eq('I9_v_I10_Brier')].copy();need(len(mm)==4,'Measurement contrasts');keys(sa,['target','algorithm','information_set'],set(itertools.product(T,['M24','M29'],['I7','I9','I10'])));ss=sa.set_index(['target','algorithm','information_set']).weighted_brier
 for r in mm.itertuples():close(float(r.value),ss[r.target,r.algorithm,'I9']-ss[r.target,r.algorithm,'I10'],'Same algorithm measurement difference')
 # Old Stage34 intervals are deliberately not exported as approved inference.
 tr=ts[['target','support_domain','strategy','support_n','full_transport_brier','support_transport_brier','weighted_support_fraction']].copy()
 return {'Subgroup_Metrics':records(g),'Subgroup_Gaps':records(q),'Subgroup_Precision':records(pr),'Subgroup_Decision_Curves':records(sd),'Matched_Three_Predictor_Performance':records(matched),'Matched_Three_Predictor_Contrasts':records(ct),'Matched_Summary':rr,'Common_Support_Coverage':sup,'Common_Support_Transport_Differences':records(tr),'Same_Algorithm_Clinical_Information':records(sa),'Measurement_Sensitivity':records(m),'Forced_Tier_Sensitivity':records(f),'Conditional_Scoreability':records(fb),'Education_Ablation_Estimability':records(x['education']),'Phenotype_Estimability':records(x['phenotype'])}

def doc(b,path):
 d=doc_start(portrait=True);g=pd.DataFrame(b['Subgroup_Metrics']).set_index(['target','strategy','dimension','group'])
 for j,t in enumerate(TARGETS):
  if j:d.add_page_break()
  rows=[]
  for dim,k,label in GROUPS:
   for st in STR:
    r=g.loc[t,st,dim,k];rows.append([label,st.split('_')[0],str(int(r.n_f4)),str(int(r.event_n)),fmt(r.Brier),fmt(r.O_over_E),pct(r.global20_selection_share),pct(r.global20_capture),pct(r.within20_capture)])
  table(d,'A'+str(j+1)+'. '+LABEL[t]+' (n = '+str(N[t])+')',['Subgroup','Strategy','n','Events','Brier score','O/E','Selected (%)','Capture: global (%)','Capture: within group (%)'],sep_groups(rows),[1.60,.60,.50,.53,.70,.54,.76,.91,1.03],9,leftcols=(0,))
  note(d,'Notes: Capture (global) is the proportion of cases in the subgroup selected under a 20% testing capacity allocated across the entire evaluation population; capture (within group) uses a 20% capacity allocated independently within that subgroup. Both use the survey-weighted number of subgroup cases as the denominator. Subgroup estimates are descriptive. Education categories were harmonized; the post-secondary category includes some college or associate degree in NHANES but requires college graduation in KNHANES.')
  note(d,'Abbreviations: BMI, body mass index; O/E, observed-to-expected ratio.')
 d.add_page_break();r=b['Matched_Summary'];rows=[[LABEL[z['target']],z['strategy'],fmt(z['brier_i3'],4),fmt(z['brier_original'],4),fmt(1000*z['brier_gain_i3_minus_original'],2),fmt(100*z['capture_gain_original_minus_i3'],2)] for z in r]
 table(d,'B. Same-algorithm three-predictor refit versus original strategy',['Evaluation population','Strategy','3-predictor Brier','Original Brier','Brier gain ×1000','Capture gain (pp)'],sep_groups(rows),[1.65,.65,1.20,1.20,1.20,1.27],9,leftcols=(0,));note(d,'Abbreviations: pp, percentage points.');gap(d)
 f=pd.DataFrame(b['Forced_Tier_Sensitivity']).set_index(['target','information_set']);rows=[]
 for t in TARGETS:
  for k in ['I5','I7','I10']:
   r=f.loc[t,k];rows.append([LABEL[t],k,fmt(r.weighted_brier,4),fmt(r.unweighted_brier_descriptive,4),pct(r.top20_weighted_capture),pct(r.unweighted_top20_capture_descriptive)])
 table(d,'C. Forced information-tier and weighting sensitivity',['Evaluation population','Set','Weighted Brier','Unweighted Brier','Weighted capture (%)','Unweighted capture (%)'],sep_groups(rows),[1.65,.65,1.20,1.20,1.20,1.27],9,leftcols=(0,))
 d.add_page_break();r=b['Common_Support_Coverage'];table(d,'D. Marginal common-support coverage',['Evaluation population','Set','Total n','Support n','Unweighted (%)','Weighted (%)'],sep_groups([[LABEL[z['target']],z['information_set'],str(z['total_n']),str(z['shared_support_n']),pct(z['unweighted_fraction']),pct(z['weighted_fraction'])] for z in r]),[1.80,.65,.85,.95,1.45,1.47],9,leftcols=(0,));gap(d)
 tr=pd.DataFrame(b['Common_Support_Transport_Differences']).set_index(['target','support_domain','strategy']);rows=[]
 for t in T:
  for dom in ['I9','I10']:
   for st in ['I5','I7','I10']:
    r=tr.loc[t,dom,st];rows.append([LABEL[t],dom,'S'+st[1:],str(int(r.support_n)),fmt(1000*r.full_transport_brier,2),fmt(1000*r.support_transport_brier,2)])
 table(d,'E. Transport Brier differences in full and common-support domains',['Evaluation population','Support set','Strategy','Support n','Full ΔBrier ×1000','Support ΔBrier ×1000'],sep_groups(rows),[1.65,.87,.65,.83,1.57,1.60],9,leftcols=(0,));gap(d)
 mm=pd.DataFrame(b['Measurement_Sensitivity']);mm=mm[mm.metric.eq('I9_v_I10_Brier')];ss=pd.DataFrame(b['Same_Algorithm_Clinical_Information']).set_index(['target','algorithm','information_set']);rows=[]
 for t in T:
  for alg in ['M24','M29']:
   r=mm[mm.target.eq(t)&mm.algorithm.eq(alg)].iloc[0];rows.append([LABEL[t],{'M24':'FT-Transformer','M29':'AutoGluon'}[alg],fmt(ss.loc[t,alg,'I9'].weighted_brier,4),fmt(ss.loc[t,alg,'I10'].weighted_brier,4),fmt(1000*float(r.value),2)])
 table(d,'F. Same-algorithm comparison of nine and ten predictors',['Evaluation population','Algorithm','9-predictor Brier','10-predictor Brier','Brier gain ×1000'],sep_groups(rows),[1.65,1.48,1.30,1.30,1.44],9,leftcols=(0,1));save(d,path)

if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
