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
def doc_start():
 d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Inches(11.69);s.page_height=Inches(8.27);s.left_margin=s.right_margin=Inches(.55);s.top_margin=s.bottom_margin=Inches(.5)
 st=d.styles['Normal'];st.font.name='Arial';st.font.size=Pt(9);st.paragraph_format.space_after=Pt(0);return d
def ctext(c,text,bold=False,left=False,size=9):
 p=c.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.04
 r=p.add_run(str(text));r.font.name='Arial';r.font.size=Pt(size);r.font.color.rgb=RGBColor(0,0,0);r.bold=bold;c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
 return p
def table(d,block,headers,rows,widths,size=9,leftcols=(0,)):
 need(len(headers)==len(widths) and sum(widths)<=10.59,'Table width invalid');tb=d.add_table(rows=0,cols=len(headers));tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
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
def save(d,p):
 need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Unexpected shading/drawing');need(not any(x.text.strip() for x in d.paragraphs),'External title/legend found');d.save(p)
def csvout(folder,name,rows):
 need(bool(rows),'Empty source table');keys=list(dict.fromkeys(k for r in rows for k in r));p=folder/(NAME+'_'+name+'.csv')
 with p.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=keys);w.writeheader();w.writerows(rows)
 return p

def write(data,folder,hashes,mode):
 folder.mkdir(parents=True,exist_ok=True);blocks=prepare(data);doc(blocks,folder/(NAME+'.docx'))
 for name,rows in blocks.items():csvout(folder,name,rows)
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'reporting_correction':'Historical Stage38 audit 20261209T091731_490693Z; author-approved reporting overlay; historical freezes retained','source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'not generated'},indent=2),encoding='utf-8')
 return blocks

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');a=p.parse_args();root=a.root.resolve();data,h=read(root);blocks=prepare(data);print('[PASS]',NAME,{k:len(v) for k,v in blocks.items()});[print('[SOURCE]',k,v) for k,v in h.items()]
 if a.check:print('[PASS] Read-only check; no files changed.');return
 dest=root/OUT/NAME
 with tempfile.TemporaryDirectory(prefix='.supp_table_',dir=root) as td:
  td=Path(td);write(data,td,h,'local_frozen_sources');targets={p:dest/p.name for p in td.iterdir() if p.is_file()}
  if a.install and Path(__file__).resolve()!=(root/CODE/Path(__file__).name).resolve():targets[Path(__file__)]=root/CODE/Path(__file__).name
  need(a.replace or not any(p.exists() for p in targets.values()),'Existing output; use --replace');need(all(sha(root/k)==v for k,v in h.items()),'Frozen source changed during build')
  backups={};done=[]
  try:
   for i,(src,dst) in enumerate(targets.items()):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if dst.exists():b=td/f'backup_{i}';shutil.copy2(dst,b);backups[dst]=b
    done.append(dst);shutil.copy2(src,dst)
  except Exception:
   for dst in reversed(done):
    if dst in backups:shutil.copy2(backups[dst],dst)
    else:dst.unlink(missing_ok=True)
   raise
 print('[PASS]',NAME,'published; original sources unchanged');[print(str(p.relative_to(root))) for p in targets.values()]



# Historical reporting correction: independent aggregate evidence, not a replacement freeze.
HISTORICAL_EVIDENCE = Path('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z')
HISTORICAL_REPORT_SHA = '884d65db9908f96f5f47d6c89f40134276fedccc074d699c3a2b0c99aabf05d7'
def historical_reporting_guard(root):
    p = root / HISTORICAL_EVIDENCE / 'Audit_Report.json'
    a = root / HISTORICAL_EVIDENCE / 'Author_Reporting_Approval.json'
    if not p.is_file() or sha(p) != HISTORICAL_REPORT_SHA:
        raise ValueError('Missing or modified historical audit report')
    d = json.loads(a.read_text(encoding='utf-8'))
    if d.get('decision') != 'APPROVE_REPORTING_CORRECTION' or d.get('audit_report_sha256') != HISTORICAL_REPORT_SHA:
        raise ValueError('Historical reporting correction requires explicit author approval')
    return {str(p.relative_to(root)): HISTORICAL_REPORT_SHA, str(a.relative_to(root)): sha(a)}

def read(root):
 data={}; hashes=historical_reporting_guard(root)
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

