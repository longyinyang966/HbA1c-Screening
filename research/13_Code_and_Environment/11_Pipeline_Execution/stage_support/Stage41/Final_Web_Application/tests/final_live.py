#!/usr/bin/env python3
"""Non-mutating browser presentation overlay for the archived Stage 41H loopback service."""
from __future__ import annotations
import argparse, datetime as dt, hashlib, http.client, json, math, os, re, sys, time, zipfile
from pathlib import Path

HERE=Path(__file__).resolve().parents[1]
import sys
sys.path.insert(0,str(HERE))
import serve_visual
ARCHIVE=Path('14_Quality_Control_and_Audit/Stage41/Final_Delivery/Stage41H_Local_Release')
SOURCE=Path('09_Final_Figures_and_Tables/05_Figure_Source_Data/Figure_07')
HTML_SHA='be20ce7b15905c42cd9440654cfce3f3ce1480e4672a50302050dc92d8271221'
KR_SHA='1ab4832739443732e27994f1cb9f55a835b164514b37110bc2797b1980dd2554'
RESEARCH_SHA='f77ec46d80313e1e56f33917ac07e24f1b62c0587bcb66c002162b3d79c64cf3'
FIXTURE_SHA='d9d507e921c7ada47b57d92d590718a19ed76a1308c7e1815ed4f76215ac983e'
LOCK_SHA='20b119691c1f37423bf21c0422bb40e706e415ff957c6618900090f32f85b19d'
def sha(b):return hashlib.sha256(b).hexdigest()
def need(v,msg):
    if not v:raise RuntimeError(msg)
def read_json(p):return json.loads(p.read_bytes())
def dump(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def pinned(p,h):
    b=p.read_bytes();need(sha(b)==h,f'Unexpected source hash: {p.name}');return b

def get(port,path):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=20)
    try:
        c.request('GET',path);r=c.getresponse();return r.status,r.read(),{k.lower():v for k,v in r.getheaders()}
    finally:c.close()

def patched(html,css,js):
    need(html.count(b'</body>')==1 and html.count(b'<script>')==1,'Unexpected original HTML structure')
    need(b'</script>' not in js.lower() and b'</style>' not in css.lower(),'Unexpected overlay markup')
    out=html.replace(b'</body>',b'<style>'+css+b'</style><script>'+js+b'</script></body>')
    need(out.startswith(html[:-len(b'</body></html>\n')]) if html.endswith(b'</body></html>\n') else out.startswith(html.split(b'</body>')[0]),'Original bytes changed')
    return out

def close(a,b,tol=1e-12):return isinstance(a,(int,float)) and math.isfinite(a) and abs(a-b)<=tol

def expected_prob(p,a,b):
    z=a+b*math.log(p/(1-p));return 1/(1+math.exp(-z))

