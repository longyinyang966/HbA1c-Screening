#!/usr/bin/env python3
"""Reviewer checks of archived aggregates and authorized local Stage41 assets; no model training."""
from pathlib import Path
import argparse, hashlib, importlib.util, json, subprocess, sys, tempfile, zipfile, os
from datetime import datetime
ROOT=Path(__file__).resolve().parent
RESEARCH=ROOT/'research'
PASS_SCRIPTS=['16_Figure_and_Table_Code/04_Main_Table_Code/Table_02_Predictive_Performance_and_Screening_Efficiency.py', '16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_02_Incremental_Predictive_Performance.py', '16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_05_Brier_Decomposition_and_Recalibration.py', '16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_06_Capacity_Constrained_Screening.py', '16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_04_Cross_Country_Gain_Reversal.py', '16_Figure_and_Table_Code/02_Main_Figure_Code/Figure_03_Nonmonotonic_Information_Expansion.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S02_Model_Selection_Stability.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S06_Predictor_Contributions_and_Sensitivity_Analyses.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S01_Development_Performance_of_Candidate_Algorithms.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S04_Extended_Discrimination_and_Calibration_Trajectories.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S03_Calibration_Across_Temporal_Populations.py', '16_Figure_and_Table_Code/03_Supplementary_Figure_Code/Figure_S05_Decision_Curves_Across_Validation_Populations.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S05_Statistical_Contrasts_and_Testing_Framework.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S07_Capacity_Constrained_Screening_Performance.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S04_Model_Selection_and_Development_Performance.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S08_Subgroup_and_Sensitivity_Analyses.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S02_Predictor_Definitions_and_Harmonisation.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S06_External_Performance_and_Model_Recalibration.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S03_Candidate_Algorithms_and_Model_Specifications.py']
PRIVATE_BLOCKED=['16_Figure_and_Table_Code/04_Main_Table_Code/Table_01_Study_Populations_Evaluation_Eligibility_and_Participant_Characteristics.py', '16_Figure_and_Table_Code/05_Supplementary_Table_Code/Table_S01_Study_Populations_and_Survey_Design.py']
WEB_ROOT='13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application'
ARC='14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release/Approved_Web/'
ASSETS={'index.html': 'be20ce7b15905c42cd9440654cfce3f3ce1480e4672a50302050dc92d8271221', 'Research_Data.json': 'f77ec46d80313e1e56f33917ac07e24f1b62c0587bcb66c002162b3d79c64cf3', 'synthetic_fixtures.json': 'd9d507e921c7ada47b57d92d590718a19ed76a1308c7e1815ed4f76215ac983e', 'Approved_Reference_Thresholds.json': '20b119691c1f37423bf21c0422bb40e706e415ff957c6618900090f32f85b19d'}
EXPECTED_HTML='7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886'
def sha(b):return hashlib.sha256(b).hexdigest()
def original_check():
    failures=[]
    for rel in PASS_SCRIPTS:
        p=subprocess.run([sys.executable,str(RESEARCH/rel),'--check'],cwd=RESEARCH,env={**os.environ,'MPLBACKEND':'Agg','PYTHONDONTWRITEBYTECODE':'1'},capture_output=True,text=True)
        print(('PASS' if p.returncode==0 else 'FAIL'),Path(rel).name,flush=True)
        if p.returncode:failures.append(rel);print(p.stdout+p.stderr)
    for rel in PRIVATE_BLOCKED:print('NOT_RUN_PRIVATE_INPUT_REQUIRED',Path(rel).name)
    print(f'Original checks: {len(PASS_SCRIPTS)-len(failures)}/19 aggregate checks passed; 2 private-input checks excluded. No training or new inference.')
    return int(bool(failures))
def offline(argv):
    p=argparse.ArgumentParser(description='Stage41 offline browser verification using separately authorized local asset ZIP');p.add_argument('--assets-zip',type=Path,required=True);p.add_argument('--browser-executable',required=True);p.add_argument('--output-dir',type=Path);a=p.parse_args(argv)
    out=(a.output_dir or ROOT.parent/'Reproduction_Output'/('Stage41_Offline_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))).expanduser().resolve()
    if out==ROOT or ROOT in out.parents:raise RuntimeError('Keep private browser outputs outside repository')
    if out.exists():raise RuntimeError('Output must be a new directory')
    final=RESEARCH/WEB_ROOT
    with tempfile.TemporaryDirectory(prefix='hba1c_local_web_') as t,zipfile.ZipFile(a.assets_zip.expanduser()) as z:
        w=Path(t)
        for n,h in ASSETS.items():
            b=z.read('private_inputs/'+ARC+n)
            if sha(b)!=h:raise RuntimeError('Local web asset hash mismatch: '+n)
            (w/n).write_bytes(b)
        spec=importlib.util.spec_from_file_location('original_visual',final/'serve_visual.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        html=m.compose((w/'index.html').read_bytes())
        if sha(html)!=EXPECTED_HTML:raise RuntimeError('Composed HTML hash mismatch')
        (w/'index.html').write_bytes(html)
        print('PASS_STAGE41_HTML_SHA256',sha(html),flush=True)
        out.mkdir(parents=True)
        for script,args in [('us_regression.py',['--lock',str(w/'Approved_Reference_Thresholds.json'),'--report',str(out/'US_Regression.json')]),('research_regression.py',['--report',str(out/'Research_Offline_Regression.json')]),('layout_regression.py',['--out',str(out/'Layout')])]:
            subprocess.run([sys.executable,str(final/'tests'/script),'--web',str(w),'--browser-executable',a.browser_executable,*args],check=True,cwd=RESEARCH)
        counts=[]
        for path,expected in [(out/'US_Regression.json',78),(out/'Research_Offline_Regression.json',166),(out/'Layout/Visual_Regression.json',26)]:
            r=json.loads(path.read_text());checks=r.get('checks') or [x for g in r.get('groups',{}).values() for x in g];n=len(checks);ok=sum(x.get('pass') is True for x in checks)
            if r.get('status')!='PASS_PENDING_REVIEW' or n!=expected or ok!=n:raise RuntimeError('Unexpected browser suite result: '+path.name)
            counts.append(n)
        print('PASS_STAGE41_OFFLINE | 270/270 checks; not Korean live inference or clinical validation')
        print('Private browser reports:',out)
    return 0
