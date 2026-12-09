#!/usr/bin/env python3
"""Stage40: immutable evidence audit and aggregate-only review package.
Run from project root using the existing .venv. inspect/run/verify.
No model fitting, outcome reanalysis, historical edits, or publication approval.
"""
import argparse, csv, hashlib, io, json, math, os, platform, re, shutil, subprocess, sys, tempfile, zipfile
from importlib import metadata
from pathlib import Path

PROJECT='HbA1c_Information_Algorithm_Study'
RID='20261127T130124_011989Z'  # source evidence identifier, not audit execution time
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
STAGES=PIPE/'stages'
SELF=STAGES/'Stage 40_Final_Research_Audit_and_Reproducibility_Package.py'
ORG=PIPE/'stage_support/Stage39A/HbA1c_Final_Project_Organization.py'
ST39=Path('07_Statistical_Results/Stage39')
BASE=ST39/'Current'; ADD=ST39/'Final_Reporting_Evidence'/RID
ENTRY=ST39/'Final_Reporting_Entry.json'
AGE=Path('07_Statistical_Results/Stage38H')/('Stage38H_'+RID)
SUP=Path('14_Quality_Control_and_Audit/Final_Supplemental_Evidence_Review/20261127T060502_920593Z')
AGE_APPROVAL=Path('14_Quality_Control_and_Audit/Age_Only_Benchmark_Review')/RID
DEST=Path('14_Quality_Control_and_Audit/Stage40')/('Stage40_For_'+RID)
VERSION=Path('PROJECT_CURRENT_VERSION.json')
BASE_MAN_SHA='f176b3096edadded33438790c51a7d6cfa87c9844cc14f83f3731613730a2df1'
BASE_ROUTE_SHA='ca5c03e3faec6482d1ff2796ccfb1e7e2632ee818d16f28cdb527555145eb17d'
ORG_SHA='d6847853ea87218a783f2ed3a93d668511d9828101ae73bd88e87e938cee9a91'
ADD_SHA='98de8d6c5e622845276c4491a5fd45bfe604164c6b5e3c200cdafc2e0dd09477'
AGE_SHA='d4a2abd9fbe0c1427648b44c227509108b1f1e09b2d81871351f561eb6ff7813'
SUP_APP_SHA='9b949ff8b283c730925b781be8de9d34fc495da9c8c3d91d712b303b44d73fc7'
AGE_APP_SHA='6b6150c1037f7c8eae9efb3dbe1e04a1f30b40b3c6a56d395cb72cde35676dac'
TARGETS={'KR2024':(6997,4369,165),'US2015_2016':(9971,3993,15),'US2017_Mar2020':(15560,5887,25),'US2021_2023':(6750,4572,15)}
LIMITS=[
 'Integrity audit of frozen evidence; not a new model fit, independent statistical implementation or cross-machine reproduction.',
 'Primary confirmatory gate remains CLOSED; no equivalence/noninferiority inference.',
 'S7-S10 Top20 post hoc supportive nominal CI/P; latest US corrected frame; not part of the original 1810 Stage38 rows.',
 'Stage36/37 same-function descriptive replay; inherited Stage34 inference not reapproved; Sensitivity_Forest checked locally, not exported.',
 'Age rank post hoc; common F4 only; nominal CIs; Holm family of 12 Top20 contrasts; 48 descriptive gains not 48 tests; no age-only probability Brier/DCA.',
 'Phenotype, education-only ablation, true fallback and full-population scoreability remain not estimable.',
 'Code inventory and syntax are not dynamic dependency completeness; prior helper not scientifically pinned remains a limitation.',
 '22 historical figure projects / 42 panels require actual route and rendered figure QC; new age figures also require QC.',
 'Final manuscript, references, figure/table numeric verification and authorized publication release remain pending.',
 'Aggregate review packet is not a full reproduction package; no participant-level records or models included.'
]

