"""Stage41F-4: read-only frozen evidence rendering. No fitting or inference on survey records."""
import csv,json,math,hashlib
from pathlib import Path

def need(ok,msg):
    if not ok: raise RuntimeError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def dump(x):return (json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False)+'\n').encode()
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def csvrows(p):return list(csv.DictReader(Path(p).read_text(encoding='utf-8-sig').splitlines()))
def typed(rows,keys):
    out=[]
    for r in rows:
        t=dict(r)
        for k in keys:
            t[k]=float(t[k]);need(math.isfinite(t[k]),'Nonfinite historical value '+k)
        out.append(t)
    return out

def data_from(root,source,paths):
    by={Path(n).name:root/n for n in paths}
    p=typed(csvrows(by['M1_M2_Parameters.csv']),['alpha','beta','probability_clip','update_population_n'])
    v=typed(csvrows(by['Update_Validation.csv']),['n','brier','AUROC_descriptive','calibration_intercept','calibration_slope','calibration_O_over_E'])
    loss=typed(csvrows(by['Transport_Loss.csv']),['n','brier_local','brier_imported','transport_loss_imported_minus_local','lower95_design','upper95_design'])
    gain=typed(csvrows(by['Transport_Information_Gain.csv']),['local_brier_information_gain','imported_brier_information_gain','gain_transport_difference_imported_minus_local','lower95_design','upper95_design'])
    cap=typed(csvrows(by['TopK_Capture.csv']),['n_f4','capacity','actual_fraction','capture','missed','PPV','NNS','prevalence','cases_per_1000','weighted_event_fraction','baseline_random_expected_capture','delta_capture_vs_random'])
    dirs={'KR2024':('US_to_KR','KNHANES_2022_2023',8243,4369),'US2021_2023':('KR_to_US','NHANES_2015_2016',3993,4572)};infos=('I5','I7','I10')
    need(len(p)==12 and {(r['target'],r['information_set'],r['method']) for r in p}=={(t,i,m) for t in dirs for i in infos for m in ('M1','M2')},'Parameter grid')
    for r in p:
        d,u,n,_=dirs[r['target']];need(r['direction']==d and r['update_period']==u and r['update_population_n']==n and r['probability_clip']==1e-12 and r['beta']>0 and (r['method']!='M1' or r['beta']==1) and r['parameter_estimation_target_label_access']=='False','Parameter role mismatch')
    need(len(v)==18 and {(r['target'],r['information_set'],r['method']) for r in v}=={(t,i,m) for t in dirs for i in infos for m in ('M0','M1','M2')},'Validation grid')
    need(all(r['n']==dirs[r['target']][3] for r in v),'Target n mismatch')
    need(len(loss)==6 and len(gain)==6,'Transport results grid')
    targets={'KR2024':4369,'US2015_2016':3993,'US2017_Mar2020':5887,'US2021_2023':4572}
    expected={(t,s,q) for t in targets for s in ([f'S{i}_LOCAL' for i in (5,7,10)]+([f'S{i}_FOREIGN_M{m}' for i in (5,7,10) for m in range(3)] if t in dirs else [])) for q in (.1,.2,.3,.4)}
    need(len(cap)==120 and {(r['target'],r['strategy'],r['capacity']) for r in cap}==expected,'Capacity grid')
    need(all(r['n_f4']==targets[r['target']] and r['evidence']=='DESCRIPTIVE_NO_CI_FRACTIONAL_TIES' for r in cap),'Capacity provenance')
    approved=read(source/'Approved_Capacity_Web_Data.json');need(approved['source_sha256']==digest(by['TopK_Capture.csv'].read_bytes()) and len(approved['rows'])==16,'Approved capacity lineage')
    loc={(r['target'],r['capacity']):r for r in cap if r['strategy']=='S5_LOCAL'}
    for r in approved['rows']:
        need(all(r[k]==loc[r['target'],r['capacity']][k] for k in r),'Approved S5 point estimate mismatch')
    return {'parameters':p,'validation':v,'transport_loss':loss,'information_gain':gain,'capacity':cap,'source_sha256':paths,'scope':'Historical aggregate research display; no new statistical analysis. Stage33 cross-national only.'}

