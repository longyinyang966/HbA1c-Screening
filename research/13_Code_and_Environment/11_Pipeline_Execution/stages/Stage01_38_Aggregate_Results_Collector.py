#!/usr/bin/env python3
"""Read-only collector: aggregate results Stage01-38, never respondent-level datasets."""
from pathlib import Path
from datetime import datetime
import csv, hashlib, io, json, os, re, sys, zipfile

ROOT = Path.cwd().resolve()
if not (ROOT/'07_Statistical_Results').is_dir() or not (ROOT/'14_Quality_Control_and_Audit').is_dir():
    sys.exit('[BLOCK] 请先 cd 到 HbA1c_Information_Algorithm_Study 项目根目录')

OUT = Path.home()/'Downloads'/('Stage01-38_Aggregate_Results_'+datetime.now().strftime('%Y%m%d_%H%M%S')+'.zip')
OUT.parent.mkdir(parents=True,exist_ok=True)
SCAN = [d for d in ROOT.iterdir() if d.is_dir() and re.match(r'^(03|04|05|06|07|08|09|10|14)_',d.name)]
MAX_FILE = 12 * 1024 * 1024
MAX_ALL = 300 * 1024 * 1024
MAX_CSV_ROWS = 60000
STAGE_RE = re.compile(r'\bStage\s*0?([1-9]|[12][0-9]|3[0-8])([AB])?\b',re.I)
FROZEN = set()
QC = ROOT/'14_Quality_Control_and_Audit'
for p in QC.glob('Stage*/Scientific_Freeze/*/*APPROVED*.json'):
    m = STAGE_RE.search(p.parts[-4])
    if m: FROZEN.add((f'Stage{int(m.group(1)):02d}{(m.group(2) or "").upper()}',p.parent.name))

BAD_NAME = re.compile(
 r'raw|read[_-]?only|individual|respondent|participant|person[_-]?level|subject[_-]?level|'
 r'patient|person[_-]?id|household|microdata|record[_-]?level|full[_-]?design|'
 r'full[_-]?survey|full[_-]?frame|clinical[_-]?(release|with|data)|'
 r'prediction|predictions|score[_-]?rows|fold[_-]?assign|'
 r'source[_-]?map|local[_-]?only|restricted|credential|secret|token|keyring|'
 r'input[_-]?data|raw[_-]?data|staging|cache|temp|failure|traceback|'
 r'[_-]xpt\b|\.sas\b|\.parquet|\.feather|\.pkl|\.joblib|\.rds|\.rdata',re.I)
BAD_COL = re.compile(r'^(id|seqn|pid|participant_?id|person_?id|subject_?id|respondent_?id|'
 r'household_?id|person_?key|survey_psu_key|survey_stratum_key|psu|strata|'
 r'cluster|f4|y|w|p5|p7|p10|l5|l7|l10|d510|d57|d710|'
 r'evaluation_weight_25|y_hba1c_ge_5p7_candidate)$|'
 r'^(p_s[0-9]|i5_age$|i5_bmi$|i5_female$|age_years$|waist_cm$)',re.I)
EXTS = {'.csv','.tsv','.json','.md','.txt','.log'}
AGG_HINT = re.compile(r'manifest|audit|approval|freeze|contract|plan|summary|results?|'
 r'metrics?|report|qc|quality|limits?|evidence|scientific|evaluation|validation|'
 r'comparison|contrast|reconciliation|performance|design|statistic|topk|dca|'
 r'capture|calibration|brier|fairness|equity|sensitivity|robustness|'
 r'coverage|ablation|source_sha256|cohort_flow|flowchart|metadata',re.I)
LOCAL = re.compile(r'(?<!\w)/(?:Users|home)/[^\s"\'<>]+')
PERSON_KEYS = re.compile(r'"(?:participant_id|respondent_id|person_id|seqn)"\s*:',re.I)

included, skipped, stage_counts = [], [], {}
used_bytes=0

def record_skip(path,why):
    skipped.append([path,why])

def status_for(p):
    m=STAGE_RE.search(p.as_posix())
    if not m:return ('UNCLASSIFIED','', '')
    stage=f'Stage{int(m.group(1)):02d}{(m.group(2) or "").upper()}'
    rid=next((c for c in p.parts if re.match(r'^Stage(?:0?\d+)(?:[AB])?_\d{8}T\d{6}',c,re.I)), '')
    return (('FROZEN' if (stage,rid) in FROZEN else 'UNVERIFIED'),stage,rid)

def csv_safe(data,ext):
    try:
        text=data.decode('utf-8-sig')
        rd=csv.reader(io.StringIO(text), delimiter='\t' if ext=='.tsv' else ',')
        cols=next(rd,None)
        if not cols:return False,'无表头'
        if len(cols)>200:return False,'字段过多，需人工核查'
        if any(BAD_COL.search(x.strip()) for x in cols):return False,'检测到逐人数据/调查框字段'
        names={x.strip().lower() for x in cols}
        if {'age','sex','bmi','y'} <= names or ('y' in names and any(x.startswith('p_') for x in names)):
            return False,'疑似逐人预测矩阵'
        if sum(1 for _ in rd)>MAX_CSV_ROWS:return False,'行数超过60000，需人工核查'
        return True,''
    except Exception as e:
        return False,'CSV解析失败:'+type(e).__name__

