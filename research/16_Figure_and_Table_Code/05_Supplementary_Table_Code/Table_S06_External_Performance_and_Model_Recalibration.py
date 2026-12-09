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
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'not generated'},indent=2),encoding='utf-8')
 return blocks

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');a=p.parse_args();root=a.root.resolve();data,h=read(root);blocks=prepare(data);print('[PASS]',NAME,{k:len(v) for k,v in blocks.items()});[print('[SOURCE]',k,v) for k,v in h.items()]
 if a.check:print('[PASS] Read-only check; no files changed.');return
 dest=root/OUT/NAME
 with tempfile.TemporaryDirectory(prefix='.supp_table_',dir=root) as td:
  td=Path(td);write(data,td,h,'local_frozen_sources');targets={p:dest/p.name for p in td.iterdir() if p.is_file()}
  if a.install:targets[Path(__file__)]=root/CODE/Path(__file__).name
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

NAME='Table_S06'
SCOPE='Original bidirectional transport of independently selected strategies, Korea 2024 and US 2021–2023 only; recalibration with independent update populations; corrected US design inference. Calibration and AUROC after transport/update are descriptive unless an approved interval exists. All 120 five-level Brier decompositions in source CSV.'
PIN={'transport_kr': ('07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/KR2024_R_Design_Contrasts.csv', 'eafd973e5cf827e4672ae8cc0b8465380c91f81f7f22037fbb7a0face91eebd1'), 'transport_us': ('07_Statistical_Results/Stage39/Current/Approved/Stage32_Corrected_US2021_2023_R_Design_Contrasts.csv', 'cda96e2d6c1848bbfac511768aa8ddd08e3de877ff8cf8c4d6ec2aadcaf42226'), 'paired_desc': ('07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/Target_Paired_Comparison.csv', '6042bd3bfbbecd9b691ff6fc62d86f4a5b2cedc8c2d34e23019b072da45430e7'), 'cal_desc': ('07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/Descriptive_Calibration_Comparison.csv', '829c6bf672c4bf406aef4e175941c43f0684c04240d0a4d18d89a93e3f932b5f'), 'decomposition': ('07_Statistical_Results/Stage39/Current/Exploratory/Stage38G_Brier_Decomposition_Calibration.csv', '0b38f8e9a4d7046bfba8173b6c773a846d58938398c1c155aa70cc694dc1f213'), 'cells': ('07_Statistical_Results/Stage39/Current/Approved/Stage38G_Cell_Estimates_CI.csv', '0bb8180cd430bb0d8f3ce985c190e1d79a119feb374b44b7d873370230f7f0de'), 'parameters': ('07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/M1_M2_Parameters.csv', '28d8c742b955dcf7d9dedd36c8b29c0b4db55c10cafc94443a2ac57d4c6b17dd'), 'validation': ('07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/Update_Validation.csv', '72990661fcbd514baecbbf10e4176060235be2d24aa63ef114d83ee0d219d68e'), 'update_kr': ('07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/KR2024_Stage33_R_Design_Metrics.csv', 'e67d584a232e726f6e51fe55cce8d8d72b61e84c99ffdbcfaa925f6e81a9bd3e'), 'update_us': ('07_Statistical_Results/Stage39/Current/Approved/Stage33_Corrected_US2021_2023_Stage33_R_Design_Metrics.csv', '686175ef53c558b24fa3cea7177004ab37dfe621bc0bc5ff69c8229e14c065a3'), 'native': ('07_Statistical_Results/Stage39/Current/Reporting/Stage39_Local_Strategy_Performance.csv', '16aec1366a0c6b2be8d6709092459e098cc59fab26ddc85cc62a00d85a884d4e')}
T=['KR2024','US2021_2023'];I=['I5','I7','I10'];M=['M0','M1','M2'];DIRECTION={'KR2024':'US → Korea','US2021_2023':'Korea → US'}
def prepare(x):
 v=x['validation'].copy();p=x['parameters'].copy();a=x['paired_desc'].copy();c=x['cal_desc'].copy();n=x['native'].copy();d=x['decomposition'].copy();cells=x['cells'].copy()
 keys(v,['target','information_set','method'],set(itertools.product(T,I,M)));keys(p,['target','information_set','method'],set(itertools.product(T,I,['M1','M2'])));keys(a,['target','information_set'],set(itertools.product(T,I)));keys(c,['target','information_set'],set(itertools.product(T,I)))
 need(v.n.eq(v.target.map(N)).all() and a.n.eq(a.target.map(N)).all(),'Sample size mismatch');need(p.beta.gt(0).all() and p.loc[p.method.eq('M1'),'beta'].eq(1).all(),'Invalid recalibration slope');need(p.update_period.eq(p.target.map({'KR2024':'KNHANES_2022_2023','US2021_2023':'NHANES_2015_2016'})).all() and p.update_population_n.eq(p.target.map({'KR2024':8243,'US2021_2023':3993})).all(),'Update population mismatch')
 if 'parameter_estimation_target_label_access' in p:need(p.parameter_estimation_target_label_access.astype(str).str.lower().eq('false').all(),'Target label access')
 pvx=p.set_index(['target','information_set','method']);vv=v.set_index(['target','information_set','method']);aa=a.set_index(['target','information_set']);cc=c.set_index(['target','information_set']);nn=n.set_index(['target','strategy']);need(len(n)==12,'Native rows')
 tr=[];updates=[];tt=[];uu=[]
 for t,k in zip(T,['kr','us']):
  trd=x['transport_'+k].copy();upd=x['update_'+k].copy();trd['target']=t;upd['target']=t;intervals(trd);intervals(upd)
  need(len(trd)==len(upd)==18 and trd.metric.is_unique and upd.metric.is_unique,'Inference rows');need(trd.inference.eq('FULL_ORIGINAL_SURVEY_DESIGN_F4_DOMAIN_T95').all(),'Transport method');need(upd.method.eq('FULL_DESIGN_F4_DOMAIN_CONDITIONAL_ON_UPDATE_PARAMS_T95').all(),'Update inference method');trd=trd.set_index('metric');upd=upd.set_index('metric');tt+=records(trd.reset_index());uu+=records(upd.reset_index())
  for i in I:
   h=i[1:];z=aa.loc[t,i];m0=vv.loc[t,i,'M0'];native=nn.loc[t,'S'+h+'_LOCAL'];imp=trd.loc['imp'+h];loc=trd.loc['loc'+h];loss=trd.loc['t'+h];close(loc.estimate,native.weighted_brier,'Native Brier');close(imp.estimate,m0.brier,'Imported Brier');close(loss.estimate,imp.estimate-loc.estimate,'Transport loss');close(z.auroc_imported,m0.AUROC_descriptive,'Transport AUROC');close(z.auroc_imported-z.auroc_local,z.auroc_imported_minus_local_DESCRIPTIVE_NO_CI,'AUROC difference');close(m0.calibration_O_over_E,z.weighted_target_prevalence/z.weighted_mean_risk_imported,'O/E')
   r=dict(target=t,information_set=i,source_country='US' if t=='KR2024' else 'Korea',n=N[t],df=DF[t],native_brier=loc.estimate,imported_brier=imp.estimate,imported_lower95=imp.lower95,imported_upper95=imp.upper95,loss=loss.estimate,loss_lower95=loss.lower95,loss_upper95=loss.upper95,auroc_imported=z.auroc_imported,auroc_difference=z.auroc_imported_minus_local_DESCRIPTIVE_NO_CI,calibration_intercept=m0.calibration_intercept,calibration_slope=m0.calibration_slope,calibration_O_over_E=m0.calibration_O_over_E)
   for fld,val in cc.loc[t,i].items():r['calibration_difference_'+fld]=val
   tr.append(r)
   for m in M:
    z=vv.loc[t,i,m];b=upd.loc[f'b_S{h}_{m}'];close(b.estimate,z.brier,'Updated Brier');close(z.AUROC_descriptive,m0.AUROC_descriptive,'AUROC invariance')
    row=dict(target=t,information_set=i,method=m,n=N[t],df=DF[t],alpha=0.,beta=1.,update_period='None (direct transport)',update_population_n=None,estimate=b.estimate,lower95=b.lower95,upper95=b.upper95,auroc=z.AUROC_descriptive,calibration_intercept=z.calibration_intercept,calibration_slope=z.calibration_slope,calibration_O_over_E=z.calibration_O_over_E,gain=None,gain_lower95=None,gain_upper95=None)
    if m!='M0':
     q=pvx.loc[t,i,m];r=upd.loc[f'd_S{h}_{m}_M0'];close(r.estimate,b.estimate-upd.loc[f'b_S{h}_M0'].estimate,'Paired update gain');row.update(alpha=q.alpha,beta=q.beta,update_period=q.update_period,update_population_n=int(q.update_population_n),gain=-r.estimate,gain_lower95=-r.upper95,gain_upper95=-r.lower95)
    updates.append(row)
   close(upd.loc[f'd_S{h}_M2_M1'].estimate,upd.loc[f'b_S{h}_M2'].estimate-upd.loc[f'b_S{h}_M1'].estimate,'M2−M1 contrast')
 need(len(updates)==18 and len(tr)==6,'Row counts');need(all(r['gain']>0 for r in updates if r['method']!='M0'),'Update improvement anchor')
 k=['target','role','algorithm','information_set'];keys(d,k,set(itertools.product(TARGETS,['local','cross'],['M03','M24','M29'],['I3','I5','I7','I9','I10'])));close(d.brier,d.uncertainty-d.grouped_resolution+d.grouped_reliability+d.within_bin_residual,'Brier identity');b=cells[cells.metric.eq('brier')];q=d.merge(b[k+['estimate']],on=k,validate='one_to_one');need(len(q)==120,'Brier merge');close(q.brier,q.estimate,'Brier cell identity')
 result={'Transport_Performance':tr,'Transport_Design_Inference':tt,'Recalibration_Performance':updates,'Recalibration_Design_Inference':uu,'Recalibration_Parameters':records(p),'Brier_Decomposition':records(d),'Transport_Discrimination':records(a),'Transport_Calibration_Differences':records(c)}
 result['M2_over_M1_Gain']=additional_gains(result)
 return result