def need(ok,msg):
    if not ok: raise RuntimeError(str(msg))
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def safe(root,rel):
    rel=Path(rel);need(not rel.is_absolute() and '..' not in rel.parts,'Unsafe relative path '+str(rel))
    p=root/rel;need(p.resolve().is_relative_to(root),'Outside project '+str(rel));return p
def pin(root,rel,h=None):
    p=safe(root,rel);need(p.is_file(),'Missing file '+str(rel));actual=sha(p)
    if h is not None:need(re.fullmatch('[0-9a-f]{64}',h) and actual==h,'SHA256 mismatch '+str(rel))
    return p
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def csv_bytes(items):
    need(items,'Empty CSV output');s=io.StringIO(newline='');w=csv.DictWriter(s,fieldnames=list(items[0]),lineterminator='\n');w.writeheader();w.writerows(items);return s.getvalue().encode()
def close(a,b,atol=1e-10):return math.isclose(float(a),float(b),rel_tol=1e-8,abs_tol=atol)
def holm(vals):
    out=[0.]*len(vals);last=0.
    for j,i in enumerate(sorted(range(len(vals)),key=vals.__getitem__)):
        last=max(last,min(1.,(len(vals)-j)*vals[i]));out[i]=last
    return out

def numerical(root):
    cap=rows(pin(root,AGE/'Capacity_Benchmark.csv'));inf=rows(pin(root,AGE/'Top20_Inference.csv'));ref=rows(pin(root,AGE/'S7_S10_Reference_Check.csv'))
    s7=rows(pin(root,ADD/'S7_S10/S7_vs_S10_Top20_Recheck.csv'))
    strategy=('AGE_ONLY','S5','S7','S10');caps=(.1,.2,.3,.4)
    need(len(cap)==64 and len(inf)==28 and len(ref)==len(s7)==4,'Age/S7-S10 counts')
    c={(r['target'],r['strategy'],float(r['capacity'])):r for r in cap};i={(r['target'],r['metric']):r for r in inf}
    need(set(c)=={(t,s,q) for t in TARGETS for s in strategy for q in caps},'Capacity keys')
    need(set(i)=={(t,s) for t in TARGETS for s in (*strategy,*(s+'_MINUS_AGE' for s in strategy[1:]))},'Inference keys')
    gains=[];tests=[];top=[]
    for t,(_,n,df) in TARGETS.items():
        rr=[r for r in ref if r['target']==t];ss=[r for r in s7 if r['target']==t];need(len(rr)==len(ss)==1,'Reference keys '+t)
        for f in ('estimate','se','df','lower95','upper95','p_value','n_f4'):need(close(rr[0][f],ss[0][f]),'S7-S10 reference '+t+' '+f)
        for q in caps:
            a=float(c[t,'AGE_ONLY',q]['capture']);prev=[]
            for s in strategy:
                r=c[t,s,q];v=float(r['capture']);ppv=float(r['PPV']);need(int(r['n_f4'])==n and 0<v<=1 and 0<ppv<=1 and close(r['effective_capacity'],q),'Capacity domain '+t)
                need(close(r['NNS'],1/ppv) and close(r['cases_per_1000'],1000*q*ppv),'Clinical metric identity '+t)
                prev.append(q*ppv/v)
                if s!='AGE_ONLY':gains.append(v-a)
            need(all(close(v,prev[0]) for v in prev),'Prevalence identity '+t)
        for s in strategy:
            r=i[t,s];v=float(c[t,s,.2]['capture']);need(int(r['df'])==df and int(r['n_f4'])==n and close(r['estimate'],v),'Top20 point mismatch '+t)
            if s=='AGE_ONLY':continue
            d=i[t,s+'_MINUS_AGE'];need(int(d['df'])==df and int(d['n_f4'])==n and close(d['estimate'],v-float(c[t,'AGE_ONLY',.2]['capture'])),'Contrast mismatch '+t)
            p=float(d['p_value']);hp=float(d['p_holm']);need(0<=p<=1 and 0<=hp<=1,'Invalid P');tests.append(d)
            top.append({'target':t,'strategy':s,'n_f4':n,'age_capture':c[t,'AGE_ONLY',.2]['capture'],'model_capture':c[t,s,.2]['capture'],'difference_pp':float(d['estimate'])*100,'nominal_lower95_pp':float(d['lower95'])*100,'nominal_upper95_pp':float(d['upper95'])*100,'p_nominal':p,'p_holm':hp})
        need(close(rr[0]['estimate'],float(c[t,'S7',.2]['capture'])-float(c[t,'S10',.2]['capture'])),'S7-S10 point')
    need(all(close(a,b['p_holm']) for a,b in zip(holm([float(r['p_value']) for r in tests]),tests)),'Holm recalculation mismatch')
    summary={'capacity_rows':64,'inference_rows':28,'reference_rows':4,'n_F4_total':sum(v[1] for v in TARGETS.values()),'positive_descriptive_contrasts':sum(v>0 for v in gains),'descriptive_contrasts':len(gains),'gain_pp_range':[min(gains)*100,max(gains)*100],'top20_positive':sum(float(v['estimate'])>0 for v in tests),'top20_nominal_significant':sum(float(v['p_value'])<.05 for v in tests),'top20_holm_significant':sum(float(v['p_holm'])<.05 for v in tests)}
    need(summary['positive_descriptive_contrasts']==48 and summary['top20_positive']==12 and summary['top20_nominal_significant']==11 and summary['top20_holm_significant']==4,'Unexpected frozen age result')
    qc=read(pin(root,AGE/'Stage38H_Result_Manifest.json'))['summary']
    for k,v in summary.items():
        if isinstance(v,list):need(len(v)==len(qc[k]) and all(close(a,b) for a,b in zip(v,qc[k])),'Age summary '+k)
        else:need(v==qc[k],'Age summary '+k)
    for name in ('Historical_Replay_Check.csv','Corrected_Descriptive_Comparison.csv'):need(len(rows(pin(root,ADD/'Stage36_37'/name)))==21,'Stage36/37 replay count')
    return summary,top

