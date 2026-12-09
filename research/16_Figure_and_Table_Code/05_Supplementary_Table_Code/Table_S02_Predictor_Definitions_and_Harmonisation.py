#!/usr/bin/env python3
"""Aggregate-only supplement table builder. Frozen files are read-only; no title/legend added."""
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
def read(root):
 data={};hashes={}
 for k,(rel,h) in PIN.items():
  p=(root/rel).resolve();need(p.is_relative_to(root) and p.is_file(),f'Missing frozen source: {rel}');actual=sha(p);need(actual==h,f'Source hash mismatch: {rel}\n  expected: {h}\n  observed: {actual}');hashes[rel]=h
  if p.suffix=='.json':data[k]=json.loads(p.read_text())
  elif p.suffix=='.parquet':
   import pandas as pd
   d=pd.read_parquet(p,columns=['period','participant_id','Y_HbA1c_ge_5p7_candidate']);y=d['Y_HbA1c_ge_5p7_candidate'];need(not d.duplicated(['period','participant_id']).any() and y.notna().all() and set(y)=={0,1},'Development membership/outcome invalid');data[k]={'n':len(d),'events':int(y.sum())}
  else:
   with p.open(encoding='utf-8-sig',newline='') as f:data[k]=list(csv.DictReader(f))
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

AGGREGATE_COUNTS={'Predictor_Definitions':10,'Missingness':70,'Clinical_Scoreability':28}
AGGREGATE_FLOATS={'Clinical_Scoreability':('scoreable_percent',)}
def validate_aggregate(b):
 need({r['predictor'] for r in b['Predictor_Definitions']}==set(FEATURES),'Predictor keys differ')
 need({(r['country'],r['period'],r['predictor']) for r in b['Missingness']}=={k+(f,) for k in EARLY for f in FEATURES},'Missingness keys differ')
 need({(r['country'],r['period'],r['information_set']) for r in b['Clinical_Scoreability']}=={k+('I'+str(i),) for k in EARLY for i in (5,7,9,10)},'Scoreability keys differ')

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
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');p.add_argument('--aggregate-only',action='store_true',help='Render Word from existing aggregate CSVs only');p.add_argument('--aggregate-dir',type=Path,help='Optional alternative aggregate input folder');a=p.parse_args();root=a.root.resolve()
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

PIN={'i5': ('03_Joint_Data_Harmonization/02_I5_Harmonization/Stage04_20261112T054546_218142Z/I5_Coding_Dictionary.csv', '754506dd963025258ebbda005d6eab94a83d739d4e4891b992cdd14c95136574'), 'i7': ('03_Joint_Data_Harmonization/03_I7_Harmonization/Stage05_20261112T061503_778028Z/I7_Coding_Dictionary.csv', 'f2f042ebf729e361a5c1431c797cacecfd56130493028fed53a06ffb5e39e8e6'), 'i10': ('03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Coding_Dictionary.csv', '9c48c46f09bb4d648a5a89636e07b173dcbbad792dc05dc4e99c04a17bd2c8e9'), 'miss': ('03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Missingness_by_Period.csv', 'dab461ae6170547b16e4b1b54ecf88ff63b7ea1bbc44c9e9dcd0a5028787ab56'), 'coverage': ('03_Joint_Data_Harmonization/05_Missingness_and_Scoreability/Stage07_20261113T071947_811990Z/Stage07_Scoreability_and_Fallback_Coverage.csv', '1146a58b551ce31bd476bfc4f459bf4891b988cb1963d9a1c2842c4da67bd1d2'), 'bp': ('03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Blood_Pressure_Method_Register.csv', 'abe6ec33fc7d55e706452e01c38563f4582866dc4a6ff15afef226f1489df318')}

