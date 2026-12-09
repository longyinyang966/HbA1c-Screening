#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the ACTUAL Stage13 official model_fit on six synthetic backend models.

No NHANES/KNHANES participant files are opened. Bound each separate process.
Any failed backend is recorded as FAIL (never silently credited as success).
"""
from __future__ import annotations
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

SMOKE = r'''
import importlib.util,json,numpy as np,pandas as pd,sys,types,tempfile
from pathlib import Path
from sklearn.model_selection import GroupShuffleSplit
from sklearn.preprocessing import StandardScaler

source=Path(sys.argv[1]); mid=sys.argv[2];artifacts=sys.argv[3]
spec=importlib.util.spec_from_file_location('stage13_under_test',source)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
rng=np.random.default_rng(20261116)
n=300
clusters=np.repeat(np.arange(30),10)
cols=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker']
X=pd.DataFrame(rng.normal(size=(n,5)),columns=cols)
X['I5_female']=(rng.random(n)<0.5).astype(float)
X['I5_current_smoker']=(rng.random(n)<0.3).astype(float)
logit=.7*X['I5_age_years']-.45*X['I5_waist_cm']+.15*X['I5_current_smoker']
p=1/(1+np.exp(-logit))
y=rng.binomial(1,p).astype(int)
w=rng.uniform(.6,1.4,size=n)
df=X.copy();df[m.LABEL]=y;df['development_weight']=w
df['group_key']=np.array(['synthetic_psu_%02d'%i for i in clusters])
df['period']='2022';df['participant_id']=np.array(['synthetic_%04d'%i for i in range(n)])
train,hold=next(GroupShuffleSplit(n_splits=1,test_size=.2,random_state=121).split(df,groups=df.group_key))
tr=df.iloc[train].copy();val=df.iloc[hold].copy()
assert set(tr.group_key).isdisjoint(set(val.group_key))

class TestFoldwise:
 def __init__(self, features,mode):self.features=list(features);self.mode=mode
 def fit(self,frame):
  self.mean=frame[self.features].astype(float).mean()
  self.std=frame[self.features].astype(float).std().replace(0,1).fillna(1)
  return self
 def transform(self,frame):
  z=frame[self.features].astype(float).copy()
  return (z.fillna(self.mean)-self.mean)/self.std
mod=types.SimpleNamespace(SETS={'I5':cols},FoldwiseTransform=TestFoldwise)
params={'n_epochs':2} if mid in {'M22','M23','M24','M28'} else {'time_limit':45} if mid=='M29' else {'time_budget':45}
flags={'allow_unweighted':True,'allow_pytabkit_wrapper':True,'allow_automl_exploratory':True}
state=m.model_fit(mod,mid,params,tr,Path(artifacts),flags)
out=m.model_predict(state,mid,val,mod)
evidence=state['internal_validation_evidence']
assert evidence['overlap_psu_count']==0 and evidence['train_n']+evidence['validation_n']==len(tr)
_,_,expect=m.prospective_backend_psu_holdout(tr)
assert evidence==expect
assert len(out)==len(val) and np.isfinite(out).all() and np.all((out>=0)&(out<=1))
assert (not state['trained_weight_applied']) == (mid in {'M22','M23','M24','M28'})
print('PROBE_RESULT='+json.dumps({'method_id':mid,'status':'PASS',
 'n_train_input':len(tr),'n_holdout':len(val),
 'group_overlap_outer':0,'group_overlap_internal':evidence['overlap_psu_count'],
 'fit_group_psu_n':evidence['train_psu_n'],
 'internal_val_group_psu_n':evidence['validation_psu_n'],
 'internal_split':state['internal_split'],
 'trained_weight_applied_flag':state['trained_weight_applied'],
 'min_prob':float(np.min(out)),'max_prob':float(np.max(out))},ensure_ascii=False))
'''

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root',default='.')
    ap.add_argument('--stage13-source',required=True)
    ap.add_argument('--per-model-timeout',type=int,default=240)
    a=ap.parse_args()
    root=Path(a.project_root).expanduser().resolve()
    if not (root/'13_Code_and_Environment/11_Pipeline_Execution/stages').is_dir():
        raise SystemExit('Run in a valid research root (directory check only)')
    source=Path(a.stage13_source).expanduser().resolve()
    if not source.is_file():raise SystemExit('Stage13 official source missing')
    if not (40<=a.per_model_timeout<=1200):raise SystemExit('Timeout outside 40..1200')
    results=[]
    env=os.environ.copy()
    for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS'):
        env[k]='1'
    import tempfile
    for mid in ('M22','M23','M24','M28','M29','M30'):
        print(mid,'SYNTHETIC_STAGE13_INTEGRATION_START',flush=True)
        with tempfile.TemporaryDirectory(prefix='stage13_synthetic_') as td:
            try:
                cp=subprocess.run([sys.executable,'-c',SMOKE,str(source),mid,str(Path(td)/mid)],
                                  capture_output=True,text=True,timeout=a.per_model_timeout,env=env)
                markers=[ln.split('PROBE_RESULT=',1)[1] for ln in cp.stdout.splitlines() if ln.startswith('PROBE_RESULT=')]
                if cp.returncode==0 and markers:
                    result=json.loads(markers[-1]);result['status']='PASS'
                else:
                    result={'method_id':mid,'status':'FAIL','returncode':cp.returncode,
                            'stderr_tail':cp.stderr[-4000:],'stdout_tail':cp.stdout[-2000:]}
            except subprocess.TimeoutExpired:
                result={'method_id':mid,'status':'TIMEOUT','timeout_sec':a.per_model_timeout}
        print(mid,result['status'],flush=True)
        results.append(result)
    dest=root/'00_Project_Management/04_Organization_Reports'
    dest.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now().strftime('%Y%m%dT%H%M%S%f')
    output=dest/f'Stage13_Backend_Integration_Probe_{stamp}.zip'
    payload={'test':'ACTUAL_STAGE13_MODEL_FIT_SYNTHETIC_ONLY',
             'research_data_accessed':False,'real_candidate_models_trained':0,
             'scientific_approval_provided':False,
             'stage13_source_sha256':hashlib.sha256(source.read_bytes()).hexdigest(),
             'models':results,
             'limitations':'Tests interface + explicit group split. Does not prove all backend internals or study-model suitability.'}
    with ZipFile(output,'x',ZIP_DEFLATED) as z:
        z.writestr('Stage13_Backend_Integration_Probe_Results.json',json.dumps(payload,ensure_ascii=False,indent=2))
        z.writestr('README.txt','Synthetic only. No research files read; no real candidates fitted.\n')
    with ZipFile(output) as z:
        assert z.testzip() is None
    print('STAGE13_BACKEND_INTEGRATION_REPORT_READY')
    print('PASS',sum(r['status']=='PASS' for r in results),'OF',len(results))
    print('FILE:',output)
    try:subprocess.run(['open','-R',str(output)],check=False)
    except OSError:pass

if __name__=='__main__':main()