PANEL='''<section id="researchResults" class="panel hide"><h2>Transfer, recalibration &amp; evidence <small>跨国迁移、再校准与真实研究结果</small></h2>
<p class="notice">Research demonstration only · hypothetical scores only. M1/M2 update a FOREIGN model for the specified target; never apply to native risk strata. Measurement equivalence is not established. Do not delay indicated testing. 不用于临床决策或诊断。</p>
<h3>1 · Probability scale update (Stage 33)</h3><div class="fields"><label>Transfer direction<select id="f4target"><option value="KR2024">US → Korea 2024</option><option value="US2021_2023">Korea → US 2021–2023</option></select></label><label>Information strategy<select id="f4info"><option>I5</option><option>I7</option><option>I10</option></select></label><label>Hypothetical source M0 probability (0–1)<input id="f4p" type="number" min="0" max="1" step="any" placeholder="0.30"></label></div>
<p id="f4role" class="muted"></p><button id="f4calc" type="button">Compare M0 / M1 / M2</button> <button id="f4example" class="secondary" type="button">Load example 0.30</button><p id="f4err" role="alert"></p>
<div class="fields" aria-live="polite"><div class="result"><div class="kicker">M0 · Original</div><div id="f4m0" class="big">—</div></div><div class="result"><div class="kicker">M1 · Intercept</div><div id="f4m1" class="big">—</div></div><div class="result"><div class="kicker">M2 · Intercept + slope</div><div id="f4m2" class="big">—</div></div></div>
<p>logit(p updated) = α + β logit(clip(p, 10⁻¹², 1−10⁻¹²)). Positive β preserves ordering of the clipped score; clipping can create ties at extremes. No native S5 cutoff applied to updated scores.</p><div style="overflow:auto"><table><thead><tr><th>Method</th><th>α</th><th>β</th><th>Brier (target)</th><th>AUROC (descriptive)</th><th>Calibration intercept</th><th>Calibration slope</th><th>O/E</th></tr></thead><tbody id="f4validation"></tbody></table></div><small>Stage 33 independent target evaluation; supportive point estimates. No new inference or update-coefficient uncertainty analysis. See historical study for conditional design-based intervals.</small>
<hr><h3>2 · Information strategy &amp; cross-national transport (Stage 32)</h3><p class="muted">Same target cohort, local versus imported M0. Lower Brier is better. Gain = Brier before minus Brier after; negative gain means deterioration.</p><div style="overflow:auto"><table><thead><tr><th>Strategy</th><th>Local Brier</th><th>Foreign M0 Brier</th><th>Transport loss</th><th>95% CI (supportive)</th></tr></thead><tbody id="f4loss"></tbody></table><table><thead><tr><th>Increment</th><th>Local gain</th><th>Imported gain</th><th>Imported − local</th><th>95% CI (supportive)</th></tr></thead><tbody id="f4gain"></tbody></table></div><small>Stage 32, unadjusted supportive contrasts. No causal inference or measurement-equivalence claim.</small>
<hr><h3>3 · Real cohort capacity (Stage 35)</h3><p class="notice">Historical survey-weighted capacity results, not the synthetic allocation in the Capacity tab. Fractional ties, descriptive point estimates, no patient scheduling.</p><div class="fields"><label>Evaluation cohort<select id="f4cohort"><option value="KR2024">Korea 2024</option><option value="US2015_2016">US 2015–2016</option><option value="US2017_Mar2020">US 2017–Mar 2020</option><option value="US2021_2023">US 2021–2023</option></select></label><label>Capacity<select id="f4q"><option value="0.1">10%</option><option value="0.2" selected>20%</option><option value="0.3">30%</option><option value="0.4">40%</option></select></label><label>Strategy<select id="f4strategy"></select></label></div><p id="f4capN" class="muted"></p><div class="fields"><div class="result"><div class="kicker">Case capture</div><div id="f4capture" class="big"></div></div><div class="result"><div class="kicker">PPV</div><div id="f4ppv" class="big"></div></div><div class="result"><div class="kicker">Cases per 1,000 target population</div><div id="f4cases" class="big"></div></div><div class="result"><div class="kicker">NNS</div><div id="f4nns" class="big"></div></div></div><p id="f4random"></p><table><thead><tr><th>Matching strategy</th><th>Capture</th><th>PPV</th><th>NNS</th></tr></thead><tbody id="f4capCompare"></tbody></table><small>Foreign M0/M1/M2 available only in the two evaluated target cohorts. M0/M1/M2 have the same positive-slope ordering except numerical ties; display uses stored results, not a recalculated ranking. S5 local points independently replayed in Stage 41F-2b.</small>
<hr><p class="muted">Sources: Stage 32 Transport_Loss / Transport_Information_Gain; Stage 33 M1_M2_Parameters / Update_Validation; Stage 35 TopK_Capture. All source hashes recorded in Research_Data.json. No training, fitting, individual survey data export or new statistical experiment.</p></section>'''
SCRIPT=r'''
const F4DATA=__DATA__;
const f4=id=>document.getElementById(id),f4pct=p=>(100*p).toFixed(2)+'%',f4dec=(p,n=6)=>p.toFixed(n);
function f4update(t,i,m,p){if(!Number.isFinite(p)||p<0||p>1)throw Error('Probability must be finite in [0,1]');if(m==='M0')return p;const r=F4DATA.parameters.find(r=>r.target===t&&r.information_set===i&&r.method===m);if(!r)throw Error('No matching frozen parameter');const c=Math.max(r.probability_clip,Math.min(1-r.probability_clip,p)),z=r.alpha+r.beta*(Math.log(c)-Math.log1p(-c));return z>=0?1/(1+Math.exp(-z)):Math.exp(z)/(1+Math.exp(z));}
function f4table(id,rows){const el=f4(id);el.replaceChildren();for(const row of rows){const tr=document.createElement('tr');for(const v of row){const td=document.createElement('td');td.textContent=String(v);tr.append(td)}el.append(tr)}}
function f4clear(){for(const m of [0,1,2]){f4('f4m'+m).textContent='—';delete f4('f4m'+m).dataset.raw}f4('f4err').textContent=''}
function f4refresh(){f4clear();const t=f4('f4target').value,i=f4('f4info').value,p=F4DATA.parameters.find(r=>r.target===t&&r.information_set===i);f4('f4role').textContent=(t==='KR2024'?'US Stage24 M03 → Korean target. ':'Korea Stage17 M29/M24/M29 → US target. ')+'Independent update: '+p.update_period+' (n='+p.update_population_n+'); evaluation: '+t+'. Source score demonstration only.';f4table('f4validation',F4DATA.validation.filter(r=>r.target===t&&r.information_set===i).map(r=>{const a=F4DATA.parameters.find(x=>x.target===t&&x.information_set===i&&x.method===r.method);return [r.method,a?f4dec(a.alpha):'0',a?f4dec(a.beta):'1',f4dec(r.brier),f4dec(r.AUROC_descriptive),f4dec(r.calibration_intercept),f4dec(r.calibration_slope),f4dec(r.calibration_O_over_E)]}));f4table('f4loss',F4DATA.transport_loss.filter(r=>r.target===t).map(r=>[r.information_set,f4dec(r.brier_local),f4dec(r.brier_imported),f4dec(r.transport_loss_imported_minus_local),f4dec(r.lower95_design)+' to '+f4dec(r.upper95_design)]));f4table('f4gain',F4DATA.information_gain.filter(r=>r.target===t).map(r=>[r.information_increment,f4dec(r.local_brier_information_gain),f4dec(r.imported_brier_information_gain),f4dec(r.gain_transport_difference_imported_minus_local),f4dec(r.lower95_design)+' to '+f4dec(r.upper95_design)]));}
function f4calculate(){f4clear();try{if(f4('f4p').value.trim()==='')throw Error('Enter a hypothetical source score');const p=Number(f4('f4p').value),t=f4('f4target').value,i=f4('f4info').value;for(const m of [0,1,2]){const y=f4update(t,i,'M'+m,p);f4('f4m'+m).textContent=f4pct(y);f4('f4m'+m).dataset.raw=String(y)}}catch(e){f4clear();f4('f4err').textContent=e.message}}
function f4resetSelection(){f4('f4p').value='';f4refresh()}
function f4capOptions(){const t=f4('f4cohort').value,e=f4('f4strategy'),old=e.value;e.replaceChildren();for(const s of [...new Set(F4DATA.capacity.filter(r=>r.target===t).map(r=>r.strategy))])e.add(new Option(s,s));e.value=Array.from(e.options).some(o=>o.value===old)?old:'S5_LOCAL';f4cap()}
function f4cap(){const t=f4('f4cohort').value,q=Number(f4('f4q').value),s=f4('f4strategy').value,r=F4DATA.capacity.find(r=>r.target===t&&r.capacity===q&&r.strategy===s);if(!r)throw Error('No stored capacity row');f4('f4capN').textContent='F4 n='+r.n_f4+'; '+s+'; actual weighted fraction '+f4pct(r.actual_fraction);for(const [id,k,fn] of [['f4capture','capture',f4pct],['f4ppv','PPV',f4pct],['f4cases','cases_per_1000',v=>v.toFixed(2)],['f4nns','NNS',v=>v.toFixed(2)]]){f4(id).textContent=fn(r[k]);f4(id).dataset.raw=String(r[k])}f4('f4random').textContent='Random expected capture: '+f4pct(r.baseline_random_expected_capture)+'; difference: '+(100*r.delta_capture_vs_random).toFixed(2)+' percentage points.';const base=s.split('_')[0];f4table('f4capCompare',F4DATA.capacity.filter(x=>x.target===t&&x.capacity===q&&x.strategy.startsWith(base+'_')).map(x=>[x.strategy,f4pct(x.capture),f4pct(x.PPV),x.NNS.toFixed(2)]))}
function f4import(country){let mid,p;if(country==='US'){if(lastScore){mid=lastScore.mid;p=lastScore.p}}else{mid=f4('krModel').value;const raw=f4('krProb').dataset.raw;if(raw!==undefined)p=Number(raw)}if(!Number.isFinite(p)||p<0||p>1){f4(country==='US'?'f4usMsg':'f4krMsg').textContent='Calculate a current hypothetical M0 score first.';return}document.querySelector('nav button[data-tab="researchResults"]').click();f4('f4target').value=country==='US'?'KR2024':'US2021_2023';f4('f4info').value='I'+mid.split('_')[0].slice(1);f4refresh();f4('f4p').value=String(p);f4calculate()}
f4('f4target').onchange=f4resetSelection;f4('f4info').onchange=f4resetSelection;f4('f4p').oninput=f4clear;f4('f4calc').onclick=f4calculate;f4('f4example').onclick=()=>{f4('f4p').value='0.30';f4calculate()};f4('f4cohort').onchange=f4capOptions;f4('f4q').onchange=f4cap;f4('f4strategy').onchange=f4cap;f4('f4usCopy').onclick=()=>f4import('US');f4('f4krCopy').onclick=()=>f4import('KR');
const f4nav=document.querySelector('nav button[data-tab="researchResults"]');f4nav.onclick=()=>{document.querySelectorAll('nav button').forEach(v=>v.setAttribute('aria-selected',String(v===f4nav)));document.querySelectorAll('main section').forEach(s=>s.classList.toggle('hide',s.id!=='researchResults'));krReset();f4resetSelection()};document.querySelectorAll('nav button:not([data-tab="researchResults"])').forEach(b=>b.addEventListener('click',()=>{f4('f4p').value='';f4clear()}));f4refresh();f4capOptions();
'''