def additional_gains(b):
 rows=[]
 for t in T:
  for i in I:
   h=i[1:];metric=f'd_S{h}_M2_M1'
   found=[r for r in b['Recalibration_Design_Inference'] if r['target']==t and r['metric']==metric]
   need(len(found)==1,'Missing or duplicate M2 vs M1 paired inference')
   r=found[0];rows.append(dict(target=t,information_set=i,estimate=-r['estimate'],lower95=-r['upper95'],upper95=-r['lower95'],se=r['se'],df=r['df'],method=r['method']))
 return rows

def doc(b,path):
 d=doc_start();rows=[]
 for r in b['Transport_Performance']:
  rows.append([LABEL[r['target']],r['source_country'],'S'+r['information_set'][1:],fmt(r['native_brier'],5),ci(dict(estimate=r['loss'],lower95=r['loss_lower95'],upper95=r['loss_upper95']),1000,2),fmt(r['auroc_imported']-r['auroc_difference']),fmt(r['auroc_difference']*1000,2)])
 table(d,'A. Direct cross-country transport differences',['Evaluation population','Source','Strategy','Native Brier score','ΔBrier score (95% CI), ×1000','Native AUROC','ΔAUROC ×1000'],rows,[2.10,.85,.85,1.40,2.75,1.20,1.44],9,leftcols=(0,));gap(d)
 for t in T:
  rs=[]
  for r in b['Recalibration_Performance']:
   if r['target']!=t:continue
   gain='—' if r['gain'] is None else ci(dict(estimate=r['gain'],lower95=r['gain_lower95'],upper95=r['gain_upper95']),1000,2)
   rs.append(['S'+r['information_set'][1:],r['method'],fmt(r['alpha']),fmt(r['beta']),ci(r,1,5),gain,fmt(r['auroc']),fmt(r['calibration_intercept']),fmt(r['calibration_slope']),fmt(r['calibration_O_over_E'])])
  table(d,('B. ' if t==T[0] else 'C. ')+DIRECTION[t]+' | '+LABEL[t]+' (n = '+str(N[t])+')',['Strategy','Update','Update α','Update β','Brier score (95% CI)','Brier gain vs M0 (95% CI), ×1000','AUROC','Logistic calibration intercept','Calibration slope','O/E'],rs,[.65,.62,.72,.72,2.03,2.15,.72,1.19,.92,.87],8.7,leftcols=());gap(d)
 gains=additional_gains(b);rows=[]
 for t in T:
  rows.append([DIRECTION[t]]+[ci(next(r for r in gains if r['target']==t and r['information_set']==i),1000,2) for i in I])
 table(d,'D. Additional Brier gain of M2 over M1 (nominal 95% CI), ×1000',['Transport direction','S5','S7','S10'],rows,[2.16,2.81,2.81,2.81],9,leftcols=(0,));save(d,path)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
