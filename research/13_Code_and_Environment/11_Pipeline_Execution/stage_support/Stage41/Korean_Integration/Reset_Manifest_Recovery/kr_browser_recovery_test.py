"""Real browser tests against local service; synthetic-only inputs."""
import argparse,json,math,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    p=argparse.ArgumentParser();p.add_argument('--url',required=True);p.add_argument('--expected',required=True);p.add_argument('--report',required=True);p.add_argument('--browser-executable');p.add_argument('--container-no-sandbox',action='store_true');a=p.parse_args()
    data=json.loads(Path(a.expected).read_text());checks=[];errors=[];remote=[];network=[];phase='startup';page=None;report={'status':'FAIL','checks':checks,'page_errors':errors,'external_requests':remote,'scope':'Software tests, hypothetical inputs only','network':network}
    def ck(n,ok,detail=''):checks.append({'name':n,'pass':bool(ok),'detail':str(detail)})
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=a.browser_executable,headless=True,args=['--disable-background-networking']+(['--no-sandbox'] if a.container_no_sandbox else []));report['browser_version']=b.version
            try:
                ctx=b.new_context(service_workers='block');page=ctx.new_page();page.set_default_timeout(30000);page.on('pageerror',lambda e:errors.append(str(e)))
                def guard(route):
                    if route.request.url.startswith(a.url+'/'):route.continue_()
                    else:remote.append(route.request.url);route.abort()
                page.on('request',lambda r:network.append({'event':'request','method':r.method,'path':r.url.split(a.url)[-1][:120]}) if r.url.startswith(a.url+'/') else None)
                page.on('response',lambda r:network.append({'event':'response','status':r.status,'path':r.url.split(a.url)[-1][:120]}) if r.url.startswith(a.url+'/') else None)
                page.on('requestfailed',lambda r:network.append({'event':'requestfailed','path':r.url.split(a.url)[-1][:120],'failure':r.failure}) if r.url.startswith(a.url+'/') else None)
                page.on('console',lambda m:network.append({'event':'console','type':m.type,'text':m.text[:300]}) if m.type=='error' else None)
                phase='direct HTTP preflight';headers={'Origin':a.url,'X-Stage41-Research':'1','Content-Type':'application/json'}
                health=ctx.request.get(a.url+'/api/health',timeout=15000);ck('HTTP health preflight',health.ok and health.json()['status']=='ready')
                for mid in ['S5_KR','S7_KR','S10_KR']:
                    row=next(r for r in data['rows'] if r['model']==mid)
                    body=dict(model=mid,input=row['input'],eligible=True,context='routine',current_sbp=None,current_dbp=None)
                    res=ctx.request.post(a.url+'/api/kr/predict',data=body,headers=headers,timeout=130000);raw=res.json()
                    ck(mid+' direct HTTP preflight',res.ok and raw.get('model')==mid and abs(raw.get('probability',-1)-row['singleton'])<=1e-6, res.status)
                if not all(r['pass'] for r in checks):raise RuntimeError('Direct HTTP preflight failed')
                phase='page navigation';page.route('**/*',guard);nav_response=page.goto(a.url+'/');policy=page.locator('meta[http-equiv="Content-Security-Policy"]').get_attribute('content');header=nav_response.headers.get('content-security-policy','');ck('same-origin CSP meta and header',all("connect-src 'self'" in v and "connect-src 'none'" not in v and "default-src 'none'" in v for v in (policy or '',header)));page.locator('nav button[data-tab="korea"]').click();ck('Korean panel visible',page.locator('#korea').is_visible());ck('default Korean S5',page.locator('#krModel').input_value()=='S5_KR')
                lo,hi=page.evaluate('[KR_CUTOFF.P60, KR_CUTOFF.P80]');ck('complete precision KR cutoffs',[lo,hi]==[data['thresholds']['P60'],data['thresholds']['P80']]);
                for i,(v,exp) in enumerate([(0,'low'),(lo-1e-12,'low'),(lo,'middle'),(lo+1e-12,'middle'),(hi-1e-12,'middle'),(hi,'high'),(hi+1e-12,'high'),(1,'high')]):ck('KR boundary '+str(i),page.evaluate('p=>krFixedBand("S5_KR",p)',v)==exp)
                for mid in ['S5_KR','S7_KR','S10_KR']:
                    rows=[r for r in data['rows'] if r['model']==mid];page.locator('#krModel').select_option(mid);ck(mid+' number of fields',page.locator('#krFields input,#krFields select').count()==len(rows[0]['input']))
                    for r in rows:
                        phase=f'{mid} browser case {r["case"]}'
                        page.locator('#krExample').click()
                        for f,v in r['input'].items():
                            field=page.locator('#kr_'+f)
                            if field.evaluate('e=>e.tagName')=='SELECT':field.select_option(str(v))
                            else:field.fill(str(v))
                        # Keep actual user click and real network; fail fast for native form or context blocks.
                        state=page.evaluate('''()=>({valid:document.getElementById('krForm').checkValidity(),eligible:ke('krEligible').checked,context:ke('krContext').value,safety:krSafetyState()[0],protocol:location.protocol,hostname:location.hostname})''')
                        report['last_form_state']=state
                        if not (state['valid'] and state['eligible'] and state['context']=='routine' and state['safety']=='neutral' and state['protocol']=='http:' and state['hostname']=='127.0.0.1'):raise RuntimeError('Form precondition failed: '+str(state))
                        try:
                            with page.expect_response(lambda res:res.url.endswith('/api/kr/predict') and res.request.method=='POST',timeout=130000) as rr:page.locator('#krCalculate').click()
                        except Exception:
                            report['last_ui_state']=page.evaluate('''()=>({error:ke('krError').textContent,probability:ke('krProb').textContent,buttonDisabled:ke('krCalculate').disabled,context:ke('krContext').value})''')
                            raise
                        resp=rr.value;raw=resp.json();page.wait_for_function("document.getElementById('krProb').dataset.raw!==undefined")
                        shown=float(page.locator('#krProb').get_attribute('data-raw'));p=r['singleton'];expected='low' if p<lo else 'middle' if p<hi else 'high';expected=expected if mid=='S5_KR' else None
                        ck(f'{mid} browser/API prediction {r["case"]}',resp.ok and raw['model']==mid and abs(shown-p)<=1e-6 and abs(raw['probability']-p)<=1e-6 and raw['band']==expected,abs(shown-p));ck(f'{mid} band rendering {r["case"]}',('No approved fixed' in page.locator('#krBand').inner_text()) if expected is None else {'low':'Lower','middle':'Intermediate','high':'Higher'}[expected] in page.locator('#krBand').inner_text())
                    page.locator('#kr_I5_age_years').fill('44');ck(mid+' stale result cleared',page.locator('#krProb').inner_text()=='—' and page.locator('#krProb').get_attribute('data-raw') is None)
                phase='safety and API negative cases';page.locator('#krModel').select_option('S5_KR');
                for c,title in [('urgent','Emergency'),('symptoms','Prompt'),('indicated','Prompt'),('unknown','Assess')]:
                    page.locator('#krExample').click();page.locator('#krContext').select_option(c);page.locator('#krCalculate').click();ck('clinical bypass '+c,page.locator('#krProb').inner_text()=='—' and title in page.locator('#krSafetyTitle').inner_text())
                page.locator('#krExample').click();page.locator('#krCurrentSBP').fill('181');page.locator('#krCalculate').click();ck('current BP bypass',page.locator('#krProb').inner_text()=='—' and 'Marked BP' in page.locator('#krSafetyTitle').inner_text())
                page.locator('#krExample').click();page.locator('#krEligible').uncheck();page.locator('#krCalculate').click();ck('eligibility gate',page.locator('#krProb').inner_text()=='—' and 'eligibility' in page.locator('#krError').inner_text());
                page.locator('#krExample').click();page.locator('#kr_I5_age_years').fill('');page.locator('#krCalculate').click();ck('missing gate',page.locator('#krProb').inner_text()=='—')
                page.locator('#krExample').click();base={'model':'S5_KR','input':data['rows'][0]['input'],'eligible':True,'context':'routine','current_sbp':None,'current_dbp':None}; headers={'Origin':a.url,'X-Stage41-Research':'1','Content-Type':'application/json'}
                for name,body in [('wrong model',{**base,'model':'S5_US'}),('ineligible',{**base,'eligible':False}),('urgent',{**base,'context':'urgent'}),('severe BP',{**base,'current_dbp':121}),('extra field',{**base,'input':{**base['input'],'unknown':0}}),('invalid binary',{**base,'input':{**base['input'],'I5_female':2}})]:ck('server rejects '+name,ctx.request.post(a.url+'/api/kr/predict',data=body,headers=headers).status==400)
                ck('server rejects cross-origin',ctx.request.post(a.url+'/api/kr/predict',data=base,headers={**headers,'Origin':'https://example.invalid'}).status==403);ck('server rejects file traversal',ctx.request.get(a.url+'/../Reviewed_Pins.json').status==404)
                page.locator('nav button[data-tab="individual"]').click();ck('US separate tab',page.locator('#individual').is_visible() and page.locator('#korea').is_hidden());page.locator('#model').select_option('S5_US');page.locator('#example').click();page.locator('#form button[type=submit]').click();ck('US calculator still works',page.locator('#prob').inner_text()!='—');page.locator('nav button[data-tab="evidence"]').click();page.locator('#selftest').click();rep=json.loads(page.locator('#testresult').inner_text());ck('US original 396 selftest',rep['passed'] is True and rep['count']==396 and rep['max_abs_error']<=1e-12);ck('18 actual same-origin browser POSTs without CSP errors',sum(e['event']=='request' and e.get('method')=='POST' and e.get('path')=='/api/kr/predict' for e in network)==18 and not any(e['event']=='console' and 'Content Security Policy' in e.get('text','') for e in network));ctx.close()
            finally:b.close()
        if len(checks)==77 and len({r['name'] for r in checks})==77 and all(r['pass'] for r in checks) and not errors and not remote:report['status']='PASS_PENDING_REVIEW'
    except Exception as e:report['error']=type(e).__name__+': '+str(e)[:1500];report['failed_phase']=phase;report['traceback']=traceback.format_exc()[-4000:]
    Path(a.report).write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print('Korean browser tests:',report['status'],len(checks),'failed:',[r['name'] for r in checks if not r['pass']],flush=True);print('Diagnostic:',report.get('failed_phase',''),report.get('error',''),report.get('last_ui_state',''),flush=True);return 0 if report['status']=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