def code_inventory(root):
    registry=read(pin(root,VERSION)).get('active_script_sha256');need(isinstance(registry,dict) and registry,'Active code registry missing')
    result=[];seen=set()
    def inspect(rel,expected,kind):
        path=safe(root,rel);state='PASS';syntax='NOT_CHECKED';h='';link=path.is_symlink()
        try:
            if not path.is_file():raise FileNotFoundError(str(rel))
            h=sha(path)
            if expected and h!=expected:state='HASH_MISMATCH'
            if path.suffix.lower()=='.py':
                try:compile(path.read_bytes(),str(rel),'exec');syntax='PASS'
                except (SyntaxError,ValueError,UnicodeError):syntax='FAIL';state='SYNTAX_FAIL' if state=='PASS' else state+';SYNTAX_FAIL'
        except OSError:state='UNREADABLE_OR_MISSING'
        if state=='PASS' and not expected:state='INVENTORY_ONLY'
        result.append({'path':str(rel),'role':kind,'expected_sha256':expected or '', 'observed_sha256':h,'syntax':syntax,'is_symlink':link,'status':state});seen.add(str(rel))
    for k,h in sorted(registry.items()):
        rel=Path(k);rel=STAGES/rel if len(rel.parts)==1 else rel
        try:inspect(rel,h,'ACTIVE_REGISTRY')
        except (OSError,RuntimeError) as e:result.append({'path':str(rel),'role':'ACTIVE_REGISTRY','expected_sha256':str(h),'observed_sha256':'','syntax':'NOT_CHECKED','is_symlink':'UNKNOWN','status':'UNSAFE_OR_UNRESOLVED_PATH'})
    for p in sorted((root/PIPE).rglob('*')):
        if p.suffix.lower() not in ('.py','.r','.sh') or '__pycache__' in p.parts:continue
        rel=p.relative_to(root)
        if str(rel) in seen:continue
        try:inspect(rel,None,'LOCAL_INVENTORY')
        except (OSError,RuntimeError):result.append({'path':str(rel),'role':'LOCAL_INVENTORY','expected_sha256':'','observed_sha256':'','syntax':'NOT_CHECKED','is_symlink':'UNKNOWN','status':'UNSAFE_OR_UNRESOLVED_PATH'})
    return result