NAME='Table_S05'
SCOPE='12 original strategy comparisons; 24 exploratory families of 1800 five-level paired contrasts; 72 separate intersection–union tests; 12 age comparisons and four S7–S10 supplementary tests. Full paired and joint estimates and original evidence grades in CSV. Internal chronology retained for audit; not displayed in the publication table.'
PIN={'KR2024': ('07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/R_Design_Metrics.csv', '78bf7337b9c385f7ce2f0b17931546f0eafd0220d0d2cf5098a22191fe8e7074'), 'US2015_2016': ('07_Statistical_Results/Stage26/Stage26_20261119T043231_137829Z/R_Design_Metrics.csv', '6a2f2d4394ac65233cdd68ccb1cdcdc728b703436fff9d9b0b6fceeb165fbba0'), 'US2017_Mar2020': ('07_Statistical_Results/Stage27/Stage27_20261119T070147_720747Z/R_Design_Metrics.csv', '1b785d14623ee0b84e6feeb5a1c70152ab6181cd70f3337f2a25caed1d85f9ac'), 'US2021_2023': ('07_Statistical_Results/Stage39/Current/Approved/Stage28_Corrected_R_Design_Metrics.csv', '73877e53637a88c199b3488f10e227af24326975f1121f2300dc4dd4bf4b3e20'), 'paired': ('07_Statistical_Results/Stage39/Current/Approved/Stage38G_Paired_Contrasts.csv', '078d30909f84b685b6f61f9c5721d40bb046dd0475c2628cd7626b980c499d8f'), 'joint': ('07_Statistical_Results/Stage39/Current/Approved/Stage38G_Joint_Rebound.csv', 'a7d7cd140e7f8249997107f34953c22422834cf5be197be18a0d7ca9d7ab08f8'), 'cells': ('07_Statistical_Results/Stage39/Current/Approved/Stage38G_Cell_Estimates_CI.csv', '0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de'), 'age': ('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/Stage38H_Corrected.csv', '4843f04382b299ecde606eb4c7b690b8631328b39834927926a5f8c20de4f43c'), 's7s10': ('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/S7_S10_Corrected.csv', 'e6b76f8595437c3dde687c214ff9ccf10305cbe439a2c2b611c7372795e8550a')}
METRICS=['brier','auroc','capture_10','capture_20','capture_30','capture_40']
FAMILIES={'adjacent':96,'cross_minus_local':60,'cross_minus_local_gain':48,'algorithm_gain_interaction':96}
ML=dict(zip(METRICS,['Brier score','AUROC','Capture at 10%','Capture at 20%','Capture at 30%','Capture at 40%']))
FL={'adjacent':'Adjacent gain','cross_minus_local':'Transported − native','cross_minus_local_gain':'Transported − native gain','algorithm_gain_interaction':'Algorithm gain difference'}
# Documented plan and run/freeze-record dates, not inferred start dates.
CHRON=[
 ('Unified research plan','16 Nov 2026 (plan date)','Prior development results and technical information on Korea 2024 already accessed','Primary S5−S10 comparison and gated key secondary comparisons; not prospectively registered'),
 ('Native strategy evaluation','19 Nov 2026 (Stage25–28 results)','Frozen selected models; temporal target outcomes used for evaluation','Korea primary / gated secondary; US supportive / descriptive'),
 ('Original transport and recalibration','19 Nov 2026 (Stage30–33 results)','Independent update samples; target labels not used to estimate update parameters','Supportive, conditional on frozen fits and update parameters'),
 ('S7−S10 capture comparison','21 Nov 2026 (addendum); 27 Nov 2026 (final evidence)','Previously evaluated targets','Post hoc supportive; nominal inference'),
 ('Five-level fixed-family analysis','25 Nov 2026 (Stage38D–G records)','Previously evaluated targets; fixed model families','Post hoc exploratory'),
 ('Age-only benchmark','27 Nov 2026 (final evidence)','Previously evaluated common F4 targets','Post hoc; Holm family at 20% capacity'),
]
def prepare(x):
 p=x['paired'].copy();j=x['joint'].copy();c=x['cells'].copy();a=x['age'].copy();s=x['s7s10'].copy()
 need(len(p)==1800 and not p.duplicated(['target','metric','family','contrast']).any(),'Paired rows');need(p.status.eq('ESTIMABLE').all(),'Nonestimable paired record');nominal(p)
 grade='POST_HOC_EXPLORATORY_CONDITIONAL_ON_FROZEN_MODELS';need(p.grade.eq(grade).all() and j.grade.eq(grade).all(),'Evidence grade drift')
 levels=['I3','I5','I7','I9','I10'];algs=['M03','M24','M29'];roles=['local','cross'];steps=[f'{a}->{b}' for a,b in zip(levels,levels[1:])];keys(c,['target','metric','role','algorithm','information_set'],set(itertools.product(TARGETS,METRICS,roles,algs,levels)));intervals(c)
 need(c.status.eq('ESTIMABLE').all(),'Cell status');lookup=c.set_index(['target','metric','role','algorithm','information_set']).estimate
 fam=[]
 for metric in METRICS:
  for f,n in FAMILIES.items():
   z=p[p.metric.eq(metric)&p.family.eq(f)];need(len(z)==n,'Family size');close(z.p_holm,holm(z.p),'Holm mismatch',1e-8)
   if f=='adjacent': expected={ (t,f'{r}:{m}:{step}') for t,r,m,step in itertools.product(TARGETS,roles,algs,steps)}
   elif f=='cross_minus_local':expected={(t,f'{m}:{l}') for t,m,l in itertools.product(TARGETS,algs,levels)}
   elif f=='cross_minus_local_gain':expected={(t,f'{m}:{step}') for t,m,step in itertools.product(TARGETS,algs,steps)}
   else:expected={(t,f'{r}:{m}-{n}:{step}') for t,r,(m,n),step in itertools.product(TARGETS,roles,itertools.combinations(algs,2),steps)}
   keys(z,['target','contrast'],expected)
   fam.append(dict(metric=metric,family=f,n=len(z),nominal_significant=int(z.p.lt(.05).sum()),holm_significant=int(z.p_holm.lt(.05).sum()),variance_method='Taylor linearisation' if metric=='brier' else 'Stratified delete-one-PSU jackknife (JKn)',adjustment='Holm within metric and contrast type'))
 for r in p.itertuples():
  parts=r.contrast.split(':'); t=r.target; q=r.metric
  def gain(role,alg,step):
   lo,hi=step.split('->');v=lookup[t,q,role,alg,hi]-lookup[t,q,role,alg,lo];return -v if q=='brier' else v
  if r.family=='adjacent':v=gain(*parts)
  elif r.family=='cross_minus_local':v=lookup[t,q,'cross',parts[0],parts[1]]-lookup[t,q,'local',parts[0],parts[1]]
  elif r.family=='cross_minus_local_gain':v=gain('cross',*parts)-gain('local',*parts)
  else:
   role,pair,step=parts;m,n=pair.split('-');v=gain(role,m,step)-gain(role,n,step)
  close(r.estimate,v,'Contrast algebra: '+str(r.contrast))
 triples=['->'.join(levels[i:i+3]) for i in range(3)];keys(j,['target','role','algorithm','triple'],set(itertools.product(TARGETS,roles,algs,triples)));need(j.df.eq(j.target.map(DF)).all(),'IUT df')
 need(j[['worsening_se','recovery_se']].gt(0).all().all(),'Joint SE');close(j.p_worsening,student_t.sf(j.worsening/j.worsening_se,j.df),'W P');close(j.p_recovery,student_t.sf(j.recovery/j.recovery_se,j.df),'R P');close(j.p_joint,j[['p_worsening','p_recovery']].max(axis=1),'IUT P');close(j.p_holm,holm(j.p_joint),'IUT Holm')
 for r in j.itertuples():
  lo,mid,hi=r.triple.split('->');v=[lookup[r.target,'brier',r.role,r.algorithm,l] for l in [lo,mid,hi]];close([r.worsening,r.recovery],[v[1]-v[0],v[1]-v[2]],'IUT identity')
 need(j.p_holm.lt(.05).sum()==4,'Joint significant count');need(j.point_rebound.astype(str).str.lower().map({'true':True,'false':False}).eq(j.worsening.gt(0)&j.recovery.gt(0)).all(),'IUT point flag')
 primary=[]
 for t in TARGETS:
  d=x[t].copy();d['target']=t;z=d[d.metric.isin(['d510','d57','d710'])].copy();need(len(z)==3 and set(z.metric)=={'d510','d57','d710'},'Original contrasts');nominal(z,'p_value')
  vals=d.set_index('metric').estimate
  for r in z.to_dict('records'):
   m=r['metric'];l,h={'d510':('b5','b10'),'d57':('b5','b7'),'d710':('b7','b10')}[m];close(r['estimate'],vals[l]-vals[h],'Original Brier difference');r['evidence_status']='Focal' if t=='KR2024' and m=='d510' else 'Supportive' if m=='d510' else 'Gate closed; descriptive' if t=='KR2024' else 'Descriptive';primary.append(r)
 q=next(r for r in primary if r['target']=='KR2024' and r['metric']=='d510');need(q['p_value']>=.05,'Primary gate changed');close(q['estimate'],-.000694124354990598,'Primary anchor')
 keys(a,['target','metric'],set(itertools.product(TARGETS,['AGE_ONLY','S5','S7','S10','S5_MINUS_AGE','S7_MINUS_AGE','S10_MINUS_AGE'])));intervals(a);a=a[a.metric.str.endswith('_MINUS_AGE')].copy();nominal(a,'p_value');close(a.p_holm,holm(a.p_value),'Age Holm');need(a.p_holm.lt(.05).sum()==4,'Age significant count');keys(s,['target'],{(t,) for t in TARGETS});nominal(s,'p_value');need(s.metric.eq('CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture').all() and s.p_value.gt(.05).all(),'S7-S10 results');need(s.method.eq('R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD').all(),'Wrong S7-S10 method')
 return {'Chronology':[dict(zip(['module','record_date','data_access','evidence'],r)) for r in CHRON],'Original_Contrasts':primary,'Multiplicity_Families':fam,'All_Paired_Contrasts':records(p),'Joint_Tests':records(j),'Age_Top20_Contrasts':records(a),'S7_S10_Top20':records(s)}
