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

NAME="Table_S03"
SCOPE="Thirty registered algorithms, prospective Stage13 search grids and implementation policies; Stage19 dependency probes are not proof of identical backend versions in every fit. Thirty Stage38D task configurations, including 18 reused and 12 refitted models."
PIN={'kr_registry': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Model_Registry.csv', '1c956a8aef9315cc6693060629a95dcd01f778672cb271e87ef5337b050017ab'), 'us_registry': ('05_Modeling_and_Validation/02_US_Experiments/Stage19_20261117T141341_573868Z/US_30_Model_Registry.csv', '708c06d40abb040eb58b11f4c83ddd14a847479b66ab9b23f951d9af7cc6621b'), 'hyper': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Hyperparameter_Protocol.json', 'c0f6b8cf33da0f6e2564ae9f5e89c556b7af4b67407a3f5008d3354416d4240c'), 'code': ('13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 13_Korea_I5_30_Algorithm_Development.py', 'cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2'), 'kr_prep': ('05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Foldwise_Preprocessing_Contract.json', 'cc24c5afb85f29f23c6bab4d0233f4da58fd905464b42e9eba428c2ced03b775'), 'us_prep': ('05_Modeling_and_Validation/02_US_Experiments/Stage19_20261117T141341_573868Z/US_Preprocessing_Contract.json', '53e154ac46cf266a3d801783b830dfc4837ba3979bd9244c396644226f302a7b'), 'fixed': ('05_Modeling_and_Validation/Stage38D/Stage38D_20261125T065532_200660Z/Model_Manifest.json', 'f552cf7079952b85cbc6da477b54bcd406957e6f9c4b952015e66f44b076ac20')}
LABELS=['Logistic regression','Ridge logistic regression','Elastic net logistic regression','Restricted cubic spline logistic regression','Generalized additive model','Explainable boosting machine','Classification and regression tree','Bagging','Random forest','Extremely randomized trees','AdaBoost','Histogram gradient boosting','XGBoost','LightGBM','CatBoost','NGBoost','Linear support vector machine','Radial basis function support vector machine','K-nearest neighbors','Linear discriminant analysis','Small multilayer perceptron','RealMLP','TabM','Feature Tokenizer + Transformer','LASSO logistic regression (L1)','Weighted Gaussian naive Bayes','Shrinkage quadratic discriminant analysis','TabR','AutoGluon','FLAML']

IDS=[f"M{i:02d}" for i in range(1,31)]

# Read the exact, hash-verified search-grid definition only, not the training program.
def grid_from_source(text,hyper):
 tree=ast.parse(text);functions=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='param_grids'];need(len(functions)==1,'Missing original grid definition')
 # Pinned function is pure grid construction: no import or training execution.
 ns={'itertools':itertools,'need':need};exec(compile(ast.Module(body=functions,type_ignores=[]),'<pinned grid definition>','exec'),ns);return ns['param_grids'](hyper)
def literal_from_source(tree,key):
 matches=[n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id==key for t in n.targets)]
 need(len(matches)==1,f'Expected one source assignment: {key}');return ast.literal_eval(matches[0].value)
def format_value(x):
 if x is None:return 'None'
 if isinstance(x,list):return '('+', '.join(map(str,x))+')'
 return str(x)
def grid_text(g):
 if g==[{}]:return 'No grid search'
 keys=list(g[0]);parts=[]
 for k in keys:
  vals=list(dict.fromkeys(format_value(x[k]) for x in g));parts.append(k+' = '+', '.join(vals))
 return '; '.join(parts)
