#!/usr/bin/env python3
"""Aggregate-only supplement table; reads frozen sources without modifying them."""
import argparse,csv,hashlib,json,shutil,tempfile,math
from pathlib import Path
from docx import Document
from docx.shared import Inches,Pt,RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT,WD_CELL_VERTICAL_ALIGNMENT
from docx.table import _Cell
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
def table(d,block,headers,rows,widths,size=9,leftcols=(0,),merge_capacity=False):
 need(len(headers)==len(widths) and sum(widths)<=float((d.sections[-1].page_width-d.sections[-1].left_margin-d.sections[-1].right_margin)/914400)+1e-6,'Table width invalid');tb=d.add_table(rows=0,cols=len(headers));tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
 for i,w in enumerate(widths):tb.columns[i].width=Inches(w)
 mar=OxmlElement('w:tblCellMar')
 for side,v in [('top',14 if merge_capacity else 28),('bottom',14 if merge_capacity else 28),('left',55),('right',55)]:
  e=OxmlElement('w:'+side);e.set(qn('w:w'),str(v));e.set(qn('w:type'),'dxa');mar.append(e)
 tb._tbl.tblPr.append(mar)
 # Explicitly suppress printable grid/vertical rules; cell-level top/header/bottom rules remain.
 borders=OxmlElement('w:tblBorders')
 for edge in ('top','left','bottom','right','insideH','insideV'):
  e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single' if edge=='bottom' else 'nil')
  if edge=='bottom':e.set(qn('w:sz'),'9');e.set(qn('w:color'),'000000')
  borders.append(e)
 tb._tbl.tblPr.insert_element_before(borders,'w:tblCellMar','w:tblLook')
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
 if merge_capacity:
  need(len(rows)==16 and [str(rows[k][0]) for k in range(0,16,4)]==['10','20','30','40'], 'Invalid capacity groups')
  for k in range(0,16,4):
   need(all(not str(rows[k+j][0]) for j in (1,2,3)) and [rows[k+j][1] for j in range(4)]==['Age only','S5','S7','S10'],'Invalid capacity row order')
   first=2+k;last=first+3
   c=tb.cell(first,0).merge(tb.cell(last,0))
   c.text='';ctext(c,rows[k][0],False,False,size)
   # Keep each four-row capacity group on one page; no extra blank paragraphs in merged cell.
   for idx in range(first,last):
    for cell in tb.rows[idx].cells:
     for paragraph in cell.paragraphs:paragraph.paragraph_format.keep_with_next=True
   # The merged cell spans the group; allow a break after its final row.
   for paragraph in c.paragraphs:paragraph.paragraph_format.keep_with_next=False
 for tc in tb.rows[-1]._tr.tc_lst:border(_Cell(tc,tb),'bottom','9')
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
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'reporting_correction':'Historical Stage38 audit 20261209T091731_490693Z; author-approved reporting overlay; historical freezes retained','source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'title not generated; table notes included'},indent=2),encoding='utf-8')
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


def pct(x):return fmt(100*x,1)
def sep_groups(rows,group=0):
 old=None;out=[]
 for r in rows:
  r=list(r);x=r[group];r[group]=x if x!=old else '';old=x;out.append(r)
 return out

NAME='Table_S07'
SCOPE='Fixed-capacity screening on common F4 populations; 64 capacity estimates, 48 descriptive age gains, 12 Holm-adjusted age comparisons and four nominal direct comparisons. Decision net benefit uses absolute probability thresholds, not testing capacity.'
PIN={'capacity': ('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Age_Benchmark/Capacity_Benchmark.csv', '42745f168b786fe09f9cd483f1f57fdb2b016d6591aa32a665025eb0780beac8'), 'age': ('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/Stage38H_Corrected.csv', '4843f04382b299ecde606eb4c7b690b8631328b39834927926a5f8c20de4f43c'), 'direct': ('07_Statistical_Results/Stage39/Historical_Weight_Reporting_Correction/20261209T091731_490693Z/S7_S10_Corrected.csv', 'e6b76f8595437c3dde687c214ff9ccf10305cbe439a2c2b611c7372795e8550a'), 'dca_historical': ('07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/DCA_Data.csv', '8557b223be075a4cda3e75564b2d6ab94cf911b5b1373b3f151b0a5d015c8d9b'), 'dca_corrected': ('07_Statistical_Results/Stage39/Current/Approved/Stage35_Corrected_US_DCA_Data.csv', '280f10439eb20ae37e4bedb9958507e4527545e1f4a0f1b36829e246e1fdb499')}
STRATEGIES=['S5','S7','S10','AGE_ONLY']
CAPS=[.1,.2,.3,.4]
SL={'S5':'S5','S7':'S7','S10':'S10','AGE_ONLY':'Age only'}

