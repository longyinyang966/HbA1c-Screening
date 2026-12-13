#!/usr/bin/env python3
"""Aggregate-only supplement table builder. Frozen files are read-only; panel C excludes the historical exclusions display column; counts retained in source data."""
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
PER=[('KNHANES','2022'),('KNHANES','2023'),('KNHANES','2024'),('NHANES','2011_2012'),('NHANES','2013_2014'),('NHANES','2015_2016'),('NHANES','2017_March2020'),('NHANES','2021_2023')]
EARLY=[k for k in PER if k!=('KNHANES','2024')]
LABEL=dict(zip(PER,['Korea 2022','Korea 2023','Korea 2024','US 2011–2012','US 2013–2014','US 2015–2016','US 2017–March 2020','US 2021–2023']))
SHORT=LABEL.copy()
FEATURES=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
FLABEL=['Age','Female sex','Body mass index','Waist circumference','Current cigarette smoking','Educational attainment','Hypertension history','Systolic blood pressure','Diastolic blood pressure','Sedentary time']
LAYER=[3,5,3,3,5,7,7,9,9,10]
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def row(rows,key):
 v=[r for r in rows if (r['country'],r['period'])==key];need(len(v)==1,f'Invalid unique cycle {key}');return v[0]
def num(r,k):
 v=float(r[k]);need(math.isfinite(v) and v.is_integer(),f"Non-integer count {k}");return int(v)
def verified_path(root, rel, expected):
 p=(root/rel).resolve()
 need(p.is_relative_to(root) and p.is_file(),f'Missing frozen source: {rel}')
 need(isinstance(expected,str) and len(expected)==64 and all(c in '0123456789abcdef' for c in expected),f'Invalid expected SHA-256: {rel}')
 actual=sha(p)
 need(actual==expected,f'Source hash mismatch: {rel}\n  expected: {expected}\n  observed: {actual}')
 return p

# Counts and SHA-256 values independently verified by the author's
# Historical_Weight_Frame_Audit.py run. These pins bind the reporting
# correction to the exact raw NHANES files; historical freezes stay intact.
HISTORICAL_NHANES = {
 ('NHANES','2011_2012'): ('DEMO_G.xpt','WTMEC2YR',9756,9338,14,31,17,'eaf0525d1952626885af3e935415a1f66ad62c18698080e7354789c125af252d'),
 ('NHANES','2013_2014'): ('DEMO_H.xpt','WTMEC2YR',10175,9813,15,30,15,'f8f0cbb3085a323d4cde22349b164878fea1e64dbc404e65b5815c7816b547d7'),
 ('NHANES','2015_2016'): ('DEMO_I.xpt','WTMEC2YR',9971,9544,15,30,15,'c9297c6c37ae8f78f29be9568fa2a03cf3b112616a39afee04030fc775a66a0d'),
 ('NHANES','2017_March2020'): ('P_DEMO.xpt','WTMECPRP',15560,14300,24,49,25,'2e46c6c26bf77cd8989f64011ace12cbf42c0f3e03414eb59acc5328c8f87913'),
}
SAS_ZERO=5.397605346934028e-79