def merge_groups(tb, groups, size=9.5):
 # Row 0 = panel heading, row 1 = column headings.
 for start,end,label in groups:
  c=tb.cell(start+2,0).merge(tb.cell(end+2,0));c.text='';ctext(c,label,left=True,size=size)

def doc(b,path):
 d=doc_start();rows=[]
 for t in TARGETS:
  for m in ['d510','d57','d710']:
   r=next(r for r in b['Original_Contrasts'] if r['target']==t and r['metric']==m);rows.append([LABEL[t],{'d510':'S5 vs S10','d57':'S5 vs S7','d710':'S7 vs S10'}[m],ci(r,1000,2),pv(r['p_value'])])
 tb=table(d,'A. Paired strategy comparisons',['Evaluation population','Contrast','Brier difference (95% CI), ×1000','Nominal P'],rows,[2.8,1.75,4.15,1.89],9.5,leftcols=(0,));merge_groups(tb,[(i*3,i*3+2,LABEL[t]) for i,t in enumerate(TARGETS)])
 gap(d);rows=[]
 for m in METRICS:
  z=[next(r for r in b['Multiplicity_Families'] if r['metric']==m and r['family']==f) for f in FAMILIES];rows.append([ML[m]]+[f"{r['holm_significant']}/{r['n']}" for r in z])
 z=b['Multiplicity_Families'];rows.append(['Total']+[f"{sum(r['holm_significant'] for r in z if r['family']==f)}/{sum(r['n'] for r in z if r['family']==f)}" for f in FAMILIES])
 tb=table(d,'B. Five-level paired comparisons (significant / total tests; Holm P < 0.05)',['Metric','Adjacent gain','Transported − native','Transported − native gain','Between-algorithm gain difference'],rows,[2.19,1.85,2.05,2.20,2.30],9.5,leftcols=(0,))
 for cell in tb.rows[-1].cells:
  for run in cell.paragraphs[0].runs:run.bold=True
 d.add_page_break()
 j=pd.DataFrame(b['Joint_Tests']);jj=j[j.p_holm.lt(.05)].copy();rows=[]
 for t in TARGETS:
  for r in jj[jj.target.eq(t)].sort_values(['algorithm','triple']).to_dict('records'):
   rows.append([LABEL[t],{'local':'Native','cross':'Transported'}[r['role']],{'M03':'Elastic Net','M24':'FT-Transformer','M29':'AutoGluon'}[r['algorithm']],r['triple'].replace('->',' → '),fmt(r['worsening']*1000,2),fmt(r['recovery']*1000,2),pv(r['p_joint']),pv(r['p_holm'])])
 table(d,f'C. Deterioration–recovery tests ({len(jj)} of {len(j)} Holm-significant; {int(j.p_joint.lt(.05).sum())} nominally significant)',['Evaluation population','Model origin','Algorithm','Information sets','Deterioration ×1000','Recovery ×1000','Nominal P','Holm P'],rows,[1.70,1.05,1.45,1.65,1.25,1.25,1.12,1.12],9.5,leftcols=(0,2));gap(d)
 rows=[]
 for t in TARGETS:
  for m in ['S5_MINUS_AGE','S7_MINUS_AGE','S10_MINUS_AGE']:
   r=next(r for r in b['Age_Top20_Contrasts'] if r['target']==t and r['metric']==m);rows.append([LABEL[t],m.split('_')[0]+' vs age only',ci(r,100,2),pv(r['p_value']),pv(r['p_holm'])])
  r=next(r for r in b['S7_S10_Top20'] if r['target']==t);rows.append([LABEL[t],'S7 vs S10',ci(r,100,2),pv(r['p_value']),'—'])
 tb=table(d,'D. Case capture comparisons at 20% testing capacity',['Evaluation population','Contrast','Difference (95% CI), percentage points','Nominal P','Holm P'],rows,[2.7,1.9,3.45,1.27,1.27],9.5,leftcols=(0,));merge_groups(tb,[(i*4,i*4+3,LABEL[t]) for i,t in enumerate(TARGETS)])
 save(d,path)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
