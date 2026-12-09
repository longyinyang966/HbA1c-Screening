#!/usr/bin/env python3
"""Stage 41G: approved F4 archive and presentation-only candidate. No fitting or analysis."""
import argparse,hashlib,importlib.util,json,os,subprocess,sys,traceback,zipfile
from pathlib import Path
from datetime import datetime,timezone
PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution');STAGE=PIPE/'stage_support/Stage41';G=STAGE/'Research_Presentation';F4=STAGE/'Recalibration_Integration';SUP=STAGE/'Korean_Integration';REC=SUP/'Reset_Manifest_Recovery';QC=Path('14_Quality_Control_and_Audit/Stage41');SOURCE=STAGE/'HbA1c_Web_Research_Results';WEB=STAGE/'HbA1c_Web_Presentation'
ENV={'OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1','VECLIB_MAXIMUM_THREADS':'1','NUMEXPR_NUM_THREADS':'1','TOKENIZERS_PARALLELISM':'false','PYTHONDONTWRITEBYTECODE':'1'}
def need(ok,msg):
 if not ok:raise RuntimeError(msg)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def stamp():return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def tree(p):return {f.relative_to(p).as_posix():sha(f) for f in sorted(p.rglob('*')) if f.is_file()}
def verify(root,paths):
 for n,h in paths.items():
  p=root/n;need(p.resolve().is_relative_to(root.resolve()) and p.is_file() and not p.is_symlink() and sha(p)==h,'Missing/changed signed source: '+str(p))
def exact(root,paths):
 verify(root,paths);need(tree(root)==paths,'Inventory changed: '+str(root))
def write(p,b):
 p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():need(p.is_file() and not p.is_symlink() and p.read_bytes()==b,'No overwrite: '+str(p));return
 with p.open('xb') as f:f.write(b)
def dump(p,x):write(p,(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode())
def archive(d,out):
 out.parent.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED) as z:
  for n in tree(d):z.write(d/n,n)
 with zipfile.ZipFile(out) as z:need(z.testzip() is None,'ZIP integrity failed')
 return out