def prepare(x):
 c=x['capacity'].copy();i=x['age'].copy();s=x['direct'].copy()
 c.capacity=c.capacity.round(10)
 keys(c,['target','strategy','capacity'],set(itertools.product(TARGETS,STRATEGIES,CAPS)))
 keys(i,['target','metric'],set(itertools.product(TARGETS,STRATEGIES+['S5_MINUS_AGE','S7_MINUS_AGE','S10_MINUS_AGE'])))
 keys(s,['target'],{(t,) for t in TARGETS})
 for z in (c,i,s):need(z.n_f4.eq(z.target.map(N)).all(),'Population size mismatch')
 need(c.capture.between(0,1).all() and c.PPV.gt(0).all() and c.PPV.le(1).all(),'Invalid capture or PPV')
 close(c.effective_capacity,c.capacity,'Effective capacity');close(c.NNS,1/c.PPV,'NNS');close(c.cases_per_1000,1000*c.capacity*c.PPV,'Cases per 1000 eligible')
 need(c.sort_values('capacity').groupby(['target','strategy']).capture.diff().dropna().ge(-1e-9).all(),'Nonmonotone capture')
 prev=c.capacity*c.PPV/c.capture
 for t,g in c.assign(prevalence=prev).groupby('target'):close(g.prevalence,g.prevalence.iloc[0],'Prevalence consistency')
 intervals(i);nominal(s,'p_value');need(s.metric.eq('CONTRAST__S7_LOCAL_MINUS_S10_LOCAL__top20_capture').all() and s.status.eq('ESTIMABLE').all() and s.method.eq('R_SURVEY_STRATIFIED_PSU_BOOTSTRAP_RETHRESHOLD').all(),'Unexpected direct inference')
 a=i[i.metric.str.endswith('_MINUS_AGE')].copy();nominal(a,'p_value');close(a.p_holm,holm(a.p_value),'Holm adjustment')
 lookup=c.set_index(['target','strategy','capacity']).capture
 for r in i.itertuples():
  v=lookup[r.target,r.metric,.2] if r.metric in STRATEGIES else lookup[r.target,r.metric.split('_MINUS_')[0],.2]-lookup[r.target,'AGE_ONLY',.2]
  close(r.estimate,v,'Age benchmark estimate')
 for r in s.itertuples():close(r.estimate,lookup[r.target,'S7',.2]-lookup[r.target,'S10',.2],'S7 vs S10 estimate')
 c['gain_over_age_pp']=[100*(r.capture-lookup[r.target,'AGE_ONLY',r.capacity]) for r in c.itertuples()]
 gains=c[c.strategy.ne('AGE_ONLY')].copy();need(len(gains)==48 and gains.gain_over_age_pp.gt(0).all(),'Age gains');need(a.estimate.gt(0).all() and a.p_holm.lt(.05).sum()==4,'Age inference anchor');need(s.estimate.gt(0).all() and s.lower95.lt(0).all() and s.upper95.gt(0).all(),'Direct comparison anchor')
 # Integrate the latest-US corrected decision curve, retaining the other three historical periods.
 h=x['dca_historical'].copy();u=x['dca_corrected'].copy();need(len(h)==480 and len(u)==192 and u.target.eq(TARGETS[-1]).all(),'DCA source size')
 h.threshold=h.threshold.round(2);u.threshold=u.threshold.round(2);key=['target','strategy','threshold'];need(set(h[h.target.eq(TARGETS[-1])][key].itertuples(index=False,name=None))==set(u[key].itertuples(index=False,name=None)),'DCA corrected keys')
 d=pd.concat([h[h.target.ne(TARGETS[-1])],u],ignore_index=True);need(len(d)==480 and not d.duplicated(key).any() and d.n_f4.eq(d.target.map(N)).all(),'DCA rows')
 need(d.treat_none.eq(0).all(),'Test-none value')
 for (t,st),g in d.groupby(['target','strategy']):close(np.sort(g.threshold),np.arange(1,17)/20,'DCA grid')
 for t,g in d.groupby('target'):
  p=g.treat_all*(1-g.threshold)+g.threshold;close(p,p.iloc[0],'Test-all prevalence');close(p.iloc[0],prev[c.target.eq(t)].iloc[0],'DCA and screening prevalence')
 v=d[d.strategy.isin(['S5_LOCAL','S7_LOCAL','S10_LOCAL'])].copy();keys(v,key,set(itertools.product(TARGETS,['S5_LOCAL','S7_LOCAL','S10_LOCAL'],np.round(np.arange(1,17)/20,2))))
 wide=v.pivot(index=['target','threshold'],columns='strategy',values='net_benefit').reset_index();wide=wide.merge(v[v.strategy.eq('S5_LOCAL')][['target','threshold','treat_all','treat_none']],on=['target','threshold'],validate='one_to_one');wide['S7_minus_S5']=wide.S7_LOCAL-wide.S5_LOCAL;wide['S10_minus_S5']=wide.S10_LOCAL-wide.S5_LOCAL
 return {'Capacity_Benchmark':records(c),'Age_Gains_All_Capacities':records(gains),'Top20_Inference':records(i),'Age_Top20_Contrasts':records(a),'S7_S10_Top20':records(s),'Decision_Curves':records(d),'Native_Decision_Curve_Comparisons':records(wide)}