def wait_kr_prediction(page, timeout_ms=180000):
    """Wait through the real API response and DOM, without string evaluation in the page."""
    prob=page.locator('#krProb')
    err=page.locator('#krError')
    button=page.locator('#krCalculate')
    need(prob.get_attribute('data-raw') is None, 'Korean result was not cleared before new inference')
    deadline=time.monotonic()+timeout_ms/1000
    with page.expect_response(lambda r: r.url.endswith('/api/kr/predict') and r.request.method=='POST', timeout=timeout_ms) as response:
        button.click()
    r=response.value
    need(r.ok, f'Korean prediction HTTP {r.status}: {err.text_content() or "no UI error"}')
    while time.monotonic()<deadline:
        message=(err.text_content() or '').strip()
        need(not message, 'Korean prediction error: '+message)
        raw=prob.get_attribute('data-raw')
        if raw is not None and button.is_enabled():
            return raw
        time.sleep(.08)
    raise RuntimeError('Korean prediction did not populate data-raw before timeout')

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--project-root',required=True,type=Path);ap.add_argument('--port',type=int,default=8767);ap.add_argument('--upstream-port',type=int,default=8765);ap.add_argument('--out',required=True,type=Path);ap.add_argument('--browser-executable',type=Path);ap.add_argument('--show',action='store_true',help='Keep the verified browser open after capture. Ctrl+C exits.');ap.add_argument('--no-export',action='store_true');args=ap.parse_args()
    root=args.project_root.resolve();need(1<=args.port<=65535,'Invalid port');arc=root/ARCHIVE;manifest=read_json(arc/'Stage41H_Manifest.json')
    need(manifest['status']=='LOCAL_RELEASE_ARCHIVED_FIGURE7_PENDING_PUBLIC_RELEASE_PENDING' and manifest['approved_web_sha256']['index.html']==HTML_SHA,'Unexpected Stage41H archive');need(not manifest['public_release'],'Not a local-only archive')
    web=arc/'Approved_Web';html=pinned(web/'index.html',HTML_SHA);kr=json.loads(pinned(arc/'Reviewer_Supplement/Evidence/Synthetic_Model_Comparison.json',KR_SHA));rd=json.loads(pinned(web/'Research_Data.json',RESEARCH_SHA));fixtures=json.loads(pinned(web/'synthetic_fixtures.json',FIXTURE_SHA));lock=json.loads(pinned(web/'Approved_Reference_Thresholds.json',LOCK_SHA));kr_cases={r['model']:r for r in kr['rows'] if r['case']==0}
    overlay=serve_visual.compose(html)
    live=root/'13_Code_and_Environment/11_Pipeline_Execution/stage_support/Stage41/HbA1c_Web_Presentation/index.html';pinned(live,HTML_SHA)
    base=f'http://127.0.0.1:{args.port}'
    st,raw,h=get(args.port,'/');need(st==200 and sha(raw)==sha(overlay),'Final served HTML differs from approved UI Plus composition');need("connect-src 'self'" in h.get('content-security-policy','') and h.get('cache-control')=='no-store','Final security headers differ')
    st,raw,_=get(args.upstream_port,'/');need(st==200 and sha(raw)==HTML_SHA,'Original service differs from approved archive')
    st,raw,_=get(args.port,'/api/health');health=json.loads(raw);need(st==200 and health.get('status')=='ready' and set(health.get('models',[]))==set(kr_cases),'Original Korean service not ready')
    try:from playwright.sync_api import sync_playwright
    except ImportError as ex:raise RuntimeError('Run this script using the independent Playwright Python environment from Stage41G (do not modify the model environment).') from ex
    runid=dt.datetime.now(dt.timezone.utc).strftime('Presentation_%Y%m%dT%H%M%S_%fZ');out=args.out;out.mkdir(parents=True,exist_ok=False)
    report={'status':'FAIL_OR_BLOCKED','scope':'Live final visual application; local software and screenshot verification only','original_html_sha256':HTML_SHA,'source_archive_sha256':sha((arc/'Stage41H_Manifest.json').read_bytes()),'research_data_sha256':RESEARCH_SHA,'kr_evidence_sha256':KR_SHA,'overlay_sha256':sha(overlay),'overlay_assets':{p.name:sha(p.read_bytes()) for p in (HERE/'paper.css',HERE/'visual.css',HERE/'english_presentation.js',HERE/'visual.js',HERE/'serve_visual.py',Path(__file__))},'no_model_refit':True,'no_new_statistical_inference':True,'public_release':False,'figure7_frozen':False,'clinical_validation':False,'checks':[]}
    def ck(name,ok,detail=None):
        report['checks'].append({'name':name,'pass':bool(ok),'detail':detail});print(('PASS ' if ok else 'FAIL ')+name,flush=True);need(ok,name)
    try:
        with sync_playwright() as pw:
            exe=args.browser_executable
            if exe is None:
                choices=[Path(pw.chromium.executable_path),Path('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'),Path('/Applications/Chromium.app/Contents/MacOS/Chromium')];exe=next((p for p in choices if p.is_file()),None)
            need(exe is not None and exe.is_file(),'Provide --browser-executable with the Stage41G Chromium executable')
            browser=pw.chromium.launch(headless=not args.show,executable_path=str(exe));report['browser_version']=browser.version
            ctx=browser.new_context(viewport={'width':1440,'height':1000},device_scale_factor=2,locale='en-US',service_workers='block');page=ctx.new_page();errors=[];route_errors=[];api_calls=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            def intercept(route):
                req=route.request;url=req.url
                try:
                    if url==base+'/' and req.method=='GET':
                        route.continue_()
                    elif (url==base+'/api/kr/predict' and req.method=='POST') or (url==base+'/api/health' and req.method=='GET'):
                        # Existing original same-origin service only; no mock, no changed request or response.
                        if req.method=='POST':api_calls.append(req.post_data_json.get('model'))
                        route.continue_()
                    else:route.abort()
                except Exception as e:
                    route_errors.append(str(e));route.abort()
            ctx.route('**/*',intercept);page.goto(base+'/',wait_until='load',timeout=30000);page.locator('#paperTools').wait_for(state='visible',timeout=30000);need(page.evaluate('()=>typeof window.runFigure7 === "function"'),'Figure 7 entry point not initialized');ck('Verified final HTML and original same-origin service',not route_errors and page.locator('.visual-hero').count()==2 and page.locator('#paperTools').count()==1)
            r=page.evaluate('()=>{const r=test();delete r.predictions;return r}');ck('Original US synthetic prediction self-test',r['passed'] and r['count']==396,r)
            # Verify all three original Korean models against the historical hypothetical cases.
            for mid,expected in kr_cases.items():
                page.locator('nav button[data-tab="korea"]').click();page.select_option('#krModel',mid);page.click('#krExample');p=wait_kr_prediction(page);inp=page.evaluate("()=>Object.fromEntries(KR_SPEC[ke('krModel').value].map(f=>[f,Number(ke('kr_'+f).value)]))");ck(mid+' original live hypothetical prediction',p is not None and inp==expected['input'] and close(float(p),expected['singleton'],1e-6),{'absolute_error':None if p is None else abs(float(p)-expected['singleton'])})
            # Check the actual English provenance display; no old externally evaluated strata in this overlay.
            page.locator('nav button[data-tab="evidence"]').click();ev=page.locator('#evidence').inner_text();ck('Updated provenance and withheld external reference-stratum table','Korean inference is not implemented' not in ev and 'not supplied here' not in ev and 'consistency with the corrected US 2021–2023 survey frame has not been established' in ev and page.locator('#realEvidenceTable').count()==0 and 'NHANES 2011–2014' in ev and 'KNHANES 2022–2023' in ev)
            for tab in ('individual','korea','researchResults','capacity','workflow','evidence'):
                page.locator(f'nav button[data-tab="{tab}"]').click();page.wait_for_timeout(100);text=page.locator('#'+tab).inner_text();ck('English display: '+tab,not re.search(r'[\u3400-\u9fff]',text))
            for width in (1440,390):
                page.set_viewport_size({'width':width,'height':1000})
                for tab in ('individual','korea','researchResults','capacity','workflow','evidence'):
                    page.locator(f'nav button[data-tab="{tab}"]').click();page.wait_for_timeout(100)
                    ck(f'Live {width}px {tab} layout',page.locator('#'+tab).is_visible() and page.evaluate('()=>document.documentElement.scrollWidth <= innerWidth+1'))
            page.set_viewport_size({'width':1440,'height':1000})
            for country,tab,mid,fields,prob,example in [('US','individual','model','fields','prob','example'),('KR','korea','krModel','krFields','krProb','krExample')]:
                page.locator(f'nav button[data-tab="{tab}"]').click()
                for n in (5,7,10):
                    page.select_option('#'+mid,f'S{n}_{country}');page.wait_for_timeout(100)
                    ck(f'{country} S{n} dynamic icons',page.locator('#'+fields+' .medical-glyph').count()==n and page.locator('#'+fields+' input,#'+fields+' select').count()==n)
                    if n!=5:ck(f'{country} S{n} S5 scale hidden',page.locator('#'+('relative .rankscale' if country=='US' else 'krRank .visual-bands')).is_hidden())
                page.select_option('#'+mid,f'S5_{country}');page.click('#'+example)
                if country=='US':page.locator('#form button[type=submit]').click()
                else:
                    wait_kr_prediction(page)
                page.wait_for_timeout(100)
                ck(country+' probability ring updated',float(page.locator('#'+tab+' .visual-prob-graphic .value').get_attribute('stroke-dasharray').split()[0])>0)
                page.locator('#'+tab).screenshot(path=str(out/f'{country}_Live_Calculator.png'),animations='disabled',timeout=30000)
                page.select_option('#'+('clinical' if country=='US' else 'krContext'),'urgent')
                if country=='US':page.locator('#form button[type=submit]').click()
                else:page.click('#krCalculate')
                page.wait_for_timeout(100)
                ck(country+' urgent context clears prediction and probability ring',page.locator('#'+prob).inner_text().strip()=='—' and float(page.locator('#'+tab+' .visual-prob-graphic .value').get_attribute('stroke-dasharray').split()[0])==0)
            # The display uses the original UI event handlers and the original live inference API.
            evidence=page.evaluate('()=>window.runFigure7()');us=evidence['us'];k=evidence['kr'];recal=evidence['recal'];cap=evidence['capacity']
            ck('Figure native US example',us['model']=='S5_US' and us['inputs']==fixtures['S5_US'][0]['input'] and close(us['raw'],fixtures['S5_US'][0]['expected']) and us['display']=='11.18%' and us['band']=='Lower relative risk')
            ck('Figure native Korean example',k['model']=='S5_KR' and k['inputs']==kr_cases['S5_KR']['input'] and close(k['raw'],kr_cases['S5_KR']['singleton'],1e-6) and k['display']=='1.76%' and k['band']=='Lower relative risk')
            ck('Native reference percentiles',all(close(s[key.lower()],lock['thresholds'][ct][key]) for s,ct in [(us,'US'),(k,'KR')] for key in ['P60','P80']))
            pars=[next(x for x in rd['parameters'] if x['target']=='KR2024' and x['information_set']=='I5' and x['method']==m) for m in ['M1','M2']];exp=[.3]+[expected_prob(.3,x['alpha'],x['beta']) for x in pars];ck('Recalibration results agree with archived coefficients',recal['target']=='KR2024' and recal['strategy']=='I5' and recal['source']==.3 and all(close(a,b) for a,b in zip(recal['raw'],exp)) and recal['display']==['30.00%','32.52%','34.24%'])
            vrows=[next(x for x in rd['validation'] if x['target']=='KR2024' and x['information_set']=='I5' and x['method']==m) for m in ['M0','M1','M2']];ck('Displayed target performance rows match archived research data',len(recal['validation'])==3 and all(row[0]==v['method'] and abs(float(row[1])-v['brier'])<=.500001e-6 and abs(float(row[2])-v['AUROC_descriptive'])<=.500001e-6 for row,v in zip(recal['validation'],vrows)))
            v=next(x for x in rd['capacity'] if x['target']=='KR2024' and x['capacity']==.2 and x['strategy']=='S5_LOCAL');ck('Capacity results agree with archived evaluation',cap['target']=='KR2024' and cap['strategy']=='S5_LOCAL' and cap['fraction']==.2 and cap['n']==v['n_f4'] and all(close(x,v[key]) for x,key in zip(cap['raw'],['capture','PPV','cases_per_1000','NNS'])) and cap['display']==['43.15%','51.54%','103.08','1.94'])
            ck('Live Korean requests and no browser errors',set(kr_cases).issubset(api_calls) and api_calls.count('S5_KR')>=2 and not errors and not route_errors,{'models':api_calls,'errors':errors+route_errors})
            view=page.locator('#figure7view');ck('Four English research panels visible',view.is_visible() and view.locator('article').count()==4 and not re.search(r'[\u3400-\u9fff]',view.inner_text()));ck('Desktop display fits viewport',page.evaluate('()=>document.documentElement.scrollWidth <= innerWidth+1'));page.set_viewport_size({'width':390,'height':844});page.wait_for_timeout(150);ck('Mobile display fits viewport',page.evaluate('()=>document.documentElement.scrollWidth <= innerWidth+1'));page.set_viewport_size({'width':1440,'height':1000});page.wait_for_timeout(250)
            # Exact screenshot of the actual browser's compact presentation view, not a reconstruction.
            view.screenshot(path=str(out/'Figure_07_Live_Presentation.png'),animations='disabled',timeout=30000);dump(out/'Figure_07_Live_Values.json',evidence);report['screenshot_sha256']=sha((out/'Figure_07_Live_Presentation.png').read_bytes())
            st,raw,_=get(args.upstream_port,'/');ck('Original served HTML remains unchanged',st==200 and sha(raw)==HTML_SHA and sha(live.read_bytes())==HTML_SHA and sha((web/'index.html').read_bytes())==HTML_SHA)
            report['status']='PASS_PENDING_AUTHOR_REVIEW';report['run_id']=runid;dump(out/'Figure_07_Presentation_QC.json',report)
            print('Candidate screenshot:',out/'Figure_07_Live_Presentation.png',flush=True)
            if args.show:
                print('Verified English view remains open. Ctrl+C to close; the original service is unchanged.',flush=True)
                try:
                    while not page.is_closed():page.wait_for_timeout(1000)
                except KeyboardInterrupt:pass
            browser.close()
    except BaseException as e:
        if report['status']!='PASS_PENDING_AUTHOR_REVIEW':report['error']=str(e);dump(out/'Figure_07_Presentation_QC.json',report)
        raise
    return 0
if __name__=='__main__':raise SystemExit(main())
