/* Separate English presentation layer. Original script is byte-identical. */
(()=>{
'use strict';
const E=id=>document.getElementById(id), CJK=/[\u3400-\u9fff]/;
const exact={
'HbA1c 筛查优先级研究演示':'',
'RESEARCH ONLY · 未批准临床使用或公开发布':'RESEARCH ONLY · No clinical or public release',
'同期 HbA1c 升高估计。Not locally recalibrated. Reference strata for US S5 only; not clinical action cutoffs.':'Estimate of concurrent elevated HbA1c. Not locally recalibrated. Reference strata for US S5 only; not clinical action cutoffs.',
'急症症状优先于任何模型结果。For a real emergency, seek emergency care immediately; do not wait for HbA1c screening.':'Emergency symptoms take precedence over any model output. For a real emergency, seek emergency care immediately; do not wait for HbA1c screening.',
'未获当前名额不等于无需检测。Clinical indications take priority.':'Not allocated does not mean no testing. Clinical indications take priority.',
'当前收缩压（选填，mmHg）':'','当前舒张压（选填，mmHg）':'',
'韩国冻结模型推理':'','跨国迁移、再校准与真实研究结果':'','个体概率估计':'','固定容量筛查演示':'','拟议临床工作流':'',
};
function english(s){
 const t=s.trim(); if(Object.hasOwn(exact,t))return exact[t];
 if(!CJK.test(s))return s;
 if(t.startsWith('Prioritized for simulated HbA1c testing'))return 'Prioritized for simulated HbA1c testing '+(t.match(/\(\d+\/\d+\)/)||[''])[0]+'. Synthetic allocation only; independent of reference strata.';
 if(t.startsWith('Defer this simulated slot only'))return 'Defer this simulated slot only '+(t.match(/\(\d+\/\d+\)/)||[''])[0]+'. Do not defer indicated clinical testing. Synthetic allocation only; independent of reference strata.';
 if(t.startsWith('Boundary tie'))return 'Boundary tie; manual review required. Synthetic allocation only; independent of reference strata.';
 if(/^[\u3400-\u9fff]/.test(t)&&t.includes(' · ')){let a=t.split(' · ').slice(1).join(' · ');if(!CJK.test(a))return a;}
 // All bilingual labels in the pinned original contain an English equivalent.
 const i=s.search(CJK); let a=s.slice(0,i).replace(/[\s/·—]+$/,'');
 if(!a.trim()||a.trim()==='HbA1c')return '';
 if(a.endsWith('(default'))a+=')';
 return a;
}
function cleanNode(n){if(n.nodeType===3){if(n.parentElement?.closest('script,style,pre,#figure7view'))return;if(CJK.test(n.data)){let v=english(n.data);if(v!==n.data)n.data=v;}return;}
 if(n.nodeType!==1||n.matches('script,style,pre,#figure7view'))return;
 for(const k of ['placeholder','title','aria-label'])if(n.hasAttribute(k)&&CJK.test(n.getAttribute(k)))n.setAttribute(k,english(n.getAttribute(k)));
 for(const c of n.childNodes)cleanNode(c);
}
function txt(id){return E(id).textContent.trim()}
function value(id){return E(id).value}
function label(id){let e=E(id);return e.selectedOptions[0].textContent.trim()}
function el(tag,cls,text){let x=document.createElement(tag);if(cls)x.className=cls;if(text!==undefined)x.textContent=String(text);return x;}
function append(p,...children){p.append(...children);return p;}
// Correct stale display prose only. Withhold the unresolved external reference-stratum table from the overlay.
const ev=E('evidence');
const table=ev.querySelector('table');
const rows=[['Development populations','NHANES 2011–2014 (n=8,202); KNHANES 2022–2023 (n=8,243).'],['Frozen models','US S5/S7/S10: elastic net logistic regression. Korean S5/S10: AutoGluon; S7: FT-Transformer.'],['Model execution','US: original preprocessing and fitted coefficients in the browser. Korea: original frozen prediction pipelines through the local Python service.'],['Probability scales','Native M0 estimates; separate cross-national M1/M2 updates using previously estimated parameters for the specified target.'],['Verification','Historical numerical verification and software tests are reported in Table S9. This independent presentation overlay requires separate verification; clinical effectiveness has not been evaluated.']];
const body=el('tbody');for(const [k,v] of rows)body.append(append(el('tr'),el('th','',k),el('td','',v)));table.replaceChildren(body);
const re=E('realEvidence');re.replaceChildren(el('h3','','Native S5 reference strata'),el('p','','Country-specific survey-weighted development-population percentiles. These populations overlap model training. Equal scores at a boundary enter the higher stratum; classification uses full precision.'));
const rt=el('table'),rbody=el('tbody');for(const [k,p60,p80] of [['Development reference','P60','P80'],['NHANES 2011–2014',f4pct(FIXED_US_S5.P60),f4pct(FIXED_US_S5.P80)],['KNHANES 2022–2023',f4pct(KR_CUTOFF.P60),f4pct(KR_CUTOFF.P80)]])rbody.append(append(el('tr'),el('th','',k),el('td','',p60),el('td','',p80)));rt.append(rbody);re.append(rt,el('p','','Applies only to native S5 (M0). S7/S10 and recalibrated probabilities have no fixed reference bands in this prototype. These strata are not clinical testing thresholds and do not guarantee a fixed testing capacity.'),el('p','','External estimates for these fixed reference strata are omitted from this display because consistency with the corrected US 2021–2023 survey frame has not been established. Historical capacity results are presented separately.'));
for(const n of E('korea').querySelectorAll('.stack p,.stack div')){if(n.children.length===0&&n.textContent.includes('Real historical capacity summaries will be integrated separately.'))n.textContent=n.textContent.replace('Real historical capacity summaries will be integrated separately.','Historical cohort capacity results are presented separately in Research results.');}
// Rename display headings; keep all underlying data and function identifiers.
const replacements={'1 · Probability scale update (Stage 33)':'1 · Cross-national probability recalibration','2 · Information strategy & cross-national transport (Stage 32)':'2 · Information strategy and cross-national transport','3 · Real cohort capacity (Stage 35)':'3 · Historical cohort screening at fixed capacity'};
for(const h of E('researchResults').querySelectorAll('h3'))if(replacements[h.textContent.trim()])h.textContent=replacements[h.textContent.trim()];
cleanNode(document.body);
const observer=new MutationObserver(records=>{for(const r of records){if(r.type==='characterData')cleanNode(r.target);else if(r.type==='attributes')cleanNode(r.target);else for(const n of r.addedNodes)cleanNode(n);}});
observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['placeholder','title','aria-label']});
// A dedicated read-only display, populated by the existing UI's real outputs. No new model calculations.
const tools=el('div');tools.id='paperTools';const run=el('button','','Run Figure 7 demonstration');run.type='button';const back=el('button','secondary','Return to full interface');back.type='button';back.hidden=true;const status=el('small','','English presentation view · uses the existing local service and frozen hypothetical examples.');tools.append(run,back,status);document.querySelector('nav').after(tools);
const view=el('div');view.id='figure7view';view.setAttribute('aria-label','Live research demonstration');tools.after(view);
let busy=false; window.figure7Evidence=null;
const nav=tab=>document.querySelector(`nav button[data-tab="${tab}"]`).click();
function setSelect(id,v){E(id).value=v; if(E(id).value!==v)throw Error('Unknown selection: '+id);E(id).dispatchEvent(new Event('change',{bubbles:true}));}
const predictors=['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker'];
const names=['Age (years)','Recorded sex','BMI (kg/m²)','Waist (cm)','Current smoking'];
function snapshot(kr){let prefix=kr?'kr_':'', p=txt(kr?'krProb':'prob'), band=english(txt(kr?'krBand':'relativeTitle'));if(!/^\d+\.\d{2}%$/.test(p)||!band.includes('relative risk'))throw Error('Native example not calculated');let inputs={};for(const f of predictors)inputs[f]=Number(value(prefix+f));return {model:value(kr?'krModel':'model'),inputs,display:p,raw:kr?Number(E('krProb').dataset.raw):lastScore.p,band,reference:kr?'KNHANES 2022–2023':'NHANES 2011–2014',p60:kr?KR_CUTOFF.P60:FIXED_US_S5.P60,p80:kr?KR_CUTOFF.P80:FIXED_US_S5.P80};}
async function waitKR(){const deadline=Date.now()+180000;while(Date.now()<deadline){if(txt('krError'))throw Error(txt('krError'));if(E('krProb').dataset.raw!==undefined&&!E('krCalculate').disabled)return;await new Promise(r=>setTimeout(r,80));}throw Error('Korean model did not return in time');}
function card(label,v){return append(el('div','paper-result'),el('div','paper-label',label),el('div','paper-number',v));}
function panel(letter,title,sub){return append(el('article','paper-panel'),append(el('h3','paper-title'),el('span','paper-letter',letter),document.createTextNode(title)),el('p','paper-sub',sub));}
function native(letter,title,model,s,i){const p=panel(letter,title,`Hypothetical profile ${i} · ${model}`),dl=el('dl','paper-input');for(let j=0;j<predictors.length;j++){let v=s.inputs[predictors[j]];if(j===1)v=v===0?'Male':'Female';if(j===4)v=v===0?'No':'Yes';dl.append(append(el('div'),el('dt','',names[j]),el('dd','',v)));}const result=card('Predicted probability (native M0)',s.display);result.append(el('p','paper-note','Concurrent HbA1c ≥ 5.7%'));const stack=el('div');stack.append(result,append(el('div','paper-band'),el('strong','',s.band),el('div','paper-note',`${s.reference} reference`),el('div','paper-note',`P60 ${f4pct(s.p60)} · P80 ${f4pct(s.p80)}`)));p.append(append(el('div','paper-native'),dl,stack));return p;}
function show(s){const grid=el('div','paper-grid');grid.append(native('A','US native S5 prediction','Elastic net logistic regression',s.us,1),native('B','Korean native S5 prediction','AutoGluon',s.kr,2));const c=panel('C','Cross-national recalibration','US → Korea 2024 · S5 · hypothetical source probability 0.30');c.append(append(el('div','paper-metrics'),card('M0 · Original',s.recal.display[0]),card('M1 · Intercept only',s.recal.display[1]),card('M2 · Intercept and slope',s.recal.display[2])));const vt=el('table','paper-validation');const vh=el('thead'),vb=el('tbody');vh.append(append(el('tr'),...['Method','Target Brier score','AUROC (descriptive)'].map(v=>el('th','',v))));for(const r of s.recal.validation)vb.append(append(el('tr'),...r.map(v=>el('td','',v))));vt.append(vh,vb);c.append(vt,el('p','paper-note','Previously estimated update parameters; positive slopes preserve ordering of the clipped score. Target performance is separate from the hypothetical probability.'));const d=panel('D','Capacity-constrained screening','KNHANES 2024 · Native S5 · 20% testing capacity');d.append(append(el('div','paper-metrics capacity'),...['Case capture','Positive predictive value','Cases per 1,000 target population','Number needed to screen'].map((x,i)=>card(x,s.capacity.display[i]))),el('p','paper-note',`Historical survey-weighted evaluation (n = ${s.capacity.n.toLocaleString('en-US')}). ${s.capacity.random}`));grid.append(c,d);view.replaceChildren(grid,el('div','paper-bottom','Research demonstration only. A–B use different hypothetical profiles; their probabilities are not a direct cross-country comparison. Reference strata are not clinical testing thresholds. C uses a hypothetical score; D reports cohort-level results. No clinical validation or public release.'));document.body.classList.add('figure7-active');back.hidden=false;status.textContent='Live demonstration completed using original model execution and stored evaluation results.';}
window.runFigure7=async()=>{if(busy)throw Error('Demonstration already running');busy=true;run.disabled=true;window.figure7Evidence=null;document.body.classList.remove('figure7-active');try{
 status.textContent='Running the frozen US hypothetical example…';nav('individual');setSelect('model','S5_US');E('example').click();E('form').requestSubmit();const us=snapshot(false);
 status.textContent='Running the frozen Korean hypothetical example via the local service…';nav('korea');setSelect('krModel','S5_KR');E('krExample').click();E('krForm').requestSubmit();await waitKR();const kr=snapshot(true);
 nav('researchResults');setSelect('f4target','KR2024');setSelect('f4info','I5');E('f4example').click();const mids=['f4m0','f4m1','f4m2'];const recal={target:value('f4target'),strategy:value('f4info'),source:Number(value('f4p')),display:mids.map(txt),raw:mids.map(id=>Number(E(id).dataset.raw)),validation:[...E('f4validation').rows].map(r=>[0,3,4].map(i=>r.cells[i].textContent.trim()))};
 setSelect('f4cohort','KR2024');setSelect('f4q','0.2');setSelect('f4strategy','S5_LOCAL');const ids=['f4capture','f4ppv','f4cases','f4nns'];const capacity={target:value('f4cohort'),strategy:value('f4strategy'),fraction:Number(value('f4q')),n:Number(txt('f4capN').match(/n=(\d+)/)[1]),display:ids.map(txt),raw:ids.map(id=>Number(E(id).dataset.raw)),random:txt('f4random')};
 if(!recal.raw.every(Number.isFinite)||!capacity.raw.every(Number.isFinite))throw Error('Incomplete research outputs');const evidence={us,kr,recal,capacity};show(evidence);window.figure7Evidence=evidence;return evidence;
 }catch(err){status.textContent='Demonstration stopped: '+err.message;throw err;}finally{busy=false;run.disabled=false;}};
run.onclick=()=>window.runFigure7().catch(()=>{});back.onclick=()=>{document.body.classList.remove('figure7-active');back.hidden=true;status.textContent='English presentation view · original full interface.';};
})();