def archive_zip(files):
    buf=io.BytesIO()
    with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
        for n,b in sorted(files.items()):
            item=zipfile.ZipInfo(n,date_time=(2026,11,27,0,0,0));item.compress_type=zipfile.ZIP_DEFLATED;item.external_attr=0o600<<16;z.writestr(item,b)
    return buf.getvalue()

def build(root):
    pins={}
    def take(rel,h=None):
        p=pin(root,rel,h);actual=sha(p);k=str(Path(rel));need(k not in pins or pins[k]==actual,'Inconsistent pin '+k);pins[k]=actual;return p
    take(SELF,sha(Path(__file__)));take(ORG,ORG_SHA);take(VERSION);take(ST39/'CURRENT.json')
    take(STAGES/'Stage 38H_Age_Only_Screening_Benchmark.py',AGE_SHA)
    take(PIPE/'stage_support/Stage38H/HbA1c_Age_Benchmark_Approval.py',AGE_APP_SHA)
    take(PIPE/'stage_support/Stage39A/HbA1c_Final_Supplemental_Evidence_Approval.py',SUP_APP_SHA)
    options=[STAGES/'Stage 39A_Final_Supplemental_Evidence_Integration.py',PIPE/'stage_support/Stage39A/Stage 39A_Final_Supplemental_Evidence_Integration.py']
    present=[p for p in options if (root/p).is_file()];need(present,'Stage39A missing')
    for p in present:take(p,ADD_SHA)
    # Existing verifiers rebuild exact reporting output bytes and validate approved archives.
    subprocess.run([sys.executable,'-B',str(root/ORG),'--mode','verify'],cwd=root,check=True)
    entry=read(take(ENTRY));need(entry['status']=='FINAL_REPORTING_ENTRY_WITH_LIMITATIONS' and entry['use_for_manuscript']=='integrated_registry','Wrong reporting entry')
    for key,rel in {'integrated_registry':ADD/'Integrated_Reporting_Sources.json','integration_manifest':ADD/'Integration_Manifest.json','age_experiment_manifest':AGE/'Stage38H_Result_Manifest.json','base_current_manifest':BASE/'Stage39_Manifest.json'}.items():
        r=entry[key];need(r['path']==str(rel),'Unexpected entry route '+key);take(rel,r['sha256'])
    for key in ('primary_gate','publication_release'):need(entry[key]==('CLOSED' if key=='primary_gate' else 'NOT_APPROVED'),'Entry scope')
    base=read(take(BASE/'Stage39_Manifest.json',BASE_MAN_SHA));routes=read(take(BASE/'Reporting/Approved_Reporting_Sources.json',BASE_ROUTE_SHA))
    add=read(take(ADD/'Integration_Manifest.json'));reg=read(take(ADD/'Integrated_Reporting_Sources.json'));age=read(take(AGE/'Stage38H_Result_Manifest.json'))
    need(len(base['input_sha256'])==154 and len(base['outputs_sha256'])==50 and len(routes['sources'])==37,'Unexpected base evidence counts')
    need(reg['base_sources']==routes['sources'] and len(reg['supplemental_sources'])==21,'Integrated source counts')
    need(reg['primary_gate']==add['primary_gate']==age['primary_gate']=='CLOSED' and reg['publication_release']==add['publication_release']==age['publication_release']=='NOT_APPROVED','Evidence scope drift')
    for m in (base,add):
        for rel,h in m['input_sha256'].items():take(rel,h)
    for rel,h in base['outputs_sha256'].items():take(rel,h)
    for folder,m in ((ADD,add),(AGE,age)):
        for rel,h in m['outputs_sha256'].items():take(folder/rel,h)
    for r in list(reg['base_sources'].values())+list(reg['supplemental_sources'].values()):take(r['path'],r['sha256'])
    hist='07_Statistical_Results/Stage38/Stage38_S7_S10_Top20_Addendum/POST_HOC_SUPPORTIVE_20261121_S7_S10_Top20/S7_vs_S10_Top20_Paired_Inference.csv'
    need(reg['superseded_for_reporting'][hist]==reg['supplemental_sources']['S7_S10/S7_vs_S10_Top20_Recheck.csv'],'Historical S7-S10 reporting override missing')
    for directory,stem in ((SUP,'Supplemental'),(AGE_APPROVAL,'Age_Benchmark')):
        cp=take(directory/(stem+'_Contract.json'));a=read(take(directory/(stem+'_APPROVED.json')));c=read(cp)
        need(a['status']=='APPROVED_WITH_LIMITATIONS' and a['decision']=='yes' and a['contract_sha256']==sha(cp),'Approval binding '+stem)
        for rel,h in c['archive_files_sha256'].items():take(directory/rel,h)
    review=read(take(BASE/'Stage39_Review_Summary.json'))
    need(review['primary_gate']=='CLOSED' and close(review['primary_p_value'],.316946101527228) and review['F4_total']==18821 and review['positive_weight_total']==39278 and review['latest_US_positive_weight']==6750 and review['latest_US_F4']==4572 and review['corrected_Stage38_rows']==1810 and review['Stage38_changed_rows']==563 and review['artifact_count']==22 and review['panel_count']==42,'Primary/design summary mismatch')
    # Existing Stage39 verifier binds the primary result table, including exact point and CI.
    key=take(BASE/'Stage39_Key_Claims.csv');kr=[r for r in rows(key) if r.get('target')=='KR2024' and r.get('nominal_p') and close(r['nominal_p'],.316946101527228)]
    need(any(close(r['estimate'],-.000694124354990598) and close(r['lower95'],-.00205945050582093) and close(r['upper95'],.000671201795839732) for r in kr),'Confirmatory estimate/CI mismatch')
    for rel,n in [('Approved/Stage38_Independent_Replication.csv',1810),('Approved/Stage38G_Paired_Contrasts.csv',1800),('Approved/Stage38G_Joint_Rebound.csv',72),('Stage39_22_Figure_Release_Gates.csv',22)]:
        need(len(rows(take(BASE/rel)))==n,'Frozen reporting row count '+rel)
    summary,top=numerical(root);print('[FINAL_NUMERIC_PASS] primary, 4 S7-S10, 64 age capacity, 28 inference, 12 Holm, 21 replay checks',flush=True)
    inventory=code_inventory(root);issues=[r for r in inventory if r['status'] not in ('PASS','INVENTORY_ONLY')];stage08=[r for r in inventory if Path(r['path']).name.startswith('Stage 08_')]
    for r in issues:print('[CODE_REVIEW_REQUIRED]',r['path'],r['status'],flush=True)
    print('[CODE_INVENTORY_COMPLETE]',len(inventory),'records;',len(issues),'review items',flush=True)
    report={'stage':'Stage40','source_run_id':RID,'status':'EVIDENCE_AUDIT_PASS_WITH_LIMITATIONS','code_inventory_status':'REVIEW_REQUIRED' if issues else 'STATIC_CHECK_PASS_WITH_LIMITATIONS','publication_release':'NOT_APPROVED','primary_gate':'CLOSED','figure_panel_qc':'PENDING','full_cross_machine_reproduction':'NOT_PERFORMED_BY_STAGE40','reporting_entry':{'path':str(ENTRY),'sha256':pins[str(ENTRY)]},'verified_input_files':len(pins),'base_sources':37,'supplemental_files':21,'primary':{'target':'KR2024','contrast':'S5_MINUS_S10_BRIER','estimate':-.000694124354990598,'lower95':-.00205945050582093,'upper95':.000671201795839732,'p_value':review['primary_p_value']},'design':{t:{'full_positive_n':v[0],'F4_n':v[1],'df':v[2]} for t,v in TARGETS.items()},'age_summary':summary,'code_inventory_rows':len(inventory),'code_review_required':issues,'stage08_inventory':stage08,'pending':['Resolve any code inventory issues and record unpinned helper limitation','Bind figure/table generators to final reporting entry and verify 22 historical figure projects / 42 panels plus new figures','Update experiment ledgers and manuscript; check every reported numeric claim','Authorized publication release after manuscript/figure QC'],'limitations':LIMITS}
    env={'python':platform.python_version(),'platform':platform.system(),'machine':platform.machine(),'packages':{}}
    for n in ('numpy','pandas','scipy','pyarrow','scikit-learn','torch','autogluon.tabular'):
        try:env['packages'][n]=metadata.version(n)
        except metadata.PackageNotFoundError:env['packages'][n]='NOT_INSTALLED'
    # Report installed environment only; not a complete lock or a portability test.
    env['Rscript_available']=bool(shutil.which('Rscript'))
    # Export only known aggregate result tables (no generic copy from participant files).
    public={'README.txt':('Aggregate-only audit evidence. Publication NOT_APPROVED. No respondent rows or models. Not a full reproduction package.\n'+'\n'.join(LIMITS)+'\n').encode(),'Age_Top20_Contrasts_pp.csv':csv_bytes(top),'Audit_Summary.json':canon({k:report[k] for k in ('status','primary','design','age_summary','primary_gate','publication_release','figure_panel_qc','limitations')})}
    for rel in [AGE/'Capacity_Benchmark.csv',AGE/'Top20_Inference.csv',AGE/'S7_S10_Reference_Check.csv',ADD/'S7_S10/S7_vs_S10_Top20_Recheck.csv']:
        public['Aggregate/'+rel.name]=take(rel).read_bytes()
    public['SHA256.json']=canon({n:digest(b) for n,b in sorted(public.items())})
    out={'Stage40_Audit_Report.json':canon(report),'Stage40_Code_Inventory.csv':csv_bytes(inventory),'Stage40_Environment_Snapshot.json':canon(env),'Stage40_Age_Top20_Contrasts_pp.csv':csv_bytes(top),'Stage40_Aggregate_Review_Package.zip':archive_zip(public)}
    out['Stage40_Manifest.json']=canon({'schema':'stage40-audit-v1','status':report['status'],'source_run_id':RID,'stage40_code_sha256':sha(Path(__file__)),'input_sha256':pins,'outputs_sha256':{n:digest(b) for n,b in sorted(out.items())},'publication_release':'NOT_APPROVED'})
    return out,report

