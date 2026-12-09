#!/usr/bin/env python3
"""Record explicitly authorized A–E technical approval, no scientific freeze."""
import argparse, hashlib, io, json, math, zipfile, shutil, getpass
from pathlib import Path
from datetime import datetime, timezone
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution'); QC=Path('14_Quality_Control_and_Audit/Stage41'); STATS=Path('07_Statistical_Results/Stage41')
BATCH='20261204T134911_031091Z'; ZIPNAME='Stage41A_E_Supplemental_Evidence_'+BATCH+'.zip'; ZIPHASH='5b81dc6c4d800683ce5c90e0f58254b743394e44c8e0cacd7b61c1cd3087d256'
DEST=QC/'Approvals'/('Stage41A_E_'+BATCH)
FLAGS=('clinical_validation_completed','scientific_freeze_approved','public_release_approved')
def need(b,m):
    if not b: raise RuntimeError(m)
def sha(p):
    with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8'))
def put(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,ensure_ascii=False,indent=2,allow_nan=False);f.write('\n')
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def verify(root,p,h):
    q=root/p;need(q.resolve().is_relative_to(root) and q.is_file() and not q.is_symlink() and sha(q)==h,'Missing/changed: '+str(p));return q

def inspect_zip(path):
    need(sha(path)==ZIPHASH,'Reviewed batch ZIP hash mismatch')
    with zipfile.ZipFile(path) as z:
        need(z.testzip() is None and len(z.namelist())==7 and len(set(z.namelist()))==7,'Batch ZIP corrupt or incomplete')
        prov=json.loads(z.read('Stage41_Code_Provenance.json'));batch=json.loads(z.read('Batch_Run.json'))
        need(batch['status']=='PASS_PENDING_REVIEW' and batch['provenance_sha256']==digest(z.read('Stage41_Code_Provenance.json')) and set(batch['results'])==set('ABCDE'),'Batch or provenance mismatch')
        need(all(x['returncode']==0 for x in batch['results'].values()) and all(batch[k] is False for k in FLAGS),'Batch not eligible')
        bound={str(QC/'Stage41_Code_Provenance.json'):batch['provenance_sha256'],str(QC/'Independent_Audits'/('Stage41A_E_Supplemental_Batch_'+BATCH)/'Batch_Run.json'):digest(z.read('Batch_Run.json')),str(STATS/'Stage41_Registration.json'):prov['original_registration_sha256']}
        bound.update(prov['original_registered_files_sha256']);bound.update(prov['new_files_sha256'])
        summaries={}
        for k in 'ABCDE':
            ns=[n for n in z.namelist() if n.startswith('Stage41'+k+'_Supplemental_') and n.endswith('_Evidence.zip')];need(len(ns)==1,'Missing or duplicate stage '+k)
            with zipfile.ZipFile(io.BytesIO(z.read(ns[0]))) as q:
                need(q.testzip() is None and len(q.namelist())==3 and len(set(q.namelist()))==3,'Sub ZIP integrity '+k)
                r=json.loads(q.read('Supplemental_Check.json'));need(r['stage']=='41'+k and r['status']=='PASS_PENDING_REVIEW' and all(r[f] is False for f in FLAGS),'Stage not eligible '+k)
                need(ns[0]=='Stage41'+k+'_Supplemental_'+r['created_utc']+'_Evidence.zip','Stage timestamp mismatch')
                base=QC/'Independent_Audits'/ns[0].removesuffix('_Evidence.zip')
                bound[str(base/'Supplemental_Check.json')]=digest(q.read('Supplemental_Check.json'))
                for n,h in r['archived_code_sha256'].items():
                    need(digest(q.read(n))==h and h in prov['new_files_sha256'].values(),'Archive code mismatch '+n);bound[str(base/n)]=h
                if k=='A':
                    need(len(r['asset_checks'])==6 and len({x['file'] for x in r['asset_checks']})==6,'A asset count');bound.update({x['file']:x['sha256'] for x in r['asset_checks']});summaries[k]=6
                if k=='B':
                    rows=r['comparisons'];need(len(rows)==396 and len({(x['model'],x['index']) for x in rows})==396,'B comparison count')
                    for mid in ('S5_US','S7_US','S10_US'):
                        rr=[x for x in rows if x['model']==mid];need({x['index'] for x in rr}==set(range(132)),'B missing fixture');
                        for x in rr:
                            need(all(math.isfinite(x[j]) and 0<=x[j]<=1 for j in ('python','fixture','browser')) and x['pass'] is True and abs(x['python']-x['fixture'])<=1e-12 and abs(x['python']-x['browser'])<=1e-12,'B numerical failure')
                    summaries[k]=396
                if k in 'CD':
                    need(len(r['checks'])==24 and len({x['name'] for x in r['checks']})==24 and all(x['pass'] is True for x in r['checks']) and not r['errors'] and not r['remote_requests'],'Browser checks incomplete '+k);summaries[k]=24
                if k=='E':
                    need(len(r['historical_evidence_sha256'])==3 and 'Historical replay evidence integrity only' in r['scope'],'E historical replay scope');bound.update(r['historical_evidence_sha256']);summaries[k]=3
        return bound,summaries