def raw_weight_counts(root,hashes):
 import numpy as np
 import pandas as pd
 result={}
 base=root/'02_Raw_Data_READ_ONLY'/'NHANES'
 for key,(name,wcol,total,expected,ns,np_,df,h) in HISTORICAL_NHANES.items():
  candidates=sorted(p for p in base.rglob('*') if p.is_file() and p.name.lower()==name.lower())
  need(bool(candidates),f'Missing raw weight file: {name}')
  for candidate in candidates:
   verified_path(root,str(candidate.relative_to(root)),h)
  p=candidates[0]
  hashes[str(p.relative_to(root))]=h
  d=pd.read_sas(p,format='xport')
  d.columns=d.columns.str.upper()
  ids=pd.to_numeric(d.SEQN,errors='raise').to_numpy(float)
  need(np.isfinite(ids).all() and (ids>0).all() and (ids==np.floor(ids)).all() and pd.Index(ids).is_unique,f'Invalid SEQN: {name}')
  w=pd.to_numeric(d[wcol],errors='raise').to_numpy(float)
  zero=(w==0)|np.isclose(w,SAS_ZERO,rtol=1e-12,atol=0)
  positive=np.isfinite(w)&(w>0)&~zero
  need((zero|positive).all() and np.array_equal(positive,d.RIDSTATR.eq(2).to_numpy()),f'Invalid weight/MEC status: {name}')
  def groups(frame):
   a=frame[['SDMVSTRA','SDMVPSU']]
   need(not a.isna().any().any(),f'Missing survey group: {name}')
   pairs=set(a.itertuples(index=False,name=None))
   nstr=len({i[0] for i in pairs})
   return (nstr,len(pairs),len(pairs)-nstr),pairs
  g0,p0=groups(d);g1,p1=groups(d.loc[positive])
  need((len(d),int(positive.sum()),int(zero.sum()))==(total,expected,total-expected),f'Raw count mismatch: {name}')
  need(g0==g1==(ns,np_,df) and p0==p1,f'Raw PSU/stratum mismatch: {name}')
  result[key]=dict(raw_n=len(d),positive_n=int(positive.sum()),zero_n=int(zero.sum()),strata=ns,psus=np_,df=df,weight=wcol,sha256=h)
  print(f'[RAW_WEIGHT_PASS] {key[1]}: {total} -> {expected}; zero={total-expected}; strata={ns}; PSUs={np_}; df={df}')
 return result

def read(root):
 data={};hashes={}
 # Stage38D uses this exact pinned manifest and the outputs map for both development files.
 rel,h=STAGE10_MANIFEST
 manifest_path=verified_path(root,rel,h)
 manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
 hashes[rel]=h
 outputs=manifest.get('outputs')
 need(isinstance(outputs,dict),'Stage10 Manifest outputs map missing')
 sources=dict(PIN)
 for k,rel in DEV_FILES.items():
  need(rel in outputs,f'Development file missing from signed Stage10 outputs: {rel}')
  sources[k]=(rel,outputs[rel])
 for k,(rel,h) in sources.items():
  p=verified_path(root,rel,h);hashes[rel]=h
  if p.suffix=='.json':data[k]=json.loads(p.read_text())
  elif p.suffix=='.parquet':
   import pandas as pd
   d=pd.read_parquet(p,columns=['period','participant_id','Y_HbA1c_ge_5p7_candidate'])
   for col in ('period','participant_id'):
    d[col]=d[col].astype('string').str.strip()
    need(d[col].notna().all() and d[col].str.len().gt(0).all(),f'Development key missing: {k}/{col}')
   if k=='devus':d['period']=d['period'].str.replace('-','_',regex=False)
   need(set(d['period'])==({'2022','2023'} if k=='devkr' else {'2011_2012','2013_2014'}),f'Development period mismatch: {k}')
   y=pd.to_numeric(d['Y_HbA1c_ge_5p7_candidate'],errors='raise')
   need(not d.duplicated(['period','participant_id']).any() and y.notna().all() and set(y)=={0,1},f'Development membership/outcome invalid: {k}')
   data[k]={'n':len(d),'events':int(y.sum())}
  else:
   with p.open(encoding='utf-8-sig',newline='') as f:data[k]=list(csv.DictReader(f))
 data['historical_raw_weights']=raw_weight_counts(root,hashes)
 return data,hashes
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
def table(d,block,headers,rows,widths,size=9,leftcols=(0,),group_rows=(),indent_rows=()):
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
 for i,vals in enumerate(rows):
  need(len(vals)==len(headers),'Row width mismatch');rr=new()
  for j,(c,v) in enumerate(zip(rr.cells,vals)):
   para=ctext(c,v,i in group_rows and j==0,j in leftcols,size)
   if j==0 and i in indent_rows:para.paragraph_format.left_indent=Inches(.14)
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
 (folder/(NAME+'_QC_Report.json')).write_text(json.dumps({'status':'PASS','mode':mode,'source_hashes':hashes,'row_counts':{k:len(v) for k,v in blocks.items()},'scope':SCOPE,'publication_release':'author review required','table_title_legend':'not generated','panel_C_display':'8 columns; historical exclusions retained in source CSV only','historical_weight_reporting':{key[1]:v for key,v in data['historical_raw_weights'].items()},'historical_weight_scope':'Raw weight counts and occupied design groups verified; reporting correction only. Does not certify Stage38 bootstrap, other stages, actual development weights or global Holm decisions.'},indent=2),encoding='utf-8')
 return blocks