def approve(root,prev,m,authorized):
 d=root/QC/'Approvals'/prev.name;ap=d/'Stage41F4_Human_Approval.json';sourcehash=sha(prev/'Stage41F4_Manifest.json')
 if ap.exists():
  a=read(ap);need(a['status']=='APPROVED_RESEARCH_INTEGRATION_ONLY' and a['source_manifest_sha256']==sourcehash and a['source_run']==prev.name and a['source_web_sha256']==m['web_files_sha256'],'Existing approval differs');exact(d,{**read(d/'Approval_File_Hashes.json'),'Approval_File_Hashes.json':sha(d/'Approval_File_Hashes.json')});print('Stage41F-4: existing approval verified',flush=True);return d
 need(authorized,'Explicit --approve-f4 required');need(not d.exists(),'Incomplete approval directory exists; no overwrite')
 for n in tree(prev):write(d/'Source'/n,(prev/n).read_bytes())
 dump(ap,{'status':'APPROVED_RESEARCH_INTEGRATION_ONLY','created_utc':stamp(),'source_run':prev.name,'source_manifest_sha256':sourcehash,'source_web_sha256':m['web_files_sha256'],'human_authorization':'Researcher approved Stage 41F-4 and invoked --approve-f4','scope':'Frozen research integration; 348 software checks; local research demo only','software_checks':348,'no_training':True,'no_new_statistical_inference':True,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
 dump(d/'Approval_File_Hashes.json',tree(d));out=archive(d,Path.home()/'Downloads'/('Stage41F4_Approval_Evidence_'+stamp()+'.zip'));print('Stage41F-4: APPROVED_RESEARCH_INTEGRATION_ONLY\nApproval evidence:',out,flush=True);return d
def load_f4(root,pins):
 path=root/PIPE/'stages/Stage 41F_Recalibration_and_Research_Integration.py';need(sha(path)==pins['f4_entry_sha256'],'F4 entry changed');spec=importlib.util.spec_from_file_location('stage41f4_signed',path);f4=importlib.util.module_from_spec(spec);spec.loader.exec_module(f4);return f4
def validate_previous(root,pins,f4):
 prev=root/QC/'Independent_Audits'/pins['f4_run'];mp=prev/'Stage41F4_Manifest.json';need(sha(mp)==pins['f4_manifest_sha256'],'F4 manifest differs');m=read(mp)
 need(m['status']=='PASS_PENDING_REVIEW' and m['run_id']==prev.name and m['error'] is None and m['no_training'] and m['no_new_statistical_inference'] and not m['clinical_validation'] and not m['public_release'] and not m['stage41_freeze'],'F4 not eligible')
 exact(prev,{**m['outputs_sha256'],'Stage41F4_Manifest.json':pins['f4_manifest_sha256']});exact(root/SOURCE,m['web_files_sha256']);verify(root,m['sources_sha256']);verify(root,read(root/F4/'Installation_Hashes.json')['files_sha256'])
 for n,h in m['outputs_sha256'].items():
  if n.startswith('Code/'):
   name=Path(n).name;p=root/PIPE/'stages'/name if name.startswith('Stage 41F_') else root/F4/name;need(sha(p)==h,'F4 executed code differs: '+name)
 f4.check_us(read(prev/'US_Regression.json'))
 for name,n in [('Korean_Browser_Regression.json',77),('Research_Offline_Regression.json',166),('Research_Live_Regression.json',13)]:f4.check_browser(read(prev/name),n)
 f4pins=read(root/F4/'Reviewed_Pins.json');old,m3,origpins,assets=f4.previous(root,f4pins);app=f4.approve(root,old,m3,False);need(sha(app/'Stage41F3_Human_Approval.json')==m['stage41f3_approval_sha256'],'F3 approval differs');need(sha(old/'Synthetic_Model_Comparison.json')==sha(prev/'Source'/'Synthetic_Model_Comparison.json'),'Signed cases differ')
 return prev,m,old,origpins,assets
def build(root,approval):
 from design_web import build as render
 files=render(root/SOURCE,sha(approval/'Stage41F4_Human_Approval.json'));web=root/WEB
 expected={n:digest(b) for n,b in files.items()}
 if web.exists():exact(web,expected)
 else:
  for n,b in files.items():write(web/n,b)
 exact(web,expected);verify(web,read(web/'Web_Build_Manifest.json')['files_sha256']);return web

def main():
 p=argparse.ArgumentParser();p.add_argument('--project-root',type=Path,required=True);p.add_argument('--approve-f4',action='store_true');p.add_argument('--browser-python');p.add_argument('--browser-executable');p.add_argument('--serve',action='store_true');p.add_argument('--verified-run');p.add_argument('--port',type=int,default=8765);a=p.parse_args();root=a.project_root.resolve();sys.dont_write_bytecode=True
 if any(os.environ.get(k)!=v for k,v in ENV.items()) or 'KMP_DUPLICATE_LIB_OK' in os.environ:
  env={**os.environ,**ENV};env.pop('KMP_DUPLICATE_LIB_OK',None);return subprocess.call([sys.executable,str(Path(__file__).resolve()),*sys.argv[1:]],env=env)
 sys.path[:0]=[str(root/G),str(root/F4),str(root/REC),str(root/SUP)]
 pins=read(root/G/'Reviewed_Pins.json');verify(root,read(root/G/'Installation_Hashes.json')['files_sha256']);f4=load_f4(root,pins);prev,m,old,origpins,assets=validate_previous(root,pins,f4);approval=approve(root,prev,m,a.approve_f4);appsha=sha(approval/'Stage41F4_Human_Approval.json');web=build(root,approval);lock=read(web/'Approved_Reference_Thresholds.json')
 from kr_engine import Engine
 from recover import with_server
 if a.serve:
  need(a.verified_run and Path(a.verified_run).name==a.verified_run and a.verified_run.startswith('Stage41G_Research_Presentation_'),'Specify successful Stage41G run ID');r=root/QC/'Independent_Audits'/a.verified_run;rr=read(r/'Stage41G_Manifest.json');need(rr['status']=='PASS_PENDING_REVIEW' and rr['stage41f4_approval_sha256']==appsha and rr['web_files_sha256']==tree(web),'G run not verified');verify(r,rr['outputs_sha256']);eng=Engine(root,origpins)
  try:with_server(eng,web,lock,a.port,None,None)
  finally:eng.close();verify(root,assets['files_sha256'])
  return 0
 run=root/QC/'Independent_Audits'/('Stage41G_Research_Presentation_'+stamp());run.mkdir(parents=True,exist_ok=False);status='FAIL_OR_BLOCKED';error=None;eng=None;us={};kr={};off={};live={};visual={}
 try:
  need(a.browser_python and Path(a.browser_python).is_file() and a.browser_executable and Path(a.browser_executable).is_file(),'Missing browser runtime')
  oldreg=root/origpins['web_regression_dir']/'regression.py';ret=subprocess.run([a.browser_python,str(oldreg),'--web',str(web),'--lock',str(web/'Approved_Reference_Thresholds.json'),'--browser-executable',a.browser_executable,'--report',str(run/'US_Regression.json')]);us=read(run/'US_Regression.json');need(ret.returncode==0,'US regression exit');f4.check_us(us)
  base=[a.browser_python,str(root/F4/'browser_test.py'),'--web',str(web),'--browser-executable',a.browser_executable];ret=subprocess.run(base+['--report',str(run/'Research_Offline_Regression.json')]);off=read(run/'Research_Offline_Regression.json');need(ret.returncode==0,'Research offline regression exit');f4.check_browser(off,166)
  ret=subprocess.run([a.browser_python,str(root/G/'visual_test.py'),'--web',str(web),'--out',str(run/'Visual'),'--browser-executable',a.browser_executable]);visual=read(run/'Visual'/'Visual_Regression.json');need(ret.returncode==0,'Visual regression exit');f4.check_browser(visual,26)
  subprocess.run([sys.executable,str(root/G/'figure7.py'),'--captures',str(run/'Visual'),'--out',str(run/'Figure')],check=True)
  need(all((run/'Figure'/('Figure_7.'+e)).stat().st_size>10000 for e in ['pdf','png','svg']),'Missing figure output')
  eng=Engine(root,origpins);need(eng.signed==assets['files_sha256'],'Frozen Korean asset set changed');exp=old/'Synthetic_Model_Comparison.json';cmd=[a.browser_python,str(root/REC/'kr_browser_recovery_test.py'),'--expected',str(exp),'--report',str(run/'Korean_Browser_Regression.json'),'--browser-executable',a.browser_executable];ret=with_server(eng,web,lock,0,cmd,run);kr=read(run/'Korean_Browser_Regression.json');need(ret==0,'Korean regression exit');f4.check_browser(kr,77)
  (run/'Live').mkdir();ret=with_server(eng,web,lock,0,base+['--report',str(run/'Research_Live_Regression.json'),'--expected',str(exp)],run/'Live');live=read(run/'Research_Live_Regression.json');need(ret==0,'Research live regression exit');f4.check_browser(live,13)
  verify(root,assets['files_sha256']);verify(root,m['sources_sha256']);exact(root/SOURCE,m['web_files_sha256']);verify(prev,m['outputs_sha256']);need(build(root,approval)==web,'Candidate drift');status='PASS_PENDING_REVIEW'
 except Exception as e:
  error=type(e).__name__+': '+str(e);print('STOP:',error,flush=True);write(run/'Failure_Trace.txt',traceback.format_exc().encode())
 finally:
  if eng:eng.close()
 for n in tree(root/G):write(run/'Code'/n,(root/G/n).read_bytes())
 write(run/'Code'/Path(__file__).name,Path(__file__).read_bytes());write(run/'Source'/'Stage41F4_Human_Approval.json',(approval/'Stage41F4_Human_Approval.json').read_bytes());write(run/'Source'/'Stage41F4_Manifest.json',(prev/'Stage41F4_Manifest.json').read_bytes())
 for n in tree(web):write(run/'Web'/n,(web/n).read_bytes())
 dump(run/'Stage41G_Manifest.json',{'status':status,'run_id':run.name,'stage41f4_approval_sha256':appsha,'prior_manifest_sha256':pins['f4_manifest_sha256'],'web_files_sha256':tree(web),'us_browser_checks':sum(len(x) for x in us.get('groups',{}).values()),'korean_browser_checks':len(kr.get('checks',[])),'research_offline_checks':len(off.get('checks',[])),'research_live_checks':len(live.get('checks',[])),'visual_checks':len(visual.get('checks',[])),'outputs_sha256':tree(run),'error':error,'no_training':True,'no_new_statistical_inference':True,'individual_records_exported':False,'clinical_validation':False,'public_release':False,'stage41_freeze':False})
 out=archive(run,Path.home()/'Downloads'/(run.name+'_Evidence.zip'));print('Stage41G:',status,'\nEvidence:',out,'\nRun ID:',run.name,flush=True);return 0 if status=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