def approve(root, archive, operator, export):
    bound,counts=inspect_zip(archive)
    for p,h in bound.items():verify(root,p,h)
    dest=root/DEST
    if dest.exists():
        record=load(dest/'Stage41AE_Human_Approval.json');need(record['status']=='APPROVED_TECHNICAL_ONLY' and record['evidence_sha256']==bound and record['reviewed_zip_sha256']==ZIPHASH,'Existing approval conflict')
        for p,h in load(dest/'Approval_File_Hashes.json').items():verify(root,DEST/p,h)
        print('Existing A–E approval retained:',dest);return dest
    dest.mkdir(parents=True,exist_ok=False)
    shutil.copyfile(Path(__file__),dest/Path(__file__).name)
    shutil.copyfile(archive,dest/ZIPNAME)
    record={'stage':'41A–41E','status':'APPROVED_TECHNICAL_ONLY','approval_scope':['41A','41B','41C','41D','41E'],'approved_utc':stamp(),'operator':operator,'human_approval':True,'decision':'批准 Stage 41A–41E 补充技术验证结果','basis':'Explicit local flag confirms researcher authorization; operator self-attested, not digital signature','batch_id':BATCH,'reviewed_zip_sha256':ZIPHASH,'evidence_sha256':bound,'check_counts':counts,'limitations':['US frozen model and original prototype only','41A retrospective source check; no original export command recovered','41B synthetic fixtures','41C/D software scenarios only','41E historical replay evidence, no new estimator replay'],'clinical_validation_completed':False,'scientific_freeze_approved':False,'public_release_approved':False,'reference_threshold_validated':False}
    put(dest/'Stage41AE_Human_Approval.json',record);put(dest/'Approval_File_Hashes.json',{p.name:sha(p) for p in dest.iterdir()})
    export.mkdir(parents=True,exist_ok=True);out=export/('Stage41AE_Approval_Evidence_'+record['approved_utc']+'.zip')
    with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.iterdir()):z.write(p,p.name)
    print('Stage41A–E: APPROVED_TECHNICAL_ONLY');print('Approval directory:',dest);print('Approval ZIP:',out);return dest

def main():
    p=argparse.ArgumentParser();p.add_argument('--project-root',required=True,type=Path);p.add_argument('--evidence',required=True,type=Path);p.add_argument('--approve-technical',required=True,action='store_true');p.add_argument('--operator',default=getpass.getuser());p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');a=p.parse_args();need(a.operator.strip(),'Operator missing');approve(a.project_root.resolve(),a.evidence,a.operator,a.export_dir)
if __name__=='__main__':main()
