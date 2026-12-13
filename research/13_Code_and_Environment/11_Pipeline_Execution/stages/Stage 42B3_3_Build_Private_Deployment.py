#!/usr/bin/env python3
"""Build and test a standalone private Stage42 candidate. No upload or installation."""
import argparse, datetime, hashlib, json, os, pathlib, shutil, subprocess, sys
from pathlib import Path
sys.dont_write_bytecode=True

SOURCE_PINS={'13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/README.txt': '3e4a6ac32e5c44715a83205c9eaeea3050735d7c09e854ae6ffa0a8f950758e0', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/english_presentation.js': '5a3c37e3ec74077ce67dd8e9eb63e51bfa28fa669578dfeceea98355f8f44f4a', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/final_web.py': '292c14b778d6915ef9df18ca238b4058e5f52c34bfeac60033f3fc046b8d559d', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/paper.css': 'c8a7ca6a0028917f4f58ba8fa017b3063089864b345d93e42d29615e55b29854', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/serve_visual.py': 'c35953f29e6a3ce9e33afa7027630ead4977be06ff84ba5d6170321d7859af02', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests/final_live.py': '5761f118bbcefddcae7e871a5ca035d4dd8890ec40f78637378f5586e4d95a64', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests/korean_regression.py': '05d26d3c7b93971b8d03d80c9e91d5da989eade45182c2cbcb4ad01adfadb11d', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests/layout_regression.py': '71f77ba56b7b79e6738e760e0900184103ba5cc43810d8b4c0a1c9c57f1f84e4', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests/research_regression.py': '31789ca13b7e6830b2fdfa9f05725bda2dc312f74ad01e341da4bb2ee7acdf22', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/tests/us_regression.py': 'af668cefd514171117488479e5b01ba7a15d3eee1d9fa6baf0b0aa4fa287393a', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/visual.css': '75dfad9db04920c654f966f316dc4af80b5c39f46289fb7ed9c4054a67debfd5', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Final_Web_Application/visual.js': '4584399ac72762a29f8295cf83192eff060f7778b0badd49641782ec81e78186', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Korean_Integration/kr_engine.py': 'babb92cd2c1c42073269ed445c03c2e1c812910f91009579d25abe4c9c9db11e', '13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/Korean_Integration/kr_web.py': '8e1101e40be2a38d896cb18bf1344c058a6f9e9f0343bf4065e83faf28fdf06e', '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py': '03ffad69d8dc437ee227b22a51eaa8fdf186d742d0584245e77af819d965dc76', '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 13_Korea_I5_30_Algorithm_Development.py': 'cab9cd8a46f1a081e8b795fdea670b1b30abd1636afdc2987802a2b3f15489a2', '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 41H_Final_Local_Release.py': '9da92a7ef56068cb5e6fa0f1a0c8e96395d4aea18400ada5d0af518af5a01bed'}
MODEL_PINS={'05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/Fit_Complete.json': '6ad504dafa38213dcc163edf1d994b5672401809beef1309b560145bc48c689a', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/Model_Descriptor.json': 'ed3fdaa0866c0f2a70937b40800fb86b527ce5f023059b10ceefd833dee55185', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/learner.pkl': '6457367d8f54e2894e970db2546e1856e6ed077f99977804081304e453d8733b', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/metadata.json': 'a6b1944563d9b973165359b3db1ee2bfe69bfebdf5dc28cfa87b5633273b8845', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/CatBoost/model.pkl': 'aa2482988432f4d032788e27eadc693f848d18df5182a12eee958cd5f9d48c1f', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/ExtraTreesEntr/model.pkl': '3d3a7c585ae7f40ca5a544dfe230737d3e920d38ac7e53e775cb1ff43cf914ed', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/ExtraTreesGini/model.pkl': 'afe55948af847dea41a22a6c4becf9adf7bef09291b2f96d3780163a21a24c76', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/LightGBM/model.pkl': 'd58218bd47900f24da26e25ed4498bc32b0961925af494d4d8a4c081e610525f', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/LightGBMLarge/model.pkl': 'bd81d385374c0306ce10dfe91654e885b574961a59dba9514d1f33eaf21cf93d', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/LightGBMXT/model.pkl': 'a2fdce504472151e9356a6dd117c0bdaaa978caf7ffc6a3ddd2e43ff898fb3c1', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/NeuralNetTorch/model.pkl': '9751fc30dc00176c8f5a2062eab0cab249e1baf426051fc545c20c4b8941a14d', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/RandomForestEntr/model.pkl': 'd066fdc55d753372758658167e25cf99282a3884374afeeef33b6d4621710491', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/RandomForestGini/model.pkl': '45a4d571dad1083030b6b2a2d321307b3396d9b60d2609ab3da6c9748f3cd0fb', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/XGBoost/model.pkl': 'd7e01351b3f6c06d4eaef9d8e77b2aa221dec68528ff0d02de6a61a9e21c1864', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/XGBoost/xgb.ubj': '6b989157214fbcb93a61c67762acb6385b637338643d474e10bd25bb52daaa18', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/models/trainer.pkl': '8fc4c5e0718d99500bdab7ec10006e5ca370ebc3416c1345809d3bcd9213ef7e', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/predictor.pkl': '8033ea38ea77a6705316dcf88399c3ebe0d77b99030d7b15a64c3eba13e903a0', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/autogluon/version.txt': 'f267ab0a5247499879a39c4b98d7d2ac4c72119b3345699d39ccb168dfa154f1', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S5_KR/fitted_preprocessor.joblib': '4018ff84595e3248323a3fab819eeda1489492721b24529ba803c3f5edd84c36', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S7_KR/Fit_Complete.json': 'b7b70f3d49e0127d6b2138c3d55ab8230c74c7c5ff5f7f2b94f62946c112477d', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S7_KR/Model_Descriptor.json': 'a28c3a8eb38dee42ae9ded70b86948fa1a74cd6a137bc4c8734bfacc7449b457', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S7_KR/fitted_estimator.joblib': '86bf1fb64c33830d20985c02f64982355f1ce1ccd1e51be741cf9c73f07a8dfd', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S7_KR/fitted_preprocessor.joblib': 'ce116dc91237ab75dd483ad0a2e1774e340d754406fc3de9550e7b6b04b4333c', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/Fit_Complete.json': 'd757c3ec5d821e481e92893e45493b532d7b0c6f868ea73c41e334d42cc45fdb', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/Model_Descriptor.json': 'ed3fdaa0866c0f2a70937b40800fb86b527ce5f023059b10ceefd833dee55185', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/learner.pkl': '569c3875aaec7d8396053de0972bf660a7eb1a739abb4f2862823cd5cf93aac8', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/metadata.json': 'a6b1944563d9b973165359b3db1ee2bfe69bfebdf5dc28cfa87b5633273b8845', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/CatBoost/model.pkl': 'ce60d391dc0ba6a8c2802c0d4a557bff0ed0c4ebff4e6f8c69f679b7a8f84347', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/ExtraTreesEntr/model.pkl': '7a678fa66f110558dcd9f902268b4aebd4f69a0c78eac29a26044d0537385c2b', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/ExtraTreesGini/model.pkl': 'dc74e416389aa6d8238a45497b8acd7ef92d3970ab02993e289be4fcf0853d69', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/LightGBM/model.pkl': '0c6e47d11334aa066b1d2a9d5ef51d7ac13d4805724acd392a8e31d2a7553c65', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/LightGBMLarge/model.pkl': 'de32be73ab6e9a0e6985cab0a8bc664c1e866fa8aa4e065cfe9ea7e21051e50e', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/LightGBMXT/model.pkl': 'efde04ebc3b35d75c4a31d0cda1d4866e0ecea12d4917d385be03d96d88e1bfc', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/NeuralNetTorch/model.pkl': '534079c209aa6ca0d95be07bafe2b45585273efc9972eda2d71c679edbd7eb79', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/RandomForestEntr/model.pkl': 'fa519164565ab2d181f2d2e1a40e52de9dd6b731f77cfedc9b94dc59bc65fd91', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/RandomForestGini/model.pkl': 'a54d51b1b1bac47b3e9f6095ac22e72b34ad9747bc01cba7b0a8dd5b004b89a8', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/XGBoost/model.pkl': 'c7c2c707db761f9bcba284771be72bcc9c6f8392fb828c6328e7ae97c3964483', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/XGBoost/xgb.ubj': '07521101f38befadabcbe2ba0c5a86a5e6916a75460aafbbbeba6ee703da0a62', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/models/trainer.pkl': '21a12fa18d95a28861f202f4207b6e0702420ecd47153b2144560daea3a8b0b0', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/predictor.pkl': '8033ea38ea77a6705316dcf88399c3ebe0d77b99030d7b15a64c3eba13e903a0', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/autogluon/version.txt': 'f267ab0a5247499879a39c4b98d7d2ac4c72119b3345699d39ccb168dfa154f1', '05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Models/S10_KR/fitted_preprocessor.joblib': 'bd555dc8c556fcf04df5fbdb95dea98d5b32ae9e0c19fd48446fd6963c737c32'}
FREEZE_PATH='05_Modeling_and_Validation/01_Korea_Experiments/Stage17_20261117T114840580832Z/Freeze_Manifest.json'
FREEZE_SHA='b0b3f7cd7895bc751c5c60db0d86073769f93282c0f9c2a4fa79acd74a70c729'
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
SUP=PIPE/'stage_support/Stage41'
ARC=Path('14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release')
FIG=Path('09_Final_Figures_and_Tables/05_Figure_Source_Data/Figure_07')
HTML_SHA='7fdd738bf4bcc9f97da58f0ec1ac7eb050ec2a7b04788b31280bcd96e2af1886'
ARCHIVE_SHA='442783a51feddbc5b424cd79189d7830540c47181a07060f180c4035f250fadc'
WEB_PINS={'index.html':'be20ce7b15905c42cd9440654cfce3f3ce1480e4672a50302050dc92d8271221','Research_Data.json':'f77ec46d80313e1e56f33917ac07e24f1b62c0587bcb66c002162b3d79c64cf3','synthetic_fixtures.json':'d9d507e921c7ada47b57d92d590718a19ed76a1308c7e1815ed4f76215ac983e','Approved_Reference_Thresholds.json':'20b119691c1f37423bf21c0422bb40e706e415ff957c6618900090f32f85b19d'}
KR_SHA='1ab4832739443732e27994f1cb9f55a835b164514b37110bc2797b1980dd2554'
CORE={'autogluon.common':'1.6.3','autogluon.core':'1.6.3','autogluon.features':'1.6.3','autogluon.tabular':'1.6.3','catboost':'1.2.10','cloudpickle':'3.1.2','joblib':'1.6.0','lightgbm':'4.7.0','numpy':'2.5.4','pandas':'2.3.3','pytabkit':'1.8.0','scikit-learn':'1.6.1','scipy':'1.16.3','torch':'2.15.0','xgboost':'2.1.4'}
RUNTIME=r'''#!/usr/bin/env python3
"""Independent PRIVATE loopback candidate; no participant data or training."""
import argparse, hashlib, importlib.util, importlib.metadata as md, json, os, sys, threading, urllib.request, urllib.error
from pathlib import Path
sys.dont_write_bytecode=True
BASE=Path(__file__).resolve().parent
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','VECLIB_MAXIMUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.environ['TOKENIZERS_PARALLELISM']='false';os.environ.pop('KMP_DUPLICATE_LIB_OK',None)
sys.path.insert(0,str(BASE/'code'))
def need(v,m):
    if not v:raise RuntimeError(m)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def verify():
    m=read(BASE/'Manifest.json');need(m['public_release'] is False,'Private candidate only')
    for rel,h in m['files_sha256'].items():
        p=BASE/rel;need(p.resolve().is_relative_to(BASE) and p.is_file() and not p.is_symlink() and sha(p)==h,'Asset mismatch: '+rel)
    actual={p.relative_to(BASE).as_posix() for p in (BASE/'Models').rglob('*') if p.is_file()}
    need(actual=={p for p in m['files_sha256'] if p.startswith('Models/')},'Model inventory changed')
    for pkg,v in m['runtime_pins'].items():need(md.version(pkg)==v,'Version mismatch: '+pkg)
    return m

def load():
    verify()
    import kr_engine as ke
    import joblib
    from autogluon.tabular import TabularPredictor
    spec=importlib.util.spec_from_file_location('stage12_signed_stage13',BASE/'code/stage12.py')
    stage=importlib.util.module_from_spec(spec);sys.modules[spec.name]=stage;sys.modules['stage12_frozen_for_stage17']=stage;spec.loader.exec_module(stage)
    engine=ke.Engine.__new__(ke.Engine);engine.models={}
    for mid,(info,method,n) in ke.METHODS.items():
        need(list(stage.SETS[info])==ke.columns(mid),'Feature order mismatch')
        f=BASE/'Models'/mid;fit=read(f/'Fit_Complete.json');desc=read(f/'Model_Descriptor.json')
        need(fit['task_id']==mid and fit['method_id']==method and fit['information_set']==info and fit['calibration']=='NONE_PREDICT_PROBA' and fit['holdout_KR2024_accessed'] is False,'Fit identity mismatch')
        need(desc['algorithm']==method and desc['kind']==('autogluon' if method=='M29' else 'pytabkit'),'Descriptor mismatch')
        prep=joblib.load(f/'fitted_preprocessor.joblib');est=TabularPredictor.load(str(f/'autogluon')) if method=='M29' else joblib.load(f/'fitted_estimator.joblib');engine.models[mid]=(prep,est)
        print('LOADED',mid,flush=True)
    return engine

def main():
    a=argparse.ArgumentParser();mode=a.add_mutually_exclusive_group(required=True);mode.add_argument('--verify',action='store_true');mode.add_argument('--serve',action='store_true');a.add_argument('--port',type=int,default=8772);args=a.parse_args()
    engine=load();import kr_engine as ke,kr_web
    from serve_visual import compose,sha as hash_bytes
    original=(BASE/'web/original.html').read_bytes();page=compose(original);need(hash_bytes(page)==read(BASE/'Manifest.json')['final_html_sha256'],'Final HTML changed')
    need(page==(BASE/'web/index.html').read_bytes(),'Composed page mismatch')
    thresholds=read(BASE/'web/Approved_Reference_Thresholds.json')['thresholds']['KR']
    need(0<=thresholds['P60']<=thresholds['P80']<=1,'Invalid thresholds')
    if args.serve:
        with kr_web.create_server(engine,page,thresholds,args.port) as server:
            print('PRIVATE_LOOPBACK_READY http://127.0.0.1:'+str(server.server_port)+'/',flush=True);server.serve_forever()
        return
    expected=read(BASE/'evidence/Synthetic_Model_Comparison.json');need(len(expected['rows'])==18,'Expected 18 reference cases');need(all(expected['thresholds'][k]==thresholds[k] for k in ('P60','P80')),'Reference thresholds mismatch')
    import pandas as pd
    checks=[]
    def ck(name,ok,detail=None):
        checks.append({'name':name,'pass':bool(ok),'detail':detail});print(('PASS ' if ok else 'FAIL ')+name,flush=True)
    for mid in ke.METHODS:
        rows=[r for r in expected['rows'] if r['model']==mid];need(len(rows)==6,'Expected 6 cases per strategy')
        vals=engine.score_frame(mid,pd.DataFrame([r['input'] for r in rows],columns=ke.columns(mid)))
        for i,r in enumerate(rows):
            p=engine.predict(mid,r['input']);err=max(abs(p-r['singleton']),abs(float(vals[i])-r['singleton']),abs(p-float(vals[i])));ck(f'{mid} synthetic {i}',err<=ke.TOL,err)
    with kr_web.create_server(engine,page,thresholds,0) as srv:
        thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start();url=f'http://127.0.0.1:{srv.server_port}'
        def request(path,body=None,origin=None):
            headers={} if body is None else {'Origin':origin or url,'X-Stage41-Research':'1','Content-Type':'application/json'}
            r=urllib.request.Request(url+path,data=None if body is None else json.dumps(body).encode(),headers=headers)
            try:
                with urllib.request.urlopen(r,timeout=150) as f:return f.status,f.read()
            except urllib.error.HTTPError as e:return e.code,e.read()
        try:
            status,data=request('/');ck('Final HTML over HTTP',status==200 and data==page)
            status,data=request('/api/health');ck('Health',status==200 and set(json.loads(data)['models'])==set(ke.METHODS))
            for r in expected['rows']:
                mid=r['model'];body=dict(model=mid,input=r['input'],eligible=True,context='routine',current_sbp=None,current_dbp=None)
                status,data=request('/api/kr/predict',body);result=json.loads(data);ok=status==200 and result.get('model')==mid and abs(result.get('probability',-1)-r['singleton'])<=ke.TOL and result.get('band')==ke.band(mid,r['singleton'],thresholds) and result.get('clinical_use') is False and result.get('probability_scale')=='native_M0';ck(f'{mid} HTTP case {r["case"]}',ok)
            for name,change in [('ineligible',{'eligible':False}),('urgent',{'context':'urgent'}),('high BP',{'current_dbp':121}),('unknown model',{'model':'bad'}),('extra input',{'input':{**body['input'],'extra':0}})]:
                status,_=request('/api/kr/predict',{**body,**change});ck('Reject '+name,status==400)
            status,_=request('/api/kr/predict',body,'https://invalid.example');ck('Reject foreign origin',status==403)
        finally:srv.shutdown();thread.join()
    verify();passed=sum(c['pass'] for c in checks);report={'status':'PASS_PRIVATE_RUNTIME' if passed==len(checks) else 'FAIL_PRIVATE_RUNTIME','checks':checks,'passed':passed,'total':len(checks),'public_release':False,'platform':sys.platform,'python':sys.version.split()[0]}
    (BASE/'Runtime_Verification.json').write_text(json.dumps(report,indent=2)+'\n');print(report['status'],passed,'/',len(checks),flush=True);need(passed==len(checks),'Runtime verification failed')
if __name__=='__main__':main()
'''
def need(v,m):
    if not v:raise RuntimeError(m)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def check(p,h):need(p.is_file() and not p.is_symlink() and sha(p)==h,'Missing or changed: '+str(p))