NAME='Table_S02'
SCOPE='Ten predictor definitions for both surveys and all applicable cycles. Unweighted candidate-level missingness and scoreability: seven cycles before Korea 2024 controlled outcome release; no operational fallback inference.'
def prepare(x):
 need(len(x['i5'])==5 and len(x['i7'])==2 and len(x['i10'])==3 and len(x['miss'])==70 and len(x['coverage'])==7 and len(x['bp'])==7,'Unexpected harmonisation source count')
 raw={r['predictor']:r for r in x['i5']+x['i7']+x['i10']};need(set(raw)==set(FEATURES),'Predictor dictionary mismatch');defs=[]
 # Wording is a compact transcription of the pinned coding dictionaries, not a new harmonisation rule.
 rules=[
 ('Age as released; top-coded 80+ retained as 80.','Age top-coding retained.'),
 ('Male = 0; female = 1.','Released sex categories.'),
 ('Observed numeric value; missing stays missing.','Measured anthropometry.'),
 ('Observed numeric value; missing stays missing.','Survey-specific measurement protocols.'),
 ('Current daily/occasional cigarette use and ≥100 lifetime cigarettes = 1; never, former or <100 = 0. Unknown = missing.','Questionnaire harmonisation.'),
 ('1 = below high school; 2 = high school; 3 = post-secondary group. US: 1/2→1, 3→2, 4/5→3. Korea: 1/2→1, 3→2, 4→3. Other/unknown = missing.','US includes some college or associate degree; Korea uses college graduates.'),
 ('US: 1→1, 2→0; Korea: 1→1, 0→0. Unknown = missing.','Self-reported clinician diagnosis; not measured blood pressure.'),
 ('US: mean of available valid paired readings. Korea: released mean of second and third readings.','US auscultatory (2011–2016), oscillometric (2017–March 2020, 2021–2023).'),
 ('Same paired-reading aggregation as systolic blood pressure.','Protocols are not assumed equivalent.'),
 ('US: 0–1440 min/day; 7777/9999 = missing. Korea: hours × 60 + minutes; 88/99 = missing.','Typical-day sitting versus usual sitting/lying excluding sleep.')]
 for i,f in enumerate(FEATURES):
  a=raw[f];us=a.get('US_fields',a.get('NHANES_field',a.get('NHANES_fields')));kr=a.get('KR_fields',a.get('KNHANES_field',a.get('KNHANES_fields')));need(us and kr,'Missing source field')
  if i==7:us='BPXSY1–4 (2011–2016); BPXOSY1–3 (2017–March 2020, 2021–2023)'
  if i==8:us='BPXDI1–4 (2011–2016); BPXODI1–3 (2017–March 2020, 2021–2023)'
  units=['years','binary','kg/m²','cm','binary','3 categories','binary','mmHg','mmHg','min/day'][i]
  defs.append(dict(predictor=f,label=FLABEL[i],first_information_set='I'+str(LAYER[i]),NHANES_fields=us,KNHANES_fields=kr,units=units,harmonised_rule=rules[i][0],measurement_note=rules[i][1],original_dictionary_json=json.dumps(a,ensure_ascii=False)))
 missing=[];coverage=[]
 for key in EARLY:
  c=row(x['coverage'],key);n=num(c,'clinical_candidate_n');m=[r for r in x['miss'] if (r['country'],r['period'])==key];need(len(m)==10 and set(r['predictor'] for r in m)==set(FEATURES),'Missingness cycle incomplete')
  for f in FEATURES:
   r=next(r for r in m if r['predictor']==f);a=num(r,'missing_n');need(num(r,'clinical_n')==n and num(r,'observed_n')+a==n,'Missingness arithmetic mismatch');missing.append(dict(country=key[0],period=key[1],predictor=f,denominator_n=n,observed_n=n-a,missing_n=a,missing_percent=100*a/n))
  ns=[num(c,'clinical_I'+str(k)+'_scoreable_n') for k in (5,7,9,10)];need(n>=ns[0]>=ns[1]>=ns[2]>=ns[3],'Scoreability nesting mismatch')
  for k,v in zip((5,7,9,10),ns):coverage.append(dict(country=key[0],period=key[1],information_set='I'+str(k),denominator_n=n,scoreable_n=v,scoreable_percent=100*v/n))
 return {'Predictor_Definitions':defs,'Missingness':missing,'Clinical_Scoreability':coverage,'BP_Protocol_Register':x['bp']}