def render(before,data):
    s=before.decode('utf-8');need(s.count('</nav>')==1 and s.count('</main>')==1 and s.count('</script></body></html>')==1,'Source HTML layout')
    s=s.replace('</nav>','<button data-tab="researchResults" aria-selected="false">06 Research results · 研究结果</button></nav>',1)
    for sid,country in [('individual','us'),('korea','kr')]:
        start=s.index('<section id="'+sid+'"');end=s.index('</section>',start)
        s=s[:end]+f'<p><button type="button" class="secondary" id="f4{country}Copy">Use current M0 score in hypothetical transfer demonstration</button> <small id="f4{country}Msg">Source-scale illustration only; not validation on target measurements.</small></p>'+s[end:]
    s=s.replace('</main>',PANEL+'</main>',1)
    payload=json.dumps(data,ensure_ascii=False,allow_nan=False,separators=(',',':')).replace('<','\\u003c')
    s=s.replace('</script></body></html>',SCRIPT.replace('__DATA__',payload)+'</script></body></html>',1)
    return s.encode('utf-8')

def build(root,source,dest,paths,approval_sha):
    data=data_from(root,source,paths);files={p.name:p.read_bytes() for p in source.iterdir() if p.is_file()};before=files['index.html'];files['index.html']=render(before,data);files['Research_Data.json']=dump(data)
    bm=read(source/'Web_Build_Manifest.json');bm['source_html_sha256']=digest(before);bm['stage41f3_approval_sha256']=approval_sha;bm['stage41f4_scope']='Frozen aggregate presentation and scalar probability transform only';bm['files_sha256']={n:digest(b) for n,b in sorted(files.items()) if n!='Web_Build_Manifest.json'};files['Web_Build_Manifest.json']=dump(bm)
    need(json.loads(files['Web_Build_Manifest.json'])==bm,'Manifest serialization');return files
