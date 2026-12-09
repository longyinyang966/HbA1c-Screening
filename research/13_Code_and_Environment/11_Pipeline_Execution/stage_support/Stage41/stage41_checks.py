"""Supplementary Stage41 code, written after original executions. Read-only checks.
No clinical validation, model training, public release or historical record changes.
"""
import argparse, csv, hashlib, json, math, os, re, shutil, subprocess, sys, tempfile, zipfile
from datetime import datetime, timezone
from pathlib import Path
from decimal import Decimal
import getpass

PIPE=Path('13_Code_and_Environment/11_Pipeline_Execution')
STAGES=PIPE/'stages'; SUPPORT=PIPE/'stage_support/Stage41'; WEB=SUPPORT/'HbA1c_Web'
STATS=Path('07_Statistical_Results/Stage41'); QC=Path('14_Quality_Control_and_Audit/Stage41')
REG=STATS/'Stage41_Registration.json'
REG_SHA='74c3e653133ee7a6e42b0145251b6b1b259b22e9e00616a858898dec52466228'
RUN='Stage41F_Aggregate_20261204T114808_461503Z'
AUDIT='Stage41F_Aggregate_Audit_20261204T115736_952614Z'
E_RUN='Stage41E_20261204T114059_003498Z'
ENTRY=STAGES/'Stage 41_Web_Screening_and_Implementation.py'
MIDS=('S5_US','S7_US','S10_US')
TOL=1e-12

def require(x,msg):
    if not x: raise RuntimeError(msg)
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''): h.update(chunk)
    return h.hexdigest()
def load(p): return json.loads(Path(p).read_text(encoding='utf-8'))
def safe(root,rel):
    p=root/rel
    require(p.resolve().is_relative_to(root) and not p.is_symlink(),f'Unsafe path: {rel}')
    return p
def verify(root,rel,expected):
    p=safe(root,rel);require(p.is_file(),f'Missing: {rel}');require(sha(p)==expected,f'SHA256 mismatch: {rel}');return p
def write(p,obj):
    with p.open('x',encoding='utf-8') as f: json.dump(obj,f,ensure_ascii=False,indent=2);f.write('\n')