DISPLAY_RULES={
 'I5_age_years':('Age as released; 80+ top-code retained as 80.','Age top-coding retained.'),
 'I5_female':('Male = 0; female = 1.','Released sex categories.'),
 'I5_bmi_kg_m2':('Observed numeric value; no imputation.','Measured anthropometry.'),
 'I5_waist_cm':('Observed numeric value; no imputation.','Survey-specific measurement protocols.'),
 'I5_current_smoker':('Daily/occasional current use and ≥100 lifetime cigarettes = 1; never, former or <100 = 0; unknown = missing.','Cigarette smoking harmonisation.'),
 'I7_education_3level':('1 = below high school; 2 = high school; 3 = post-secondary.\nUS: 1/2→1, 3→2, 4/5→3. Korea: 1/2→1, 3→2, 4→3. Unknown/other = missing.','US includes some college or associate degree; Korea uses college graduates.'),
 'I7_hypertension_history':('US: 1→1, 2→0; Korea: 1→1, 0→0. Unknown = missing.','Self-reported clinician diagnosis, not measured blood pressure.'),
 'I10_sbp_mmHg':('US: mean of valid paired readings. Korea: released mean of readings 2 and 3.','US: auscultatory (2011–2016); oscillometric (2017–March 2020, 2021–2023).'),
 'I10_dbp_mmHg':('Same paired-reading rule as systolic blood pressure.','Measurement protocols not assumed equivalent.'),
 'I10_sedentary_min_day':('US: 0–1440 min/day; 7777/9999 = missing. Korea: hours × 60 + minutes; 88/99 = missing.','US typical-day sitting; Korea usual sitting/lying excluding sleep.')}
def missing_display(r):
 n=int(r['missing_n']);v=float(r['missing_percent'])
 return '0' if n==0 else f'{n} ({v:.2f})'
def doc(b,path):
 d=doc_start();table(d,'A   Predictor definitions and coding',['Predictor (unit)','First set','NHANES field(s)','KNHANES field(s)','Harmonised coding','Measurement considerations'],[[r['label']+' ('+r['units']+')',r['first_information_set'],r['NHANES_fields'],r['KNHANES_fields'],*DISPLAY_RULES[r['predictor']]] for r in sorted(b['Predictor_Definitions'],key=lambda z:int(z['first_information_set'][1:]))],[1.37,.60,1.55,1.15,3.30,2.57],9,leftcols=(0,2,3,4,5))
 d.add_page_break();m={(r['country'],r['period'],r['predictor']):r for r in b['Missingness']};table(d,'B   Clinical-candidate missingness in development and pre-2024 survey cycles, n (%)',['Predictor']+[SHORT[k] for k in EARLY],[['Clinical candidates, n']+[m[k+(FEATURES[0],)]['denominator_n'] for k in EARLY]]+[[lab]+[missing_display(m[k+(f,)]) for k in EARLY] for f,lab in sorted(zip(FEATURES,FLABEL),key=lambda z:LAYER[FEATURES.index(z[0])])],[2.3]+[1.17]*7,9.2)
 gap(d);q={(r['country'],r['period'],r['information_set']):r for r in b['Clinical_Scoreability']};table(d,'C   Clinical scoreability in development and pre-2024 survey cycles, n (%)',['Survey cycle','Clinical n','I5, n (%)','I7, n (%)','I9, n (%)','I10, n (%)'],[[LABEL[k],q[k+('I5',)]['denominator_n']]+[f"{q[k+('I'+str(i),)]['scoreable_n']} ({q[k+('I'+str(i),)]['scoreable_percent']:.1f})" for i in (5,7,9,10)] for k in EARLY],[2.45,1.25]+[1.7]*4,9.2);save(d,path)

if __name__=="__main__":
 try:main()
 except Exception as e:raise SystemExit("[STOP] "+str(e))