AGGREGATE_COUNTS={'Cohort_Flow':88,'Historical_Scoreability':7,'Survey_Design':8,'Final_Populations':6}
AGGREGATE_FLOATS={}
def validate_aggregate(b):
 keys=lambda rows,fields:{tuple(r[f] for f in fields) for r in rows}
 need(keys(b['Cohort_Flow'],('country','period','step'))=={k+(s,) for k in PER for s in STEPS+['F1','VALID_LAB','COMMON_SAMPLE']},'Cohort flow keys differ')
 need(keys(b['Historical_Scoreability'],('country','period'))==set(EARLY),'Scoreability cycle keys differ')
 need(keys(b['Survey_Design'],('country','period'))==set(PER),'Survey design cycle keys differ')
 need([(int(r['n']),int(r['events'])) for r in b['Final_Populations']]==[(8243,2058),(8202,2593),(4369,1211),(3993,1353),(5887,2125),(4572,1431)],'Final population counts/order differ from frozen expectations')

def aggregate_render(root, args):
 # Display-only rebuild from existing aggregate CSV exports. No prepare(), raw records,
 # model execution, or statistical inference. The full pinned-source route is unchanged.
 import os, io
 folder=root/OUT/NAME
 source_dir=args.aggregate_dir.resolve() if args.aggregate_dir else folder
 need(not args.install,'Install these same-name scripts directly; --install is not supported in aggregate mode')
 blocks={}; snapshots={}
 for key, count in AGGREGATE_COUNTS.items():
  p=source_dir/(NAME+'_'+key+'.csv');need(p.is_file(),f'Missing aggregate CSV: {p}')
  raw=p.read_bytes();snapshots[p]=hashlib.sha256(raw).hexdigest()
  reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')));rows=list(reader)
  need(len(rows)==count and all(None not in r and None not in r.values() for r in rows),f'Unexpected aggregate CSV structure: {p}')
  for r in rows:
   for field in AGGREGATE_FLOATS.get(key,()):
    r[field]=float(r[field]);need(math.isfinite(r[field]),f'Nonfinite display field: {p}/{field}')
  if key=="Survey_Design":
   for r in rows:r["excluded_invalid_historical_weights"]=int(r["excluded_invalid_historical_weights"])
  blocks[key]=rows
  print('[AGGREGATE SHA256]',p.name,snapshots[p])
 validate_aggregate(blocks)
 if args.check:
  print('[PASS] Aggregate input check; no files changed.');return
 target=folder/(NAME+'.docx');need(args.replace or not target.exists(),'Existing DOCX; use --replace')
 need(not target.is_symlink(),'Refusing symlink output')
 folder.mkdir(parents=True,exist_ok=True)
 with tempfile.TemporaryDirectory(prefix='.aggregate_render_',dir=folder) as tmp:
  p=Path(tmp)/target.name;doc(blocks,p)
  need(bool(Document(p).tables),'Missing generated Word tables')
  need(all(hashlib.sha256(q.read_bytes()).hexdigest()==h for q,h in snapshots.items()),'Aggregate source changed during build')
  os.replace(p,target)
 print('[PASS]',target,'; aggregate CSVs unchanged; original pinned evidence not independently verified in this mode')


def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');p.add_argument('--aggregate-only',action='store_true');p.add_argument('--aggregate-dir',type=Path);a=p.parse_args();root=a.root.resolve()
 if a.aggregate_only:return aggregate_render(root,a)
 need(a.aggregate_dir is None,'--aggregate-dir requires --aggregate-only');data,h=read(root);blocks=prepare(data);print('[PASS]',NAME,{k:len(v) for k,v in blocks.items()});[print('[SOURCE]',k,v) for k,v in h.items()]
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