def stamp(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S_%fZ')
def registration(root):
    p=verify(root,REG,REG_SHA); r=load(p); require(r['stage']=='41','Unexpected registration'); hashes=r['registered_files_sha256'];require(len(hashes)==9,'Unexpected registration size')
    for n,h in hashes.items(): verify(root,n,h)
    return hashes

def asset_check(root,info):
    base=Path('05_Modeling_and_Validation/02_US_Experiments/Stage24_20261118T121245_246704Z/Models')
    original=load(root/WEB/'Stage41A_Asset_Audit.json'); specs=load(root/WEB/'model_specs.json')
    require(original['source_run']==base.parent.name and set(specs)==set(MIDS),'Unexpected asset inventory')
    require(len(original['hash_checks'])==6,'Expected six asset checks')
    seen=set(); info['asset_checks']=[]
    for r in original['hash_checks']:
        mid,n=r['model_id'],r['file']; require(mid in MIDS and n in ('Estimator.joblib','Model_Spec.json') and (mid,n) not in seen,'Invalid asset key'); seen.add((mid,n))
        p=verify(root,base/mid/n,r['expected_sha256'])
        if n=='Model_Spec.json': require(load(p)==specs[mid],f'Web spec differs: {mid}')
        info['asset_checks'].append({'file':str(p.relative_to(root)),'sha256':sha(p)})
    require(len(seen)==6,'Incomplete assets');info['scope']='US Stage24 assets only; no new export or release-rights assessment'

def predict(s,x):
    require(s['classes']==[0,1] and s['method_id']=='M03','Unexpected model')
    cols={}
    for f in s['features']:
        v=x[f];par=s['stage19_preprocessor_parameters'][f];missing=v is None
        cols[f+'__missing']=int(missing)
        if missing:v=par['median'] if par['kind']=='continuous' else par['category_mode']
        require(type(v) in (int,float) and math.isfinite(v),'Invalid value')
        if par['kind']=='continuous':cols[f]=(v-par['mean'])/(par['sd'] if par['sd']>0 else 1)
        elif par['kind']=='education':
            require(v in (1,2,3),'Invalid education');cols.update({f+'__level_'+str(k):int(v==k) for k in (1,2,3)})
        elif par['kind']=='binary':require(v in (0,1),'Invalid binary');cols[f]=v
        else:raise RuntimeError('Unexpected transformation')
    require(list(cols)==s['feature_columns'],'Column order mismatch')
    require(len(s['coefficients'])==1 and len(s['coefficients'][0])==len(cols) and len(s['intercept'])==1,'Model dimensions')
    z=math.fsum([s['intercept'][0]]+[cols[k]*v for k,v in zip(s['feature_columns'],s['coefficients'][0])]);return 1/(1+math.exp(-z)) if z>=0 else math.exp(z)/(1+math.exp(z))

def replay_evidence(root):
    result={n:verify(root,QC/'Independent_Audits'/E_RUN/n,h) for n,h in E_HASHES.items()}
    r=load(result['Stage41E_Replay_Audit.json']);require(r['status']=='PASS' and r['return_code']==0 and r['registration_sha256']==REG_SHA,'Historical replay not passed')
    require(r['browser_report_sha256']==sha(result['Stage41_browser_report.json']) and r['replay_log_sha256']==sha(result['Replay.log']),'Replay evidence links mismatch')
    require('ORIGINAL ESTIMATOR REPLAY: 396/396 PASS' in result['Replay.log'].read_text(),'Replay log missing result')
    return result

def inference_check(root,info):
    specs=load(root/WEB/'model_specs.json'); fixtures=load(root/WEB/'synthetic_fixtures.json'); browser=load(replay_evidence(root)['Stage41_browser_report.json'])
    html=(root/WEB/'index.html').read_text();
    for symbol,obj in [('SPECS',specs),('FIXTURES',fixtures)]:
        m=re.search(r'\b'+symbol+r'\s*=\s*',html); require(m is not None,'Embedded object missing: '+symbol)
        actual,_=json.JSONDecoder().raw_decode(html[m.end():]); require(actual==obj,'Embedded data mismatch: '+symbol)
    require(set(specs)==set(fixtures)==set(browser['predictions'])==set(MIDS),'Model set mismatch')
    result={}; rows=[]
    for mid in MIDS:
        require(len(fixtures[mid])==len(browser['predictions'][mid])==132,'Fixture count mismatch')
        for i,(r,b) in enumerate(zip(fixtures[mid],browser['predictions'][mid])):
            p=predict(specs[mid],r['input']); require(0<=b<=1 and 0<=r['expected']<=1,'Invalid probability'); e1=abs(p-r['expected']);e2=abs(p-b)
            rows.append({'model':mid,'index':i,'python':p,'fixture':r['expected'],'browser':b,'fixture_error':e1,'browser_error':e2,'pass':max(e1,e2)<=TOL})
        rr=[r for r in rows if r['model']==mid];result[mid]={'count':len(rr),'max_abs_error':max(max(r['fixture_error'],r['browser_error']) for r in rr),'failed':sum(not r['pass'] for r in rr)}
    info['comparisons']=rows;info['models']=result;require(all(r['pass'] for r in rows),'Independent formula mismatch');info['scope']='Independent Python formula against historical browser and reference values; not original estimator replay'

# Browser tests use actual DOM + installed Chromium; no dependency installs, no external network calls in application.
class BrowserUnavailable(RuntimeError):pass

def chrome_path(explicit):
    if explicit:return str(Path(explicit).expanduser())
    for p in ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',str(Path.home()/'Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),'/Applications/Chromium.app/Contents/MacOS/Chromium','/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge']:
        if Path(p).is_file():return p
    for cmd in ('chromium','chromium-browser','google-chrome','msedge'):
        p=shutil.which(cmd)
        if p:return p
    raise BrowserUnavailable('Chrome/Chromium/Edge not found. Install separately or use --browser-executable; Safari is not supported by this runner.')

