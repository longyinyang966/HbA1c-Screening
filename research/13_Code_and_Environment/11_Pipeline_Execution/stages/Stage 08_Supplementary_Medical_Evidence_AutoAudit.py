#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage08 supplement: non-destructive, reproducible medical-method evidence collector.

Commands:
  run --project-root PROJECT [--offline] [--timeout 12]
  verify --package OUTPUT_DIRECTORY

Safety: read only signed Stage08 registry, metadata, original code and its OFFICIAL
reference cache; optionally fetch HTTPS public methods documents. Never open any
participant-level file, including Korea 2024 outcomes. Never edit a signed output.
Auto evidence is NOT an expert certification of clinical measurement equivalence.
No third-party Python packages are needed. Python >= 3.9.
"""
from __future__ import annotations
import argparse
import csv
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import importlib.util
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.request
from urllib.parse import urlparse
import zipfile

BASE_OUT = Path('03_Joint_Data_Harmonization/08_Measurement_Equivalence/Outputs')
BASE_QC = Path('14_Quality_Control_and_Audit/Stage08')
BASE_SCRIPT = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
OUTPUT_VERSION = 'Supplementary_Medical_Evidence_AutoAudit_V1.0'

CONCEPT_LABELS = {'AGE':'年龄','SEX':'性别','BMI':'BMI','WAIST':'腰围','SMOKING':'吸烟',
 'EDUCATION':'教育','HTN_DIAG':'高血压诊断史','SBP':'收缩压','DBP':'舒张压',
 'SEDENTARY':'久坐','HBA1C':'HbA1c结局'}
CONCEPT_STAGE = {'AGE':'Stage04','SEX':'Stage04','BMI':'Stage04','WAIST':'Stage04',
 'SMOKING':'Stage04','EDUCATION':'Stage05','HTN_DIAG':'Stage05',
 'SBP':'Stage06','DBP':'Stage06','SEDENTARY':'Stage06','HBA1C':'Stage02'}
CONCEPT_ORDER = list(CONCEPT_LABELS)

# Source/claim registry is a prospectively identified search set, NOT a claim
# that documents were already downloaded or that all claims are verified.
SOURCES = [
 ('E01','HBA1C','CDC 2021-2023 glycohemoglobin bridge',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/GHB_L.htm',
  ['No Correction Needed','D-100','201'],
  '支持美国2021–2023调查期内G8/D-100比较；不证明美韩互换或所有早期周期等价'),
 ('E02','HBA1C','CDC 2017-March2020 glycohemoglobin methods',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/P_GHB.htm',
  ['secondary method','instrument change'],
  '涉及美国预疫情周期二次测定仪器变化；需解释实际影响和桥接范围'),
 ('E03','SBP;DBP','CDC 2017-2018 BP methods comparison',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/BPXO_J.htm',
  ['methodology study','oscillometric'],
  '2017–2018双协议对照，不直接提供韩国血压校正参数'),
 ('E04','SBP;DBP','CDC 2017-March2020 BP protocol',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/P_BPXO.htm',
  ['Auscultatory','2017-2018'],
  '美国中期示波法血压采集说明'),
 ('E05','SBP;DBP','CDC 2021-2023 BP protocol',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/BPXO_L.htm',
  ['oscillometric','auscultatory'],
  '美国后期测量说明，不保证两国读数聚合方式相同'),
 ('E06','SEDENTARY','CDC 2021-2023 PAD680 questionnaire',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/PAQ_L.htm',
  ['PAD680','probes'],
  'CDC指出询问提示改变可能影响跨期报告的久坐时长'),
 ('E07','SEDENTARY','CDC 2017-March2020 PAD680 questionnaire',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2017/DataFiles/P_PAQ.htm',
  ['PAD680','sitting'],
  '用于核对PAD680原始问题、例示与有效范围'),
 ('E08','AGE','CDC 2021-2023 demographics and topcoding',
  'https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/2021/DataFiles/DEMO_L.htm',
  ['RIDAGEYR','top-coded'],
  '美国公开年龄高龄截顶证据，不证明韩国年龄规则相同'),
 ('E09','SBP;DBP','Peer-reviewed NHANES BP difference method example',
  'https://pmc.ncbi.nlm.nih.gov/articles/PMC9370255/',
  ['1.5','1.3','oscillometric'],
  '作者采用的桥接敏感性示例；其修正系数不得未经验证套用韩国'),
 ('E10','ALL','Cross-source harmonization methods paper',
  'https://www.nature.com/articles/s41597-024-02956-3',
  ['harmonization','data'],
  '一般数据协调方法学；不提供本研究特定的测量等价证明'),
 ('E11','ALL','TRIPOD+AI reporting guidance',
  'https://www.bmj.com/content/385/bmj-2023-078378',
  ['TRIPOD','prediction'],
  '透明报告标准；不构成具体测量校正公式的依据'),
 ('E12','ALL','US-Korea diabetes screening comparison',
  'https://pmc.ncbi.nlm.nih.gov/articles/PMC8987693/',
  ['NHANES','KNHANES'],
  '可参考跨国变量操作定义，须核对研究年份与研究结局'),
]

RISK_ACTIONS = {
 'AGE':'官方公开年龄截顶审查；共同年龄范围敏感性须另立估计总体',
 'SEX':'核对公开二分类的采集含义与编码；不默认两国采集方法一致',
 'BMI':'核对测量与计算规范；不要把单位相同当作仪器一致',
 'WAIST':'核对美韩腰围解剖测量点；无同构桥接则去腰围独立重训',
 'SMOKING':'核对100支定义、当前吸烟频率和问卷跳题；不可将缺失当否定',
 'EDUCATION':'逐项核对教育分类；粗分组或去教育仅作另行登记的重训敏感性',
 'HTN_DIAG':'核对告知主体和既往诊断问法；必要时去此变量重训',
 'SBP':'核对设备、读数与聚合；只有在合适桥接证据支持时才测试转换',
 'DBP':'核对设备、读数与聚合；只有在合适桥接证据支持时才测试转换',
 'SEDENTARY':'核对问卷与提示；I9去久坐另立重训，不能自动消除其他C级风险',
 'HBA1C':'核查仪器、可追溯性及桥接适用范围；不随意更改5.7%阈值',
}
EXTERNAL_BY_CONCEPT = {
 'AGE':'E08', 'SEX':'', 'BMI':'', 'WAIST':'', 'SMOKING':'',
 'EDUCATION':'E12','HTN_DIAG':'E12','SBP':'E03;E04;E05;E09',
 'DBP':'E03;E04;E05;E09', 'SEDENTARY':'E06;E07',
 'HBA1C':'E01;E02'
}


def utc_now():
    return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')


def digest_bytes(b):
    return hashlib.sha256(b).hexdigest()


def digest_file(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for chunk in iter(lambda: f.read(1024*1024), b''):
            h.update(chunk)
    return h.hexdigest()


def jread(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def csvread(path):
    with Path(path).open('r',encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def csvwrite(path,rows,keys):
    with Path(path).open('x',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=keys,extrasaction='ignore');w.writeheader();w.writerows(rows)


def jwrite(path,obj):
    Path(path).write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')


def is_valid_sha(v):
    return isinstance(v,str) and re.fullmatch('[0-9a-fA-F]{64}',v) is not None


def original_location(root,p):
    """Only resolve files *within* this project, never outside it."""
    s=str(p).replace('\\','/')
    marker=root.name+'/'
    if marker not in s:
        return None
    rel=s.split(marker,1)[1]
    candidate=(root/rel).resolve()
    if not candidate.is_relative_to(root.resolve()):
        return None
    return candidate


class HTMLText(HTMLParser):
    def __init__(self): super().__init__();self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','noscript'):self.skip+=1
        if tag in ('p','div','tr','li','h2','h3','h4','br'):self.parts.append(' ')
    def handle_endtag(self,tag):
        if tag in ('script','style','noscript') and self.skip:self.skip-=1
        if tag in ('p','div','tr','li','h2','h3','h4'):self.parts.append(' ')
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)


def clean_html(b):
    txt=b.decode('utf-8','replace')
    h=HTMLText();h.feed(txt)
    return re.sub(r'\s+',' ',' '.join(h.parts)).strip()


def safe_excerpt(text,term,limit=120):
    # Small locating excerpt, not an equivalence assertion; bounded copyright snippet.
    m=re.search(re.escape(term),text,re.I)
    if not m:return ''
    start=max(0,m.start()-30)
    return text[start:min(len(text),m.end()+min(54,limit))][:limit]


def download_https(url,timeout):
    """TLS-verified, only predeclared publisher hosts. System curl fallback."""
    def permitted(s):
        u=urlparse(s)
        host=(u.hostname or '').lower()
        return u.scheme=='https' and (host=='wwwn.cdc.gov' or host=='www.cdc.gov' or
          host=='pmc.ncbi.nlm.nih.gov' or host=='www.nature.com' or host=='nature.com' or
          host=='www.bmj.com' or host=='bmj.com')
    if not permitted(url):return None,'REJECTED_HOST',''
    try:
        req=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0 (Academic Measurement Evidence Archiver)'})
        with urllib.request.urlopen(req,timeout=timeout) as res:
            final=res.url
            ct=res.headers.get('Content-Type','')
            if not permitted(final):return None,'UNTRUSTED_REDIRECT',final
            data=res.read(5_000_001)
        if 1500<=len(data)<=5_000_000 and ('html' in ct.lower() or b'<html' in data[:2000].lower()):
            return data,'HTTPS_FETCH_OK',final
        return None,'UNRECOGNIZED_CONTENT',final
    except Exception as e:
        reason=f'PYTHON_{type(e).__name__}'
    if shutil.which('curl'):
        try:
            cp=subprocess.run(['curl','-f','-sS','-L','--max-redirs','4',
               '--proto','=https','--proto-redir','=https',
               '--connect-timeout',str(min(timeout,12)),'--max-time',str(timeout+8),
               '-A','Mozilla/5.0 (Academic Measurement Evidence Archiver)',
               '-w','\n__AUDIT_URL__%{url_effective}',url],capture_output=True,timeout=timeout+14)
            if cp.returncode==0 and b'\n__AUDIT_URL__' in cp.stdout:
                data,eff=cp.stdout.rsplit(b'\n__AUDIT_URL__',1)
                final=eff.decode('utf-8','replace')
                if permitted(final) and 1500<=len(data)<=5_000_000 and b'<html' in data[:3000].lower():
                    return data,'CURL_TLS_FETCH_OK',final
                return None,'CURL_UNRECOGNIZED_OR_REDIRECT',final
            return None,f'CURL_EXIT_{cp.returncode}',url
        except Exception as e:
            return None,f'CURL_{type(e).__name__}',url
    return None,reason,url


def locate_scripts(root):
    stagebase=root/BASE_SCRIPT
    found={}
    for k,needle in [('Stage02','02'),('Stage04','04'),('Stage05','05'),('Stage06','06')]:
        choices=sorted(stagebase.glob('Stage '+needle+'*.py'))
        if len(choices)!=1:
            choices=sorted(p for p in stagebase.glob('*.py') if re.search(r'Stage[ _-]*'+needle+r'(?=[_ \-])',p.name,re.I))
        if len(choices)==1:found[k]=choices[0]
    return found


def first_matching_code(file, fields, max_lines=4):
    if not file or not file.is_file():return '', '', 'SCRIPT_NOT_LOCATED'
    lines=file.read_text(encoding='utf-8',errors='replace').splitlines()
    needles=[x for x in fields if len(x)>=3]
    hits=[(i+1,l.strip()) for i,l in enumerate(lines)
          if any(re.search(r'(?<![A-Za-z0-9_])'+re.escape(x)+r'(?![A-Za-z0-9_])',l,re.I) for x in needles)]
    if not hits:return '', '', 'FIELD_NOT_FOUND_IN_CODE_TEXT'
    indices=';'.join(str(n) for n,_ in hits[:max_lines])
    return indices,' | '.join(t[:110] for _,t in hits[:max_lines])[:400],'CODE_FIELD_TEXT_MATCH_ONLY'


def local_source_lookup(root, signed, report):
    """Check signed original input files by byte hash, no row-level parsing."""
    rows=[];compromised=[]
    for orig,expected in sorted(signed['manifest'].get('inputs',{}).items()):
        p=original_location(root,orig)
        if not is_valid_sha(expected):state='BAD_EXPECTED_HASH';actual=''
        elif p is None:state='PATH_NOT_IN_PROJECT';actual=''
        elif not p.is_file():state='INPUT_FILE_MISSING';actual=''
        else:
            actual=digest_file(p)
            state='PASS' if actual==expected else 'HASH_MISMATCH'
        if state=='HASH_MISMATCH':compromised.append(str(p))
        rows.append({'signed_input':orig,'resolved_local_path':str(p) if p else '',
            'expected_sha256':expected,'actual_sha256':actual,'verification':state})
    csvwrite(report/'Signed_Inputs_Hash_Audit.csv',rows,list(rows[0]))
    return Counter(r['verification'] for r in rows),compromised


def verify_originals(root):
    approvals=sorted((root/BASE_QC/'Approvals').glob('Stage08_*/Stage08_Scientific_Freeze_APPROVED.json'))
    if len(approvals)!=1:
        raise RuntimeError('Need exactly one Stage08 signed approval; found '+str(len(approvals)))
    ap=approvals[0];runid=ap.parent.name
    mf=root/BASE_OUT/runid/'Stage08_Manifest.json'
    if not mf.is_file():raise FileNotFoundError('Signed Stage08 Manifest missing: '+str(mf))
    approval=jread(ap);manifest=jread(mf)
    checks={
        'run_id_matches':approval.get('run_id')==runid,
        'approval_status_with_limits':approval.get('status')=='SCIENTIFIC_METHOD_FREEZE_WITH_LIMITS_PASS',
        'manifest_actual_sha256':digest_file(mf)==approval.get('stage08_manifest_sha256'),
        'signed_output_registry_matches':manifest.get('outputs')==approval.get('stage08_output_sha256'),
        'signed_code_registry_matches':manifest.get('stage08_code_sha256')==approval.get('stage08_script_sha256'),
        'upstream_hash_declarations_match':manifest.get('upstream_approval_hashes')==approval.get('stage08_upstream_approval_hashes'),
        'i9_hash_registry_matches':approval.get('stage08_i9_contract_sha256')==next(
           (v for k,v in manifest.get('outputs',{}).items() if k.endswith('I9_Sensitivity_Contract.json')),None),
    }
    paths={};outrows=[]
    for signedpath,expected in sorted(manifest.get('outputs',{}).items()):
        name=Path(signedpath).name
        p=(root/BASE_OUT/runid/name)
        if not is_valid_sha(expected):state='INVALID_EXPECTED_SHA';actual=''
        elif not p.is_file():state='MISSING';actual=''
        else:
            actual=digest_file(p)
            state='PASS' if actual==expected else 'HASH_MISMATCH'
        paths[name]=p
        outrows.append({'file':name,'expected_sha256':expected,'actual_sha256':actual,'verification':state})
    code=root/BASE_SCRIPT/'stage08.py'
    codehash=digest_file(code) if code.is_file() else ''
    checks['signed_stage08_script_bytes']=bool(codehash and codehash==approval.get('stage08_script_sha256'))
    checks['all_signed_output_files_sha256']=bool(outrows and all(r['verification']=='PASS' for r in outrows))
    for essential in ('Information_Set_Gates.csv','Directional_Equivalence_Grades.csv','Measurement_Equivalence_Matrix.csv'):
        checks['required_'+essential]=paths.get(essential,Path('__MISSING__')).is_file() and any(
           x['file']==essential and x['verification']=='PASS' for x in outrows)
    return {'run_id':runid,'ap':ap,'mf':mf,'approval':approval,'manifest':manifest,
            'paths':paths,'outrows':outrows,'checks':checks,'code':code}


def get_signed_cdc_sources(root,signed,folder):
    registry=signed['manifest'].get('source_statuses',{})
    cache=root/BASE_QC/'Official_CDC_Codebook_Cache'
    records=[];mapping={}
    folder.mkdir(parents=True,exist_ok=True)
    for idx,(url,meta) in enumerate(sorted(registry.items()),1):
        fname=hashlib.sha256(url.encode('utf-8')).hexdigest()[:22]+'.html'
        p=cache/fname
        expected=meta.get('cached_sha256','')
        actual=digest_file(p) if p.is_file() else ''
        status=('SIGNED_CACHE_VERIFIED' if expected and actual==expected
                else 'MISSING' if not p.is_file() else 'SIGNED_CACHE_HASH_MISMATCH')
        archive='';raw=None;plain=''
        if status=='SIGNED_CACHE_VERIFIED':
            dest=folder/('CDC_'+fname)
            shutil.copyfile(p,dest)
            archive=str(dest)
            raw=p.read_bytes();plain=clean_html(raw)
        mapping[url]={'status':status,'sha256':actual,'text':plain,'snapshot':archive}
        records.append({'evidence_id':'CDC%03d'%idx,'url':url,
            'signed_source_status':meta.get('source_status',''),
            'expected_sha256':expected,'actual_sha256':actual,
            'verification':status,'source_snapshot':archive})
    return records,mapping


def verify_kdca(root,signed):
    code_dir=root/BASE_SCRIPT
    asset=code_dir/'stage08_assets'
    return_rows=[];text=''
    for name,kind in [('KDCA_2022_2024_Guide.pdf','PDF'),('KDCA_2022_2024_Guide_pdftotext.txt','TEXT')]:
        p=asset/name
        expected=next((v for x,v in signed['manifest'].get('inputs',{}).items() if x.endswith('/'+name)),'')
        actual=digest_file(p) if p.is_file() else ''
        state='PASS' if expected and actual==expected else 'MISSING' if not p.is_file() else 'HASH_MISMATCH_OR_UNREGISTERED'
        return_rows.append({'source':kind,'file':str(p),'expected_sha256':expected,'actual_sha256':actual,'verification':state})
        if kind=='TEXT' and state=='PASS':text=p.read_text(encoding='utf-8',errors='replace')
    return return_rows,text


def fetch_external_sources(signed_map,out,offline,timeout):
    folder=out/'Source_Snapshots'/'Supplemental_Public_Literature'
    folder.mkdir(parents=True,exist_ok=True)
    result=[]
    def one(source):
        eid,topic,title,url,terms,limitation=source
        signed=signed_map.get(url)
        body=None;status='';final=url;archive='';origin=''
        if signed and signed['status']=='SIGNED_CACHE_VERIFIED':
            text=signed['text'];sha=signed['sha256']
            status='SIGNED_CDC_CACHE_REUSED';archive=signed['snapshot'];origin='Stage08 approved cache'
        elif offline:
            status='OFFLINE_NOT_CACHED';text='';sha='';origin='Not obtained'
        else:
            body,status,final=download_https(url,timeout)
            if body:
                sha=digest_bytes(body)
                path=folder/(eid+'.html');path.write_bytes(body)
                archive=str(path);text=clean_html(body)
                origin='Public HTTPS document fetched during supplement'
            else:
                text='';sha='';origin='Download failure'
        terms_found=[x for x in terms if re.search(re.escape(x),text,re.I)]
        all_match=bool(text and len(terms_found)==len(terms))
        # Rule must not infer scientific equivalence from text matches.
        return {'evidence_id':eid,'construct_topics':topic,'document_title':title,'source_url':url,
         'effective_url':final,'snapshot_path':archive,'source_origin':origin,'fetch_state':status,
         'actual_sha256':sha,'automatic_keyword_match':'ALL_TERMS_PRESENT' if all_match else 'PARTIAL_OR_NOT_VERIFIED',
         'keywords_expected':';'.join(terms),'keywords_found':';'.join(terms_found),
         'locating_excerpt':safe_excerpt(text,terms[0]) if text else '',
         'scope_limitation':limitation,'clinical_equivalence_conclusion':'NOT_AUTOMATICALLY_CERTIFIED'}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(one,s):s for s in SOURCES}
        for f in as_completed(futures):result.append(f.result())
    result.sort(key=lambda r:r['evidence_id'])
    return result


def make_code_evidence(root,source_rows,report):
    scripts=locate_scripts(root)
    lines=[];codes={}
    for code in sorted(set(CONCEPT_STAGE.values())):
        p=scripts.get(code)
        codes[code]={'path':str(p) if p else '', 'sha256':digest_file(p) if p else '',
             'status':'SOURCE_SCRIPT_FOUND' if p else 'SOURCE_SCRIPT_NOT_LOCATED'}
    for concept in CONCEPT_ORDER:
        stage=CONCEPT_STAGE[concept];p=scripts.get(stage)
        names=sorted({f for r in source_rows if r['construct_id']==concept for f in r['raw_fields'].split(';') if f})
        # US and KR official field spelling deliberately not conflated.
        linenum,excerpt,state=first_matching_code(p,names)
        lines.append({'construct_id':concept,'script_stage':stage,'source_script':str(p) if p else '',
          'script_sha256':codes[stage]['sha256'],'original_source_fields':';'.join(names),
          'matched_line_numbers':linenum,'short_code_excerpt':excerpt,'verification':state,
          'clinical_mapping_validated':'NO; CODE LOCATION IS NOT PROOF OF CONSTRUCT EQUIVALENCE'})
    csvwrite(report/'Code_Provenance_11.csv',lines,list(lines[0]))
    return lines,codes


def verify_package(out):
    out=Path(out).expanduser().resolve()
    manifest=out/'Supplement_Manifest.json'
    if not manifest.is_file():raise RuntimeError('Supplement_Manifest.json missing')
    content=jread(manifest)
    state=[]
    for filename,expect in sorted(content['file_sha256'].items()):
        p=(out/filename).resolve()
        valid=p.is_relative_to(out) and p.is_file() and digest_file(p)==expect
        state.append(valid)
        print(('PASS' if valid else 'FAIL'),filename)
    print('SUPPLEMENT_PACKAGE_REVERIFY',sum(state),'/',len(state),'PASS' if all(state) else 'FAIL')
    return 0 if all(state) else 2


def run(root,offline,timeout):
    root=Path(root).expanduser().resolve()
    if not (root/BASE_QC).is_dir() or not (root/BASE_OUT).is_dir():
        raise RuntimeError('Invalid project root; Stage08 QC or output folders absent')
    signed=verify_originals(root)
    # Create a never-overwrite, separately versioned supplement folder.
    destbase=root/BASE_QC/'Supplementary_Medical_Evidence_Review'
    out=destbase/('Review_'+utc_now())
    out.mkdir(parents=True,exist_ok=False)
    print('OUTPUT_DIR:',out,flush=True)
    csvwrite(out/'Signed_Stage08_Outputs_Hash_Audit.csv',signed['outrows'],list(signed['outrows'][0]))
    input_counts,compromised=local_source_lookup(root,signed,out)
    checks=signed['checks']
    approval=signed['approval']
    grades=csvread(signed['paths']['Directional_Equivalence_Grades.csv']) if signed['paths']['Directional_Equivalence_Grades.csv'].is_file() else []
    gates=csvread(signed['paths']['Information_Set_Gates.csv']) if signed['paths']['Information_Set_Gates.csv'].is_file() else []
    matrix=csvread(signed['paths']['Measurement_Equivalence_Matrix.csv']) if signed['paths']['Measurement_Equivalence_Matrix.csv'].is_file() else []
    if len(matrix)!=88:print('WARNING: signed 88 matrix unavailable or count mismatch',flush=True)
    if len(grades)!=176:print('WARNING: signed directional 176 grades unavailable or count mismatch',flush=True)
    if len(gates)!=64:print('WARNING: signed 64 info gates unavailable or count mismatch',flush=True)
    originalcache,cachemap=get_signed_cdc_sources(root,signed,out/'Source_Snapshots'/'Signed_Stage08_CDC')
    csvwrite(out/'Signed_CDC_Source_Archive_Audit.csv',originalcache,list(originalcache[0]) if originalcache else ['evidence_id'])
    kdca_rows,kdca_text=verify_kdca(root,signed)
    csvwrite(out/'KDCA_Guide_Hash_Audit.csv',kdca_rows,list(kdca_rows[0]))
    ext=fetch_external_sources(cachemap,out,offline,timeout)
    csvwrite(out/'Supplemental_Public_Literature_12.csv',ext,list(ext[0]))
    by_source={(r['period_id'],r['construct_id']):r for r in matrix}
    code_rows,codes=make_code_evidence(root,matrix,out)
    code_map={r['construct_id']:r for r in code_rows}
    # 88 rows, with raw sources from signed stage; status recorded with verifiable byte snapshots.
    harmonized=[]
    for r in matrix:
        pid=r['period_id']; concept=r['construct_id'];url=r['official_source'];path='';source_state=''
        if pid.startswith('US'):
            cache=cachemap.get(url,{})
            source_state=cache.get('status','SIGNED_CDC_URL_NOT_REGISTERED')
            path=cache.get('snapshot','')
            if r.get('source_sha256') and cache.get('sha256')!=r.get('source_sha256'):
                source_state='ROW_SHA_MISMATCH_WITH_ARCHIVED_CACHE'
        else:
            source_state='KDCA_GUIDE_SHA_PASS' if all(x['verification']=='PASS' for x in kdca_rows) else 'KDCA_GUIDE_NOT_VERIFIED'
            path=kdca_rows[0]['file']
        raw_fields=[f.strip() for f in r.get('raw_fields','').split(';') if f.strip()]
        if pid.startswith('US'):
            txt=cachemap.get(url,{}).get('text','')
        else:txt=kdca_text
        visible_fields=[f for f in raw_fields if re.search(r'(?<![A-Za-z0-9_])'+re.escape(f)+r'(?![A-Za-z0-9_])',txt,re.I)]
        field_find=raw_fields[0] if raw_fields else ''
        if pid.startswith('US'):
            # For CDC codebooks prefer the exact Variable Name block, rather than an unrelated page mention.
            field_loc=(re.search(r'Variable\s+Name\s*:?\s*'+re.escape(field_find)+r'(?![A-Za-z0-9_])',txt,re.I)
                       if field_find else None)
        else:
            field_loc=(re.search(r'(?<![A-Za-z0-9_])'+re.escape(field_find)+r'(?![A-Za-z0-9_])',txt,re.I)
                       if field_find else None)
        context=(txt[max(0,field_loc.start()-30):field_loc.end()+85][:120] if field_loc else '')
        harmonized.append({**r,
            'source_field_context_excerpt':context,
            'source_field_locator':('variable-name:'+field_find if field_loc and pid.startswith('US') else 'field:'+field_find if field_loc else 'NOT_FOUND'),
            'construct_name_cn':CONCEPT_LABELS.get(concept,concept),
            'snapshot_archive_path':path,'snapshot_verification':source_state,
            'fields_located_in_document':';'.join(visible_fields),
            'all_fields_mentioned':bool(raw_fields and len(visible_fields)==len(raw_fields)),
            'signed_source_field_presence':r.get('field_presence_verified',''),
            'original_mapping_script':code_map.get(concept,{}).get('source_script',''),
            'original_mapping_script_sha256':code_map.get(concept,{}).get('script_sha256',''),
            'source_provenance':'SIGNED_STAGE08_AUTOMATIC_SOURCE_MATRIX',
            'medical_interpretation_status':'DOCUMENTED_VARIABLE_NOT_EQUIVALENCE_PROOF',
            'sensitivity_candidate_NOT_APPROVED':RISK_ACTIONS.get(concept,''),
            'independent_medical_review':'NOT_PERFORMED_BY_AUTOMATION'})
    if harmonized:csvwrite(out/'Construct_Source_88.csv',harmonized,list(harmonized[0]))
    pairs=[]
    for r in grades:
        key=r['construct_id'];sr=by_source.get((r['source_period_id'],key),{});tr=by_source.get((r['target_period_id'],key),{})
        pairs.append({**r,
           'risk_domain':'OUTCOME_MEASUREMENT' if key=='HBA1C' else 'PREDICTOR_MEASUREMENT',
           'source_document_sha256':sr.get('source_sha256',''),
           'target_document_sha256':tr.get('source_sha256',''),
           'additional_evidence_ids':EXTERNAL_BY_CONCEPT.get(key,''),
           'review_candidate':RISK_ACTIONS.get(key,''),
           'original_grade_preserved':'YES',
           'automatic_documented_not_clinically_certified':'YES'})
    if pairs:csvwrite(out/'Directional_Review_176.csv',pairs,list(pairs[0]))
    bypair=defaultdict(list)
    for r in pairs:bypair[r['comparison_id']].append(r)
    expanded=[]
    for g in gates:
        info=g['information_set'];members={'I5':CONCEPT_ORDER[:5], 'I7':CONCEPT_ORDER[:7],
          'I9':CONCEPT_ORDER[:7]+['SBP','DBP'], 'I10':CONCEPT_ORDER[:10]}.get(info,[])+['HBA1C']
        grp=[r for r in bypair[g['comparison_id']] if r['construct_id'] in members]
        risks=[r for r in grp if r['automatic_grade'] in ('C','D','UNRESOLVED')]
        expanded.append({**g,
         'c_grade_predictors':';'.join(r['construct_id'] for r in risks if r['construct_id']!='HBA1C'),
         'hba1c_outcome_grade':next((r['automatic_grade'] for r in grp if r['construct_id']=='HBA1C'),'NOT_FOUND'),
         'c_grade_all':';'.join(r['construct_id'] for r in risks),
         'c_grade_reasons':';'.join(r['automatic_reason'] for r in risks),
         'signed_decision_preserved':'YES',
         'clinical_resolution_status':'NOT_AUTOMATICALLY_RESOLVED'})
    if expanded:csvwrite(out/'Gate_Explanation_64.csv',expanded,list(expanded[0]))
    issues=[]
    for concept in CONCEPT_ORDER:
        c=[r for r in pairs if r['construct_id']==concept and r['automatic_grade']=='C']
        p=[r for r in harmonized if r['construct_id']==concept]
        issues.append({'construct_id':concept,'construct_zh':CONCEPT_LABELS[concept],
          'stage08_C_occurrences':len(c),'affected_comparisons':';'.join(sorted({r['comparison_id'] for r in c})),
          'source_periods_count':len(p),'literature_evidence_ids':EXTERNAL_BY_CONCEPT.get(concept,''),
          'recommended_methodological_review':RISK_ACTIONS[concept],
          'evidence_interpretation':'Requires human scientific adjudication before any grade change',
          'proposed_rule_status':'CANDIDATE_ONLY_DO_NOT_CHANGE_SIGNED_METHOD'})
    csvwrite(out/'Construct_Risk_and_Options_11.csv',issues,list(issues[0]))
    summary={
       'tool_version':OUTPUT_VERSION,'review_generated_utc':utc_now(),'original_run_id':signed['run_id'],
       'signed_approval_status':approval.get('status'),
       'original_checks':checks,
       'original_checks_pass_count':sum(checks.values()),
       'original_checks_total':len(checks),
       'original_input_byte_checks':dict(input_counts),
       'original_input_hash_mismatch_files':compromised,
       'original_documented_approval_is_not_peer_review':approval.get('not_independent_peer_review'),
       'signed_approval_cryptographic_identity_verified':approval.get('approver_identity_cryptographically_verified'),
       'counts':{'source_constructs':len(harmonized),'directional_constructs':len(pairs),
          'information_set_gates':len(expanded),'cdc_sources_signed_registry':len(originalcache),
          'cdc_signed_cache_byte_verified':sum(x['verification']=='SIGNED_CACHE_VERIFIED' for x in originalcache),
          'kdca_guide_bytes_verified':sum(x['verification']=='PASS' for x in kdca_rows),
          'supplemental_literature_sources':len(ext),'supplemental_keyword_document_matches':sum(x['automatic_keyword_match']=='ALL_TERMS_PRESENT' for x in ext)},
       'gate_decision_counts':dict(Counter(r.get('decision','') for r in gates)),
       'stage08_grade_counts':dict(Counter(r.get('automatic_grade','') for r in grades)),
       'constraints':[
           'No original signed outputs or source code were modified',
           'All C/B/D grades and signed decisions copied without change',
           'Reading original source pages and keyword matches does not validate medical semantic equivalence',
           'Unverified or absent documents must not be represented as reviewed',
           'Official documents may support narrow within-cycle bridging, not cross-country interchangeability',
           'No Korean 2024 participant-level record or outcome was opened',
           'Not an independent clinician or laboratory-method expert sign-off',
           'Further changes require separate amendment, versioned data and re-fitting as appropriate',
       ]}
    jwrite(out/'Medical_Method_Evidence_Summary.json',summary)
    lines=['# Stage08 补充医学方法学证据自动审查（不替代原签署）','',
      '生成时间（UTC）：'+summary['review_generated_utc'],'','原签署运行：`'+signed['run_id']+'`',
      '原签署状态：`'+str(approval.get('status'))+'`','',
      '## 一、原冻结SHA-256核验',
      f"签署合同检查通过 {sum(checks.values())}/{len(checks)} 项；原始输入文件检查：{dict(input_counts)}。",
      '只有原始文件字节匹配Manifest时，才记为核验通过；失配或缺失均单独记录。',
      '', '## 二、自动复核统计',
      f"- 变量/时期定义：{len(harmonized)} 条（预期88）。",
      f"- 方向×构念：{len(pairs)} 条（预期176）。",
      f"- 方向×信息集：{len(expanded)} 条（预期64，含I9）。",
      f"- Stage08签署CDC缓存核验：{summary['counts']['cdc_signed_cache_byte_verified']}/{len(originalcache)}。",
      f"- 韩国方法指南 PDF/TXT SHA核验：{summary['counts']['kdca_guide_bytes_verified']}/2。",
      f"- 公共补充文献自动获取/关键词命中：{summary['counts']['supplemental_keyword_document_matches']}/{len(ext)}，未命中不等于反证。",
      '', '## 三、医学解释的硬边界',
      '- 自动验证文档字节、来源URL、字段出现和关键词；**不自动认定两个国家/时期测量等价**。',
      '- HbA1c属于结局构念，I5也可能因其方法改变而降级；与预测变量差异分开报告。',
      '- 仪器变化并不自动证明有实质误差；文献桥接在目标周期/仪器范围之外不能直接外推。',
      '- 绝不依据外部Brier、p值或跨国迁移性能倒选新变量转换规则。',
      '', '## 四、C级自动理由与对应候选', '',
      '| 构念 | C级方向数量 | 可复核资料/候选（未批准） |','|---|---:|---|']
    for r in issues:
        lines.append(f"| {r['construct_zh']}（{r['construct_id']}） | {r['stage08_C_occurrences']} | {r['recommended_methodological_review']} |")
    lines +=['','## 五、给审稿人的可追踪证据入口','',
      '`Construct_Source_88.csv`：每国×时期×构念源字段、原文档快照/哈希、原转换代码位置。',
      '`Directional_Review_176.csv`：原C/B评级、原自动理由、源/目标文档与补充文献ID。',
      '`Gate_Explanation_64.csv`：独立列出预测输入与HbA1c结局导致的降级。',
      '`Supplemental_Public_Literature_12.csv`：资料URL、HTTP/TLS获取情况、文档哈希、关键词定位、外推限制。',
      '`Signed_Inputs_Hash_Audit.csv`：Stage08上游所有Manifest登记输入的逐字节复核。',
      '`Supplement_Manifest.json`：本次新证据包自身的完整哈希。',
      '', '## 六、仍不能由程序完成的证据判定',
      '新信息是否足以将某个C级更改为B级，必须根据官方桥接设计、适用人群、测量误差大小、预测器/结局区别及审稿规范作正式科学裁定。',
      '程序不要求用户逐行手工填写；它会自动形成待审事项表。但在证据不足时只能标注“未证实”，不能伪造已认可的医学结论。',
      '如后续批准替代规则，应新增独立敏感性版本，必要时重训模型；不得修改Stage04–15冻结产物。',
      '', '## 七、文件验证',
      '运行：`python Stage08_Supplementary_Medical_Evidence_AutoAudit.py verify --package <本报告目录>`', '']
    (out/'Medical_Method_Evidence_Report.md').write_text('\n'.join(lines),encoding='utf-8')
    refs=['# 来源与支持范围索引','',
          '| 证据ID | 主题 | 文献或官方代码本 | 来源网址 | 自动获取 | 适用边界 |',
          '|---|---|---|---|---|---|']
    for r in ext:
        refs.append('| '+' | '.join([r['evidence_id'],r['construct_topics'],
         r['document_title'],r['source_url'],r['fetch_state'],r['scope_limitation']])+' |')
    refs+=['','来自原Stage08签署CDC缓存及KDCA原用户指南的来源清单见两个SHA核验CSV。',
       '原Stage08 C级评级没有被本次程序修改。', '']
    (out/'Reviewer_Evidence_References.md').write_text('\n'.join(refs),encoding='utf-8')
    methods=[
       '# 论文Methods与审稿回复：可自动引用的程序化证据模板','',
       '以下文字仅依据本程序实际核对的来源字节和已签署Stage08评级，不能直接声称临床等价性已经验证。','',
       '## Methods（中文草稿）','',
       f'在预先签署的Stage08批次（{signed["run_id"]}）中，我们建立了8个调查时期、11项构念的{len(harmonized)}条逐期来源定义、{len(pairs)}条方向级测量评级及{len(expanded)}条信息集准入记录。',
       '我们独立对照签署Manifest中的SHA-256核验原始输出，并对CDC官方代码本网页、KDCA来源文件及发表的方法学资料进行自动来源归档。',
       '预测变量与HbA1c结局的测量差异分别登记。自动审查能够确认文件来源、字段出现及部分文献描述，但并不把字段对应或关键词命中认定为医学测量等价性的充分证据。',
       '所有既有B/C评级及准入状态保持不变；替代变量编码、桥接方案和信息集消融分析均需另立有时间戳的方案，在目标结局参与任何模型选择之前明确冻结，不覆盖原始已签署模型。','',
       '## Methods (English draft)','',
       f'We constructed a reproducible provenance audit of the signed Stage08 measurement-equivalence protocol ({signed["run_id"]}), comprising {len(harmonized)} period-by-construct entries, {len(pairs)} direction-by-construct comparisons, and {len(expanded)} information-set eligibility decisions. We verified original records against their registered SHA-256 digests and archived accessible official NHANES codebooks and methodological references with source URLs, retrieval states, and content hashes.',
       'Predictor measurement heterogeneity was distinguished from glycohemoglobin outcome-assay heterogeneity. Verification of a source document or codebook field was not considered proof of measurement invariance. All original evidence grades and decision gates were retained, and any literature-supported alternative harmonization was designated for separately registered sensitivity analyses rather than retrospective replacement of frozen models.','',
       '## Reviewer-response (English draft)','',
       'We agree that cross-period and cross-country differences in predictor definitions could influence apparent transport performance. We therefore provide machine-auditable source-to-variable mappings, signed protocol hashes, archived official documentation, and a direction-specific risk matrix that separately records predictor- and outcome-measurement concerns. We do not interpret transport differences as causal country effects or regard an instrument change, in isolation, as proof of clinically consequential measurement bias. Where direct bridging evidence does not establish interchangeability, we retain the original evidence restriction and report appropriately labeled sensitivity analyses.','',
       '## Before claiming full clinical validation','',
       '需要独立实验室/调查方法专家基于桥接设计、目标仪器、时间、适用人群与原问卷原文作科学裁定；不应将本自动生成文件称作专家签字报告。','',
    ]
    (out/'Manuscript_Methods_and_Reviewer_Draft.md').write_text('\n'.join(methods),encoding='utf-8')
    # Only files inside the supplement are hashed and archived, never original raws.
    hashes={}
    for p in sorted(out.rglob('*')):
        if p.is_file() and p.name!='Supplement_Manifest.json':
            hashes[p.relative_to(out).as_posix()]=digest_file(p)
    jwrite(out/'Supplement_Manifest.json',{'tool_version':OUTPUT_VERSION,'run_id':signed['run_id'],
       'generated_utc':utc_now(),'file_sha256':hashes,
       'interpretation':'SHA integrity proves file identity, not clinical equivalence'})
    package=destbase/(out.name+'_Supplement.zip')
    with zipfile.ZipFile(package,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(out.rglob('*')):
            if p.is_file():z.write(p,arcname=out.name+'/'+p.relative_to(out).as_posix())
    print('ORIGINAL_HASH_CHECKS:',sum(checks.values()),'/',len(checks))
    print('CDC_SIGNED_CACHE:',summary['counts']['cdc_signed_cache_byte_verified'],'/',len(originalcache))
    print('AUTO_MEDICAL_EVIDENCE:',len(harmonized),'source rows,',len(pairs),'pair rows,',len(expanded),'gates')
    print('SUPPLEMENT_PACKAGE_REVERIFY:')
    verify_package(out)
    print('SUPPLEMENT_ZIP_SHA256:',digest_file(package))
    print('SUPPLEMENT_ZIP:',package)
    print('NOTE: NO CLINICAL EQUIVALENCE WAS AUTOMATICALLY CERTIFIED.')
    print('NOTE: SIGNED STAGE08 RESULTS WERE NOT MODIFIED.')
    return 0 if all(checks.values()) else 2


def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('run',help='generate separate supplementary evidence package')
    a.add_argument('--project-root',default='.')
    a.add_argument('--offline',action='store_true',help='only use signed CDC cache; no network')
    a.add_argument('--timeout',type=int,default=12)
    b=sub.add_parser('verify',help='independently check supplement manifest byte hashes')
    b.add_argument('--package',required=True)
    args=p.parse_args()
    if args.command=='run':return run(args.project_root,args.offline,max(3,min(45,args.timeout)))
    return verify_package(args.package)

if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:
        print('STAGE08_SUPPLEMENT_STOP:',type(e).__name__,str(e),file=sys.stderr)
        sys.exit(3)
