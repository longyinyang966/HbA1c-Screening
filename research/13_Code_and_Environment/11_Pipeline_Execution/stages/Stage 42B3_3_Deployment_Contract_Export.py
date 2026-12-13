#!/usr/bin/env python3
"""Local, code-only handoff for the independent Stage42 deployment adapter.
No model loading, network requests, installation, Git changes or project writes.
Review the resulting ZIP before sharing it; it contains Python/JS source code.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import zipfile
from pathlib import Path

PIPE = Path('13_Code_and_Environment/11_Pipeline_Execution')
ST41 = PIPE / 'stage_support/Stage41'
FINAL = ST41 / 'Final_Web_Application'
KR = ST41 / 'Korean_Integration'
ARC = Path('14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release')
FIG = Path('09_Final_Figures_and_Tables/05_Figure_Source_Data/Figure_07')

def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def safe(p, base):
    return p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(base.resolve())

def diffkeys(a,b,p=''):
    if type(a) != type(b):
        return [p or '/']
    if isinstance(a,dict):
        out=[]
        for k in sorted(set(a)|set(b)):
            q=f'{p}/{k}'
            out.extend(diffkeys(a[k],b[k],q) if k in a and k in b else [q])
        return out
    if isinstance(a,list):
        if len(a)!=len(b): return [p+'/#length']
        return [q for i,(x,y) in enumerate(zip(a,b)) for q in diffkeys(x,y,f'{p}/{i}')]
    return [] if a==b else [p or '/']

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root',type=Path,default=Path.home()/'Desktop/科研/HbA1c_Information_Algorithm_Study')
    ap.add_argument('--repo',type=Path,default=Path.home()/'Research/HbA1c-GitHub')
    a=ap.parse_args(); root=a.project_root.resolve(); repo=a.repo.resolve()
    if not root.is_dir() or not repo.is_dir(): raise SystemExit('BLOCKED: project or repository not found')
    outdir=Path.home()/'Downloads'/'Stage42_Work'; outdir.mkdir(parents=True,exist_ok=True)
    dest=outdir/('Stage42B3_3_Code_Contract_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')+'.zip')
    wanted=[FINAL/n for n in ('final_web.py','serve_visual.py','README.txt','english_presentation.js','visual.js','paper.css','visual.css','tests/korean_regression.py','tests/final_live.py','tests/us_regression.py','tests/research_regression.py','tests/layout_regression.py')]
    wanted += [KR/'kr_engine.py',KR/'kr_web.py']
    for pattern in ('Stage 12*.py','Stage12*.py','Stage 13_Korea_I5_30_Algorithm_Development.py','Stage 41H*Local*Release*.py'):
        wanted.extend(p.relative_to(root) for p in sorted((root/PIPE/'stages').glob(pattern)) if p.is_file())
    records=[]; missing=[]; excluded=[]
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for rel in sorted(set(wanted)):
            p=root/rel
            if not safe(p,root): missing.append(str(rel)); continue
            if p.suffix.lower() not in {'.py','.js','.css','.txt'} or p.stat().st_size>2*1024**2:
                excluded.append(str(rel)); continue
            z.write(p,'code/project/'+rel.as_posix()); records.append({'name':'code/project/'+rel.as_posix(),'sha256':sha(p),'bytes':p.stat().st_size})
        for rel in [Path('tools/prepare_kr_inference_private.py'),Path('docs/STAGE41_REPRODUCTION.md')]:
            p=repo/rel
            if not safe(p,repo): missing.append(str(rel)); continue
            if p.stat().st_size>2*1024**2: excluded.append(str(rel)); continue
            z.write(p,'code/repo/'+rel.as_posix()); records.append({'name':'code/repo/'+rel.as_posix(),'sha256':sha(p),'bytes':p.stat().st_size})
        # Only local report metadata, no report values except explicitly selected hashes/counts.
        report={'stage':'Stage42B3.3','scope':'code-only contract export; not deployment validation','files':records,'missing':missing,'excluded':excluded,'public_release':False,'candidate_report_matches':[]}
        x=root/FIG/'Final_Web_Acceptance.json'; y=repo/'research'/FIG/'Final_Web_Acceptance.json'
        if safe(x,root) and safe(y,repo):
            aa=json.loads(x.read_text()); bb=json.loads(y.read_text())
            report['acceptance_comparison']={'source_sha256':sha(x),'repo_sha256':sha(y),'difference_paths':diffkeys(aa,bb),'source_status':aa.get('status'),'repo_status':bb.get('status'),'source_new_checks_passed':aa.get('new_checks_passed'),'repo_new_checks_passed':bb.get('new_checks_passed'),'source_html_sha256':aa.get('served_final_html_sha256'),'repo_html_sha256':bb.get('served_final_html_sha256')}
        h=root/ARC/'Approved_Web/index.html'
        if safe(h,root):
            # Collect guard token counts, never export HTML (may embed fitted assets).
            t=h.read_text(encoding='utf-8')
            report['approved_html']={'sha256':sha(h),'bytes':h.stat().st_size,'guard_token_counts':{k:t.count(k) for k in ['127.0.0.1','localhost','location.protocol','location.hostname','location.host','/api/kr/predict','/api/health','X-Stage41-Research']}}
        for base in (repo/'docs',Path.home()/'Downloads'):
            if base.is_dir():
                for p in sorted(base.glob('KR_Inference_Check*.json')):
                    if safe(p,base):
                        try:
                            d=json.loads(p.read_text()); report['candidate_report_matches'].append({'name':p.name,'sha256':sha(p),'top_level_keys':sorted(d) if isinstance(d,dict) else [],'public_release':d.get('public_release') if isinstance(d,dict) else None})
                        except (ValueError,OSError): pass
        z.writestr('Contract_Summary.json',json.dumps(report,ensure_ascii=False,indent=2))
    print('STAGE42B3_3_CODE_CONTRACT_EXPORTED')
    print('CODE_FILES:',len(records)); print('MISSING:',missing); print('EXCLUDED:',excluded)
    print('ACCEPTANCE_DIFF:',json.dumps(report.get('acceptance_comparison',{}),ensure_ascii=False))
    print('HTML_GUARDS:',json.dumps(report.get('approved_html',{}),ensure_ascii=False))
    print('CANDIDATE_REPORTS:',len(report['candidate_report_matches']))
    print('ZIP:',dest); print('ZIP_SHA256:',sha(dest))
    print('Review ZIP before sharing. No model binaries, participant data, HTML, or private evidence archives intentionally included.')
    print('No packages installed. No project files modified. No Git changes. No upload. No money spent.')
if __name__=='__main__': main()
