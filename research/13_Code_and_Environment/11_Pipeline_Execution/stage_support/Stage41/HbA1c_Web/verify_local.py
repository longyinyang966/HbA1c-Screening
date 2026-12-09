"""Read-only original estimator replay of the browser's synthetic test report."""
import argparse, hashlib, importlib.util, json, sys
from pathlib import Path
import numpy as np
import pandas as pd
sys.dont_write_bytecode = True

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    sys.modules[name]=module
    spec.loader.exec_module(module)
    return module

def check(ok,msg):
    if not ok: raise RuntimeError(msg)

def main():
    p=argparse.ArgumentParser(); p.add_argument('--project-root',required=True,type=Path); p.add_argument('--browser-report',required=True,type=Path); a=p.parse_args()
    root=a.project_root.resolve(); here=Path(__file__).resolve().parent
    audit=json.loads((here/'Stage41A_Asset_Audit.json').read_text()); fixtures=json.loads((here/'synthetic_fixtures.json').read_text()); report=json.loads(a.browser_report.read_text())
    check(report.get('version')=='0.1' and report.get('passed') is True,'Browser self-test missing or failed')
    code=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'
    m19=load(code/'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py','stage19_original'); m24=load(code/'Stage 24_US_Champion_Bridge_Refit_and_Transfer_Update_Freeze.py','stage24_original')
    base=root/'05_Modeling_and_Validation/02_US_Experiments'/audit['source_run']/'Models'
    total=0; mx=0
    for mid,rows in fixtures.items():
        hashes={r['file']:r['expected_sha256'] for r in audit['hash_checks'] if r['model_id']==mid}
        check(len(hashes)==2,'Incomplete hash inventory')
        for name,h in hashes.items(): check(hashlib.sha256((base/mid/name).read_bytes()).hexdigest()==h,'Hash mismatch: '+mid+'/'+name)
        X=pd.DataFrame([r['input'] for r in rows]); expected=np.asarray(m24.predict_reload(base/mid,X,m19,verify_hashes=hashes),dtype=float); browser=np.asarray(report['predictions'][mid],dtype=float)
        check(browser.shape==expected.shape and np.isfinite(browser).all(),'Invalid browser prediction shape/value')
        err=float(np.max(np.abs(browser-expected))); check(err<=1e-12,f'{mid}: tolerance exceeded ({err})'); total+=len(rows); mx=max(mx,err); print(f'{mid}: {len(rows)} PASS; max error={err:.17g}')
    print(f'ORIGINAL ESTIMATOR REPLAY: {total}/{total} PASS; max error={mx:.17g}')
    print('Synthetic fixtures only. No clinical validation or public release approval. No original files modified.')
if __name__=='__main__': main()
