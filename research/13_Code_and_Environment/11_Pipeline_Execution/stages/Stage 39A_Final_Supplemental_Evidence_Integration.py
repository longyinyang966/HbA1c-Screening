#!/usr/bin/env python3
"""Append-only Stage39 reporting addendum. Never modifies Current or releases publication.
Run from original project root. inspect / build / verify. Uses approved archives only.
"""
import argparse, csv, hashlib, io, json, os, subprocess, sys, tempfile, zipfile
from pathlib import Path

BASE=Path('07_Statistical_Results/Stage39/Current')
DEST=Path('07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z')
SUP=Path('14_Quality_Control_and_Audit/Final_Supplemental_Evidence_Review/20261127T060502_920593Z')
AGE=Path('14_Quality_Control_and_Audit/Age_Only_Benchmark_Review/20261127T130124_011989Z')
CODE=Path('13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 39_Integrated_Research_Evidence_and_Reporting_Source_Freeze.py')
PACKS=[('HbA1c_S7_S10_待审批证据_20261127T060013_117586Z.zip','8960b93d0b4fe69abebc9a0df72d1561d312b52ec0d9476e01e8b0ae68d83ab1'),('Stage36_37_Descriptive_Recheck_20261127T060502_920593Z.zip','5265336a6e12218aa8bf343410db186cbe8c6373f70ed1a43642b65116666db4'),('HbA1c_Age_Only_Benchmark_20261127T130124_011989Z.zip','90bce14b69158beb8b3f65988fbeda8e687db323f427610ec1aebe1ced3d0a83')]
LIMITS=[
 'Original confirmatory gate CLOSED. No changes to model selection or primary results.',
 'S7-S10 Top20: four post hoc supportive contrasts; nominal CI/P; use approved correction, not historical addendum; not part of the 1810-row Stage38 table.',
 'Stage36/37: same-function descriptive replay passed. No independent new inference. Inherited Stage34 inference is not reapproved. Sensitivity_Forest checked locally but not exported.',
 'Phenotype, education-only ablation, true missingness fallback and full-population scoreability remain NOT_ESTIMABLE.',
 'Age benchmark: post hoc, frozen F4 only, 48 positive descriptive contrasts; 12 Top20 paired tests with Holm adjustment, 4 significant. Not a guideline comparison or probability model; no age-only Brier or DCA.',
 'No universal best information set, equivalence, causality or clinical effectiveness established.',
 'This append-only registry does not change Current, CURRENT.json, PROJECT_CURRENT_VERSION.json, historical approvals, existing figure contracts or Stage40. Figure routes and Stage40 must explicitly bind this addendum before final release. Publication NOT_APPROVED.'
]
def need(ok,msg):
    if not ok: raise ValueError(msg)
