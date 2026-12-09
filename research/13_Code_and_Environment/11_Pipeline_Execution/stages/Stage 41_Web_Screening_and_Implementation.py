"""Stage 41: local research prototype verification, not clinical validation."""
import argparse, datetime, hashlib, json, pathlib, subprocess, sys

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser(); p.add_argument('--project-root',type=pathlib.Path,required=True); p.add_argument('--browser-report',type=pathlib.Path,required=True); a=p.parse_args()
    root=a.project_root.resolve(); app=root/'13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/HbA1c_Web'
    reg=root/'07_Statistical_Results/Stage41/Stage41_Registration.json'
    manifest=json.loads(reg.read_text())
    for name,h in manifest['registered_files_sha256'].items():
        f=root/name
        if not f.is_file() or sha(f)!=h: raise SystemExit('STOP: registered file missing or changed: '+name)
    report=a.browser_report.resolve(); raw=report.read_bytes(); r=json.loads(raw)
    fixtures=json.loads((app/'synthetic_fixtures.json').read_text())
    if set(r)!= {'version','count','max_abs_error','tolerance','invalid_rejected','tie_pass','passed','predictions'} or r['count']!=396 or r['passed'] is not True or set(r['predictions'])!=set(fixtures): raise SystemExit('STOP: not the expected synthetic browser report')
    import math
    for mid,rows in fixtures.items():
        values=r['predictions'][mid]
        if not isinstance(values,list) or len(values)!=len(rows) or any(type(v) not in (int,float) or not math.isfinite(v) or not 0<=v<=1 for v in values): raise SystemExit('STOP: unexpected synthetic report values')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
    out=root/'14_Quality_Control_and_Audit/Stage41/Independent_Audits'/('Stage41E_'+stamp); out.mkdir(parents=True,exist_ok=False)
    saved=out/'Stage41_browser_report.json'; saved.write_bytes(raw)
    proc=subprocess.run([sys.executable,str(app/'verify_local.py'),'--project-root',str(root),'--browser-report',str(saved)],cwd=root,capture_output=True,text=True)
    log=proc.stdout+'\n'+proc.stderr; (out/'Replay.log').write_text(log,encoding='utf-8'); print(log)
    passed=proc.returncode==0 and 'ORIGINAL ESTIMATOR REPLAY: 396/396 PASS' in proc.stdout
    status={'stage':'41E','status':'PASS' if passed else 'FAIL','scope':'US frozen estimators; synthetic inputs only','return_code':proc.returncode,'browser_report_sha256':sha(saved),'registration_sha256':sha(reg),'replay_log_sha256':sha(out/'Replay.log'),'clinical_validation':False,'public_release_approved':False,'scientific_freeze_approved':False}
    (out/'Stage41E_Replay_Audit.json').write_text(json.dumps(status,indent=2),encoding='utf-8'); print('Evidence directory:',out); print('Stage41E:',status['status']); return 0 if passed else 1
if __name__=='__main__': sys.exit(main())
