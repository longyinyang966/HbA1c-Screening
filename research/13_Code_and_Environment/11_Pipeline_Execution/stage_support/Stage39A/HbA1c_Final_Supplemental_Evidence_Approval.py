#!/usr/bin/env python3
"""Append-only review of two exact aggregate evidence packets. Not publication release.
Run from original project root. inspect is read-only; approve requires authorized human decision;
verify checks the immutable archive (including a snapshot of the prior Current sources).
"""
import argparse, csv, datetime as dt, hashlib, io, json, math, os, shutil, tempfile, zipfile
from pathlib import Path

PACKETS = {
    'HbA1c_S7_S10_待审批证据_20261127T060013_117586Z.zip': '8960b93d0b4fe69abebc9a0df72d1561d312b52ec0d9476e01e8b0ae68d83ab1',
    'Stage36_37_Descriptive_Recheck_20261127T060502_920593Z.zip': '5265336a6e12218aa8bf343410db186cbe8c6373f70ed1a43642b65116666db4',
}
DEST = Path('14_Quality_Control_and_Audit/Final_Supplemental_Evidence_Review/20261127T060502_920593Z')
LIMITS = [
    'Four S7-S10 Top20 contrasts are post hoc supportive, with nominal CI/P conditional on frozen predictions; no equivalence or superiority claim.',
    'US2021_2023 positive-weight frame 6750, F4 4572 unchanged; original confirmatory gate remains closed.',
    'Stage36/37 same-function descriptive replay only; no independent new inference; inherited Stage34 inference is not reapproved.',
    'Phenotype, education-only ablation, true missingness fallback and full-population scoreability remain NOT_ESTIMABLE.',
    'Sensitivity_Forest checked in local replay but not exported in the packet.',
    'Approval does not edit original freezes, Stage39 Current, Stage40, or authorize publication.',
]
def need(ok, msg):
    if not ok: raise ValueError(msg)
