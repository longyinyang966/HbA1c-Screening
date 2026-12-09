"""Offline browser layout checks and actual interface captures (hypothetical examples)."""
import argparse,json,traceback
from pathlib import Path
from playwright.sync_api import sync_playwright

def main():
 p=argparse.ArgumentParser();p.add_argument('--web',required=True);p.add_argument('--out',required=True);p.add_argument('--browser-executable',required=True);p.add_argument('--container-no-sandbox',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True);checks=[];errors=[];requests=[];rep={'status':'FAIL_OR_BLOCKED','checks':checks,'page_errors':errors,'external_requests':requests}
 def ck(name,ok,detail=None):checks.append({'name':name,'pass':bool(ok),'detail':detail})
 try:
  with sync_playwright() as pw:
   b=pw.chromium.launch(executable_path=a.browser_executable,headless=True,args=['--disable-background-networking']+(['--no-sandbox'] if a.container_no_sandbox else []));rep['browser_version']=b.version
   try:
    for width in [1200,390]:
     ctx=b.new_context(viewport={'width':width,'height':950},device_scale_factor=2,offline=True,service_workers='block');pg=ctx.new_page();pg.on('pageerror',lambda e:errors.append(str(e)))
     def guard(route):requests.append(route.request.url);route.abort()
     pg.route('**/*',guard);pg.set_content((Path(a.web)/'index.html').read_text(),wait_until='load')
     for t in ['individual','korea','researchResults','capacity','workflow','evidence']:
      pg.locator(f'nav button[data-tab="{t}"]').click();ck(f'{width} {t} visible',pg.locator('#'+t).is_visible() and pg.locator('main section:not(.hide)').count()==1)
      dim=pg.evaluate('({viewport:document.documentElement.clientWidth,content:document.documentElement.scrollWidth})');ck(f'{width} {t} page width',dim['content']<=dim['viewport']+1,dim)
     pg.locator('nav button[data-tab="researchResults"]').click();pg.locator('#f4target').select_option('US2021_2023');pg.locator('#f4info').select_option('I5');pg.locator('#f4example').click();pg.locator('#f4cohort').select_option('KR2024');pg.locator('#f4q').select_option('0.2');pg.locator('#f4strategy').select_option('S5_LOCAL')
     ck(f'{width} example and capacity values',pg.locator('#f4m0').inner_text()=='30.00%' and pg.locator('#f4capture').inner_text()=='43.15%')
     if width==1200:
      pg.locator('#gRecal').screenshot(path=str(out/'Recalibration_UI.png'),animations='disabled');pg.locator('#gCapacity').screenshot(path=str(out/'Capacity_UI.png'),animations='disabled');pg.locator('nav button[data-tab="workflow"]').click();pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=str(out/'Workflow_UI.png'),animations='disabled',full_page=True);pg.locator('nav button[data-tab="individual"]').click();pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=str(out/'Website_Desktop.png'),animations='disabled')
     else:
      pg.locator('nav button[data-tab="individual"]').click();pg.evaluate('window.scrollTo(0,0)');pg.screenshot(path=str(out/'Website_Mobile.png'),animations='disabled')
     ctx.close()
   finally:b.close()
  if len(checks)==26 and all(x['pass'] for x in checks) and not errors and not requests:rep['status']='PASS_PENDING_REVIEW'
 except Exception:rep['error']=traceback.format_exc()
 (out/'Visual_Regression.json').write_text(json.dumps(rep,indent=2)+'\n');print('Visual regression:',rep['status'],len(checks),[r for r in checks if not r['pass']],rep.get('error',''),flush=True);return 0 if rep['status']=='PASS_PENDING_REVIEW' else 1
if __name__=='__main__':raise SystemExit(main())
