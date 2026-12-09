#!/usr/bin/env python3
"""Approve the exact reviewed age-ranking evidence packet, not publication release.
inspect checks packet and original frozen sources; approve requires authorized human;
verify checks immutable archive. No training, rerunning R, or editing Stage39.
"""
import argparse, hashlib, io, json, os, shutil, tempfile, zipfile, importlib.util, sys
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

PACK='HbA1c_Age_Only_Benchmark_20261127T130124_011989Z.zip'
PACK_SHA='90bce14b69158beb8b3f65988fbeda8e687db323f427610ec1aebe1ced3d0a83'
CODE='HbA1c_Age_Only_Screening_Benchmark_Corrected.py'
CODE_SHA='d4a2abd9fbe0c1427648b44c227509108b1f1e09b2d81871351f561eb6ff7813'
REF_PACK='HbA1c_S7_S10_待审批证据_20261127T060013_117586Z.zip'
PARENT='14_Quality_Control_and_Audit/Final_Supplemental_Evidence_Review/20261127T060502_920593Z'
DEST='14_Quality_Control_and_Audit/Age_Only_Benchmark_Review/20261127T130124_011989Z'
TARGETS={'KR2024':(4369,165),'US2015_2016':(3993,15),'US2017_Mar2020':(5887,25),'US2021_2023':(4572,15)}
STRATS=['AGE_ONLY','S5','S7','S10']; CONTRASTS=[s+'_MINUS_AGE' for s in STRATS[1:]]
CAPS=[.1,.2,.3,.4]
LIMITS=['Post hoc exploratory benchmark; original confirmatory gate CLOSED.', 'Same frozen F4 populations; not population-wide coverage or a guideline comparison.', 'Age-descending ranking is not a probability model; no age-only Brier or DCA.', '499 stratified PSU bootstrap replicates; conditional on frozen predictions; nominal 95% CIs; Holm across exactly 12 Top20 model-minus-age contrasts.', '48/48 positive descriptive point contrasts do not constitute 48 significant tests.', 'No universal best information set, equivalence, causality, clinical effectiveness or model superiority to all guidelines established.', 'Approval does not alter previous freezes or Stage39 Current or authorize publication.']

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def canon(x):return (json.dumps(x,sort_keys=True,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def same(a,b):return np.allclose(np.asarray(a,float),np.asarray(b,float),rtol=1e-8,atol=1e-10,equal_nan=False)
def pin(root,rel,h):
    p=(root/rel).resolve();need(p.is_relative_to(root) and p.is_file() and sha(p)==h,'Missing or changed source: '+str(rel));return p

def read_packet(path,code):
    need(sha(path)==PACK_SHA,'Unexpected evidence ZIP SHA256');need(sha(code)==CODE_SHA,'Benchmark script SHA256 mismatch')
    with zipfile.ZipFile(path) as z:
        names=z.namelist();expected={'Capacity_Benchmark.csv','Top20_Inference.csv','S7_S10_Reference_Check.csv','QC.json'}
        need(len(names)==4 and set(names)==expected and z.testzip() is None,'ZIP inventory or CRC mismatch')
        data={n:z.read(n) for n in names}
    q=json.loads(data['QC.json']);need(q['status']=='POST_HOC_BENCHMARK_PASS_PENDING_SCIENTIFIC_REVIEW' and q['publication_release']=='NOT_APPROVED','Invalid QC status')
    need(q['script_sha256']==CODE_SHA and q['reference_matches']==4 and q['replicates']==499 and q['seed_base']==20261120 and q['holm_family']=='12 Top20 model-minus-age contrasts across 4 periods','QC method mismatch')
    need(set(q['output_sha256'])==expected-{'QC.json'},'QC hash inventory mismatch')
    for n,h in q['output_sha256'].items():need(digest(data[n])==h,'Output hash mismatch: '+n)
    need(len(q['source_sha256'])==19,'Source inventory count mismatch')
    p,c,r=[pd.read_csv(io.BytesIO(data[n])) for n in ['Capacity_Benchmark.csv','Top20_Inference.csv','S7_S10_Reference_Check.csv']]
    need(len(p)==64 and len(c)==28 and len(r)==4,'Row count mismatch')
    need(set(map(tuple,p[['target','strategy','capacity']].to_numpy()))=={(t,s,k) for t in TARGETS for s in STRATS for k in CAPS},'Capacity keys mismatch')
    need(set(map(tuple,c[['target','metric']].to_numpy()))=={(t,s) for t in TARGETS for s in STRATS+CONTRASTS},'Inference keys mismatch')
    need(set(r.target)==set(TARGETS) and r.metric.eq('S7_MINUS_S10').all(),'Reference keys mismatch')
    need(np.isfinite(p.select_dtypes('number')).all().all() and p.capture.between(0,1).all() and p.PPV.gt(0).all() and p.PPV.le(1).all(),'Invalid point estimates')
    need(same(p.effective_capacity,p.capacity) and same(p.NNS,1/p.PPV) and same(p.cases_per_1000,1000*p.capacity*p.PPV),'Metric identity mismatch')
    need(p.capture.gt(0).all(),'Unexpected zero capture')
    for t,(nf,df) in TARGETS.items():
        a=p[p.target==t];b=c[c.target==t];v=r[r.target==t];need(a.n_f4.eq(nf).all() and b.n_f4.eq(nf).all() and v.n_f4.eq(nf).all() and b.df.eq(df).all() and v.df.eq(df).all(),'Design mismatch '+t)
        prev=a.capacity*a.PPV/a.capture;need(same(prev, np.repeat(prev.iloc[0],len(prev))),'Prevalence consistency '+t)
        for s in STRATS:
            x=a[a.strategy==s].sort_values('capacity');need(np.all(np.diff(x.capture)>=-1e-10),'Nonmonotonic cumulative capture')
        top=a[a.capacity==.2].set_index('strategy').capture;iv=b.set_index('metric')
        for s in STRATS:need(same(iv.loc[s,'estimate'],top[s]),'Top20 mismatch')
        for s in STRATS[1:]:need(same(iv.loc[s+'_MINUS_AGE','estimate'],top[s]-top['AGE_ONLY']),'Paired difference mismatch')
        need(same(v.estimate,top['S7']-top['S10']),'Reference difference mismatch')
    for d in [c,r]:
        need(np.isfinite(d[['estimate','se','df','lower95','upper95']]).all().all() and d.se.gt(0).all(),'Invalid inference')
        qcrit=student_t.ppf(.975,d.df);need(same(d.lower95,d.estimate-qcrit*d.se) and same(d.upper95,d.estimate+qcrit*d.se),'CI mismatch')
    sel=c.metric.isin(CONTRASTS);a=c[sel];need(c.loc[~sel,['p_value','p_holm']].isna().all().all(),'Unexpected point-estimate P values')
    for d in [a,r]:need(same(d.p_value,2*student_t.sf(abs(d.estimate/d.se),d.df)),'P value mismatch')
    pv=a.p_value.to_numpy();order=np.argsort(pv);h=np.empty(12);h[order]=np.minimum(1,np.maximum.accumulate(pv[order]*np.arange(12,0,-1)));need(same(a.p_holm,h),'Holm mismatch')
    w=p.pivot(index=['target','capacity'],columns='strategy',values='capture');gain=w[STRATS[1:]].subtract(w.AGE_ONLY,axis=0)
    summary={'capacity_rows':64,'inference_rows':28,'reference_rows':4,'n_F4_total':18821,'positive_descriptive_contrasts':int((gain>0).sum().sum()),'descriptive_contrasts':48,'gain_pp_range':[float(gain.min().min()*100),float(gain.max().max()*100)],'top20_positive':int(a.estimate.gt(0).sum()),'top20_nominal_significant':int(a.p_value.lt(.05).sum()),'top20_holm_significant':int(a.p_holm.lt(.05).sum())}
    print('[PACKET_NUMERIC_PASS]',summary,flush=True)
    return q,r,summary

def reference_check(r, path):
    with zipfile.ZipFile(path) as z:old=pd.read_csv(z.open('S7_vs_S10_Top20_Recheck.csv'))
    a=r.set_index('target').sort_index();b=old.set_index('target').sort_index();need(a.index.equals(b.index),'Reference targets mismatch')
    for f in ['estimate','se','df','lower95','upper95','p_value','n_f4']:need(same(a[f],b[f]),'Approved reference mismatch '+f)
    print('[REFERENCE_PASS] four approved contrast rows',flush=True)

def local(root,q,r,code):
    for rel,h in q['source_sha256'].items():pin(root,rel,h)
    parent=root/PARENT;cp=parent/'Supplemental_Contract.json';ap=parent/'Supplemental_APPROVED.json';c=json.loads(cp.read_text());a=json.loads(ap.read_text())
    need(a['status']=='APPROVED_WITH_LIMITATIONS' and a['decision']=='yes' and a['contract_sha256']==sha(cp) and c['primary_gate']=='CLOSED','Parent approval binding failed')
    ref=pin(parent,'Evidence/'+REF_PACK,c['packet_sha256'][REF_PACK]);reference_check(r,ref)
    # Reuse the exact reviewed Python source preflight, not the R analysis.
    sys.dont_write_bytecode=True
    spec=importlib.util.spec_from_file_location('reviewed_age_benchmark',code);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
    pins,frames,_=m.preflight(root);need(pins==q['source_sha256'] and sum(f[2] for f in frames)==18821,'Preflight input binding mismatch')
    print('[LOCAL_SOURCE_PASS] all 19 pinned sources and F4 linkages',flush=True)
    return cp,ap,ref

def verify(dest):
    cp=dest/'Age_Benchmark_Contract.json';ap=dest/'Age_Benchmark_APPROVED.json';c=json.loads(cp.read_text());a=json.loads(ap.read_text())
    need(a['decision']=='yes' and a['status']=='APPROVED_WITH_LIMITATIONS' and a['approver'].strip() and a['contract_sha256']==sha(cp) and a['approval_program_sha256']==sha(Path(__file__)) and a['publication_release']=='NOT_APPROVED','Approval binding invalid')
    need(c['primary_gate']=='CLOSED' and c['publication_release']=='NOT_APPROVED','Contract state mismatch')
    files=c['archive_files_sha256'];actual={p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()};need(actual==set(files)|{cp.name,ap.name},'Archive inventory mismatch')
    for rel,h in files.items():pin(dest,rel,h)
    q,r,s=read_packet(dest/'Evidence'/PACK,dest/'Code'/CODE);need(s==c['summary'] and q['source_sha256']==c['source_sha256'],'Contract numeric evidence mismatch')
    pc=dest/'Parent_Snapshot'/'Supplemental_Contract.json';pa=dest/'Parent_Snapshot'/'Supplemental_APPROVED.json'
    need(sha(pc)==q['source_sha256'][PARENT+'/Supplemental_Contract.json'] and sha(pa)==q['source_sha256'][PARENT+'/Supplemental_APPROVED.json'],'Archived parent hash mismatch')
    parent_c=json.loads(pc.read_text());parent_a=json.loads(pa.read_text());need(parent_a['contract_sha256']==sha(pc) and parent_a['decision']=='yes' and parent_a['status']=='APPROVED_WITH_LIMITATIONS' and parent_c['primary_gate']=='CLOSED','Archived parent approval mismatch')
    ref=pin(dest,'Parent_Snapshot/'+REF_PACK,parent_c['packet_sha256'][REF_PACK]);reference_check(r,ref)
    print('[VERIFIED_AGE_BENCHMARK_APPROVAL_WITH_LIMITATIONS]',dest,flush=True);print('[NO_PUBLICATION_RELEASE]')

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--mode',required=True,choices=['inspect','approve','verify']);args=parser.parse_args()
    root=Path.cwd().resolve();need(root.name=='HbA1c_Information_Algorithm_Study','Run from original project root');dest=root/DEST;need(dest.resolve().is_relative_to(root),'Archive outside project')
    if args.mode=='verify':verify(dest);return
    dl=Path.home()/'Downloads';packet=dl/PACK;code=dl/CODE;q,r,s=read_packet(packet,code);parents=local(root,q,r,code)
    for l in LIMITS:print('-',l)
    if args.mode=='inspect':print('[INSPECT_PASS_NOT_APPROVAL]');return
    need(not dest.exists(),'Archive already exists; use --mode verify')
    print('Only an authorized scientific reviewer may approve. Not publication approval.')
    name=input('Authorized reviewer name (blank cancels): ').strip()
    if not name or input('Approve age benchmark with stated limitations? Type yes: ').strip()!='yes':print('[NOT_APPROVED]');return
    q,r,s=read_packet(packet,code);parents=local(root,q,r,code)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.pending_') as td:
        tmp=Path(td)/'record';tmp.mkdir();files={}
        sources={'Evidence/'+PACK:(packet,PACK_SHA),'Code/'+CODE:(code,CODE_SHA),'Parent_Snapshot/Supplemental_Contract.json':(parents[0],q['source_sha256'][PARENT+'/Supplemental_Contract.json']),'Parent_Snapshot/Supplemental_APPROVED.json':(parents[1],q['source_sha256'][PARENT+'/Supplemental_APPROVED.json']),'Parent_Snapshot/'+REF_PACK:(parents[2],json.loads(parents[0].read_text())['packet_sha256'][REF_PACK])}
        for rel,(src,h) in sources.items():
            p=tmp/rel;p.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src,p);need(sha(p)==h,'Archive copy mismatch');files[rel]=h
        c={'schema':'age-benchmark-approval-v1','scope':'post hoc age-only ranking benchmark on frozen F4 populations','source_sha256':q['source_sha256'],'archive_files_sha256':files,'summary':s,'limits':LIMITS,'primary_gate':'CLOSED','publication_release':'NOT_APPROVED'}
        cp=tmp/'Age_Benchmark_Contract.json';cp.write_bytes(canon(c));a={'status':'APPROVED_WITH_LIMITATIONS','decision':'yes','approver':name,'approved_at_utc':datetime.now(timezone.utc).isoformat(),'contract_sha256':sha(cp),'approval_program_sha256':sha(Path(__file__)),'publication_release':'NOT_APPROVED'};(tmp/'Age_Benchmark_APPROVED.json').write_bytes(canon(a))
        for rel,h in q['source_sha256'].items():pin(root,rel,h)
        need(not dest.exists(),'Archive already exists');os.rename(tmp,dest)
    verify(dest);print('[ORIGINAL_FILES_UNCHANGED] Stage39 integration is separate.')
if __name__=='__main__':
    try:main()
    except Exception as e:raise SystemExit('[STOP] '+str(e))