def digest(b): return hashlib.sha256(b).hexdigest()
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def canon(x): return (json.dumps(x, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()
def rows(b): return list(csv.DictReader(io.StringIO(b.decode('utf-8-sig'))))
def unzip(z, nested=False):
    names=z.namelist(); need(len(names)==len(set(names)), 'Duplicate ZIP entries')
    need(all(not Path(n).is_absolute() and '..' not in Path(n).parts for n in names), 'Unsafe member path')
    names=[n for n in names if not n.endswith('/')]
    need(nested or all(Path(n).name==n for n in names), 'Unexpected member path')
    need(len({Path(n).name for n in names})==len(names),'Duplicate basenames')
    need(z.testzip() is None, 'ZIP CRC failure')
    return {Path(n).name:z.read(n) for n in names}
def inventory_check(d, hashes, exclude):
    need(set(d)==set(hashes)|set(exclude), 'Unexpected package inventory')
    for n,h in hashes.items(): need(digest(d[n])==h, 'Member hash mismatch: '+n)
def packets(folder):
    found={}
    for name,h in PACKETS.items():
        p=folder/name; need(p.is_file() and sha(p)==h, 'Packet missing or changed: '+name)
        with zipfile.ZipFile(p) as z: found[name]=unzip(z)
    a,b=found.values()
    m=json.loads(a['Pending_Archive_Manifest.json']); r=json.loads(a['Scientific_Review_Request.json']); q=json.loads(a['Recheck_QC.json']); d=json.loads(b['Recheck_QC.json'])
    need(m['status']=='PENDING_REVIEW_NOT_APPROVED' and r['status']=='PENDING_HUMAN_SCIENTIFIC_REVIEW' and r['scientific_approval'] is None, 'Unexpected S7/S10 review state')
    inventory_check(a,m['files_sha256'],['Pending_Archive_Manifest.json'])
    with zipfile.ZipFile(io.BytesIO(a['Original_Recheck_Evidence.zip'])) as z: inner=unzip(z, nested=True)
    need(set(inner)==set(r['evidence_files_sha256']), 'Nested evidence inventory differs')
    for n,h in r['evidence_files_sha256'].items(): need(digest(inner[n])==h and inner[n]==a[n], 'Nested evidence mismatch: '+n)
    need(digest(a['Original_Recheck_Evidence.zip'])==r['evidence_zip_sha256'], 'Nested ZIP hash mismatch')
    inventory_check(inner,q['output_sha256'],['Recheck_QC.json'])
    inventory_check(b,d['output_sha256'],['Recheck_QC.json'])
    need(q['status']=='NUMERIC_REPLAY_PASS_PENDING_SCIENTIFIC_APPROVAL' and q['historical_matches']==4 and q['approved_reference_matches']==8 and q['replicates']==499, 'S7/S10 QC failed')
    need(d['status']=='DESCRIPTIVE_REPLAY_PASS_PENDING_SCIENTIFIC_APPROVAL' and d['all_aggregate_csv_values_unchanged_with_tolerance'] is True and d['original_files_modified'] is False, 'Stage36/37 QC failed')
    need(d['US2021_2023']=={'historical_full_n':7199,'corrected_full_n':6750,'F4':4572,'strata':15,'PSU':30,'df':15},'Design mismatch')
    need(q['raw_lab_sha256']==d['raw_lab_sha256'] and q['source_manifest_sha256']==d['source_manifest_sha256']['36'], 'Packets disagree on source')
    need(all(x['publication_release']=='NOT_APPROVED' for x in [r,q,d]),'Unexpected publication release')
    hr=rows(b['Historical_Replay_Check.csv']); cr=rows(b['Corrected_Descriptive_Comparison.csv'])
    need(len(hr)==len(cr)==21 and {(x['stage'],x['file']) for x in hr}=={(x['stage'],x['file']) for x in cr},'Replay row mismatch')
    need(all(x['byte_identical']==x['historical_match']=='True' for x in hr),'Historical replay mismatch')
    need(all(x['corrected_status'] in {'UNCHANGED','FRAME_METADATA_ONLY','FRAME_ONLY_7199_TO_6750_F4_IDENTICAL','UNCHANGED_INCLUDING_INHERITED_STAGE34_ROWS_NOT_NEW_INFERENCE'} for x in cr),'Unexpected corrected comparison')
    need(sum(x['corrected_status']=='FRAME_ONLY_7199_TO_6750_F4_IDENTICAL' for x in cr)==2,'Frame correction count')
    need(all(d[k] is True for k in ['historical_stage34_inherited_inference_not_reapproved','sensitivity_forest_checked_but_not_exported','phenotype_not_estimable','education_only_not_estimable','true_missingness_coverage_not_estimable']), 'Evidence limits changed')
    s=rows(a['S7_vs_S10_Top20_Recheck.csv']); need(len(s)==4,'Contrast count')
    from scipy.stats import t
    for x,target,n,df in zip(s,['KR2024','US2015_2016','US2017_Mar2020','US2021_2023'],[4369,3993,5887,4572],[165,15,25,15]):
        need(x['target']==target and int(x['n_f4'])==n and int(x['df'])==df and x['version']==('corrected' if target=='US2021_2023' else 'historical'),'Contrast design mismatch')
        e,se,lo,hi,p=map(float,[x[k] for k in ['estimate','se','lower95','upper95','p_value']]); c=t.ppf(.975,df)
        need(se>0 and all(math.isclose(u,v,rel_tol=1e-8,abs_tol=1e-10) for u,v in [(lo,e-c*se),(hi,e+c*se),(p,2*t.sf(abs(e/se),df))]),'Contrast arithmetic mismatch')
    print('[PACKET_PASS] Two exact packets; 4 contrasts; 21 historical/corrected replay rows')
    return r,d,s

def local(root,r,d):
    pins=r['verified_local_source_pins']; counts={}
    def check(rel,h):
        p=(root/rel).resolve(); need(p.is_relative_to(root) and p.is_file() and sha(p)==h,'Local source missing/changed: '+rel); return p
    for rel,h in pins.items(): check(rel,h)
    for stage in ['36','37','39']:
        suffix=f'Stage{stage}_Manifest.json'; hits=[k for k in pins if k.endswith(suffix)]; need(len(hits)==1,'Manifest key mismatch')
        rel=hits[0]; m=json.loads(check(rel,pins[rel]).read_text())
        if stage!='39':
            need(pins[rel]==d['source_manifest_sha256'][stage] and m['code_sha256']==d['source_code_sha256'][stage],'Frozen stage binding mismatch')
        for path,h in m['outputs_sha256'].items(): check(path,h)
        counts[stage]=len(m['outputs_sha256'])
    need(counts==r['verified_manifest_output_counts'],'Local manifest output count changed')
    need(d['current_reporting_sources_sha256']==next(h for k,h in pins.items() if k.endswith('Approved_Reporting_Sources.json')),'Current source binding mismatch')
    raw='02_Raw_Data_READ_ONLY/NHANES/2021_2023/GHB_L.xpt'; check(raw,d['raw_lab_sha256'])
    print('[LOCAL_PIN_PASS]',counts,'raw laboratory SHA256 matched')
    return pins,counts

def verify(dest):
    need(dest.is_dir(),'Approval archive missing')
    a=json.loads((dest/'Supplemental_APPROVED.json').read_text()); c=json.loads((dest/'Supplemental_Contract.json').read_text())
    need(a['status']=='APPROVED_WITH_LIMITATIONS' and a['decision']=='yes' and a['approver'].strip(),'Missing human approval record')
    need(a['contract_sha256']==sha(dest/'Supplemental_Contract.json') and a['approval_program_sha256']==sha(Path(__file__)),'Contract/program hash mismatch')
    expected=set(c['archive_files_sha256'])|{'Supplemental_Contract.json','Supplemental_APPROVED.json'}
    actual={p.relative_to(dest).as_posix() for p in dest.rglob('*') if p.is_file()}
    need(expected==actual,'Archive inventory mismatch')
    for n,h in c['archive_files_sha256'].items(): need(sha(dest/n)==h,'Archive hash mismatch: '+n)
    print('[VERIFIED_SUPPLEMENTAL_APPROVAL_WITH_LIMITATIONS]',dest)
    print('[NO_PUBLICATION_RELEASE]')

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument('--mode',required=True,choices=['inspect','approve','verify']); args=ap.parse_args()
    root=Path.cwd().resolve(); need(root.name=='HbA1c_Information_Algorithm_Study','Run from original project root')
    dest=root/DEST; need(dest.resolve().is_relative_to(root),'Archive path outside project')
    if args.mode=='verify': verify(dest); return
    folder=Path.home()/'Downloads'; r,d,s=packets(folder); pins,counts=local(root,r,d)
    for x in s: print(x['target'], 'difference(pp)=',round(float(x['estimate'])*100,6),'P=',x['p_value'])
    for x in LIMITS: print('-',x)
    if args.mode=='inspect': print('[INSPECT_PASS_NOT_APPROVAL]'); return
    need(not dest.exists(),'Archive already exists; use --mode verify')
    print('Only an authorized scientific reviewer may approve. This is not publication approval.')
    name=input('Authorized reviewer name (blank cancels): ').strip()
    if not name or input('Approve these two evidence packets with the stated limitations? Type yes: ').strip()!='yes': print('[NOT_APPROVED]'); return
    r,d,s=packets(folder); pins,counts=local(root,r,d)
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent,prefix='.pending_') as td:
        temp=Path(td)/'record'; temp.mkdir(); archive={}
        for n,h in PACKETS.items():
            rel='Evidence/'+n; p=temp/rel; p.parent.mkdir(exist_ok=True); shutil.copyfile(folder/n,p); need(sha(p)==h,'Packet copy mismatch'); archive[rel]=h
        for rel,h in pins.items():
            n='Parent_Snapshot/'+rel; p=temp/n; p.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(root/rel,p); need(sha(p)==h,'Parent copy mismatch'); archive[n]=h
        contract={'schema':'supplemental-evidence-review-v1','scope':'S7-S10 Top20 correction and Stage36/37 descriptive replay only','parent_source_pins':pins,'verified_manifest_output_counts':counts,'packet_sha256':PACKETS,'archive_files_sha256':archive,'limits':LIMITS,'publication_release':'NOT_APPROVED','primary_gate':'CLOSED'}
        cp=temp/'Supplemental_Contract.json'; cp.write_bytes(canon(contract))
        approval={'status':'APPROVED_WITH_LIMITATIONS','decision':'yes','approver':name,'approved_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'contract_sha256':sha(cp),'approval_program_sha256':sha(Path(__file__)),'publication_release':'NOT_APPROVED'}
        (temp/'Supplemental_APPROVED.json').write_bytes(canon(approval))
        local(root,r,d); need(not dest.exists(),'Archive already exists'); os.rename(temp,dest)
    verify(dest)
    print('[ORIGINAL_FILES_UNCHANGED] Stage39 integration is a separate task.')

if __name__=='__main__':
    try: main()
    except Exception as exc: raise SystemExit('[STOP] '+str(exc))