JS_COMMON=r'''
const checks=[]; const ck=(name,ok,detail='')=>checks.push({name,pass:Boolean(ok),detail:String(detail)});
const el=id=>document.getElementById(id);const txt=id=>el(id).textContent;
const input=(id,v)=>{el(id).value=v;el(id).dispatchEvent(new Event('input',{bubbles:true}));el(id).dispatchEvent(new Event('change',{bubbles:true}));};
const model=m=>input('model',m);const example=()=>el('example').click();const submit=()=>el('form').requestSubmit();const nav=t=>document.querySelector('nav button[data-tab="'+t+'"]').click();
'''
JS_C=r'''
ck('default S5',el('model').value==='S5_US'&&el('fields').querySelectorAll('input,select').length===5);
for(const [mid,n] of [['S5_US',5],['S7_US',7],['S10_US',10]]){model(mid);ck(mid+' fields',el('fields').querySelectorAll('input,select').length===n);example();submit();ck(mid+' example probability',txt('prob')===(FIXTURES[mid][0].expected*100).toFixed(2)+'%',txt('prob'));input('I5_age_years',44);ck(mid+' stale score cleared',txt('prob')==='—');example();el('eligible').checked=false;el('eligible').dispatchEvent(new Event('change'));submit();ck(mid+' eligibility gate',txt('prob')==='—');}
model('S5_US');example();input('I5_age_years','');submit();ck('missing field blocks scoring',txt('prob')==='—');
for(const t of ['capacity','workflow','evidence','individual']){nav(t);ck('navigation '+t,!el(t).classList.contains('hide')&&document.querySelectorAll('main section:not(.hide)').length===1);}
nav('capacity');for(const q of [10,20,30,40]){input('q',q);ck('capacity '+q,txt('slots')===Math.floor(120*q/100)+' / 120'&&el('dots').querySelectorAll('.on').length===Math.floor(120*q/100),txt('slots'));}
nav('evidence');el('selftest').click();const report=JSON.parse(txt('testresult'));ck('built-in 396 predictions',report.count===396&&report.passed===true&&report.invalid_rejected===4&&report.tie_pass===true&&report.max_abs_error<=1e-12);
'''
JS_D=r'''
model('S5_US');example();submit();ck('routine synthetic estimate visible',txt('prob')!=='—');ck('unmeasured BP not called safe',txt('safetyTitle').includes('BP not fully assessed'));
for(const [context,title] of [['urgent','Emergency assessment'],['symptoms','Prompt assessment'],['indicated','Indicated testing']]){example();submit();input('clinical',context);submit();ck(context+' overrides scoring',txt('prob')==='—'&&txt('actionTitle').includes(title),txt('actionTitle'));ck(context+' stale rank cleared',txt('relativeTitle').includes('Not assessed'));}
example();input('currentSBP',181);input('currentDBP',80);submit();ck('current SBP >180 bypass',txt('safetyTitle').includes('Severe BP alert')&&txt('prob')==='—');
example();input('currentSBP',140);input('currentDBP',121);submit();ck('current DBP >120 bypass',txt('safetyTitle').includes('Severe BP alert')&&txt('prob')==='—');input('clinical','urgent');submit();ck('urgent takes precedence over BP',txt('safetyTitle').includes('Emergency assessment')&&txt('prob')==='—');
example();input('I5_age_years',35);submit();ck('age 35 screening cue',txt('actionTitle').includes('Screening indicated by age'));example();input('I5_age_years',34);submit();ck('under 35 not ruled out',txt('actionText').includes('Do not infer'));example();input('clinical','unknown');submit();ck('unknown clinical context needs review',txt('actionTitle').includes('Clinical context needed'));
for(const [p,b] of [[1,'high'],[0,'low']]){const r=relativeRisk(p,'S5_US',20);ck('rank extreme '+p,r.band===b&&r.n===121&&r.k===24);}
const ref=FIXTURES.S5_US.slice(0,120).map(r=>predict('S5_US',r.input)).sort((a,b)=>b-a);const middle=relativeRisk((ref[32]+ref[33])/2,'S5_US',20);ck('middle relative band',middle.band==='mid');
for(const q of [10,20,30,40]){const p=(ref[20]+ref[21])/2,r=relativeRisk(p,'S5_US',q);ck('individual capacity '+q,r.k===Math.floor(121*q/100)&&r.slot===(r.last<=r.k?'yes':r.first>r.k?'no':'tie'));}
const tieP=ref[23],tieR=relativeRisk(tieP,'S5_US',20);ck('boundary tie not forced into slot',tieR.first<=24&&tieR.last>24&&tieR.slot==='tie');
example();submit();input('individualQ',20);ck('low slot not medical deferral',txt('individualSlot').includes('Defer this simulated slot only')&&txt('individualSlot').includes('不等于'),txt('individualSlot'));
model('S10_US');example();input('I10_sbp_mmHg',181);input('I10_dbp_mmHg',80);submit();ck('study BP distinguished from current BP',txt('safetyTitle').includes('Marked study BP')&&txt('prob')==='—');
'''