STAGE10_MANIFEST=('04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Stage10_Manifest.json', 'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99')
DEV_FILES={'devkr': '04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Development/KNHANES_DEVELOPMENT_I10_COMMON.parquet', 'devus': '04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'}
PIN={'flow': ('03_Joint_Data_Harmonization/02_Cohort_Eligibility/Stage03_20261112T052205_138610Z/Cohort_Flow.csv', '57ba9f458c2d74233d9cdfcbf654939da3cc62d7223001da54e2e58f39cea0f4'), 'cascade': ('03_Joint_Data_Harmonization/02_Cohort_Eligibility/Stage03_20261112T052205_138610Z/Screening_Cascade_by_Period.csv', 'dedf7805a2270cd278a1a4ff6df6c308861dff98192c5d355335b8b8f95fa12c'), 'coverage': ('03_Joint_Data_Harmonization/05_Missingness_and_Scoreability/Stage07_20261113T071947_811990Z/Stage07_Scoreability_and_Fallback_Coverage.csv', '1146a58b551ce31bd476bfc4f459bf4891b988cb1963d9a1c2842c4da67bd1d2'), 'freeze': ('04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Seven_Period_Freeze_Cascade.csv', '04a791855a0cdbadb2c5528ef9e3ac0452719a6ac514583638fa96fb9ad3f07d'), 'design': ('03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/Seven_Period_Design_QC.csv', 'ab3ae06db9b7091862a4b39d3632d37b3f1834f73e5a68c79ddbe5f4d534dd64'), 'survey': ('03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/Eight_Period_Survey_Contract.csv', '5302d0c73dd86c49d63fc7ed2a7ee2e8ad34a7d500279f8eee8e7b720d413b7c'), 'rcheck': ('03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/R_survey_reference_checks.csv', 'a26dbc60112e552868506bb6827c46e0e846f5620c9c579ed0f7d0899132bada'), 'krpoint': ('07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/Python_Independent_Point_Estimates.json', 'b2cce8cd6e5827b5b6b65ce89ba0b9685209d949e3a3865bf8872a13ed46ae43'), 'us1': ('07_Statistical_Results/Stage26/Stage26_20261119T043231_137829Z/Stage26_Cohort_Denominator.json', 'df95d76024ba3e1e0b7326f3fad14a0a32c300cf98a4c3733403cbc86bcddf1c'), 'us2': ('07_Statistical_Results/Stage27/Stage27_20261119T070147_720747Z/Stage27_Cohort_Denominator.json', 'd504daccc653a3851e2f2c61a7f45df1485eee2a6ca75e41044e5371397d9df9'), 'us3': ('07_Statistical_Results/Stage28/Stage28_20261119T081933_755689Z/Stage28_Cohort_Denominator.json', '9079e973bc34fd081d7632990c72c8fa4a8674822920d0c1884dd9090bced1aa'), 'krmeta': ('07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/Controlled_Release/Stage25_Release_Denominator_Manifest.json', '34cab522b19fb61d334ed50742c74c69a5d6f2645ce0c271a09f4779d6a7859a'), 'audit': ('14_Quality_Control_and_Audit/Stage40/Stage40_For_20261127T130124_011989Z/Stage40_Audit_Report.json', 'd365d571b61f03c49a50cc74f5c70348b972a4d9fd32905a14a49bb4a265b552')}

