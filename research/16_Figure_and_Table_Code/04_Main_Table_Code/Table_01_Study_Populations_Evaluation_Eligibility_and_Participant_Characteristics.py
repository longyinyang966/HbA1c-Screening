#!/usr/bin/env python3
"""Table 1: aggregate-only descriptive table from the signed development and F4 domains.
Uses the original Stage38D/E read-only data loaders, not candidate-population summaries.
No model fitting, predictions, individual-level export or historical source modification.
"""
from __future__ import annotations
import argparse, csv, hashlib, importlib.util, json, math, shutil, sys, tempfile
from pathlib import Path
import numpy as np
import pandas as pd
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.section import WD_ORIENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

NAME='Table_01'
SCRIPT='Table_01_Study_Populations_Evaluation_Eligibility_and_Participant_Characteristics.py'
OUT=Path('09_Final_Figures_and_Tables')
CODE=Path('16_Figure_and_Table_Code/04_Main_Table_Code')/SCRIPT
STAGES=Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
E_NAME='Stage 38E_Five_Level_Domestic_Temporal_Evaluation.py'
D_NAME='Stage 38D_Five_Level_Fixed_Algorithm_Development_and_Freeze.py'
RID='Stage38E_20261125T100115_582456Z'
R=Path('07_Statistical_Results/Stage38E')/RID
Q=Path('14_Quality_Control_and_Audit/Stage38E')/RID
S10=Path('04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Stage10_Manifest.json')
CAP=Path('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Age_Benchmark/Capacity_Benchmark.csv')
PIN={R/'Result_Manifest.json':'a700514e7a9b8a5173ef93c5ef9e8769b776cdd5a8531dd68fec0cdcd480080b',Q/'Independent_Replay_Audit.json':'8083883eda18291df929e6b6a90d4374be8881b6c05af9a2c972705633151f6e',Q/'Scientific_Freeze_APPROVED.json':'bff5276f44a3042a3606f46dee4c645d080fd6423db149a9d467d6ad31437862',S10:'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99',CAP:'42745f168b786fe09f9cd483f1f57fdb2b016d6591aa32a665025eb0780beac8'}
TARGETS=['KR2024','US2015_2016','US2017_Mar2020','US2021_2023']
COHORTS=['KR_DEV','US_DEV']+TARGETS
N=dict(zip(COHORTS,[8243,8202,4369,3993,5887,4572]))
LABELS=dict(zip(COHORTS,['Korea 2022–2023','United States 2011–2014','Korea 2024','United States 2015–2016','United States 2017–March 2020','United States 2021–2023']))
DEV_EVENTS={'KR_DEV':2058,'US_DEV':2593}
DEV_PERIOD_COUNTS={'KR_DEV':{'2022':3874,'2023':4369},'US_DEV':{'2011_2012':3942,'2013_2014':4260}}
FEATURES=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker','I7_education_3level','I7_hypertension_history','I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
KEYS=['period','participant_id']; Y='Y_HbA1c_ge_5p7_candidate'
# Explicitly match the frozen harmonisation codebook, not inferred category names.
ITEMS=[('n','Participants, n','count',None,None),('events','HbA1c ≥5.7%, n (%)','binary',Y,1),('age','Age, years','continuous',FEATURES[0],None),('female','Female sex, n (%)','binary',FEATURES[1],1),('bmi','Body mass index, kg/m²','continuous',FEATURES[2],None),('waist','Waist circumference, cm','continuous',FEATURES[3],None),('smoking','Current cigarette smoking, n (%)','binary',FEATURES[4],1),('education_below','    Below high school','binary',FEATURES[5],1),('education_high','    High school','binary',FEATURES[5],2),('education_post','    Post-secondary group','binary',FEATURES[5],3),('hypertension','History of hypertension, n (%)','binary',FEATURES[6],1),('sbp','Systolic blood pressure, mmHg','continuous',FEATURES[7],None),('dbp','Diastolic blood pressure, mmHg','continuous',FEATURES[8],None),('sedentary','Sedentary time, min/day','continuous',FEATURES[9],None)]
def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
def readj(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def pinned(root,rel,expected,hashes):
    p=(root/rel).resolve();need(p.is_relative_to(root),f'Path outside project: {rel}');need(p.is_file(),f'Missing signed source: {rel}');need(isinstance(expected,str) and len(expected)==64,f'Invalid hash contract: {rel}');need(sha(p)==expected,f'Hash mismatch: {rel}');hashes[str(p.relative_to(root))]=expected;return p

def equal(a,b,msg,tol=1e-9):need(math.isclose(float(a),float(b),rel_tol=0,abs_tol=tol),f'{msg}: {a} != {b}')

def load_contract(root):
    sys.dont_write_bytecode=True
    hashes={}
    for p,h in PIN.items():pinned(root,p,h,hashes)
    m=readj(root/R/'Result_Manifest.json');audit=readj(root/Q/'Independent_Replay_Audit.json');freeze=readj(root/Q/'Scientific_Freeze_APPROVED.json')
    need(m['run_id']==RID and m['cells']==60,'Stage38E manifest identity mismatch')
    need(freeze['decision']=='yes' and freeze['status']=='STAGE38E_SCIENTIFIC_FREEZE_WITH_LIMITS' and freeze['result_manifest_sha256']==PIN[R/'Result_Manifest.json'] and freeze['audit_sha256']==PIN[Q/'Independent_Replay_Audit.json'],'Stage38E freeze binding mismatch')
    need(audit['result_manifest_sha256']==PIN[R/'Result_Manifest.json'] and audit['score_cells']==60 and audit['metric_cells']==60,'Stage38E audit binding mismatch')
    pp=pinned(root,Q/'Evaluation_Contract.json',m['plan_sha256'],hashes);pl=readj(pp)
    ap=readj(pinned(root,Q/'Target_Outcome_Access_APPROVED.json',m['approval_sha256'],hashes))
    need(pl['run_id']==RID and ap['decision']=='yes' and ap['plan_sha256']==m['plan_sha256'] and ap['d_freeze_sha256']==pl['d_freeze_sha256']==m['d_freeze_sha256'],'Target access/plan mismatch')
    # Pin executable code before importing; do not call model replay or training.
    ep=pinned(root,STAGES/E_NAME,pl['code_sha256'],hashes)
    pinned(root,STAGES/D_NAME,pl['d_code_sha256'],hashes)
    need(set(pl['target_sources'])==set(TARGETS)==set(pl['feature_sources']),'Target contract mismatch')
    for t in TARGETS:
        for z in pl['target_sources'][t].values():pinned(root,z['path'],z['sha256'],hashes)
        z=pl['feature_sources'][t];pinned(root,z['path'],z['sha256'],hashes)
    s=importlib.util.spec_from_file_location('hb_table01_stage38e',ep);need(s is not None and s.loader is not None,'Cannot load Stage38E');E=importlib.util.module_from_spec(s);sys.modules[s.name]=E;s.loader.exec_module(E)
    D=E.D
    need(D.KEYS==KEYS and D.FEATURES==FEATURES and D.Y==Y,'Frozen feature schema changed')
    need(tuple(D.STAGE10)==(str(S10),PIN[S10]),'Stage10 contract changed')
    for k,h in pl['backend_sources'].items():pinned(root,D.source(root,k).relative_to(root),h,hashes)
    dp=D.paths(root,pl['d_run_id']);pinned(root,dp['freeze'].relative_to(root),pl['d_freeze_sha256'],hashes);pinned(root,dp['manifest'].relative_to(root),pl['d_manifest_sha256'],hashes)
    sm=readj(root/S10)
    for c in ('KR','US'):pinned(root,D.DEV[c],sm['outputs'][D.DEV[c]],hashes)
    return E,pl,hashes

def aggregate(cohort,d,weight,expected_n=None):
    n=N[cohort] if expected_n is None else expected_n
    need(len(d)==n and not d.duplicated(KEYS).any() and d[KEYS].notna().all().all(),f'{cohort}: invalid participant membership')
    x=d[FEATURES+[Y,weight]].apply(pd.to_numeric,errors='raise')
    need(np.isfinite(x.to_numpy(float)).all(),f'{cohort}: nonfinite complete-domain data')
    w=x[weight].to_numpy(float);need((w>0).all() and np.isfinite(w.sum()),f'{cohort}: invalid weights');w=w/w.sum()
    for k in [Y,FEATURES[1],FEATURES[4],FEATURES[6]]:need(set(x[k]).issubset({0,1}),f'{cohort}: invalid binary coding {k}')
    need(set(x[FEATURES[5]]).issubset({1,2,3}),f'{cohort}: invalid education coding')
    need(x[FEATURES[0]].ge(20).all(),f'{cohort}: age eligibility mismatch')
    result=[]
    for key,label,kind,col,category in ITEMS:
        r={'cohort':cohort,'population':LABELS[cohort].replace('\n',' '),'characteristic':key,'label':label.strip(),'type':kind,'source_column':col or '', 'category':category if category is not None else '', 'denominator_n':n,'unweighted_n':None,'weighted_percent':None,'weighted_mean':None,'weighted_sd':None,'missing_n':0,'weight_column':weight,'status':'computed_from_frozen_membership'}
        if kind=='count':r['unweighted_n']=n
        elif kind=='binary':
            a=x[col].eq(category).to_numpy(float);r['unweighted_n']=int(a.sum());r['weighted_percent']=float(100*np.dot(w,a))
        else:
            a=x[col].to_numpy(float);mu=float(np.dot(w,a));r['weighted_mean']=mu;r['weighted_sd']=float(np.sqrt(np.dot(w,(a-mu)**2)))
        result.append(r)
    ed=[r for r in result if r['characteristic'].startswith('education_')];need(sum(r['unweighted_n'] for r in ed)==n,'Education counts do not sum to denominator');equal(sum(r['weighted_percent'] for r in ed),100,'Education weighted shares')
    return result

def index(rows):return {(r['cohort'],r['characteristic']):r for r in rows}
def compute(root):
    E,pl,hashes=load_contract(root);D=E.D;rows=[];details={}
    cap=pd.read_csv(root/CAP);need(len(cap)==64,'Capacity source must contain 64 records')
    for cohort,c in [('KR_DEV','KR'),('US_DEV','US')]:
        d=D.development(root,c,'M03');need(d.period.value_counts().to_dict()==DEV_PERIOD_COUNTS[cohort],f'{cohort}: cycle counts changed');rr=aggregate(cohort,d,'development_weight');need(index(rr)[cohort,'events']['unweighted_n']==DEV_EVENTS[cohort],f'{cohort}: development event count mismatch');rows.extend(rr)
        details[cohort]={'n':len(d),'events':DEV_EVENTS[cohort],'weighted_prevalence':index(rr)[cohort,'events']['weighted_percent']/100,'weight':'development_weight','cycles':DEV_PERIOD_COUNTS[cohort]};print('[PASS]',cohort,details[cohort],flush=True)
    for t in TARGETS:
        f=E.features(root,pl,t);o=E.outcome_frame(root,pl,t)
        need(len(f)==len(o)==N[t] and f[KEYS].astype(str).equals(o[KEYS].astype(str)),f'{t}: feature/outcome identity mismatch')
        d=f.merge(o[KEYS+[Y,'w_eval']],on=KEYS,how='inner',validate='one_to_one');rr=aggregate(t,d,'w_eval');z=index(rr)[t,'events'];prev=z['weighted_percent']/100
        q=cap[(cap.target==t)&np.isclose(cap.capacity,.20,rtol=0,atol=1e-12)&cap.strategy.isin(['S5','S7','S10'])];need(len(q)==3 and set(q.strategy)=={'S5','S7','S10'},f'{t}: capacity reference missing')
        for _,a in q.iterrows():
            equal(a.n_f4,N[t],f'{t}: capacity n');equal(a.effective_capacity,.20,f'{t}: effective capacity');need(a.capture>0,f'{t}: zero capture');equal(prev,a.cases_per_1000/1000/a.capture,f'{t}: corrected weighted prevalence');equal(prev,a.effective_capacity*a.PPV/a.capture,f'{t}: PPV/capture prevalence')
        rows.extend(rr);details[t]={'n':len(d),'events':z['unweighted_n'],'weighted_prevalence':prev,'weight':'w_eval','corrected_capacity_prevalence_check':'PASS'};print('[PASS]',t,details[t],flush=True)
    need(len(rows)==6*len(ITEMS) and len(index(rows))==len(rows),'Aggregate cell count mismatch');need(sum(N[c] for c in COHORTS[:2])==16445 and sum(N[c] for c in TARGETS)==18821,'Population totals changed')
    return rows,hashes,details

def border(cell,edge,size='7'):
    pr=cell._tc.get_or_add_tcPr();b=pr.find(qn('w:tcBorders'))
    if b is None:b=OxmlElement('w:tcBorders');pr.append(b)
    e=OxmlElement('w:'+edge);e.set(qn('w:val'),'single');e.set(qn('w:sz'),size);e.set(qn('w:color'),'000000');b.append(e)
def celltext(cell,txt,bold=False,left=False,size=9):
    p=cell.paragraphs[0];p.alignment=WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER;p.paragraph_format.space_before=Pt(0);p.paragraph_format.space_after=Pt(0);p.paragraph_format.line_spacing=1.15
    r=p.add_run(str(txt));r.font.name='Arial';r.font.size=Pt(size);r.bold=bold
    r.font.color.rgb=RGBColor(0,0,0)
    cell.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER

def fmt(r):
    if r is None:return '—'
    if r['type']=='count':return f"{r['unweighted_n']}" if r['unweighted_n'] is not None else '—'
    if r['type']=='binary':
        n='—' if r['unweighted_n'] is None else f"{r['unweighted_n']}"
        p='—' if r['weighted_percent'] is None else f"{r['weighted_percent']:.1f}"
        return f'{n} ({p})' if n!='—' or p!='—' else '—'
    return '—' if r['weighted_mean'] is None else f"{r['weighted_mean']:.1f} ({r['weighted_sd']:.1f})"

def doc(rows,path,preview=False):
    d=Document();s=d.sections[0];s.orientation=WD_ORIENT.LANDSCAPE;s.page_width=Inches(11.69);s.page_height=Inches(8.27);s.left_margin=s.right_margin=Inches(.55);s.top_margin=Inches(.55);s.bottom_margin=Inches(.55)
    sty=d.styles['Normal'];sty.font.name='Arial';sty.font.size=Pt(9);sty.paragraph_format.space_after=Pt(5)
    widths=[2.52]+[1.33]*6;need(sum(widths)<=10.59,'Table width exceeds page')
    tb=d.add_table(rows=2,cols=7);tb.autofit=False;tb.alignment=WD_TABLE_ALIGNMENT.CENTER
    for i,w in enumerate(widths):tb.columns[i].width=Inches(w)
    for rr in tb.rows:
        for i,c in enumerate(rr.cells):c.width=Inches(widths[i])
    for a,b,lab in [(0,0,''),(1,2,'Development populations'),(3,6,'Temporal evaluation populations')]:
        c=tb.cell(0,a) if a==b else tb.cell(0,a).merge(tb.cell(0,b));celltext(c,lab,True,size=9.5);border(c,'top','9')
        if a:border(c,'bottom','4')
    for j,h in enumerate(['Characteristic']+[LABELS[c] for c in COHORTS]):celltext(tb.cell(1,j),h.replace('United States ', 'United States \n') if j else h,True,j==0,9);border(tb.cell(1,j),'bottom','7')
    for j in (0,1):tb.rows[j]._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
    ix=index(rows)
    for key,label,kind,col,category in ITEMS:
        if key=='education_below':
            rr=tb.add_row();celltext(rr.cells[0],'Educational attainment, n (%)',True,True,9)
            for j,c in enumerate(rr.cells):c.width=Inches(widths[j])
        rr=tb.add_row();celltext(rr.cells[0],label + (',\nmean (SD)' if key in ('sbp','dbp') else ', mean (SD)' if kind=='continuous' else ''),left=True,size=9)
        for j,c in enumerate(COHORTS,1):
            value=fmt(ix.get((c,key)));celltext(rr.cells[j],value,size=9)
        for j,c in enumerate(rr.cells):c.width=Inches(widths[j]);
        rr._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
    for c in tb.rows[-1].cells:border(c,'bottom','9')
    if preview:d.core_properties.comments='LAYOUT PREVIEW ONLY; dashes denote aggregates pending local calculation. Not for submission.'
    need(len(d.tables)==1 and not any(p.text.strip() for p in d.paragraphs),'DOCX must contain only the editable table')
    need(not d.element.xpath('.//w:shd') and not d.element.xpath('.//w:drawing'),'Shading or drawing found in table document')
    d.save(path)

def write(rows,folder,hashes,details):
    need(len(rows)==84 and all(r['missing_n']==0 for r in rows),'Missing or incomplete final analytic aggregates')
    doc(rows,folder/'Table_01.docx')
    with (folder/'Table_01_Source_Data.csv').open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    (folder/'Table_01_QC_Report.json').write_text(json.dumps({'status':'PASS_LOCAL_FROZEN_AGGREGATES','publication_release':'author review required','populations':details,'n_development':16445,'n_evaluation':18821,'aggregate_rows':len(rows),'source_hashes':hashes,'continuous_summary':'weighted mean and weighted population SD, not SE','missingness_check':'PASS: all ten predictors and outcome finite in all six final samples','missing_cells_total':sum(r['missing_n'] for r in rows),'no_participant_level_export':True,'no_model_refitting':True},ensure_ascii=False,indent=2),encoding='utf-8')

def selftest():
    # Synthetic data only; never used for publication or preview.
    d=pd.DataFrame({'period':['a','a','a'],'participant_id':['1','2','3'],Y:[0,1,1],'w':[1.,2.,3.]})
    for c in FEATURES:d[c]=[20.,30.,40.]
    for c in [FEATURES[1],FEATURES[4],FEATURES[6]]:d[c]=[0,1,1]
    d[FEATURES[5]]=[1,2,3];r=index(aggregate('KR_DEV',d,'w',expected_n=3));equal(r['KR_DEV','events']['weighted_percent'],100*5/6,'synthetic prevalence');equal(r['KR_DEV','age']['weighted_mean'],200/6,'synthetic weighted mean');equal(r['KR_DEV','age']['weighted_sd'],math.sqrt((1*(20-200/6)**2+2*(30-200/6)**2+3*(40-200/6)**2)/6),'synthetic weighted SD')
    try:aggregate('KR_DEV',pd.concat([d.iloc[:2],d.iloc[:1]]),'w',expected_n=3)
    except ValueError:pass
    else:raise AssertionError('duplicate key not rejected')
    bad=d.copy();bad.loc[0,FEATURES[2]]=np.nan
    try:aggregate('KR_DEV',bad,'w',expected_n=3)
    except ValueError:pass
    else:raise AssertionError('missing data not rejected')
    print('[PASS] Synthetic aggregation, duplicate-key and missing-value checks; no project data read.')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--root',type=Path,default=Path.cwd());p.add_argument('--check',action='store_true');p.add_argument('--replace',action='store_true');p.add_argument('--install',action='store_true');p.add_argument('--selftest',action='store_true');a=p.parse_args()
    if a.selftest:return selftest()
    root=a.root.resolve();rows,h,details=compute(root);print('[PASS] Six frozen cohorts, 35,266 participants, all ten predictors; no model fitting.');print('[PASS] Corrected capacity/prevalence reconciliation for all four evaluation cohorts.');print('[PASS] No missing values among all ten predictors and the binary outcome in all six final samples.')
    if a.check:print('[PASS] Read-only check; no output files changed.');return
    dest=OUT/'03_Main_Tables'/NAME; names=['Table_01.docx','Table_01_Source_Data.csv','Table_01_QC_Report.json'];targets={n:dest/n for n in names}
    if a.install:targets[SCRIPT]=CODE
    need(a.replace or not any((root/r).exists() for r in targets.values()),'Existing outputs; use --replace');need((root/OUT).is_dir(),'Project output root missing')
    with tempfile.TemporaryDirectory(prefix='.table01_',dir=root/OUT) as tmp:
        tmp=Path(tmp);write(rows,tmp,h,details)
        if a.install:shutil.copy2(__file__,tmp/SCRIPT)
        need(all(sha(root/k)==v for k,v in h.items()),'Source changed during table build')
        backups={};done=[]
        try:
            for i,(src,rel) in enumerate(targets.items()):
                dst=root/rel;dst.parent.mkdir(parents=True,exist_ok=True)
                if dst.exists():backup=tmp/f'backup_{i}';shutil.copy2(dst,backup);backups[dst]=backup
                done.append(dst);shutil.copy2(tmp/src,dst)
        except Exception:
            for dst in reversed(done):
                if dst in backups:shutil.copy2(backups[dst],dst)
                else:dst.unlink(missing_ok=True)
            raise
    print('[PASS] Table 1 published; signed inputs unchanged.');[print(r) for r in targets.values()]
if __name__=='__main__':
    try:main()
    except Exception as exc:raise SystemExit('[STOP] '+str(exc))
