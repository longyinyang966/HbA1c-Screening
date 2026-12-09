"""Research UI software tests; no statistical recomputation."""
import argparse,json,math,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
    p=argparse.ArgumentParser();p.add_argument('--web',required=True);p.add_argument('--report',required=True);p.add_argument('--browser-executable',required=True);p.add_argument('--url');p.add_argument('--expected');p.add_argument('--container-no-sandbox',action='store_true');a=p.parse_args();web=Path(a.web);d=json.loads((web/'Research_Data.json').read_text());checks=[];errors=[];remote=[];rep={'status':'FAIL','checks':checks,'page_errors':errors,'external_requests':remote,'mode':'live frozen inference' if a.url else 'offline research UI'}
    def ck(n,ok):checks.append({'name':n,'pass':bool(ok)})
    def expected(r,p):
        c=max(r['probability_clip'],min(1-r['probability_clip'],p));z=r['alpha']+r['beta']*(math.log(c)-math.log1p(-c));return 1/(1+math.exp(-z)) if z>=0 else math.exp(z)/(1+math.exp(z))
    try:
        with sync_playwright() as pw:
            b=pw.chromium.launch(executable_path=a.browser_executable,headless=True,args=['--disable-background-networking']+(['--no-sandbox'] if a.container_no_sandbox else []));rep['browser_version']=b.version
            try:
                ctx=b.new_context(offline=not bool(a.url),service_workers='block');page=ctx.new_page();page.set_default_timeout(15000);page.on('pageerror',lambda e:errors.append(str(e)))
                def guard(route):
                    if a.url and route.request.url.startswith(a.url+'/'):route.continue_()
                    else:remote.append(route.request.url);route.abort()
                page.route('**/*',guard)
                if a.url:page.goto(a.url+'/')
                else:page.set_content((web/'index.html').read_text(),wait_until='load')
                def click(id):page.locator('#'+id).click()
                def sel(id,value):page.locator('#'+id).select_option(value)
                def text(id):return page.locator('#'+id).inner_text()
                def raw(id):return page.locator('#'+id).get_attribute('data-raw')
                def nav(t):page.locator(f'nav button[data-tab="{t}"]').click()
                if a.url:
                    rows=json.loads(Path(a.expected).read_text())['rows']
                    for mid in ['S5_KR','S7_KR','S10_KR']:
                        nav('korea');sel('krModel',mid);click('krExample')
                        with page.expect_response(lambda r:r.url.endswith('/api/kr/predict') and r.request.method=='POST',timeout=130000) as rr:click('krCalculate')
                        res=rr.value;page.wait_for_function("ke('krProb').dataset.raw!==undefined");p0=float(raw('krProb'));exp=next(r['singleton'] for r in rows if r['model']==mid and r['case']==0);ck(mid+' actual M0',res.ok and abs(p0-exp)<=1e-6)
                        click('f4krCopy');info='I'+mid.split('_')[0][1:];ck(mid+' transfer import',page.locator('#researchResults').is_visible() and page.locator('#f4target').input_value()=='US2021_2023' and page.locator('#f4info').input_value()==info and float(raw('f4m0'))==p0)
                        for m in ['M1','M2']:
                            r=next(r for r in d['parameters'] if r['target']=='US2021_2023' and r['information_set']==info and r['method']==m);ck(mid+' live '+m,abs(float(raw('f4m'+m[-1]))-expected(r,p0))<=1e-12)
                    nav('korea');click('f4krCopy');ck('stale Korean source blocked',page.locator('#korea').is_visible() and 'first' in text('f4krMsg'))
                else:
                    nav('researchResults');ck('research navigation',page.locator('#researchResults').is_visible() and page.locator('main section:not(.hide)').count()==1)
                    ck('embedded source data exact',page.evaluate('F4DATA')==d)
                    for t in ['KR2024','US2021_2023']:
                        for i in ['I5','I7','I10']:
                            sel('f4target',t);sel('f4info',i)
                            ps=[r for r in d['parameters'] if r['target']==t and r['information_set']==i];vs=[r for r in d['validation'] if r['target']==t and r['information_set']==i];prefix=t+'/'+i
                            for r in ps:
                                vals=[0,1e-14,1e-12,.01,.1,.3,.5,.9,.99,1-1e-12,1]
                                actual=page.evaluate('([t,i,m,vs])=>vs.map(p=>f4update(t,i,m,p))',[t,i,r['method'],vals]);ck(prefix+' '+r['method']+' formula endpoints and monotonicity',all(abs(x-expected(r,v))<=1e-12 for x,v in zip(actual,vals)) and all(x<=y for x,y in zip(actual,actual[1:])))
                            exp=[]
                            for v in vs:
                                r=next((r for r in ps if r['method']==v['method']),None);exp.append([v['method'],f"{r['alpha']:.6f}" if r else '0',f"{r['beta']:.6f}" if r else '1']+[f'{v[k]:.6f}' for k in ['brier','AUROC_descriptive','calibration_intercept','calibration_slope','calibration_O_over_E']])
                            ck(prefix+' displayed validation',page.locator('#f4validation tr').evaluate_all('(rs)=>rs.map(r=>Array.from(r.cells).map(c=>c.textContent))')==exp)
                            click('f4example');ck(prefix+' displayed probabilities',float(raw('f4m0'))==.3 and all(abs(float(raw('f4m'+r['method'][-1]))-expected(r,.3))<=1e-12 for r in ps))
                            page.locator('#f4p').fill('.4');ck(prefix+' stale probability cleared',all(raw('f4m'+str(m)) is None and text('f4m'+str(m))=='—' for m in range(3)))
                        loss=[r for r in d['transport_loss'] if r['target']==t];gain=[r for r in d['information_gain'] if r['target']==t]
                        fmt=lambda r,k:f'{r[k]:.6f}'
                        exp=[[r['information_set'],*[fmt(r,k) for k in ['brier_local','brier_imported','transport_loss_imported_minus_local']],fmt(r,'lower95_design')+' to '+fmt(r,'upper95_design')] for r in loss];ck(t+' displayed transport loss',page.locator('#f4loss tr').evaluate_all('(rs)=>rs.map(r=>Array.from(r.cells).map(c=>c.textContent))')==exp)
                        exp=[[r['information_increment'],*[fmt(r,k) for k in ['local_brier_information_gain','imported_brier_information_gain','gain_transport_difference_imported_minus_local']],fmt(r,'lower95_design')+' to '+fmt(r,'upper95_design')] for r in gain];ck(t+' displayed information gain',page.locator('#f4gain tr').evaluate_all('(rs)=>rs.map(r=>Array.from(r.cells).map(c=>c.textContent))')==exp)
                    for v in ['','-0.01','1.01']:
                        page.locator('#f4p').fill(v);click('f4calc');ck('invalid probability '+repr(v),text('f4m0')=='—' and bool(text('f4err')))
                    click('f4example');sel('f4target','KR2024');ck('direction change clears score',page.locator('#f4p').input_value()=='' and raw('f4m0') is None)
                    for r in d['capacity']:
                        if page.locator('#f4cohort').input_value()!=r['target']:sel('f4cohort',r['target'])
                        sel('f4q',str(r['capacity']));sel('f4strategy',r['strategy']);ck(f"capacity {r['target']}/{r['strategy']}/{r['capacity']}",all(float(raw(id))==r[k] and text(id)==(f'{r[k]*100:.2f}%' if k in ['capture','PPV'] else f'{r[k]:.2f}') for id,k in [('f4capture','capture'),('f4ppv','PPV'),('f4cases','cases_per_1000'),('f4nns','NNS')]))
                    sel('f4cohort','US2015_2016');ck('unsupported imported early US absent',page.locator('#f4strategy option').count()==3 and not any('FOREIGN' in x for x in page.locator('#f4strategy option').all_text_contents()))
                    for mid in ['S5_US','S7_US','S10_US']:
                        nav('individual');sel('model',mid);click('example');page.locator('#form button[type=submit]').click();p0=page.evaluate('lastScore.p');click('f4usCopy');info='I'+mid.split('_')[0][1:];ck(mid+' source import',page.locator('#f4target').input_value()=='KR2024' and page.locator('#f4info').input_value()==info and float(raw('f4m0'))==p0)
                    nav('individual');page.locator('#I5_age_years').fill('44');click('f4usCopy');ck('stale US source blocked',page.locator('#individual').is_visible() and 'first' in text('f4usMsg'))
                    ck('native cutoffs unchanged',page.evaluate('[FIXED_US_S5,KR_CUTOFF]')==[dict((k,json.loads((web/'Approved_Reference_Thresholds.json').read_text())['thresholds'][c][k]) for k in ['P60','P80']) for c in ['US','KR']])
                ctx.close()
            finally:b.close()
        if checks and all(r['pass'] for r in checks) and len({r['name'] for r in checks})==len(checks) and not errors and not remote:rep['status']='PASS_PENDING_REVIEW'
    except Exception:rep['error']=traceback.format_exc()
    Path(a.report).write_text(json.dumps(rep,indent=2,ensure_ascii=False)+'\n');print('Research UI',rep['mode'],rep['status'],len(checks),'failed:',[r['name'] for r in checks if not r['pass']],rep.get('error',''),flush=True);return 0 if rep['status']=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
