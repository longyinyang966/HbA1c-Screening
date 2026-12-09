"""Build separate research-only web from approved evidence, never mutate original."""
import csv, html, json, re, io

def replace_once(s, old, new):
    if s.count(old)!=1: raise ValueError('Expected unique source fragment: '+old[:100])
    return s.replace(old,new,1)

def build(original, lock, csvtext):
    t=lock['thresholds']['US']; p60,p80=t['P60'],t['P80']
    if t['model_id']!='S5_US' or not 0<p60<p80<1: raise ValueError('Invalid US lock')
    rows=list(csv.DictReader(io.StringIO(csvtext)))
    if len(rows)!=48 or len({(r['target'],r['band'],r['metric']) for r in rows})!=48: raise ValueError('Invalid results')
    lookup={(r['target'],r['band'],r['metric']):r for r in rows}
    targets=[('US2015_2016','NHANES 2015–2016'),('US2017_Mar2020','NHANES 2017–March 2020'),('US2021_2023','NHANES 2021–2023')]
    def cell(target,band,metric):
        r=lookup[target,band,metric]
        if r['model_id']!='S5_US' or float(r['P60'])!=p60 or float(r['P80'])!=p80: raise ValueError('Evidence model/threshold mismatch')
        return f"{100*float(r['estimate']):.2f}% ({100*float(r['lower95']):.2f}–{100*float(r['upper95']):.2f})"
    table=''.join('<tr><th>'+label+'</th><td>'+'</td><td>'.join(cell(target,b,'observed_prevalence') for b in ['low','middle','high'])+'</td><td>'+cell(target,'high','coverage')+'</td><td>'+cell(target,'high','case_capture')+'</td></tr>' for target,label in targets)
    evidence=f'''<div id="realEvidence"><h3 style="margin-top:18px">Fixed reference strata · 真实参考风险分层</h3><p>US S5 native M0 only. NHANES 2011–2014 development reference (n=8,202), overlapping model training. Survey-weighted P60 = {100*p60:.4f}%; P80 = {100*p80:.4f}%. Equal scores at a boundary enter the higher stratum. Full precision is used for classification. 美国开发参考人群与训练重叠；仅适用于美国原始 S5 概率。</p><p>Three independent temporal evaluation cohorts (n=14,452). Survey-weighted estimates (conditional 95% CI), independently checked using R survey. Not a diagnostic threshold or a clinical testing rule. No prospective clinical validation.</p><div style="overflow-x:auto"><table id="realEvidenceTable"><thead><tr><th>Cohort</th><th>Low observed prevalence</th><th>Middle observed prevalence</th><th>High observed prevalence</th><th>High coverage</th><th>High case capture</th></tr></thead><tbody>{table}</tbody></table></div><p>Fixed probability strata do not guarantee fixed testing capacity. Low relative risk does not rule out elevated HbA1c or justify delaying indicated testing. 固定界值不等于固定容量；低相对风险不能排除 HbA1c 升高。</p><p>KR S5 thresholds are archived in the research record, but Korean inference is not implemented here. S7/S10 and recalibrated probabilities have no approved fixed strata in this prototype. 韩国模型尚未接入；S7/S10 不套用 S5 界值。</p></div>'''
    s=original
    changes=[('HbA1c 检测分诊与筛查优先级','HbA1c 筛查优先级研究演示'),('Relative to 120 synthetic examples scored by the same model; not a clinical risk classification. 仅为合成队列排序演示，不代表真实人群风险等级。','US S5: fixed weighted reference strata; S7/S10: no approved fixed bands. 仅美国 S5 提供真实参考分层。'),('Synthetic reference only; no validated clinical risk bands. 合成参考队列演示，非临床风险界值。','US S5 fixed reference strata; S7/S10 have no approved fixed bands. 非临床检测阈值。'),('Simulated capacity · 模拟容量','Independent synthetic capacity · 独立模拟容量'),('No validated absolute risk bands or clinical action cutoffs.','Reference strata for US S5 only; not clinical action cutoffs.'),('Relative score bands use synthetic examples only; not validated clinical risk categories.','US S5 uses fixed survey-weighted reference strata; synthetic allocation remains a separate demonstration, not a clinical rule.'),('Software reference fixtures only; independent original estimator replay and public release approval pending. Korean models not included.','US frozen inference verified against synthetic fixtures and original estimators. US S5 fixed reference strata evaluated in three later NHANES cohorts and independently checked using R survey. Korean inference and public release not approved.'),('The synthetic reference bands (upper 20%, next 20%, remaining 60%) are illustrative design choices, not study-derived clinical cutoffs.','Fixed US S5 reference bands are population-relative research strata, not clinical cutoffs. The capacity simulation is still unweighted and synthetic.'),('<h3 style="margin-top:18px">Clinical guidance references',''+evidence+'<h3 style="margin-top:18px">Clinical guidance references'),('grid-template-columns:60fr 20fr 20fr;','grid-template-columns:repeat(3,1fr);')]
    for a,b in changes:s=replace_once(s,a,b)
    # Retain synthetic allocation logic unchanged; fixed risk display is separate.
    js=f'''const FIXED_US_S5=Object.freeze({json.dumps({'P60':p60,'P80':p80},separators=(',',':'))});
function fixedRisk(p,mid){{if(mid!=='S5_US'||typeof p!=='number'||!Number.isFinite(p)||p<0||p>1)return null;return p<FIXED_US_S5.P60?'low':p<FIXED_US_S5.P80?'mid':'high';}}
function showRank(){{if(!lastScore)return;const r=relativeRisk(lastScore.p,lastScore.mid,Number($('individualQ').value));const b=fixedRisk(lastScore.p,lastScore.mid);const labels={{high:'Higher relative risk · 高相对风险',mid:'Intermediate relative risk · 中相对风险',low:'Lower relative risk · 低相对风险'}};$('relative').dataset.tone=b==='high'?'red':b==='mid'?'amber':b==='low'?'low':'neutral';$('relativeTitle').textContent=b?labels[b]:'No approved fixed stratum · 尚无固定参考分层';for(const [key,id] of [['low','bandLow'],['mid','bandMid'],['high','bandHigh']])$(id).classList.toggle('active',b===key);$('relativeText').textContent=b?`US S5 native M0 · NHANES 2011–2014 weighted reference (n=8,202). P60=${{(100*FIXED_US_S5.P60).toFixed(4)}}%, P80=${{(100*FIXED_US_S5.P80).toFixed(4)}}%; equality enters higher stratum. Not a clinical testing threshold. 低相对风险不等于无需检测。`:'S7/S10 probability only; S5 cutoffs do not apply. 无对应真实参考界值，不套用 S5。';$('individualSlot').textContent=(r.slot==='yes'?`Prioritized for simulated HbA1c testing · 纳入本轮模拟优先检测 (${{r.k}}/${{r.n}})` :r.slot==='no'?`Defer this simulated slot only · 暂缓本轮模拟名额 (${{r.k}}/${{r.n}})；不等于延迟临床检测。`:'Boundary tie · 名额边界并列，需人工复核。')+' Synthetic allocation only · 合成容量演示，与固定风险分层独立。';}}
'''
    pattern=r'(?m)^function showRank\(\)\{[^\n]*\}\n'
    s,n=re.subn(pattern,lambda _:js,s)
    if n!=1: raise ValueError('Unexpected showRank source')
    return s