def browser_check(root,info,kind,args):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise BrowserUnavailable('Playwright is not installed in this interpreter. Use a separate browser-test environment; do not modify the frozen model environment.') from exc
    executable=chrome_path(args.browser_executable); info['browser_executable']=executable
    js=JS_COMMON+(JS_C if kind=='C' else JS_D)
    errors=[]; remote=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=executable,headless=True,timeout=20000,args=['--disable-background-networking','--disable-component-update']+(['--no-sandbox'] if args.container_no_sandbox else []))
        try:
            ctx=browser.new_context(offline=True,service_workers='block',accept_downloads=True);page=ctx.new_page();page.set_default_timeout(10000)
            page.on('pageerror',lambda err:errors.append(str(err)))
            page.on('request',lambda req:remote.append(req.url) if req.url.startswith(('http://','https://')) else None)
            page.set_content((root/WEB/'index.html').read_text(encoding='utf-8'),wait_until='load',timeout=20000)
            result=page.evaluate('()=>{'+js+';return checks;}')
            if kind=='C':
                page.locator('nav button[data-tab="evidence"]').click()
                with page.expect_download(timeout=10000) as event: page.locator('#export').click()
                report=load(event.value.path());fixtures=load(root/WEB/'synthetic_fixtures.json')
                ok=report.get('passed') is True and report.get('count')==396 and set(report.get('predictions',{}))==set(MIDS) and event.value.suggested_filename=='Stage41_browser_report.json'
                for mid in MIDS:
                    values=report.get('predictions',{}).get(mid,[]);ok=ok and len(values)==len(fixtures[mid]) and all(type(v) in (int,float) and math.isfinite(v) and abs(v-r['expected'])<=TOL for v,r in zip(values,fixtures[mid]))
                result.append({'name':'actual exported report and 396 probabilities','pass':bool(ok),'detail':'Synthetic report checked in browser download'})
            info['browser_version']=browser.version
        finally:browser.close()
    info.update(checks=result,errors=errors,remote_requests=remote)
    require(len(result)>0 and not errors and not remote and all(r['pass'] for r in result),'Browser scenario failure')
    info['scope']='Software behavior with synthetic profiles only; no clinical accuracy or guideline completeness assessment'

def e_check(root,info,args):
    result=replay_evidence(root); info['historical_evidence_sha256']={str(p.relative_to(root)):sha(p) for p in result.values()}
    if not args.replay:
        info['scope']='Historical replay evidence integrity only; use --replay for a new original estimator run';return
    proc=subprocess.run([sys.executable,str(root/ENTRY),'--project-root',str(root),'--browser-report',str(result['Stage41_browser_report.json'])],cwd=root,capture_output=True,text=True);info['replay_stdout']=proc.stdout;info['replay_stderr']=proc.stderr;info['return_code']=proc.returncode;require(proc.returncode==0 and 'ORIGINAL ESTIMATOR REPLAY: 396/396 PASS' in proc.stdout,'Original estimator replay failed');info['scope']='New synthetic original estimator replay through existing registered entry';print(proc.stdout)