# Explicit constants transcribed from the pinned Stage13 implementation; not generic estimator defaults.
FIXED=['No penalty; max_iter 3000','max_iter 3000','Elastic net; saga; max_iter 4000','4 training quantile knots; max_iter 3000','max_iter 150','No interactions','min_samples_leaf 25','Base tree depth 5','200 trees','200 trees','150 estimators','max_iter 200','200 estimators; learning_rate 0.05; hist','Binary objective; 12 grid combinations','200 iterations; learning_rate 0.05','learning_rate 0.04','Linear kernel; grouped Platt calibration','RBF kernel; grouped Platt calibration','Distance weighting','SVD (None); LSQR (auto)','max_iter 300; no early stopping','CPU; n_cv 1; n_refit 0','CPU; n_cv 1; n_refit 0','CPU; n_cv 1; n_refit 0','L1; liblinear; max_iter 3000','Gaussian class likelihood','Weighted covariance shrinkage and ridge','CPU; n_cv 1; n_refit 0','120 s per fit; medium_quality; 1 CPU; no GPU/bagging/dynamic stacking/weighted ensemble','120 s budget; explicit PSU holdout; log loss; 1 job']
def prepare(x):
 kr=x['kr_registry'];us=x['us_registry'];need(len(kr)==len(us)==30 and set(kr.method_id)==set(us.method_id)==set(IDS),'Registry identities mismatch')
 kr=kr.set_index('method_id');us=us.set_index('method_id');need(all(json.loads(us.loc[m,'stage12_kr_registry_source_row_json'])[0]['method_id']==m and json.loads(us.loc[m,'stage12_kr_registry_source_row_json'])[0]['official_method_name']==kr.loc[m,'official_method_name'] for m in IDS),'Registry parent identities differ')
 need(set(us.stage12_kr_registry_file_sha256)=={PIN['kr_registry'][1]},'US registry not linked to pinned KR registry')
 tree=ast.parse(x['code']);unweighted=literal_from_source(tree,'UNWEIGHTED');auto=literal_from_source(tree,'AUTO');backend=literal_from_source(tree,'BACKEND_GROUPED');seed=literal_from_source(tree,'SEED');need(seed==20261116,'Seed changed');grids=grid_from_source(x['code'],x['hyper']);need(set(grids)==set(IDS),'Incomplete grid')
 need(x['kr_prep']['fit_scope']=='ONLY_RELEVANT_TRAINING_PSU_GROUPS' and x['us_prep']['fit_only_within_relevant_training_psu_folds'] is True,'Preprocessing scope changed')
 rows=[]
 for i,m in enumerate(IDS):
  a=kr.loc[m];u=us.loc[m];weight='Unweighted' if m in unweighted else 'API forwarded; backend unverified' if m in auto else 'Weighted fit'
  prep='Spline (4 knots)' if m=='M04' else 'Native missing mode' if m in {'M12','M13','M14','M15'} else 'Linear transform'
  if m in backend:prep+='; PSU holdout'
  rows.append(dict(method_id=m,algorithm=LABELS[i],registry_name=a.official_method_name,stage12_dependency=a.dependency_package,stage19_probe=u.optional_dependency_probe,stage19_probe_version=str(u.optional_dependency_version),compute_tier=a.compute_tier,preprocessing=prep,grid=grid_text(grids[m]),grid_n=len(grids[m]),fixed_settings=FIXED[i],training_weight_policy=weight,seed=seed,full_grid_json=compact_json(grids[m]),registry_kr_json=compact_json(a.to_dict()),registry_us_json=compact_json(u.to_dict())))
 manifest=x['fixed'];entries=manifest['entries'];need(len(entries)==30 and len({r['task'] for r in entries})==30,'Fixed family tasks mismatch')
 need(set(r['task'] for r in entries)=={f'{c}_{m}_{l}' for c in ('KR','US') for m in ('M03','M24','M29') for l in ('I3','I5','I7','I9','I10')},'Fixed family keys mismatch')
 fixed_rows=[]
 for r in entries:
  c,m,l=r['task'].split('_');fixed_rows.append(dict(country=c,method_id=m,information_set=l,action=r['action'],family=r['family'],params=compact_json(r['params']),folder=r['folder'],feature_count=len(r['features']),features=compact_json(r['features']),frozen_entry_json=compact_json(r)))
 need(sum(r['action']=='REUSED' for r in fixed_rows)==18 and sum(r['action']=='REFIT' for r in fixed_rows)==12,'Fixed family reuse/refit mismatch')
 return {'Candidate_Configurations':rows,'Fixed_Family_Configurations':fixed_rows}

def doc(b,path):
 d=doc_start(); rows=b['Candidate_Configurations']; hdr=['ID','Candidate algorithm','Stage19 dependency probe (version)','Foldwise preprocessing','Search grid and explicit settings','Training-weight policy','Compute tier']
 widths=[.46,1.73,1.03,1.32,3.85,1.50,.70]
 for i in range(2):
  if i:d.add_page_break()
  vals=[]
  for r in (rows[:18] if i==0 else rows[18:]):
   vals.append([r['method_id'],r['algorithm'],r['stage19_probe']+' ('+r['stage19_probe_version']+')',r['preprocessing'],r['grid']+'; '+r['fixed_settings'],r['training_weight_policy'],r['compute_tier'].replace('Tier ','')])
  table(d,'A. Candidate algorithms and development settings'+(' (continued)' if i else ''),hdr,vals,widths,8.2,leftcols=(1,2,3,4,5))
  if i==0:
   gap(d);table(d,'Shared development settings',['Setting','Specification'],[['Random seed (where applicable)',str(rows[0]['seed'])],['Foldwise transformations','Training-only continuous median / categorical mode; standardisation and fixed education indicators'],['Backend internal tuning','Explicit group-disjoint PSU holdout (20% of groups) for deep / AutoML backends']], [2.75,7.84],8.5,leftcols=(0,1))
 gap(d);f=b['Fixed_Family_Configurations'];v=[]
 for c in ('KR','US'):
  for m in ('M03','M24','M29'):
   g=[r for r in f if r['country']==c and r['method_id']==m];need(len({r['params'] for r in g})==1,'Parameters differ across layers')
   params=json.loads(g[0]['params']);v.append(['Korea' if c=='KR' else 'US',m+' '+LABELS[IDS.index(m)],'; '.join(k+' = '+str(x)+(' s' if k=='time_limit' else '') for k,x in params.items()),', '.join(r['information_set'] for r in g if r['action']=='REUSED') or '—',', '.join(r['information_set'] for r in g if r['action']=='REFIT') or '—'])
 table(d,'B. Fixed-family model configurations', ['Development population','Algorithm','Frozen parameters','Reused models','Refitted models'],v,[1.36,2.10,3.35,1.85,1.93],9,leftcols=(0,1,2))
 # Explicit page-break paragraphs carry no visible text except a break.
 need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Unexpected shading/drawing');d.save(path)
if __name__=='__main__':
 try:main()
 except Exception as e:raise SystemExit('[STOP] '+str(e))