def doc(b,path):
 d=doc_start();d.sections[0].top_margin=Inches(.42);d.sections[0].bottom_margin=Inches(.42);c=pd.DataFrame(b['Capacity_Benchmark']).set_index(['target','strategy','capacity']);i=pd.DataFrame(b['Age_Top20_Contrasts']).set_index(['target','metric']);s=pd.DataFrame(b['S7_S10_Top20']).set_index('target')
 for j,t in enumerate(TARGETS):
  if j==2:d.add_page_break()
  elif j:gap(d)
  rows=[]
  for cap in CAPS:
   for st in ['AGE_ONLY','S5','S7','S10']:
    r=c.loc[t,st,cap];rows.append([fmt(cap*100,0),SL[st],pct(r.capture),pct(r.PPV),fmt(r.NNS,1),fmt(r.cases_per_1000,1),'—' if st=='AGE_ONLY' else fmt(r.gain_over_age_pp,2)])
  table(d,'A'+str(j+1)+'. '+LABEL[t]+' (n = '+str(N[t])+')',['Testing capacity (%)','Strategy','Case capture (%)','PPV (%)','NNS','Cases per 1000 eligible','Capture gain vs age (pp)'],sep_groups(rows),[1.45,1.25,1.55,1.30,1.00,1.60,2.15],9.5,leftcols=(1,),merge_capacity=True)
 d.add_page_break();rows=[]
 for t in TARGETS:
  for st in ['S5','S7','S10']:
   r=i.loc[t,st+'_MINUS_AGE'];rows.append([LABEL[t],st+' vs age only',ci(r,100,2),pv(r.p_value),pv(r.p_holm)])
 table(d,'B. Case capture differences versus age only at 20% testing capacity',['Evaluation population','Comparison','Difference (95% CI), pp','Nominal P','Holm-adjusted P'],sep_groups(rows),[2.65,2.2,3.0,1.2,1.25],9.5,leftcols=(0,1));gap(d)
 table(d,'C. Case capture differences between S7 and S10 at 20% testing capacity',['Evaluation population','Comparison','Difference (95% CI), pp','Nominal P'],[[LABEL[t],'S7 vs S10',ci(s.loc[t],100,2),pv(s.loc[t].p_value)] for t in TARGETS],[2.65,2.2,3.0,2.45],9.5,leftcols=(0,1));gap(d)
 w=pd.DataFrame(b['Native_Decision_Curve_Comparisons']);w=w[w.threshold.eq(.2)].set_index('target')
 table(d,'D. Decision net benefit at probability threshold 0.20',['Evaluation population','S5','S7','S10','Test all','Test none'],[[LABEL[t],*[fmt(w.loc[t,k],4) for k in ['S5_LOCAL','S7_LOCAL','S10_LOCAL','treat_all','treat_none']]] for t in TARGETS],[2.8,1.5,1.5,1.5,1.5,1.5],9.5,leftcols=(0,));note(d,'Abbreviations: CI, confidence interval; NNS, number needed to screen; pp, percentage points; PPV, positive predictive value.');save(d,path)

if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
