#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage08 medical-method evidence chain -- evidence-first, READ ONLY.

Python >=3.9, standard library only, offline by default. Reads the prior
Review_*_Supplement.zip and optionally signed local metadata/source scripts.
Produces a *new*, verifiable evidence chain. Does not modify grades, data,
preprocessing, Stage08 freezing, or participant-level files.

Usage:
 python Stage08_Medical_Method_Evidence_Chain_AutoReview_V2.py \
    --project-root . [--evidence-zip /path/Review_*_Supplement.zip]
 python Stage08_Medical_Method_Evidence_Chain_AutoReview_V2.py \
    --project-root . --verify-package /path/to/Medical_Evidence_Chain_*.zip
"""
from __future__ import annotations
import argparse
import collections
import csv
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import sys
from datetime import datetime, timezone
from zipfile import ZipFile, ZIP_DEFLATED

VERSION = 'STAGE08_METHOD_EVIDENCE_CHAIN_V2.0_2026-11-15'
RUN = 'Stage08_20261114T042120_491394Z'
CONSTRUCTS = ['AGE','SEX','BMI','WAIST','SMOKING','EDUCATION','HTN_DIAG','SBP','DBP','SEDENTARY','HBA1C']
LABELS = dict(zip(CONSTRUCTS,['年龄','性别','BMI','腰围','吸烟','教育','高血压病史','收缩压','舒张压','久坐','HbA1c结局']))
EVIDENCE = {
 'AGE':['E08'], 'SEX':[], 'BMI':[], 'WAIST':[], 'SMOKING':[],
 'EDUCATION':['E12'], 'HTN_DIAG':['E12'],
 'SBP':['E03','E04','E05','E09'], 'DBP':['E03','E04','E05','E09'],
 'SEDENTARY':['E06','E07'], 'HBA1C':['E01','E02']
}
RULES = {
 'AGE_TOPCODING_DIFFERENCE_NOT_RESOLVED': ('AGE', '共同年龄上限或截顶前后一致性; 不得将截顶值当作真实年龄', '两国公开年龄截顶规则或共同年龄支持尚无完整比较证据'),
 'WAIST_MEASUREMENT_SITE_NOT_VERIFIED': ('WAIST','腰围解剖位置对照; 必要时独立重训去腰围模型','无同一受试者跨位置桥接证据'),
 'US_SOME_COLLEGE_VS_KR_COLLEGE_GRADUATION': ('EDUCATION','教育原问卷逐类别对照; 粗分组或去教育须另行批准重训','美国some college不等于韩国college graduate'),
 'HEALTH_PROFESSIONAL_VS_PHYSICIAN': ('HTN_DIAG','高血压曾被告知主体及时间窗逐字核对; 可设计去史模型','两国告知主体不同, 尚无严格等价的证据'),
 'BP_DEVICE_OR_AGGREGATION_DIFFERENCE': ('SBP/DBP','核对测量仪器/协议/读数汇总; 若适用可独立重训桥接敏感性模型','跨国家或跨时期个体层面的桥接证据未充分确立'),
 'PAD680_REPORTED_PROBES': ('SEDENTARY','原始问题及probe逐期核查; I9需重训且不替代I10','受访者报告可能受调查提示变化影响'),
 'SITTING_VS_SITTING_OR_LYING': ('SEDENTARY','核对坐/卧活动定义; 可设计I9敏感性','缺乏两个问法之间的可验证转换'),
 'US_2021_2023_G8_TO_D100_INSTRUMENT_CHANGE': ('HBA1C','检查2021-23官方桥接及结局发布值; 明确桥接适用周期','该周期内有桥接证据, 不能推出所有跨时期等价'),
 'US_PREPANDEMIC_SECONDARY_ASSAY_CHANGES': ('HBA1C','核对仪器变更与实验室方法比对; 必要时结局方法敏感性','没有证明所有周期间标签误差同质'),
 'CROSS_COUNTRY_HPLC_DIFFERENT_ASSAY_OR_INSTRUMENT': ('HBA1C','核对美韩实验室方法、标准化溯源与直接桥接研究','未找到足以证明美韩HbA1c互换的配对桥接'),
}
RISK_TO_EVIDENCE = {
 'AGE_TOPCODING_DIFFERENCE_NOT_RESOLVED':['E08'],
 'WAIST_MEASUREMENT_SITE_NOT_VERIFIED':[],
 'US_SOME_COLLEGE_VS_KR_COLLEGE_GRADUATION':['E12'],
 'HEALTH_PROFESSIONAL_VS_PHYSICIAN':['E12'],
 'BP_DEVICE_OR_AGGREGATION_DIFFERENCE':['E03','E04','E05','E09'],
 'PAD680_REPORTED_PROBES':['E06','E07'],
 'SITTING_VS_SITTING_OR_LYING':['E06','E07'],
 'US_2021_2023_G8_TO_D100_INSTRUMENT_CHANGE':['E01'],
 'US_PREPANDEMIC_SECONDARY_ASSAY_CHANGES':['E02'],
 'CROSS_COUNTRY_HPLC_DIFFERENT_ASSAY_OR_INSTRUMENT':['E01','E02'],
}
# Keyword extraction is evidence *location*, never a clinical equivalence certificate.
PHRASES = {
 'E01':['No Correction Needed','D-100','201'],
 'E02':['secondary method','instrument change'],
 'E03':['methodology study','oscillometric'],
 'E04':['Auscultatory','2017-2018'],
 'E05':['oscillometric','auscultatory'],
 'E06':['These probes may partially explain','PAD680'],
 'E07':['PAD680','sitting'],
 'E08':['RIDAGEYR','top-coded'],
 'E09':['1.5 mm Hg','1.3 mm Hg','oscillometric'],
 'E10':['harmonization'],
 'E11':['TRIPOD'],
 'E12':['NHANES','KNHANES'],
}


def sha_bytes(data): return hashlib.sha256(data).hexdigest()
def sha_path(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
 return h.hexdigest()
def now(): return datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
def csv_b(data): return list(csv.DictReader(io.StringIO(data.decode('utf-8-sig'))))
def csv_write(path, rows, cols):
 with path.open('w',newline='',encoding='utf-8-sig') as f:
  writer=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
def jwrite(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,sort_keys=True)+'\n',encoding='utf-8')
def uniq(items):return list(dict.fromkeys(items))
def compact(v):return re.sub(r'\s+',' ',str(v or '')).strip()

def clean_path(v, root):
 s=str(v or '').replace('\\','/')
 if not s: return ''
 if s.startswith('http://') or s.startswith('https://'):return s
 token='/'+root.name+'/'
 if token in s:return s.split(token,1)[1]
 if s.startswith(str(root)+'/'):return s[len(str(root))+1:]
 return Path(s).name  # avoid leaking the researcher's username in review files


def safe_member(s):
 p=PurePosixPath(s)
 return bool(s) and not p.is_absolute() and '..' not in p.parts and '\\' not in s

class VisibleText(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=True);self.buf=[];self.hide=0
 def handle_starttag(self,tag,attrs):
  if tag in ('script','style','noscript','svg'): self.hide+=1
  if tag in ('p','div','tr','li','section','h1','h2','h3','br'):self.buf.append(' ')
 def handle_endtag(self,tag):
  if tag in ('script','style','noscript','svg') and self.hide:self.hide-=1
  if tag in ('p','div','tr','li','section','h1','h2','h3'):self.buf.append(' ')
 def handle_data(self,data):
  if not self.hide and data.strip():self.buf.append(data)
 def text(self):return compact(' '.join(self.buf))

def visible_text(b):
 parser=VisibleText()
 try:parser.feed(b.decode('utf-8','replace'));return parser.text()
 except Exception:return compact(re.sub('<[^>]*>',' ',b.decode('utf-8','replace')))

def snippet(text, phrase, maxchars=185):
 """A short, literal locator (not an inference). At most one per document."""
 if not phrase:return ''
 low=text.casefold();key=phrase.casefold(); pos=low.find(key)
 if pos<0:return ''
 half=(maxchars-len(phrase))//2
 a=max(pos-half,0);b=min(pos+len(phrase)+half,len(text))
 return text[a:b].strip()

def find_package(root, given):
 if given:
  f=Path(given).expanduser().resolve()
  if not f.is_file():raise FileNotFoundError(f'指定证据ZIP不存在: {f}')
  return f
 locations=[root/'14_Quality_Control_and_Audit/Stage08/Supplementary_Medical_Evidence_Review',Path.home()/'Downloads',root]
 candidates=[]
 for d in locations:
  if not d.is_dir():continue
  candidates += list(d.glob('Review_*_Supplement.zip'))
  if d.name=='Supplementary_Medical_Evidence_Review':candidates+=list(d.glob('Review_*/Review_*_Supplement.zip'))
 candidates=list({p.resolve():p.resolve() for p in candidates}.values())
 if not candidates:raise FileNotFoundError('找不到 Review_*_Supplement.zip，请用 --evidence-zip 指定')
 return max(candidates,key=lambda f:f.stat().st_mtime)


def verify_input_zip(zip_path):
 with ZipFile(zip_path) as z:
  names=[x.filename for x in z.infolist() if not x.is_dir()]
  if len(names)>2000 or any(not safe_member(n) for n in names):raise RuntimeError('ZIP路径或条目数量不安全')
  if any(x.file_size>35_000_000 for x in z.infolist()):raise RuntimeError('ZIP包含过大文件')
  manifests=[n for n in names if n.endswith('/Supplement_Manifest.json')]
  if len(manifests)!=1:raise RuntimeError('必须且只能包含一个Supplement_Manifest.json')
  base=manifests[0].rsplit('/',1)[0]+'/'
  manifest=json.loads(z.read(manifests[0]));expected=manifest.get('file_sha256',{})
  if not expected or not isinstance(expected,dict):raise RuntimeError('补充包缺少文件SHA-256清单')
  audit=[]
  for rel, hash_value in sorted(expected.items()):
   member=base+rel
   if not safe_member(member):raise RuntimeError('Manifest中含非法路径')
   actual=sha_bytes(z.read(member)) if member in names else ''
   match=(actual==hash_value)
   audit.append(dict(file=rel,expected_sha256=hash_value,actual_sha256=actual,result='PASS' if match else 'FAIL'))
  if any(x['result']!='PASS' for x in audit):raise RuntimeError('原补充包某些文件SHA-256不匹配，停止审查')
  def get_csv(basename):
   member=base+basename
   if member not in names:raise RuntimeError('缺少必需文件 '+basename)
   return csv_b(z.read(member))
  original={
   k:get_csv(k+'.csv') for k in ['Construct_Source_88','Directional_Review_176','Gate_Explanation_64',
    'Code_Provenance_11','Construct_Risk_and_Options_11','Supplemental_Public_Literature_12',
    'Signed_CDC_Source_Archive_Audit','Signed_Inputs_Hash_Audit','Signed_Stage08_Outputs_Hash_Audit']
  }
  if (len(original['Construct_Source_88']),len(original['Directional_Review_176']),len(original['Gate_Explanation_64']))!=(88,176,64):
   raise RuntimeError('主要数据行数不是88/176/64，停止审查')
  # Retain snapshot bytes, with independent linkage to the signed cache index.
  snapshots={n.split('/')[-1]:z.read(n) for n in names if '/Source_Snapshots/' in n and n.endswith('.html')}
  if len(snapshots)<35:raise RuntimeError('不足35份官方来源快照，停止审查')
  return original, snapshots, audit, manifest


def local_audit(root, original, code_rows):
 """Rehash only metadata/code files; never access any participant-level table."""
 items=[]
 base=root/'13_Code_and_Environment/11_Pipeline_Execution/stages'
 for r in code_rows:
  origin=r.get('source_script','');relative=clean_path(origin,root)
  possible=[root/relative,base/Path(origin).name,root/Path(origin).name]
  file=next((p for p in possible if p.is_file()),None)
  expected=r.get('script_sha256','');got=sha_path(file) if file else ''
  items.append(dict(check='SOURCE_MAPPING_SCRIPT',name=r['construct_id'],source=clean_path(origin,root),
    expected_sha256=expected,actual_sha256=got,status=('PASS' if got==expected else ('MISSING' if not file else 'FAIL'))))
 # The signed Stage08 file entries here are method metadata, provenance/approval, not participant data.
 allow=('Manifest.json','APPROVED.json','Verification.json','Stage08_SAP_Locked.json',
        'KDCA_2022_2024_Guide.pdf','KDCA_2022_2024_Guide_pdftotext.txt','stage08.py','Outcome_Access_Log.csv')
 for r in original['Signed_Inputs_Hash_Audit']:
  orig=r.get('signed_input',''); rel=clean_path(orig,root)
  if not any(rel.endswith(x) for x in allow):
   items.append(dict(check='PRIOR_MAC_UPSTREAM_ONLY',name=Path(rel).name,source=rel,
    expected_sha256=r.get('expected_sha256',''),actual_sha256=r.get('actual_sha256',''),status='PRIOR_MAC_REPORTED_PASS_NOT_REHASHED'))
   continue
  file=root/rel
  exp=r.get('expected_sha256','');got=sha_path(file) if file.is_file() else ''
  items.append(dict(check='SIGNED_METADATA',name=Path(rel).name,source=rel,expected_sha256=exp,
    actual_sha256=got,status=('PASS' if got==exp else ('MISSING' if not file.is_file() else 'FAIL'))))
 return items


def make_report(out,root,srczip,original,snapshots,audit,manifest):
 sources=original['Construct_Source_88'];grades=original['Directional_Review_176'];gates=original['Gate_Explanation_64'];lit=original['Supplemental_Public_Literature_12'];code=original['Code_Provenance_11']
 signed_cache=original['Signed_CDC_Source_Archive_Audit']; local=local_audit(root,original,code)
 # Independent check: a cached CDC snapshot must match its originally logged SHA.
 signed_refs=[]
 for r in signed_cache:
  name=Path(r.get('source_snapshot','')).name;b=snapshots.get(name)
  got=sha_bytes(b) if b else ''
  signed_refs.append(dict(evidence_id=r['evidence_id'],url=r['url'],snapshot='Source_Snapshots/'+name,
   source_sha256=r['expected_sha256'],independent_sha256=got,check='PASS' if got==r['expected_sha256'] else 'FAIL'))
 if any(r['check']!='PASS' for r in signed_refs):raise RuntimeError('原签署CDC缓存SHA未通过独立校验')
 # Imported outside literature is usable only if its actual bytes are present and match the declared hash.
 lit_links=[]; evidence_map={}
 for r in lit:
  eid=r['evidence_id'];basename=Path(r.get('snapshot_path','')).name
  data=snapshots.get(basename);got=sha_bytes(data) if data else ''
  exp=r.get('actual_sha256','')
  valid=bool(data and got==exp)
  body=visible_text(data) if valid else ''
  terms=PHRASES.get(eid,[])
  hits=[q for q in terms if q.casefold() in body.casefold()]
  # Quote at most one short passage from each evidence source, cite it elsewhere by ID.
  evidence_sentence=snippet(body,hits[0],155) if hits else ''
  state=('ARCHIVED_SOURCE_TEXT_AND_HASH_VERIFIED' if valid and hits else
         'ARCHIVED_SOURCE_NO_KEY_PHRASE' if valid else 'SOURCE_ABSENT_OR_HASH_UNVERIFIED')
  this=dict(evidence_id=eid,topic=r['construct_topics'],document_title=r['document_title'],
    url=r['source_url'],snapshot=('Source_Snapshots/'+basename if valid else ''),
    declared_sha256=exp,independent_sha256=got,archive_status=state,
    locating_phrases=';'.join(hits),required_phrases=';'.join(terms),short_literal_locator=evidence_sentence,
    applicability_scope=r.get('scope_limitation',''),scientific_verdict='NO_AUTOMATIC_EQUIVALENCE_CERTIFICATION')
  lit_links.append(this);evidence_map[eid]=this
 # verified source (field) records 88
 code_map={r['construct_id']:r for r in code}
 snap_hash={r['source_sha256']:r for r in signed_refs}
 snap_text_by_hash={sha_bytes(b):visible_text(b) for b in snapshots.values()}
 guide_txt=root/'13_Code_and_Environment/11_Pipeline_Execution/stages/stage08_assets/KDCA_2022_2024_Guide_pdftotext.txt'
 signed_guide_txt_sha=next((x.get('expected_sha256','') for x in original['Signed_Inputs_Hash_Audit'] if x.get('signed_input','').endswith('KDCA_2022_2024_Guide_pdftotext.txt')),'')
 kdca_text=(guide_txt.read_text(encoding='utf-8',errors='replace') if guide_txt.is_file() and sha_path(guide_txt)==signed_guide_txt_sha else '')
 source_chain=[]
 for r in sources:
  result=dict(period=r['period_id'],country=r['country'],construct_id=r['construct_id'],construct_cn=LABELS.get(r['construct_id'],''),
    raw_fields=r['raw_fields'],harmonized_unit=r['normalized_unit'],method_profile=r['method_profile'],
    source_url=r['official_source'],source_sha256=r['source_sha256'],source_excerpt_from_prior_review=compact(r.get('source_field_context_excerpt',''))[:215],
    mapping_script=clean_path(code_map.get(r['construct_id'],{}).get('source_script',''),root),
    mapping_source_line_numbers=code_map.get(r['construct_id'],{}).get('matched_line_numbers',''),
    input_evidence_kind='OUTCOME' if r['construct_id']=='HBA1C' else 'PREDICTOR',
    source_field_document_verified='NO',bridge_equivalence_proven='NO',review_scope='DOCUMENT_AND_MAPPING_ONLY')
  raw_names=[t.strip() for t in r['raw_fields'].split(';') if t.strip()]
  if r['country']=='NHANES':
   verified=r['source_sha256'] in snap_hash
   text=snap_text_by_hash.get(r['source_sha256'],'')
   matched=bool(verified and raw_names and all(re.search(r'(?<![A-Za-z0-9_])'+re.escape(t)+r'(?![A-Za-z0-9_])',text,re.I) for t in raw_names))
   result['source_field_document_verified']=('VERIFIED_FIELD_TOKENS_IN_HASHED_CDC_SNAPSHOT' if matched else 'NOT_INDEPENDENTLY_VERIFIED')
  else:
   matched=bool(kdca_text and raw_names and all(re.search(r'(?<![A-Za-z0-9_])'+re.escape(t)+r'(?![A-Za-z0-9_])',kdca_text,re.I) for t in raw_names))
   result['source_field_document_verified']=('VERIFIED_FIELD_TOKENS_IN_SIGNED_KDCA_TEXT' if matched else 'PRIOR_KDCA_EXCERPT_ONLY; FULL_TEXT_UNAVAILABLE_OR_TOKEN_NOT_FOUND')
  source_chain.append(result)
 # Join source and target references to 176 original pair grades.
 key={(x['period'],x['construct_id']):x for x in source_chain}
 risk_rows=[];pair_rows=[]
 for g in grades:
  r=dict(comparison_id=g['comparison_id'],source=g['source_period_id'],target=g['target_period_id'],construct=g['construct_id'],
    original_grade=g['automatic_grade'],original_reason=g['automatic_reason'],risk_domain=g['risk_domain'],
    source_url=g['source_official_url'],target_url=g['target_official_url'],
    source_sha256=g['source_sha256'],target_sha256=g['target_sha256'],
    source_verification=key.get((g['source_period_id'],g['construct_id']),{}).get('source_field_document_verified','UNKNOWN'),
    target_verification=key.get((g['target_period_id'],g['construct_id']),{}).get('source_field_document_verified','UNKNOWN'))
  candidates=RISK_TO_EVIDENCE.get(g['automatic_reason'],[]) if g['automatic_grade']=='C' else []
  verified=[x for x in candidates if evidence_map.get(x,{}).get('archive_status')=='ARCHIVED_SOURCE_TEXT_AND_HASH_VERIFIED']
  r.update(supporting_source_ids=';'.join(verified),suggested_source_ids=';'.join(candidates),
    evidence_discovery=('METHOD_SOURCE_TEXT_LOCATED_NOT_PAIR_EQUIVALENCE' if verified else 'NO_DIRECT_METHOD_TEXT_LOCATED'),
    measurement_equivalence_certified='NO',new_grade='UNCHANGED',
    science_scope='REVIEW_SOURCE_SCOPE_BEFORE_INTERPRETING_MEASUREMENT_BRIDGE')
  pair_rows.append(r)
  if g['automatic_grade']=='C':
   _,candidate,limitation=RULES.get(g['automatic_reason'],(g['construct_id'],'无专属处理方案','缺乏方法学证据'))
   sensitivity=('PREPLAN_ONLY; MUST_NOT_CHANGE_SIGNED_INPUTS' if candidate else 'NOT_PROPOSED')
   risk_rows.append(dict(**r,source_scope_status=('GENERAL_CROSS_COUNTRY_EXAMPLE_NOT_MEASUREMENT_BRIDGE' if g['automatic_reason'] in ('US_SOME_COLLEGE_VS_KR_COLLEGE_GRADUATION','HEALTH_PROFESSIONAL_VS_PHYSICIAN') else ('INSTRUMENT_BRIDGE_NOT_CROSS_COUNTRY_PROOF' if g['automatic_reason']=='US_2021_2023_G8_TO_D100_INSTRUMENT_CHANGE' else 'METHOD_DESCRIPTION_ONLY')),check_priority=('HIGH' if g['construct_id'] in ('HBA1C','SBP','DBP') else 'NORMAL'),
     proposed_sensitivity=candidate,sensitivity_status=sensitivity,unresolved_issue=limitation,
     review_decision='RETAIN_C; NO_AUTO_UPGRADE',independent_expert_signoff='NOT_PROVIDED'))
 # 64 original information-set gates, no change.
 gate_chain=[]
 for g in gates:
  gate_chain.append(dict(comparison_id=g['comparison_id'],information_set=g['information_set'],
    original_grade=g['aggregate_grade'],original_decision=g['decision'],
    c_grade_predictors=g['c_grade_predictors'],hba1c_outcome_grade=g['hba1c_outcome_grade'],
    evidence_conclusion='SIGNED_GATE_PRESERVED',new_grade='UNCHANGED',
    reviewer_explanation='结局HbA1c风险与预测变量风险分开陈述; 评级仍以原签署合同为准'))
 # Construct-level triage, supported information vs scientific certification.
 C_by=collections.Counter(r['construct'] for r in risk_rows)
 construct_report=[]
 for x in CONSTRUCTS:
  ids=EVIDENCE[x];found=[k for k in ids if evidence_map.get(k,{}).get('archive_status')=='ARCHIVED_SOURCE_TEXT_AND_HASH_VERIFIED']
  construct_report.append(dict(construct_id=x,construct_cn=LABELS[x],c_grade_comparisons=C_by[x],
    available_external_evidence_ids=';'.join(found),all_proposed_evidence_ids=';'.join(ids),
    documentary_status=('SOME_SOURCE_TEXT_VERIFIED' if found else 'NO_TARGETED_BRIDGE_TEXT'),
    clinical_equivalence_status='NOT_ESTABLISHED',
    next_action=('REVIEW_METHOD_SCOPE_AND_PREPLAN_SENSITIVITY' if C_by[x] else 'RETAIN_PERIOD_SPECIFIC_METHOD_RECORD'),
    model_change='NO; FREEZE_PRESERVED'))
 # Local checks exclude participant-level files; signoff provenance is only as strong as local metadata.
 csv_write(out/'Original_Supplement_SHA_Audit.csv',audit,['file','expected_sha256','actual_sha256','result'])
 csv_write(out/'Signed_CDC_Cache_35_Independent_Verification.csv',signed_refs,list(signed_refs[0]))
 csv_write(out/'Original_Scripts_and_Metadata_Local_Verification.csv',local,list(local[0]))
 csv_write(out/'Official_and_Literature_Evidence_12.csv',lit_links,list(lit_links[0]))
 csv_write(out/'Period_Construct_88_Evidence_Chain.csv',source_chain,list(source_chain[0]))
 csv_write(out/'Directional_176_Evidence_Chain.csv',pair_rows,list(pair_rows[0]))
 csv_write(out/'C_Grade_52_Targeted_Review.csv',risk_rows,list(risk_rows[0]))
 csv_write(out/'Information_Set_64_Signed_Decisions.csv',gate_chain,list(gate_chain[0]))
 csv_write(out/'Construct_11_Clinical_Limitations.csv',construct_report,list(construct_report[0]))
 # Copy verified source snapshots in same bundle, never execute HTML as code.
 source_out=out/'Source_Snapshots';source_out.mkdir()
 for k,b in snapshots.items():(source_out/k).write_bytes(b)
 risk_counts=collections.Counter(r['original_reason'] for r in risk_rows)
 no_external=sum(not r['supporting_source_ids'] for r in risk_rows)
 verified_local=sum(r['status']=='PASS' for r in local)
 local_failed=sum(r['status']=='FAIL' for r in local)
 found_lit=sum(r['archive_status']=='ARCHIVED_SOURCE_TEXT_AND_HASH_VERIFIED' for r in lit_links)
 summary={
  'tool_version':VERSION,'generated_utc':now(),'source_archive_filename':srczip.name,
  'source_archive_sha256':sha_path(srczip),'source_manifest_fingerprint_sha256':sha_bytes(json.dumps(manifest,sort_keys=True).encode()),
  'original_supplement_files_verified':len(audit),
  'signed_cdc_snapshots_verified':len(signed_refs),
  'archived_literature_text_located':found_lit,'external_literature_total':len(lit_links),
  'construct_period_records':len(source_chain),'original_directional_records':len(pair_rows),
  'original_c_grade_records':len(risk_rows),'original_gate_records':len(gate_chain),
  'local_metadata_checks_pass':verified_local,'local_metadata_checks_missing':sum(r['status']=='MISSING' for r in local),
  'local_metadata_checks_failed':local_failed,
  'risk_cases_without_linked_methods_text':no_external,
  'C_reasons':dict(risk_counts),
  'medical_equivalence_final_state':'NOT_ESTABLISHED; SIGNED_STAGE08_GRADES_UNCHANGED',
  'holdout_outcome_access':'THIS_TOOL_READS_NO_PARTICIPANT_LEVEL_DATA',
  'scope_note':'Source field validation, document presence, and documentary method notes are NOT clinical bridge or interchangeability.'}
 jwrite(out/'Machine_Review_Summary.json',summary)
 md=[
 '# Stage08预测变量/结局测量异质性——自动方法学证据链复核（V2）','',
 f'- 源ZIP：`{srczip.name}`；SHA-256：`{sha_path(srczip)}`',
 f'- 审核时间（UTC）：`{summary["generated_utc"]}`',
 f'- 原证据包哈希：**{len(audit)}/{len(audit)} PASS**；CDC原签署缓存：**{len(signed_refs)}/{len(signed_refs)} PASS**。',
 f'- 外部文献快照包含且关键词定位：**{found_lit}/{len(lit_links)}**（其余不得视作已取证）。',
 f'- 88条时期×构念、176条逐方向评级、64条信息集准入、52条C级理由：**全部保留原始身份**。',
 f'- 本机上游可复核的元数据/代码：{verified_local}项通过，{summary["local_metadata_checks_missing"]}项缺失，{local_failed}项哈希不符；其他仅保留Mac原审计声明。',
 '', '## 科学结论与边界',
 '- 这次是**程序化来源、代码和方法学段落复核**，不是由专家独立签署的测量等价性证明。',
 '- 原Stage08的B/C等级及PERMITTED_WITH_CAVEAT、SENSITIVITY_ONLY、SUPPORT_ONLY均**未改动**。',
 '- 官方网页记录某时期仪器或问卷变化，可证明“变化存在”；不能仅据此计算这些变化造成多少Brier或TL差异。',
 '- CDC 2021–2023 HbA1c仪器桥接结论只适用于相应的官方比较；不能扩展为美韩跨国或美国所有时期等价。',
 '- 韩国KDCA资料如只有上一轮提取片段或PDF哈希，属于“定位证据”；并不等于完成韩文问卷逐字医学审查。',
 '- 任何教育重新分类、血压转换、I9/去腰围等都须另立敏感性方案并按规定重训，不能修改Stage04–15冻结结果。',
 '', '## C级问题与文献线索（无自动升级）','',
 '|自动C级原因|出现次数|已核验资料|仍需处理|','|---|---:|---|---|'
 ]
 for reason,count in sorted(risk_counts.items(),key=lambda kv:(-kv[1],kv[0])):
  ids=RISK_TO_EVIDENCE.get(reason,[])
  found=[e for e in ids if evidence_map.get(e,{}).get('archive_status')=='ARCHIVED_SOURCE_TEXT_AND_HASH_VERIFIED']
  md.append(f'|`{reason}`|{count}|{"、".join(found) or "尚无直接快照"}|{RULES.get(reason,(None,None,"需专门审查"))[2]}|')
 md+=['','## 可重复证据索引',
 '- `C_Grade_52_Targeted_Review.csv`：每一条C级的原理由、直接来源、哈希、有限文献依据、不可消除的限制。',
 '- `Official_and_Literature_Evidence_12.csv`：每份官方/文献的URL、原始文档SHA-256、短段落定位和适用边界。',
 '- `Source_Snapshots/`：本次独立验证过的35份CDC及可用的附加文献快照。',
 '- `Period_Construct_88_Evidence_Chain.csv`：源字段、模型代码位置、国别/时期、原始出处及证据类型。',
 '- `Information_Set_64_Signed_Decisions.csv`：不变的准入等级及预测变量/结局分离字段。',
 '- `Original_Supplement_SHA_Audit.csv`、`Signed_CDC_Cache_35_Independent_Verification.csv`：可复算原始证据链。',
 '', '## 审稿人可直接采用的透明报告原则',
 '说明预测变量与结局均按调查年份追踪原始代码本及方法学变化；先保留签署的算法/变量协调规则，随后单独呈现官方材料支持的测量敏感性分析；对无法通过配对方法验证的跨国变化，限制为支持性结论，不能声称测量等价或因果归因。',
 '', '## 尚未完成的医学科学任务',
 '1. 仍需真实的美韩腰围测点、教育问法、血压聚合及HbA1c跨实验室桥接证据才能判定相应C级能否改变。',
 '2. 官方方法桥接结论需核对适用周期、目标人群、设备、误差范围，不能直接套用韩国。',
 '3. 医学专家批准、变更日期、评价集访问历史及新模型敏感性重训仍不在本程序自动可证范围。',
 '', f'**自动证据链复核结果：FILE_AND_METHOD_SOURCE_AUDIT_PASS_WITH_UNRESOLVED_CLINICAL_EQUIVALENCE**。'
 ]
 (out/'Medical_Method_Evidence_Chain_Review.md').write_text('\n'.join(md)+'\n',encoding='utf-8')
 (out/'Reviewer_Ready_Methods_Draft.md').write_text('''# Suggested methodological wording (draft, not peer-reviewed)\n\nSource-level predictor and outcome harmonization was traced to period-specific documentation and original transformation scripts. We separately audited the comparability of predictor definitions and HbA1c laboratory measurement. The signed Stage08 grades were retained without data-driven revision. Comparisons with documented measurement heterogeneity were reported under their existing prespecified evidence tiers. Evidence of an instrument or questionnaire change was not treated as proof of a clinically consequential difference, nor was a within-period bridge assumed to establish interchangeability between countries. Any alternative recoding or bridge-based model would require a separately versioned sensitivity protocol and refitting, where applicable, before evaluating outcomes in the target data.\n\n## Unresolved issue for reviewers\nThe present automatic source-chain audit documents method references, not independently validated cross-country measurement invariance. Results from comparisons graded SUPPORT_ONLY or SENSITIVITY_ONLY should not be promoted to confirmatory evidence without additional, independently approved methodology evidence.\n''',encoding='utf-8')
 return summary


def finalize(out):
 # Manifest excludes itself; files inside Source_Snapshots included for offline reproducibility.
 files=sorted((p for p in out.rglob('*') if p.is_file() and p.name!='Evidence_Chain_Manifest.json'),key=lambda p:str(p))
 mf={"file_sha256":{p.relative_to(out).as_posix():sha_path(p) for p in files},'created_utc':now(),'script_version':VERSION,'status':'SOURCE_CHAIN_AUDIT_NOT_EQUIVALENCE_CERTIFICATE'}
 jwrite(out/'Evidence_Chain_Manifest.json',mf)
 zip_path=out.parent/(out.name+'.zip')
 if zip_path.exists():raise FileExistsError(zip_path)
 with ZipFile(zip_path,'x',compression=ZIP_DEFLATED,compresslevel=7) as z:
  for f in sorted(out.rglob('*')):
   if f.is_file():z.write(f,arcname=out.name+'/'+f.relative_to(out).as_posix())
 return zip_path


def verify_package(p):
 with ZipFile(p) as z:
  names=z.namelist();m=[n for n in names if n.endswith('/Evidence_Chain_Manifest.json')]
  if len(m)!=1:raise RuntimeError('找不到唯一验证清单')
  mf=json.loads(z.read(m[0]));base=m[0].rsplit('/',1)[0]+'/'
  count=0
  for rel,expected in mf['file_sha256'].items():
   actual=sha_bytes(z.read(base+rel))
   if actual!=expected:raise RuntimeError(f'ZIP内部文件SHA不一致：{rel}')
   count+=1
  print(f'SUPPLEMENT_V2_PACKAGE_VERIFY_PASS | {count} files | {p.name}')
 return count


def main():
 a=argparse.ArgumentParser(description='Stage08 补充医学方法学证据链一键自动复核（只读）')
 a.add_argument('--project-root',default='.')
 a.add_argument('--evidence-zip',help='原Review_*_Supplement.zip，省略则自动搜索')
 a.add_argument('--out-root',help='新输出目录上级，默认项目内QC目录')
 a.add_argument('--verify-package',help='仅独立复核上次输出包SHA')
 args=a.parse_args()
 if args.verify_package:return verify_package(Path(args.verify_package).expanduser())
 root=Path(args.project_root).expanduser().resolve()
 src=find_package(root,args.evidence_zip)
 original,snapshots,audit,manifest=verify_input_zip(src)
 dest=Path(args.out_root).expanduser().resolve() if args.out_root else (root/'14_Quality_Control_and_Audit/Stage08/Supplementary_Medical_Evidence_Review')
 dest.mkdir(parents=True,exist_ok=True)
 newrun='Medical_Evidence_Chain_'+now();out=dest/newrun
 out.mkdir(exist_ok=False)
 summary=make_report(out,root,src,original,snapshots,audit,manifest)
 package=finalize(out)
 verify_package(package)
 print('SOURCE_ZIP_SHA256:',sha_path(src))
 print('SUPPLEMENT_ORIGINAL_HASH_CHECKS:',summary['original_supplement_files_verified'])
 print('SIGNED_CDC_CACHE_CHECKS:',summary['signed_cdc_snapshots_verified'])
 print('EVIDENCE_SOURCE_TEXT_LOCATED:',str(summary['archived_literature_text_located'])+'/'+str(summary['external_literature_total']))
 print('CONSTRUCT_PERIOD:',summary['construct_period_records'],'DIRECTIONAL:',summary['original_directional_records'],'C_GRADE:',summary['original_c_grade_records'],'GATES:',summary['original_gate_records'])
 print('MEDICAL_EQUIVALENCE:',summary['medical_equivalence_final_state'])
 print('RESULT_ZIP:',package)
 print('RESULT_ZIP_SHA256:',sha_path(package))
 print('SIGNED_FILES_MODIFIED: NO')
 return 0

if __name__=='__main__':
 try:sys.exit(main())
 except Exception as e:
  print('STAGE08_EVIDENCE_CHAIN_ERROR:',type(e).__name__,str(e),file=sys.stderr)
  sys.exit(2)