def dump(p,obj):p.write_text(json.dumps(obj,indent=2,ensure_ascii=False)+'\n',encoding='utf-8')
def main():
    a=argparse.ArgumentParser();a.add_argument('--project-root',type=Path,default=Path.home()/'Desktop/科研/HbA1c_Information_Algorithm_Study');a.add_argument('--out',type=Path,default=Path.home()/'Downloads/Stage42_Work');a.add_argument('--build-only',action='store_true');args=a.parse_args()
    root=args.project_root.resolve();out=args.out.resolve();repo=(Path.home()/'Research/HbA1c-GitHub').resolve();need(root.is_dir() and not out.is_relative_to(root) and not out.is_relative_to(repo),'Output must be outside source/repo');need(sys.version_info[:2]==(3,12),'Use frozen Python 3.12')
    print('Stage42B3.3 - private independent deployment candidate',flush=True)
    check(root/FREEZE_PATH,FREEZE_SHA);fm=read(root/FREEZE_PATH);need(all(fm['files_sha256'].get(p)==h for p,h in MODEL_PINS.items()),'Model pins differ from source freeze');need(len(MODEL_PINS)==42,'Expected 42 retained files')
    check(root/ARC/'Stage41H_Manifest.json',ARCHIVE_SHA);arc=read(root/ARC/'Stage41H_Manifest.json');need(arc['public_release'] is False,'Historical release scope changed')
    accept=read(root/FIG/'Final_Web_Acceptance.json');need(accept['served_final_html_sha256']==HTML_SHA and accept['new_checks_passed']==409,'Acceptance differs')
    assets={}
    for n in ('serve_visual.py','paper.css','visual.css','english_presentation.js','visual.js'):
        rel=SUP/'Final_Web_Application'/n;h=SOURCE_PINS[rel.as_posix()];check(root/rel,h);need(accept['package_sha256'][n]==h,'Acceptance code mismatch '+n);assets['code/'+n]=(root/rel,h)
    for n in ('kr_engine.py','kr_web.py'):
        rel=SUP/'Korean_Integration'/n;assets['code/'+n]=(root/rel,SOURCE_PINS[rel.as_posix()])
    rel=PIPE/'stages/Stage 12_Korea_Foldwise_Preprocessing_and_30_Algorithm_Registry.py';assets['code/stage12.py']=(root/rel,SOURCE_PINS[rel.as_posix()])
    for n,h in WEB_PINS.items():
        need(arc['approved_web_sha256'][n]==h,'Archive web pin mismatch '+n);assets['web/'+('original.html' if n=='index.html' else n)]=(root/ARC/'Approved_Web'/n,h)
    assets['evidence/Synthetic_Model_Comparison.json']=(root/ARC/'Reviewer_Supplement/Evidence/Synthetic_Model_Comparison.json',KR_SHA)
    base=Path(FREEZE_PATH).parent
    for n,h in MODEL_PINS.items():assets[Path(n).relative_to(base).as_posix()]=(root/n,h)
    for p,h in assets.values():check(p,h)
    print('PASS_SOURCE_PINS',len(assets),'files; 42 model assets',flush=True)
    import importlib.metadata as md
    pins=dict(CORE)
    for mid in ('S5_KR','S7_KR','S10_KR'):
        fit=read(root/base/'Models'/mid/'Fit_Complete.json')
        for k,v in fit['backend_versions'].items():need(k not in pins or pins[k]==v,'Conflicting pin '+k);pins[k]=v
    for k,v in pins.items():need(md.version(k)==v,'Frozen local version mismatch '+k)
    out.mkdir(parents=True,exist_ok=True);dest=out/('Stage42_Private_Deployment_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'));dest.mkdir(mode=0o700)
    for n,(p,h) in assets.items():
        d=dest/n;d.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(p,d);check(d,h)
    # Compose exact Stage41 HTML using only independently copied assets.
    import importlib.util
    spec=importlib.util.spec_from_file_location('stage42_visual',dest/'code/serve_visual.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    page=mod.compose((dest/'web/original.html').read_bytes());need(hashlib.sha256(page).hexdigest()==HTML_SHA,'Final composed HTML differs');(dest/'web/index.html').write_bytes(page)
    (dest/'run_private.py').write_text(RUNTIME,encoding='utf-8');compile(RUNTIME,'run_private.py','exec')
    (dest/'requirements-core.txt').write_text(''.join(f'{k}=={v}\n' for k,v in sorted(pins.items())),encoding='utf-8')
    # Evidence only; not a cross-platform lockfile.
    freeze=subprocess.check_output([sys.executable,'-m','pip','freeze','--all'],text=True);(dest/'Local_Environment_Snapshot_PRIVATE.txt').write_text(freeze,encoding='utf-8')
    files={p.relative_to(dest).as_posix():sha(p) for p in sorted(dest.rglob('*')) if p.is_file()};dump(dest/'Manifest.json',{'status':'PRIVATE_DEPLOYMENT_CANDIDATE','public_release':False,'final_html_sha256':HTML_SHA,'source_freeze_sha256':FREEZE_SHA,'runtime_pins':pins,'files_sha256':files,'model_count':42,'excluded_known_cache_count':28,'note':'No raw participant files copied. Serialized estimators can retain training information. Do not upload. Not a Linux lock or public release.'})
    print('PASS_PRIVATE_PACKAGE_BUILT',dest,flush=True);print('MODEL_MiB',round(sum((dest/n).stat().st_size for n in files if n.startswith('Models/'))/1024**2,2),flush=True)
    if not args.build_only:
        rc=subprocess.run([sys.executable,str(dest/'run_private.py'),'--verify'],cwd=dest,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'}).returncode
        print('RUNTIME_EXIT',rc,flush=True);need(rc==0,'Private runtime not verified; preserve candidate and logs')
    print('PRIVATE_PATH:',dest,flush=True);print('No original files modified, no packages installed, no uploads, no money spent.',flush=True)
    print('NEXT: Linux dependency resolution and runtime replay; browser regression; separate authorized public adapter.',flush=True)
if __name__=='__main__':main()