def check_output(dest,out):
    need(dest.is_dir() and not dest.is_symlink(),'Stage40 archive missing')
    need({p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}==set(out),'Stage40 archive inventory changed')
    for n,b in out.items():need((dest/n).is_file() and not (dest/n).is_symlink() and (dest/n).read_bytes()==b,'Stage40 output changed '+n)

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--mode',required=True,choices=('inspect','run','verify'));a=ap.parse_args()
    root=Path.cwd().resolve();need(root.name==PROJECT,'Run from original project root')
    out,report=build(root);dest=safe(root,DEST)
    print('[AUDIT_PLAN]',report['verified_input_files'],'unique pinned files;',report['code_inventory_status'],flush=True)
    if a.mode=='inspect':print('[STAGE40_INSPECT_PASS_NO_FILES_MODIFIED]');return
    if a.mode=='run' and not dest.exists():
        dest.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.stage40_') as td:
            q=Path(td)/'candidate';q.mkdir()
            for n,b in out.items():(q/n).write_bytes(b)
            check_output(q,out);need(not dest.exists(),'Stage40 destination appeared; stop');os.rename(q,dest)
    check_output(dest,out)
    print('[VERIFIED_STAGE40_EVIDENCE_AUDIT_WITH_LIMITATIONS]',dest)
    print('[CODE_INVENTORY_STATUS]',report['code_inventory_status'])
    print('[FIGURE_QC_AND_MANUSCRIPT_PENDING; NO_PUBLICATION_RELEASE; NO_MODEL_RERUN]')

if __name__=='__main__':
    try:main()
    except Exception as e:raise SystemExit('[STOP] '+str(e))