NAME='Table_S01'
SCOPE='Eight-cycle clinical screening cascade and survey design; seven-cycle historical preprocessing coverage; six final analytic populations. Historical NHANES positive-weight denominators verified against pinned raw demographic files. Preprocessing coverage is not an operational or final F3 evaluation.'
STEPS=['SOURCE_PARTICIPANTS','AGE_MISSING','AGE_UNDER_20','SEX_UNKNOWN','PRIOR_DIABETES_DIAGNOSIS','DIABETES_HISTORY_UNKNOWN','CURRENT_PREGNANCY','PREGNANCY_STATUS_UNDETERMINED']
STEP_NAMES=['Source participants (F0)','Age missing','Age below 20 years','Sex unknown','Prior diabetes diagnosis','Diabetes history unknown','Current pregnancy','Pregnancy status undetermined']
def prepare(x):
 need(len(x['flow'])==64 and len(x['coverage'])==len(x['freeze'])==len(x['design'])==len(x['rcheck'])==7 and len(x['survey'])==8,'Unexpected frozen row count')
 flow=[];cover=[];design=[];final=[]
 for key in PER:
  c=row(x['cascade'],key);f=[r for r in x['flow'] if (r['country'],r['period'])==key];need([r['step'] for r in f]==STEPS,'Flow order mismatch');n=num(c,'source_n');cur=n
  for j,r in enumerate(f):
   exc=num(r,'excluded_at_step');cur-=exc;need(cur==num(r,'remaining_n'),'Cascade arithmetic mismatch');flow.append(dict(country=key[0],period=key[1],step=STEPS[j],excluded_n=exc,remaining_n=cur))
  need(cur==num(c,'clinical_candidate_n'),'Clinical denominator mismatch');kr=key==('KNHANES','2024')
  if kr:
   m=x['krmeta'];need((m['clinical_n'],m['valid_lab_clinical_n'],m['f4_n'],m['f4_unweighted_cases'],m['full_survey_frame_n'])==(5164,4985,4369,1211,6997),'KR release denominator mismatch');lab=m['valid_lab_clinical_n'];common=m['f4_n'];positive=6997;strata=27;psu=192;df=165
  else:
   a=row(x['freeze'],key);b=row(x['coverage'],key);r=row(x['rcheck'],key);q=row(x['design'],key);lab=num(a,'lab_n');common=num(a,'I10_common_n');need(lab==num(c,'valid_hba1c_n')==num(b,'hba1c_lab_observed_n')==num(r,'b_domain_n') and common==num(b,'measured_I10_scoreable_n')==num(r,'domain_n'),'Frozen denominator mismatch');need(num(a,'clinical_n')==num(b,'clinical_candidate_n')==cur,'Clinical denominator mismatch')
   positive=num(q,'eval_weight_positive_n');strata=num(q,'positive_eval_strata');psu=num(q,'positive_eval_psus');df=num(q,'positive_eval_design_df')
   if key==('NHANES','2021_2023'):need(positive==7199,'Historical frame mismatch');positive=6750
   cc=[num(b,'clinical_I'+str(k)+'_scoreable_n') for k in (5,7,9,10)];mm=[num(b,'measured_I'+str(k)+'_scoreable_n') for k in (5,7,10)];need(cur>=cc[0]>=cc[1]>=cc[2]>=cc[3] and lab>=mm[0]>=mm[1]>=mm[2],'Non-nested coverage');cover.append(dict(country=key[0],period=key[1],clinical_n=cur,lab_n=lab,**{'clinical_I'+str(k):v for k,v in zip((5,7,9,10),cc)},**{'measured_I'+str(k):v for k,v in zip((5,7,10),mm)}))
  need(n>=cur>=lab>=common,'Final denominator nesting mismatch');flow.extend([dict(country=key[0],period=key[1],step='F1',excluded_n='',remaining_n=cur),dict(country=key[0],period=key[1],step='VALID_LAB',excluded_n=cur-lab,remaining_n=lab),dict(country=key[0],period=key[1],step='COMMON_SAMPLE',excluded_n=lab-common,remaining_n=common)])
  sv=row(x['survey'],key);need(psu-strata==df,'Design df mismatch');target={('KNHANES','2024'):'KR2024',('NHANES','2015_2016'):'US2015_2016',('NHANES','2017_March2020'):'US2017_Mar2020',('NHANES','2021_2023'):'US2021_2023'}.get(key)
  # First validate the frozen historical metadata as originally recorded.
  if target:need(x['audit']['design'][target]==dict(F4_n=common,df=df,full_positive_n=positive),'Stage40 design mismatch')
  excluded=449 if key==('NHANES','2021_2023') else 0
  if key in HISTORICAL_NHANES:
   raw=x['historical_raw_weights'][key]
   need(n==positive==raw['raw_n'] and (strata,psu,df)==(raw['strata'],raw['psus'],raw['df']),'Historical frozen/raw reporting metadata mismatch')
   need(sv['hba1c_evaluation_weight']==raw['weight'],'Historical weight field mismatch')
   # Only correct the reported positive-frame denominator; F0 and F4 stay fixed.
   positive=raw['positive_n'];excluded=raw['zero_n']
   need(common<=positive and positive+excluded==n,'Corrected denominator mismatch')
   print(f'[REPORTING_CORRECTION] {key[1]}: positive_full_n={positive}; excluded_zero_weight={excluded}; common_n={common}')
  design.append(dict(country=key[0],period=key[1],role='Evaluation' if target else 'Development',evaluation_weight=sv['hba1c_evaluation_weight'],stratum_field=sv['stratum_field'],psu_field=sv['psu_field'],positive_full_n=positive,full_strata=strata,full_psus=psu,df=df,common_n=common,excluded_invalid_historical_weights=excluded))
 for k,label,n,events in [('devkr','Korea 2022–2023',8243,2058),('devus','United States 2011–2014',8202,2593)]:
  need(x[k]==dict(n=n,events=events),'Development event count mismatch');final.append(dict(population=label,role='Development',n=x[k]['n'],events=x[k]['events']))
 k=x['krpoint'];need(k['n']==4369 and k['cases']==1211,'KR final outcome mismatch');final.append(dict(population='Korea 2024',role='Evaluation',n=4369,events=1211))
 for k,label,n,e in [('us1','United States 2015–2016',3993,1353),('us2','United States 2017–March 2020',5887,2125),('us3','United States 2021–2023',4572,1431)]:
  q=x[k];need(q['i10_common_valid_label_legal_weight_n']==n and q['y_positive_n']==e,'US final outcome mismatch');final.append(dict(population=label,role='Evaluation',n=n,events=e))
 need(sum(r['n'] for r in final if r['role']=='Development')==16445 and sum(r['n'] for r in final if r['role']=='Evaluation')==18821,'Sample totals mismatch');return {'Cohort_Flow':flow,'Historical_Scoreability':cover,'Survey_Design':design,'Final_Populations':final}