def digest(b): return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def canon(x): return (json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()
def read(p): return json.loads(p.read_text())
def pin(root,rel,h=None):
    p=root/rel; need(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'Missing/unsafe source: '+str(rel))
    if h is not None: need(sha(p)==h,'SHA mismatch: '+str(rel))
    return p
def archive(root,rel,stem):
    cp=pin(root,rel/(stem+'_Contract.json')); ap=pin(root,rel/(stem+'_APPROVED.json'))
    c,a=read(cp),read(ap)
    need(a['status']=='APPROVED_WITH_LIMITATIONS' and a['decision']=='yes' and a['approver'].strip() and a['contract_sha256']==sha(cp),'Approval binding invalid: '+stem)
    need(a['publication_release']==c['publication_release']=='NOT_APPROVED' and c['primary_gate']=='CLOSED','Invalid approval scope')
    files=c['archive_files_sha256']; actual={p.relative_to(root/rel).as_posix() for p in (root/rel).rglob('*') if p.is_file()}
    need(actual==set(files)|{cp.name,ap.name},'Archive inventory mismatch: '+stem)
    for n,h in files.items(): pin(root,rel/n,h)
    return c,a,cp,ap

def packet(path,h):
    need(sha(path)==h,'Packet hash mismatch '+path.name)
    with zipfile.ZipFile(path) as z:
        names=z.namelist(); need(len(names)==len(set(names)) and all(Path(n).name==n for n in names) and z.testzip() is None,'Invalid packet '+path.name)
        return {n:z.read(n) for n in names}
def count(b): return len(list(csv.DictReader(io.StringIO(b.decode('utf-8-sig')))))
def extract(paths):
    s,d,a=[packet(p,h) for p,(_,h) in zip(paths,PACKS)]
    need(count(s['S7_vs_S10_Top20_Recheck.csv'])==4,'S7-S10 row count')
    need(count(d['Historical_Replay_Check.csv'])==count(d['Corrected_Descriptive_Comparison.csv'])==21,'Replay row count')
    need(count(a['Capacity_Benchmark.csv'])==64 and count(a['Top20_Inference.csv'])==28 and count(a['S7_S10_Reference_Check.csv'])==4,'Age row count')
    selected={}
    for n in ('S7_vs_S10_Top20_Recheck.csv','S5_Age_Selection_Point_Recheck.csv'):
        selected['S7_S10/'+n]=s[n]
    for n,b in d.items(): selected['Stage36_37/'+n]=b
    for n,b in a.items(): selected['Age_Benchmark/'+n]=b
    return selected

def build(root):
    # Use official verifier; its exact inventory contract prevents modifying Current in place.
    code=pin(root,CODE)
    subprocess.run([sys.executable,'-B',str(code),'--mode','verify'],cwd=root,check=True)
    c,s,cp,ap=archive(root,SUP,'Supplemental'); ac,aa,acp,aap=archive(root,AGE,'Age_Benchmark')
    pins={p.relative_to(root).as_posix():sha(p) for p in (code,cp,ap,acp,aap)}
    for rel,h in {**c['parent_source_pins'],**ac['source_sha256']}.items(): pin(root,rel,h); pins[rel]=h
    for rel,h in c['parent_source_pins'].items(): need(pins[rel]==h,'Overlapping parent pins disagree')
    need(ac['summary']['top20_holm_significant']==4 and ac['summary']['positive_descriptive_contrasts']==48,'Unexpected age summary')
    for rel,prefix in [(SUP,'Supplemental'),(AGE,'Age_Benchmark')]:
        contract=c if prefix=='Supplemental' else ac
        for n,h in contract['archive_files_sha256'].items(): pins[(rel/n).as_posix()]=h
    mp=pin(root,BASE/'Stage39_Manifest.json','f176b3096edadded33438790c51a7d6cfa87c9844cc14f83f3731613730a2df1')
    rp=pin(root,BASE/'Reporting/Approved_Reporting_Sources.json','ca5c03e3faec6482d1ff2796ccfb1e7e2632ee818d16f28cdb527555145eb17d')
    m,r=read(mp),read(rp); need(r['primary_gate']=='CLOSED' and r['publication_release']=='NOT_APPROVED','Parent report state')
    pins[mp.relative_to(root).as_posix()]=sha(mp);pins[rp.relative_to(root).as_posix()]=sha(rp)
    for rel,h in m['outputs_sha256'].items(): pin(root,rel,h); pins[rel]=h
    for v in r['sources'].values(): pin(root,v['path'],v['sha256'])
    paths=[]
    for i,(n,h) in enumerate(PACKS):
        parent=SUP if i<2 else AGE; con=c if i<2 else ac
        need(con['archive_files_sha256']['Evidence/'+n]==h,'Approved packet binding mismatch')
        paths.append(pin(root,parent/'Evidence'/n,h))
    out=extract(paths); routes={}
    for n,b in out.items():
        label='POST_HOC_SUPPORTIVE_APPROVED' if n.startswith('S7_S10/') else ('POST_HOC_EXPLORATORY_APPROVED' if n.startswith('Age_Benchmark/') else 'DESCRIPTIVE_REPLAY_APPROVED_WITH_LIMITATIONS')
        routes[n]={'path':(DEST/n).as_posix(),'sha256':digest(b),'evidence_status':label}
    historical='07_Statistical_Results/Stage38/Stage38_S7_S10_Top20_Addendum/POST_HOC_SUPPORTIVE_20261121_S7_S10_Top20/S7_vs_S10_Top20_Paired_Inference.csv'
    registry={'status':'INTEGRATED_ADDENDUM_WITH_LIMITATIONS_NOT_PUBLICATION_RELEASE','base_reporting_registry':{'path':rp.relative_to(root).as_posix(),'sha256':sha(rp)},'base_sources':r['sources'],'supplemental_sources':routes,'superseded_for_reporting':{historical:routes['S7_S10/S7_vs_S10_Top20_Recheck.csv']},'primary_gate':'CLOSED','publication_release':'NOT_APPROVED','stage40':'PENDING','figure_panel_qc':'PENDING','age_summary':ac['summary'],'limitations':LIMITS}
    out['Integrated_Reporting_Sources.json']=canon(registry)
    out['Integration_Manifest.json']=canon({'schema':'stage39-addendum-v1','status':registry['status'],'code_sha256':sha(Path(__file__)),'input_sha256':pins,'outputs_sha256':{n:digest(b) for n,b in out.items()},'primary_gate':'CLOSED','publication_release':'NOT_APPROVED'})
    print('[INTEGRATION_PREFLIGHT_PASS]',len(r['sources']),'base reporting sources;',len(routes),'additional files; 4 S7-S10 contrasts; 64 age capacity rows; 28 inference rows; 21 replay checks',flush=True)
    return out

def verify(dest,out):
    need(dest.is_dir() and not dest.is_symlink(),'Integrated addendum missing')
    actual={p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}
    need(actual==set(out),'Integrated inventory mismatch')
    for n,b in out.items(): need((dest/n).read_bytes()==b,'Integrated file mismatch '+n)
    print('[VERIFIED_STAGE39_INTEGRATED_ADDENDUM_WITH_LIMITATIONS]',dest)
    print('[ORIGINAL_CURRENT_UNCHANGED; FIGURE_ROUTES_AND_STAGE40_PENDING; NO_PUBLICATION_RELEASE]')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--mode',required=True,choices=['inspect','build','verify']);args=p.parse_args()
    root=Path.cwd().resolve();need(root.name=='HbA1c_Information_Algorithm_Study','Run from project root')
    out=build(root);dest=root/DEST;need(dest.resolve().is_relative_to(root),'Unsafe destination')
    if args.mode=='inspect': print('[INSPECT_PASS_NO_FILES_MODIFIED]');return
    if args.mode=='verify' or dest.exists(): verify(dest,out);return
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.integration_') as td:
        candidate=Path(td)/'candidate';candidate.mkdir()
        for n,b in out.items(): q=candidate/n;q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
        need(not dest.exists(),'Destination exists'); os.rename(candidate,dest)
    verify(dest,out)
if __name__=='__main__':
    try: main()
    except Exception as e: raise SystemExit('[STOP] '+str(e))