def is_allowed(p):
    rel=p.relative_to(ROOT).as_posix()
    if p.is_symlink():return False,'符号链接不跟随'
    if p.suffix.lower() not in EXTS:return False,'不属于可审阅汇总文本格式'
    if BAD_NAME.search(p.name):return False,'受限/逐人/非正式文件名'
    if p.stat().st_size>MAX_FILE:return False,'单文件超过12MB，保守排除'
    if p.stat().st_size==0:return False,'空文件'
    if not AGG_HINT.search(p.name) and not rel.startswith('07_Statistical_Results/'):
        return False,'非结果目录且名称不能证明为汇总文件'
    return True,''

with zipfile.ZipFile(OUT,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
    for base in sorted(SCAN):
        for parent, dirs, files in os.walk(base,followlinks=False):
            dirs[:]=sorted(d for d in dirs if d not in {'__pycache__','.git','.venv','node_modules'}
                           and not BAD_NAME.search(d))
            for name in sorted(files):
                p=Path(parent)/name
                rel=p.relative_to(ROOT).as_posix()
                try:
                    okay,why=is_allowed(p)
                    if not okay:record_skip(rel,why);continue
                    b=p.read_bytes()
                    if p.suffix.lower() in ('.csv','.tsv'):
                        okay,why=csv_safe(b,p.suffix.lower())
                        if not okay:record_skip(rel,why);continue
                    else:
                        try:
                            txt=b.decode('utf-8-sig')
                        except UnicodeError:
                            record_skip(rel,'非UTF-8文本');continue
                        if PERSON_KEYS.search(txt) and p.name.lower().find('manifest')<0:
                            record_skip(rel,'文本包含潜在受试者ID键');continue
                    # Exclude all run outputs unless they belong to a frozen run when this stage has approved freezes.
                    status,stage,rid=status_for(p.relative_to(ROOT))
                    if rel.startswith('07_Statistical_Results/') and stage and rid:
                        has_stage_freeze=any(x[0]==stage for x in FROZEN)
                        if has_stage_freeze and status!='FROZEN':
                            record_skip(rel,'旧运行/非批准冻结版本');continue
                    if used_bytes+len(b)>MAX_ALL:
                        record_skip(rel,'汇总包达到300MB上限');continue
                    original_sha=hashlib.sha256(b).hexdigest()
                    # Redact local home paths only (no frozen source is altered on disk).
                    redacted=LOCAL.sub('[LOCAL_HOME_PATH_REDACTED]',b.decode('utf-8-sig'))
                    cooked=redacted.encode('utf-8')
                    arc='Collected_Results/'+rel
                    z.writestr(arc,cooked)
                    used_bytes+=len(b)
                    included.append([rel,status,stage,rid,len(b),original_sha,hashlib.sha256(cooked).hexdigest(),int(b!=cooked)])
                    if stage:stage_counts[stage]=stage_counts.get(stage,0)+1
                except (OSError,ValueError) as e:
                    record_skip(rel,'读取失败:'+type(e).__name__)
    def sheet(name,header,rows):
        buf=io.StringIO();w=csv.writer(buf);w.writerow(header);w.writerows(rows)
        z.writestr(name,buf.getvalue().encode('utf-8-sig'))
    sheet('INDEX_Included.csv',['relative_path','freeze_status','stage','run_id','original_bytes','original_sha256','packaged_sha256','redacted_home_paths'],included)
    sheet('INDEX_Skipped.csv',['relative_path','reason'],skipped)
    sheet('INDEX_Stage01_38.csv',['stage','included_files','has_detected_freeze'],[
        [f'Stage{n:02d}',stage_counts.get(f'Stage{n:02d}',0),int(any(s==f'Stage{n:02d}' for s,_ in FROZEN))]
        for n in range(1,39)])
    readme='''Stage01–38 科研汇总结果只读导出包\n\n此包收集已存在的统计汇总表、结果报告与审计/冻结元数据，不包含原始数据、受试者级记录、逐人预测、完整调查设计文件和本地源映射。\n\n1. Collected_Results/: 保留原项目相对路径；表格及统计结论。\n2. INDEX_Included.csv: 原件 SHA256、打包件 SHA256、冻结状态。若本地 home 绝对路径被脱敏，两个 SHA256 可能不同。\n3. INDEX_Skipped.csv: 未打包文件及原因；这是覆盖性审核索引，不代表文件均存在科研问题。\n4. INDEX_Stage01_38.csv: 阶段覆盖情况；0项表示本次规则下未收录，不代表该阶段未运行。\n5. FROZEN 仅代表检测到对应运行号的 APPROVED 冻结文件；本打包器没有再次独立验证整条冻结哈希链。\n6. UNVERIFIED/UNCLASSIFIED 数据不可与正式冻结结论混淆。\n7. Stage38 已完成审计的状态由用户 Mac 冻结日志判定，不由此包重新进行R复算。\n8. 不包含受限微观数据，不允许由此包主张全候选人群可评分或指南比较已完成。\n'''
    z.writestr('README_FIRST_中文.txt',readme)

with zipfile.ZipFile(OUT) as check:
    bad=check.testzip()
    if bad:sys.exit('[BLOCK] ZIP完整性测试失败:'+bad)
print('[AGGREGATE_PACKAGE_READY]',OUT)
print('[INCLUDED]',len(included),'[EXCLUDED_OR_REVIEW]',len(skipped))
print('[SIZE_MB]',round(OUT.stat().st_size/1024**2,2))
print('[STAGE_COVERAGE]',','.join(f'{x}:{c}' for x,c in sorted(stage_counts.items())))
print('[SHA256]',hashlib.sha256(OUT.read_bytes()).hexdigest())
print('只上传上述 ZIP；不要另行上传原始 XPT/SAS、Parquet 或 Full_Design_For_R 文件。')