def doc(b,path):
 d=doc_start();ix={(r['country'],r['period'],r['step']):r for r in b['Cohort_Flow']};labels=['Characteristic']+[SHORT[k] for k in PER];vals=[]
 for step,label in zip(STEPS,STEP_NAMES):vals.append([label]+[ix[k+(step,)]['remaining_n' if step=='SOURCE_PARTICIPANTS' else 'excluded_n'] for k in PER])
 vals.insert(1,['Excluded:']+['']*len(PER))
 for step,label in [('F1','Clinical candidates (F1)'),('VALID_LAB','Valid HbA1c measurement'),('COMMON_SAMPLE','Final common sample')]:vals.append([label]+[ix[k+(step,)]['remaining_n'] for k in PER])
 table(d,'A   Cohort selection (unweighted counts)',labels,vals,[2.55]+[1.00]*8,9,group_rows=(1,),indent_rows=range(2,9))
 gap(d);c=b['Historical_Scoreability'];table(d,'B   Historical scoreability in development and pre-2024 survey cycles', ['Survey cycle','Clinical n','Clinical I5','Clinical I7','Clinical I9','Clinical I10','Measured n','Measured I5','Measured I7','Measured I10'],[[LABEL[r['country'],r['period']]]+[r[k] for k in ['clinical_n','clinical_I5','clinical_I7','clinical_I9','clinical_I10','lab_n','measured_I5','measured_I7','measured_I10']] for r in c],[1.77]+[.97]*9,8.8)
 d.add_page_break();table(d,'C   Survey design by cycle',['Survey cycle','Role','Evaluation weight','Positive full frame','Strata','PSUs','Design df','Common sample'],[[LABEL[r['country'],r['period']],r['role'],r['evaluation_weight'],r['positive_full_n'],r['full_strata'],r['full_psus'],r['df'],r['common_n']] for r in b['Survey_Design']],[2.10,1.30,1.55,1.50,.85,.85,.90,1.50],9.2)
 need([num(r,'excluded_invalid_historical_weights') for r in b['Survey_Design']]==[0,0,0,418,362,427,1260,449],'Historical weight exclusion counts mismatch')
 gap(d);table(d,'D   Final analytic populations',['Population','Role','Participants, n','HbA1c ≥5.7%, n'],[[r['population'].replace('United States ', 'US '),r['role'],r['n'],r['events']] for r in b['Final_Populations']],[4.2,2.2,2,2.15],9.8);save(d,path)

if __name__=="__main__":
 try:main()
 except Exception as e:raise SystemExit("[STOP] "+str(e))