def stage_main(kind,entry):
    p=argparse.ArgumentParser();p.add_argument('--project-root',required=True,type=Path);p.add_argument('--browser-executable');p.add_argument('--replay',action='store_true');p.add_argument('--export-dir',type=Path,default=Path.home()/'Downloads');p.add_argument('--container-no-sandbox',action='store_true',help=argparse.SUPPRESS);a=p.parse_args();root=a.project_root.resolve();t=stamp();out=safe(root,QC/'Independent_Audits'/('Stage41'+kind+'_Supplemental_'+t));out.mkdir(parents=True,exist_ok=False)
    info={'stage':'41'+kind,'created_utc':t,'provenance':'POST_HOC_SUPPLEMENTAL_CODE_NOT_HISTORICAL_EXECUTION','status':'FAIL','clinical_validation_completed':False,'public_release_approved':False,'scientific_freeze_approved':False,'entry_sha256':sha(entry),'support_code_sha256':sha(Path(__file__))}
    try:
        info['registered_files_verified']=len(registration(root))
        if kind=='A':asset_check(root,info)
        elif kind=='B':inference_check(root,info)
        elif kind in ('C','D'):browser_check(root,info,kind,a)
        elif kind=='E':e_check(root,info,a)
        info['status']='PASS_PENDING_REVIEW'
    except BrowserUnavailable as exc:info['status']='BLOCKED_BROWSER_UNAVAILABLE';info['error']=str(exc)
    except Exception as exc:info['error']=f'{type(exc).__name__}: {exc}'
    shutil.copyfile(entry,out/Path(entry).name);shutil.copyfile(Path(__file__),out/'stage41_checks.py');info['archived_code_sha256']={p.name:sha(p) for p in out.iterdir()};write(out/'Supplemental_Check.json',info)
    a.export_dir.mkdir(parents=True,exist_ok=True);archive=a.export_dir/(out.name+'_Evidence.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for f in sorted(out.iterdir()):z.write(f,f.name)
    print('Stage41'+kind,info['status']);print('Evidence:',archive)
    if 'error' in info:print(info['error'])
    if 'checks' in info:print('Scenarios:',len(info['checks']),'failed:',[r['name'] for r in info['checks'] if not r['pass']])
    if 'models' in info:print(info['models'])
    return 0 if info['status']=='PASS_PENDING_REVIEW' else 1

F_HASHES={'Capacity_Identity_Check.csv': '0122d6ff460de79397d1e30ab6873e3a3e7e794f9af069770877a99c994137c9', 'Capacity_S5_Local.csv': 'c380c8895b28214fcfdc07f29ddd8c982bd5c3c4a1a9cb5c04924b7fb1ea938a', 'Risk_Bands_S5_Local.csv': '0a60a5455f9c1743a1223c60e459a25fb84b0eee23c8538c869edc410db9a05e', 'Stage41F_Aggregate_Manifest.json': 'fbbd45c7f52b79776882b8a590c3b54851f23edea25ec57a0be581a67ecdfd85', 'Stage41F_Aggregate_Recheck.py': 'dce4bcaea1d1b5daba921ab0211d4f9615c52fdbf3e678746357d0de66e80036'}
AUDIT_HASHES={'Independent_Numerical_Checks.csv': '82d438722bd6ac2109ad9a3e0126c56909b64d60663e421d18f59acd83e2380f', 'Stage41F_Aggregate_Independent_Audit.py': '08c3cd7e48ce00705e42b2fc79ab6c716e542a0287b333b6ddf644a2282541bb', 'Stage41F_Aggregate_Independent_Review.json': '9fef2bbc99589aaeb86d2b11e9a43f8b429c75f2eb40c485c6201839a4701a96'}
E_HASHES={'Replay.log': 'feb94ea61062f173a884823d2738aa44a869478724e622d326fbf4a1abd6ff41', 'Stage41E_Replay_Audit.json': 'cbd5619065bf07b4f332fb89f16def37154c5ea5ad655cc4d7e57a6b6b55aa6d', 'Stage41_browser_report.json': '91cf52eaeef433193fc8eef12126c8a8a1e1e9d63d0604ee15f008d66ea17208'}

def check_approval_inputs(root):
    registration(root)
    run=STATS/RUN; aud=QC/'Independent_Audits'/AUDIT
    bound={str(REG):REG_SHA}
    for base,hashes in [(run,F_HASHES),(aud,AUDIT_HASHES)]:
        for n,h in hashes.items():verify(root,base/n,h);bound[str(base/n)]=h
    m=load(root/run/'Stage41F_Aggregate_Manifest.json');r=load(root/aud/'Stage41F_Aggregate_Independent_Review.json')
    require(m['status']=='PASS_PENDING_REVIEW' and r['status']=='PASS_PENDING_HUMAN_APPROVAL' and r['run_id']==RUN and AUDIT.endswith(r['audit_utc']),'Run/audit status or identity mismatch')
    require(r['source_manifest_sha256']==F_HASHES['Stage41F_Aggregate_Manifest.json'] and r['output_hashes_verified']==m['outputs_sha256'],'Audit not bound to producing manifest')
    for n,h in m['source_files'].items():verify(root,n,h);bound[n]=h
    for rel,h in [(STAGES/'Stage 41F_Aggregate_Recheck.py',F_HASHES['Stage41F_Aggregate_Recheck.py']),(STAGES/'Stage 41F_Aggregate_Independent_Audit.py',AUDIT_HASHES['Stage41F_Aggregate_Independent_Audit.py'])]:verify(root,rel,h);bound[str(rel)]=h
    require(r['tolerance']=='1E-10' and r['registration_files_verified']==9,'Unexpected audit tolerance or registration count')
    for k in ['human_approval','clinical_validation_completed','scientific_freeze_approved','public_release_approved']: require(r[k] is False,'Unexpected original audit flag: '+k)
    expected={'bands':60,'capacity':160,'historical_topk':160,'producer_check':16,'producer_manifest':1}
    with (root/aud/'Independent_Numerical_Checks.csv').open(newline='',encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    require(len(rows)==397 and len({(x['group'],x['key'],x['field']) for x in rows})==397,'Unexpected number of checks or duplicate keys')
    for g,n in expected.items():
        rr=[x for x in rows if x['group']==g];s=r['independent_recalculation'][g]
        require(len(rr)==n==s['count'] and s['failed']==0,'Audit count/fail mismatch')
        errors=[Decimal(x['abs_error']) for x in rr]
        require(all(e.is_finite() and 0<=e<=Decimal('1e-10') and x['status']=='PASS' for e,x in zip(errors,rr)) and max(errors)==Decimal(s['max_abs_error']),'Audit comparison failure')
    return bound,r

def approve(root,operator,export_dir,entry=None):
    bound,r=check_approval_inputs(root)
    dest=safe(root,QC/'Approvals'/RUN)
    if dest.exists():
        existing=load(dest/'Approval_File_Hashes.json');require(set(existing)==({'stage41_checks.py','Stage41F_Aggregate_Human_Approval.json'}|({'Stage41F_Aggregate_Approval.py'} if entry else set())),'Existing approval hash inventory mismatch');
        for n,h in existing.items():verify(root,dest.relative_to(root)/n,h)
        old=load(dest/'Stage41F_Aggregate_Human_Approval.json'); require(old['status']=='APPROVED_AGGREGATE_ONLY' and old['evidence_sha256']==bound,'Existing approval conflicts; no overwrite');require(old['approval_scope']==['41F-1a','41F-2a'] and old['clinical_validation_completed'] is False and old['scientific_freeze_approved'] is False and old['public_release_approved'] is False,'Existing approval scope mismatch');print('Existing aggregate approval retained:',dest);return dest
    t=stamp();dest.mkdir(parents=True,exist_ok=False)
    record={'stage':'41F','run_id':RUN,'audit_id':AUDIT,'approval_utc':t,'status':'APPROVED_AGGREGATE_ONLY','approval_scope':['41F-1a','41F-2a'],'decision':'批准 Stage 41F-1a 和 Stage 41F-2a 汇总分析结果','approval_basis':'Explicit researcher authorization in chat, reaffirmed by running --approve-aggregate locally; operator label is self-attested, not authenticated identity','operator':operator,'human_approval':True,'evidence_sha256':bound,'numerical_checks':r['independent_recalculation'],'limitations':r['limitations'],'clinical_validation_completed':False,'fixed_reference_threshold_validated':False,'individual_level_replay_completed':False,'scientific_freeze_approved':False,'public_release_approved':False}
    shutil.copyfile(Path(__file__),dest/'stage41_checks.py');record['approval_support_code_sha256']=sha(dest/'stage41_checks.py')
    if entry:
        shutil.copyfile(entry,dest/'Stage41F_Aggregate_Approval.py');record['approval_entry_sha256']=sha(dest/'Stage41F_Aggregate_Approval.py')
    write(dest/'Stage41F_Aggregate_Human_Approval.json',record)
    write(dest/'Approval_File_Hashes.json',{p.name:sha(p) for p in dest.iterdir()})
    export_dir.mkdir(parents=True,exist_ok=True);archive=export_dir/('Stage41F_Aggregate_Approval_Evidence_'+t+'.zip')
    with zipfile.ZipFile(archive,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dest.iterdir()):z.write(p,p.name)
    print('Stage41F: APPROVED_AGGREGATE_ONLY');print('Approval directory:',dest);print('Approval ZIP:',archive);return dest
