#!/usr/bin/env python3
"""Final private wording and regression gate; no public release or original edits."""
import datetime as dt
import hashlib, json, os, re, runpy, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

HOME = Path.home()
WORK = HOME / 'Downloads/Stage42_Work'
PREP = WORK / 'Stage42B3_5_Public_Candidate_20261212T183335_084912Z'
SCRIPT = HOME / 'Downloads/Stage42B3_5_Public_Candidate_Preparation.py'
BROWSER_SCRIPT = HOME / 'Downloads/Stage42B3_5_Private_Browser_Regression.py'
SCRIPT_SHA = 'df9d04445c2ed98e89cbcd82cacd86a13e544cd14ec8d5257b90a68a829d500d'
BROWSER_SHA = '20a847d060670b7c944e1801f300a2b52fbdaca6f64c3bc066a582b3ea6ce269'
ADAPTER_SHA = '9627186461cd8e39be9c9558b71cb8d840b3f6b3195b8059705b4ab3c1aeac9c'


def need(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def sha(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))


def dump(p, obj):
    p.write_text(json.dumps(obj, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')


def main():
    need(sys.platform == 'darwin' and sys.version_info[:2] == (3,12), 'Use original Mac model Python 3.12')
    sys.dont_write_bytecode = True
    need(sha(SCRIPT)==SCRIPT_SHA and sha(BROWSER_SCRIPT)==BROWSER_SHA, 'Previous launcher hashes mismatch; do not proceed')
    pp=runpy.run_path(str(SCRIPT)); bb=runpy.run_path(str(BROWSER_SCRIPT))
    m=pp['integrity'](); c=pp['C']; bb['verify'](c)
    bmanifest=sha(c/'Manifest.json'); runtime_sha=sha(c/'Runtime_Verification.json')
    prev=read(PREP/'Preparation_Summary.json'); ip=PREP/'Interface'; pr=PREP/'Reports/Interface_Replay.json'; pm=read(ip/'Preparation_Manifest.json'); wording=read(PREP/'Reports/Deployment_Wording_Review.json')
    rr=read(pr)
    need(prev['status']=='PASS_STAGE42B3_5_INTERFACE_PREPARATION' and prev['public_release'] is False and prev['candidate_manifest_sha256']==bmanifest and prev['interface_replay_sha256']==sha(pr) and prev['candidate_html_sha256']==sha(ip/'index.html')==pm['candidate_html_sha256'] and pm['public_release'] is False, 'Previous public-interface candidate chain mismatch')
    need(rr['passed']==rr['total']==len(rr['checks'])==35 and all(x['pass'] for x in rr['checks']) and rr['actual_https_tested'] is False, 'Previous interface replay invalid')
    need(len(wording['residual_matches'])==prev['residual_wording_matches']==3,'Unexpected wording review')
    need(sha(ip/'public_interface_preview.py')==pm['adapter_sha256']==ADAPTER_SHA, 'Unexpected adapter')
    old=(c/'web/index.html').read_text(encoding='utf-8')
    for a,b in pp['PATCHES']: old=old.replace(a,b)
    need(old.encode()==(ip/'index.html').read_bytes(),'Previous HTML is not the expected transport and prose patch')
    print('PASS_PREVIOUS_EVIDENCE_CHAIN',flush=True)
    # Three reviewed prose locations only. Retain historical and current approval status.
    patches=[(r'Korean inference and public release not approved\.', 'At that historical audit, Korean inference and public release were not approved.'),
             (r'The local\s*Python verification script', 'The offline Python verification script'),
             (r'Not approved for clinical use or public release\.', 'Not approved for clinical use; private research preview pending public release authorization.')]
    page=old; changes=[]
    for pattern,new in patches:
        matches=re.findall(pattern,page); need(len(matches)==1,'Expected exactly one match for '+pattern)
        page,n=re.subn(pattern,lambda _:new,page);changes.append({'old':matches[0],'new':new,'count':n})
    need(page!=old and all(x['count']==1 for x in changes),'Prose changes incomplete')
    # Verify image ID against the accepted evidence, not just mutable tag.
    image=pp['IMAGE']; d=[shutil.which('docker') or '/usr/local/bin/docker','--context','desktop-linux']
    im=json.loads(subprocess.check_output(d+['image','inspect',image]))[0]
    need(im['Id']==prev['image_id']==read(pp['L']/'Linux_Verification_Summary.json')['image_id'] and im['Os']=='linux' and im['Architecture']=='arm64','Accepted Linux image changed')
    out=WORK/('Stage42B3_5_Final_Private_Release_Gate_'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ'));out.mkdir(mode=0o700)
    iface=out/'Interface';iface.mkdir(); reports=out/'Reports';reports.mkdir(); tests=out/'Test_Code';tests.mkdir(); web=out/'Browser_Web';web.mkdir()
    summary={'status':'FAIL_OR_BLOCKED','scope':'Private release candidate only; Linux simulated HTTPS interface replay and Mac loopback browser replay','public_release':False,'clinical_validation':False,'model_distribution_authorization':'PENDING','actual_https_tested':False,'production_concurrency_tested':False,'source_candidate_manifest_sha256':bmanifest,'source_preparation_summary_sha256':sha(PREP/'Preparation_Summary.json'),'image_id':im['Id'],'image_tag':image,'image_bytes':im['Size'],'suites':[],'wording_changes':changes}
    child=None
    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','NO_PROXY':'127.0.0.1,localhost','no_proxy':'127.0.0.1,localhost'}
    def run(cmd, logfile):
        with logfile.open('w',encoding='utf-8') as log:
            proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors='replace',env=env,cwd=out)
            try:
                for line in proc.stdout:
                    print(line,end='',flush=True);log.write(line);log.flush()
                return proc.wait()
            finally:
                if proc.poll() is None:
                    proc.terminate();proc.wait()
    try:
        (iface/'index.html').write_bytes(page.encode());shutil.copyfile(ip/'public_interface_preview.py',iface/'public_interface_preview.py')
        newsha=sha(iface/'index.html');dump(iface/'Preparation_Manifest.json',{'public_release':False,'candidate_html_sha256':newsha,'original_html_sha256':pp['HTML'],'adapter_sha256':ADAPTER_SHA,'previous_candidate_html_sha256':pm['candidate_html_sha256']})
        dump(reports/'Wording_Review.json',{'changes':changes,'scope':'Three prose locations only. Historical and current release restrictions intentionally retained.'})
        summary['candidate_html_sha256']=newsha;print('PASS_REVIEWED_WORDING_PATCH 3 / 3',flush=True)
        # Model directory mounted read-only; work copy exists only inside container; no networking.
        cmd=d+['run','--rm','--platform','linux/arm64','--network','none','--mount',f'type=bind,source={c},target=/candidate,readonly','--mount',f'type=bind,source={iface},target=/interface,readonly','--mount',f'type=bind,source={reports},target=/reports',image,'sh','-c','set -eu; mkdir /work; cp -a /candidate/. /work/; python -B /interface/public_interface_preview.py --candidate /work --report /reports/Interface_Replay.json']
        need(run(cmd,out/'Linux_Interface_Replay.log')==0,'Linux interface replay failed')
        r=read(reports/'Interface_Replay.json');need(r['status']=='PASS_PRIVATE_PUBLIC_INTERFACE_REPLAY' and r['passed']==r['total']==len(r['checks'])==35 and all(x['pass'] for x in r['checks']),'Linux replay incomplete')
        summary['linux_interface_report_sha256']=sha(reports/'Interface_Replay.json');summary['linux_interface_passed']=35
        for n,h in bb['PINS'].items():
            src=bb['ROOT']/bb['TESTS']/n;need(sha(src)==h,'Historical test changed: '+n);shutil.copyfile(src,tests/n)
        shutil.copyfile(iface/'index.html',web/'index.html')
        for n in ('Research_Data.json','synthetic_fixtures.json','Approved_Reference_Thresholds.json'):
            shutil.copyfile(c/'web'/n,web/n)
        bpy=Path(os.environ.get('BROWSER_PY',str(HOME/'.venvs/HbA1c_Figure7_Browser/bin/python')))
        need(bpy.is_file(),'Existing browser Python missing')
        raw=subprocess.check_output([str(bpy),'-B','-c','from playwright.sync_api import sync_playwright\nimport importlib.metadata as m\nwith sync_playwright() as p: print(m.version("playwright")); print(p.chromium.executable_path)'],env=env,text=True).splitlines();need(len(raw)==2,'Browser environment query failed')
        exe=next((p for p in (Path(raw[1]),Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),Path('/Applications/Chromium.app/Contents/MacOS/Chromium')) if p.is_file()),None);need(exe is not None,'Existing Chromium missing')
        summary['playwright_version']=raw[0];summary['browser_executable']=str(exe)
        def suite(label,n,args,report,count):
            print('RUN',label,flush=True)
            rc=run([str(bpy),'-B',str(tests/n),*map(str,args),'--browser-executable',str(exe)],out/(label+'.log'))
            z=read(report) if report.is_file() else {}; checks=z.get('checks') or [x for g in z.get('groups',{}).values() for x in g];passed=sum(x.get('pass') is True for x in checks)
            ok=rc==0 and z.get('status')=='PASS_PENDING_REVIEW' and len(checks)==passed==count
            summary['suites'].append({'name':label,'status':'PASS' if ok else 'FAIL','passed':passed,'total':len(checks),'expected':count,'report':str(report.relative_to(out)),'sha256':sha(report) if report.is_file() else None});dump(out/'Final_Private_Gate_Summary.json',summary)
            need(ok,'Browser suite failed: '+label);print('PASS_SUITE',label,passed,'/',count,flush=True)
        suite('US_Regression','us_regression.py',['--web',web,'--lock',web/'Approved_Reference_Thresholds.json','--report',reports/'US_Regression.json'],reports/'US_Regression.json',78)
        suite('Research_Offline_Regression','research_regression.py',['--web',web,'--report',reports/'Research_Offline_Regression.json'],reports/'Research_Offline_Regression.json',166)
        suite('Layout_Regression','layout_regression.py',['--web',web,'--out',reports/'Layout_Regression'],reports/'Layout_Regression/Visual_Regression.json',26)
        # The exact modified adapter is served on loopback only from a temporary copy.
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        url=f'http://127.0.0.1:{port}';expected=c/'evidence/Synthetic_Model_Comparison.json'
        with tempfile.TemporaryDirectory(prefix='stage42_private_browser_',dir=out) as tmp:
            copy=Path(tmp)/'candidate';shutil.copytree(c,copy)
            with (out/'Private_Preview.log').open('w',encoding='utf-8') as log:
                child=subprocess.Popen([sys.executable,'-B',str(iface/'public_interface_preview.py'),'--candidate',str(copy),'--preview','--port',str(port)],cwd=out,env=env,stdout=log,stderr=subprocess.STDOUT)
                try:
                    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+240
                    while True:
                        need(child.poll() is None,'Private preview exited; see Private_Preview.log')
                        try:
                            with opener.open(url+'/api/health',timeout=3) as f:health=json.load(f)
                            if health.get('status')=='ready' and set(health.get('models',[]))=={'S5_KR','S7_KR','S10_KR'}:break
                        except (OSError,ValueError):pass
                        need(time.monotonic()<deadline,'Preview readiness timeout');time.sleep(1)
                    with opener.open(url+'/',timeout=10) as f:need(hashlib.sha256(f.read()).hexdigest()==newsha,'Served candidate HTML differs')
                    suite('Korean_Browser_Regression','korean_regression.py',['--url',url,'--expected',expected,'--report',reports/'Korean_Browser_Regression.json'],reports/'Korean_Browser_Regression.json',77)
                    suite('Research_Live_Regression','research_regression.py',['--web',web,'--url',url,'--expected',expected,'--report',reports/'Research_Live_Regression.json'],reports/'Research_Live_Regression.json',13)
                finally:
                    if child.poll() is None:
                        child.terminate()
                        try:child.wait(timeout=15)
                        except subprocess.TimeoutExpired:child.kill();child.wait()
                    child=None
        pp['integrity']();bb['verify'](c);need(sha(c/'Manifest.json')==bmanifest and sha(c/'Runtime_Verification.json')==runtime_sha,'Original candidate evidence changed')
        need(sha(iface/'index.html')==newsha and sha(iface/'public_interface_preview.py')==ADAPTER_SHA and sha(ip/'index.html')==pm['candidate_html_sha256'],'Interface changed during replay')
        passed=sum(x['passed'] for x in summary['suites']);need(passed==360,'Browser total mismatch')
        summary.update(status='PASS_STAGE42B3_5_FINAL_PRIVATE_GATE',browser_passed=passed,browser_total=360,linux_interface_total=35,release_blockers=['Author/data-provider authorization for server-side hosting and public access','Production TLS and reverse proxy, request limits and privacy controls','Actual deployed HTTPS/browser and concurrent load verification'])
        print('PASS_STAGE42B3_5_FINAL_PRIVATE_GATE 395 / 395',flush=True)
    except Exception as e:summary['error']=str(e);raise
    finally:
        if child is not None and child.poll() is None:child.terminate();child.wait()
        dump(out/'Final_Private_Gate_Summary.json',summary);print('EVIDENCE_DIR:',out,flush=True);print('Private only. No installs, model uploads, public exposure, or Git changes.',flush=True)

if __name__=='__main__':
    try:main()
    except Exception as e:print('STAGE42B3_5_FINAL_GATE_BLOCKED:',e,file=sys.stderr);sys.exit(1)
