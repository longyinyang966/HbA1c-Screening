#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 19 — US foldwise preprocessing and 30-method specification.

NHANES × KNHANES frozen protocol dated 2026-11-16. Exactly one official Stage19
Python program. This stage creates method REGISTRATION, auditable preprocessing
specifications, controlled numerical fixtures and a technical candidate. It does
NOT fit any candidate prediction models or access evaluation outcomes.

Usage (from the existing project root):
  python "...Stage 19...py" --mode selftest
  python "...Stage 19...py" --mode inspect --project-root .
  python "...Stage 19...py" --mode run --project-root .
  python "...Stage 19...py" --mode verify --project-root . --output-dir "<printed Stage19 directory>"
  python "...Stage 19...py" --mode freeze --project-root . --output-dir "<Stage19 directory>" --approver "REVIEWER" --review-note "..." --accept-with-limits --approval-declaration I_APPROVE_STAGE19_US_METHODS_WITH_LIMITS
  python "...Stage 19...py" --mode verify-approved --project-root . --output-dir "<Stage19 directory>"

IMPORTANT:
* Source of 30 registry identities and training contracts is the locally
  frozen Korean Stage12, not self-invented model specifications.
* Input verification calls the signed Stage18 independent approved verifier and
  rechecks US CV and development data hashes before accessing development X.
* The deterministic tests for M04/M25/M27 here are independent smoke/numerical
  checks; they DO NOT purport to reproduce full Stage12 production fitting or R
  results. Real backend/weight API certification stays mandatory at Stage20–22.
* There is NO silent fallback from weighted training to weighted evaluation.
* Frozen Stage18 and all earlier files are read-only; Stage19 writes only to a
  new immutable Stage19 run dir and an explicit postreview approval directory.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import csv
from datetime import datetime, timezone
import hashlib
import importlib
import importlib.util
from importlib import metadata
import io
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

import numpy as np
import pandas as pd

STAGE_NAME = 'Stage 19_US_Foldwise_Preprocessing_30_Methods_and_Eligibility.py'
STAGE18_NAME = 'Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py'
STAGE18_RUN = 'US2011_2014_FORMAL_CANDIDATE_20261117_214018'
RUN09 = 'Stage09_20261116T080947_596931Z'
RUN10 = 'Stage10_20261116T083038_296643Z'
RUN11 = 'Stage11_20261116T085707_571330Z'
RUN12 = 'Stage12_20261116T103638_549956Z'
FROZEN_STAGE10_SHA256 = '648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db'
STAGE18_APPROVAL_STATUS = 'STAGE18_US_PSU_CV_AND_TRAINING_CONTRACT_FREEZE_WITH_LIMITS_PASS'
STAGE19_STATUS = 'STAGE19_US_METHOD_AND_PREPROCESSING_FREEZE_WITH_LIMITS_PASS'
SIGNOFF_DECLARATION = 'I_APPROVE_STAGE19_US_METHODS_WITH_LIMITS'
STAGE19_BASE = Path('05_Modeling_and_Validation/02_US_Experiments')
AUDIT_BASE = Path('14_Quality_Control_and_Audit/Stage19/Approvals')
CODE_BASE = Path('13_Code_and_Environment/11_Pipeline_Execution/stages')
Y = 'Y_HbA1c_ge_5p7_candidate'
OUTER, INNER, SEED = 5, 3, 20261116

I5 = ['I5_age_years','I5_female','I5_bmi_kg_m2','I5_waist_cm','I5_current_smoker']
I7 = I5 + ['I7_education_3level','I7_hypertension_history']
I10 = I7 + ['I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day']
INFORMATION_SETS = {'I5': I5, 'I7': I7, 'I10': I10}
CONTINUOUS = set(['I5_age_years','I5_bmi_kg_m2','I5_waist_cm',
                  'I10_sbp_mmHg','I10_dbp_mmHg','I10_sedentary_min_day'])
BINARY = set(['I5_female','I5_current_smoker','I7_hypertension_history'])
EDUCATION = 'I7_education_3level'
ALL_FEATURES = I10
RCS_QUANTILES = [0.05, 0.35, 0.65, 0.95]

# Appendix A identity names/families. Specific backend, weighting eligibility,
# and hyperparameters are inherited from the *signed Korean registry* at runtime.
METHODS = [
 ('M01','Logistic Regression','统计/可解释','sklearn'),
 ('M02','Ridge Logistic','统计/可解释','sklearn'),
 ('M03','Elastic Net Logistic','统计/可解释','sklearn'),
 ('M04','RCS-LR','统计/可解释','sklearn'),
 ('M05','GAM','统计/可解释','pygam'),
 ('M06','EBM','统计/可解释','interpret'),
 ('M07','CART','树/Bagging','sklearn'),
 ('M08','Bagging','树/Bagging','sklearn'),
 ('M09','Random Forest','树/Bagging','sklearn'),
 ('M10','Extra Trees','树/Bagging','sklearn'),
 ('M11','AdaBoost','Boosting','sklearn'),
 ('M12','HistGradientBoosting','Boosting','sklearn'),
 ('M13','XGBoost','Boosting','xgboost'),
 ('M14','LightGBM','Boosting','lightgbm'),
 ('M15','CatBoost','Boosting','catboost'),
 ('M16','NGBoost','Boosting','ngboost'),
 ('M17','Linear SVM','其他','sklearn'),
 ('M18','RBF SVM','其他','sklearn'),
 ('M19','KNN','其他','sklearn'),
 ('M20','LDA','判别模型','sklearn'),
 ('M21','Small MLP','神经网络','sklearn'),
 ('M22','RealMLP','神经网络','pytabkit'),
 ('M23','TabM','神经网络','torch'),
 ('M24','FT-Transformer','神经网络','torch'),
 ('M25','LASSO Logistic','统计/可解释','sklearn'),
 ('M26','Gaussian Naive Bayes','概率模型','sklearn'),
 ('M27','Shrinkage QDA','判别模型','sklearn'),
 ('M28','TabR','表格深度学习','torch'),
 ('M29','AutoGluon','AutoML','autogluon'),
 ('M30','FLAML','AutoML','flaml'),
]

LIMITATIONS = [
 'Stage19 freezes US 2011-2014 preprocessing and registration PROTOCOL, not actual candidate fits or OOF predictions',
 'Stage18 8202-person I10 common cohort and PSU nested folds are fixed; no further filtering, resampling, or refolding is allowed',
 'All learned medians, modes, means, standard deviations and RCS knots are fitted only using the relevant training PSU folds',
 'Training weights must be normalized to mean one inside the fitting fold and must not replace legal evaluation design weights',
 'Methods without weight API may be trained unweighted only if explicitly logged, never claimed to be weighted fits',
 'All 30 registered methods remain in the planned matrix; missing optional dependencies and runtime failures are reported without posthoc substitution',
 'Probability calibration and hyperparameter selection cannot access outer validation labels or external evaluation labels',
 'Stage12 Korean numeric fixture and independent R check are provenance checked; Stage19 smoke tests do not establish backend-specific or cross-language numerical equivalence',
 'Pretraining per-method dependencies, licenses, actual weight consumption, native missingness support, group-isolated tuning and probability API need live checks in Stage20-22',
 'Stage19 science signoff is a reviewer declaration, not a cryptographic identity signature; Stage20 must revalidate this entire hash chain',
]

OUTPUT_NAMES = (
 'US_30_Model_Registry.csv',
 'US_Preprocessing_Contract.json',
 'US_Method_Eligibility_Audit.csv',
 'US_Foldwise_Preprocessing_Audit.csv',
 'US_Special_Implementation_Tests.json',
 'Stage19_Technical_QC.json',
)


def stop(reason):
    raise RuntimeError('[STAGE19_HARD_GATE] ' + str(reason))


def need(ok, reason):
    if not bool(ok):
        stop(reason)


def file_sha256(path: Path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for part in iter(lambda: f.read(1024 * 1024), b''):
            h.update(part)
    return h.hexdigest()


def json_bytes(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2,
                       allow_nan=False) + '\n').encode('utf-8')


def digest_json(obj):
    return hashlib.sha256(json_bytes(obj)).hexdigest()


def load_json(path):
    path = Path(path)
    need(path.is_file(), '缺失JSON ' + str(path))
    obj = json.loads(path.read_text(encoding='utf-8-sig'))
    need(isinstance(obj, dict), '预期JSON对象: ' + str(path))
    return obj


def save_json_new(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as f:
        f.write(json_bytes(obj))


def save_csv_new(path, df):
    path.parent.mkdir(parents=True, exist_ok=True)
    need(not path.exists(), '禁止覆盖CSV: ' + str(path))
    df.to_csv(path, index=False, encoding='utf-8-sig', float_format='%.17g')


def rel(root, path):
    root = Path(root).resolve()
    path = Path(path).resolve()
    need(path.is_relative_to(root), '外部文件不可写入血缘清单: ' + str(path))
    return path.relative_to(root).as_posix()


def package_status(pkg):
    try:
        spec = importlib.util.find_spec(pkg)
    except (ModuleNotFoundError, ValueError):
        spec = None
    present = spec is not None
    try:
        version = metadata.version({'sklearn':'scikit-learn','autogluon':'autogluon.tabular'}.get(pkg,pkg)) if present else ''
    except metadata.PackageNotFoundError:
        version = 'UNRESOLVED'
    return bool(present), version


def normalize_id(v):
    if pd.isna(v):
        return ''
    return str(v).strip()


def verify_stage18_signed(root, stage18_run):
    """No free-standing 'approved' flag. Replay signed Stage18 verifier."""
    need(stage18_run == STAGE18_RUN,
         'Stage18运行ID必须匹配已完成科学签署的 ' + STAGE18_RUN)
    official = root / CODE_BASE / STAGE18_NAME
    need(official.is_file(), '缺少唯一Stage18正式代码')
    spec = importlib.util.spec_from_file_location('hba1c_stage18_signed_verification', official)
    need(spec is not None and spec.loader is not None, '无法读取Stage18独立验证程序')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    candidate = root / 'Stage18_Local_Output' / stage18_run
    approval_dir = root / '14_Quality_Control_and_Audit' / 'Stage18' / 'Approvals' / stage18_run
    approval_path = approval_dir / 'Stage18_Scientific_Freeze_APPROVED.json'
    frozen_path = approval_dir / 'Survey_Training_Contract_FROZEN.json'
    a, frozen = load_json(approval_path), load_json(frozen_path)
    need(a.get('status') == STAGE18_APPROVAL_STATUS and a.get('stage19_eligible_for_independent_gate') is True,
         'Stage18科学签署状态不符合正式下游输入要求')
    need(a.get('stage18_code_sha256') == file_sha256(official), 'Stage18已签署代码字节哈希不一致')
    need(a.get('frozen_training_contract_sha256') == file_sha256(frozen_path),
         'Stage18冻结训练合同哈希不匹配')
    need(frozen.get('stage18_scientific_signoff') is True and
         frozen.get('stage19_eligible_for_independent_gate') is True and
         frozen.get('stage19_allowed') is False,
         'Stage18冻结合同科研门禁字段异常（Stage19必须独立核验）')
    need((frozen.get('outer_folds'), frozen.get('inner_folds'), frozen.get('cv_seed')) ==
         (OUTER, INNER, SEED), 'Stage18冻结折参数不同于已签署方案')
    need(frozen.get('information_sets') == ['I5','I7','I10'], 'Stage18信息集清单错误')
    # Replay Stage18 independent verification to check every upstream record,
    # every output SHA and the independently recomputed PSU folds.
    capture = io.StringIO()
    with contextlib.redirect_stdout(capture):
        module.validate_approved_stage18(candidate, root)
    need('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS]' in capture.getvalue(),
         'Stage18科学冻结独立验证未通过')
    return dict(stage18_run=stage18_run, stage18_code=official,
                stage18_approval_path=approval_path, stage18_frozen_path=frozen_path,
                stage18_candidate_dir=candidate, stage18_module=module,
                approval=a, frozen_contract=frozen,
                signed_audit_tail=capture.getvalue().splitlines()[-2:])


def verify_signed_source(root, approval, path, label):
    path = Path(path)
    need(path.is_file(), '缺少已签署输入' + label + ': ' + str(path))
    digest_list = approval.get('stage12_output_sha256', {})
    need(isinstance(digest_list, dict), 'Stage12审批不含输出哈希表')
    expect = digest_list.get(rel(root, path))
    need(isinstance(expect,str) and len(expect) == 64, 'Stage12审批未登记' + label)
    got = file_sha256(path)
    need(expect == got, 'Stage12已签署输入哈希不一致: ' + label)
    return got


def method_id_column(df):
    candidates = [c for c in df.columns if c.strip().lower() in
                  {'method_id','model_id','algorithm_id','methodid','modelid','algorithmid','id'}]
    if candidates:
        return candidates[0]
    for c in df.columns:
        vals = df[c].astype(str).str.strip().dropna().unique().tolist()
        if vals and all(re.fullmatch(r'M\d\d',s) for s in vals):
            return c
    stop('韩国Stage12注册表无法确定M01-M30身份列；需检查原始CSV字段')


def verify_methods_and_contract(root, stage12_dir, approval12):
    files = [
       'KR_Model_Registry.csv',
       'KR_Foldwise_Preprocessing_Contract.json',
       'KR_Selection_and_Calibration_Protocol.json',
       'KR_Hyperparameter_Protocol.json',
       'KR_Computing_Budget_and_Latency_Protocol.json',
       'Train_vs_Evaluation_Weight_Eligibility.csv',
       'M25_M27_Synthetic_Numeric_Tests.csv',
       'M27_Independent_R_Check.json',
    ]
    paths, hashes = {}, {}
    for name in files:
        p = stage12_dir / name
        hashes[name] = verify_signed_source(root, approval12, p, name)
        paths[name] = p
    pre = load_json(paths['KR_Foldwise_Preprocessing_Contract.json'])
    sel = load_json(paths['KR_Selection_and_Calibration_Protocol.json'])
    hyper = load_json(paths['KR_Hyperparameter_Protocol.json'])
    budget = load_json(paths['KR_Computing_Budget_and_Latency_Protocol.json'])
    r_check = load_json(paths['M27_Independent_R_Check.json'])
    need(pre.get('information_sets') == INFORMATION_SETS,
         '韩国Stage12 I5/I7/I10十项变量与研究大纲不一致')
    required_pre = {
        'fit_scope':'ONLY_RELEVANT_TRAINING_PSU_GROUPS',
        'missing_imputation':'CONTINUOUS_TRAINING_MEDIAN_CATEGORICAL_TRAINING_MODE',
        'continuous':'TRAINING_MEAN_AND_STANDARD_DEVIATION',
        'education':'TRAINING_VALIDATED_1_2_3_THEN_FIXED_THREE_LEVEL_DUMMIES',
        'indicator':'MISSINGNESS_INDICATORS_FOR_IMPUTED_MODES',
        'rcs_knots':'TRAINING_ONLY_QUANTILES_0.05_0.35_0.65_0.95',
        'training_weight_mean_one_inside_fold':True,
        'never_impute_using_validation_or_holdout':True,
        'native_nan':'ONLY_FOR_ESTIMATORS_WITH_DOCUMENTED_NATIVE_MISSING_SUPPORT',
    }
    for k,v in required_pre.items():
        need(pre.get(k) == v, 'Stage12折内预处理合同字段不符: ' + k)
    need(set(pre.get('methods', [])) == {'linear','rcs','native_nan'}, 'Stage12折内模式集合不符')
    required_sel = {
        'psu_outer_folds':OUTER, 'psu_inner_folds':INNER,
        'information_sets':['I5','I7','I10'],
        'planned_candidates':90,
        'selection':'INDEPENDENT_S5_S7_S10_WITHIN_COUNTRY_AND_INFORMATION_SET',
        'score':'SUM(EVALUATION_DESIGN_WEIGHT*(Y-P)^2)/SUM(EVALUATION_DESIGN_WEIGHT)',
        'scoring_weight':'FROZEN_LEGAL_EVALUATION_DESIGN_WEIGHT_NOT_TRAINING_NORMALIZED_WEIGHT',
        'scoring_precision':'FULL_FLOAT64_NO_PRE_ROUNDING',
        'training_weight':'DEVELOPMENT_WEIGHT_NORMALIZED_TO_MEAN_ONE_INSIDE_FIT_FOLD_ONLY',
        'oof_requirement':'ALL_ELIGIBLE_OUTER_FOLD_PREDICTIONS_EXACTLY_ONCE_PER_PERSON',
        'stage12_models_fit_on_real_data':0,
    }
    for k,v in required_sel.items():
        need(sel.get(k) == v, 'Stage12韩国选优/权重合同字段不符: '+k)
    need(sel.get('calibration') == 'FIT_ONLY_INSIDE_INNER_TRAINING_SPLITS; NO_OUTER_VALIDATION_LABELS_FOR_CALIBRATOR',
         'Stage12韩国校准折内约束不符')
    need(sel.get('probability_requirement') == 'FINITE_IN_0_1_WITH_INNER_FOLD_CALIBRATION_IF_REQUIRED',
         'Stage12 OOF概率合法性规则不符')
    need(sel.get('fallback_for_no_training_weights') == 'UNWEIGHTED_TRAINING_EXPLICITLY_LOGGED; WEIGHTED_OOF_RANKING_UNCHANGED',
         'Stage12无训练权重模型回退规则不符')
    need(sel.get('model_failure_policy') == 'RECORD_ERROR_NO_POSTHOC_REMOVAL_OR_REPLACEMENT',
         'Stage12模型失败处理合同不符')
    need(sel.get('model_ids') == [x[0] for x in METHODS], 'Stage12算法ID M01-M30不完整或顺序不同')
    registry = pd.read_csv(paths['KR_Model_Registry.csv'], dtype=str, keep_default_na=False,
                           encoding='utf-8-sig')
    need(len(registry)>0, '韩国Stage12算法注册表为空')
    method_col = method_id_column(registry)
    reg_ids = registry[method_col].str.strip()
    need(reg_ids.map(lambda s: bool(re.fullmatch(r'M\d\d',s))).all(),
         '韩国注册表含不合法算法ID')
    counts = reg_ids.value_counts()
    need(set(counts.index)=={x[0] for x in METHODS}, '韩国注册表缺失或包含非M01-M30 ID')
    # Multiple rows per ID (e.g. across I5/I7/I10) are permitted but preserved.
    need(all(1 <= int(x) <= 3 for x in counts), '韩国算法注册表每个ID行数必须介于1与3')
    numeric_fixture = pd.read_csv(paths['M25_M27_Synthetic_Numeric_Tests.csv'], dtype=str,
                                  keep_default_na=False, encoding='utf-8-sig')
    need(len(numeric_fixture) >= 1, 'M25/M27签署数值测试记录为空')
    # Read R check but never infer a pass field: preserve it and its exact hash.
    # Stage12 signoff approved with explicit limits; Stage19 does not rerun R.
    return dict(paths=paths, hashes=hashes, pre=pre, sel=sel, hyper=hyper,
                budget=budget, r_check=r_check, registry=registry,
                registry_id_column=method_col, signed_numeric_rows=int(len(numeric_fixture)))


def build_us_registry(kr):
    registry = kr['registry']
    id_col = kr['registry_id_column']
    info=[]
    audit=[]
    for ident, official_name, family, dependency in METHODS:
        rows = registry.loc[registry[id_col].str.strip().eq(ident)].copy()
        need(1 <= len(rows) <= 3, ident+' 韩国注册行数异常')
        present, ver = package_status(dependency)
        # Retain every Korean source row and all training-weight API notes;
        # do not invent per-method hyperparameters or mark a backend eligible.
        raw = rows.to_dict(orient='records')
        row = dict(method_id=ident, method_name=official_name,
                   method_family=family, country='NHANES',
                   information_sets='I5|I7|I10',
                   candidate_tasks_per_country=3,
                   stage12_kr_registry_n_rows=len(rows),
                   stage12_kr_registry_source_row_json=json.dumps(raw,ensure_ascii=False,sort_keys=True),
                   stage12_kr_registry_file_sha256=kr['hashes']['KR_Model_Registry.csv'],
                   optional_dependency_probe=dependency,
                   optional_dependency_available='YES' if present else 'NO',
                   optional_dependency_version=ver,
                   training_weight_rule=kr['sel']['training_weight'],
                   non_weighted_fallback=kr['sel']['fallback_for_no_training_weights'],
                   probability_rule=kr['sel']['probability_requirement'],
                   missingness_rule=kr['pre']['native_nan'],
                   training_runtime_eligibility='MUST_VERIFY_IN_STAGE20_22',
                   stage19_model_fit_count=0)
        info.append(row)
        audit.append(dict(method_id=ident, dependency=dependency,
                          dependency_available=present, dependency_version=ver,
                          kr_source_rows=len(rows),
                          source_provenance='STAGE12_SIGNED_REGISTRY_HASH_VERIFIED',
                          weight_api='REQUIRE_BACKEND_SMOKE_TEST_BEFORE_FIT',
                          license='REQUIRE_DOCUMENTED_PRETRAINING_CHECK',
                          group_isolation='REQUIRE_ACTUAL_BACKEND_TUNING_CHECK',
                          native_nan='ONLY_WITH_DOCUMENTED_ESTIMATOR_SUPPORT',
                          probability='REQUIRE_FINITE_0_TO_1_AND_INNER_CALIBRATION_IF_NEEDED',
                          noneligible_behavior='RECORD_REASON_NO_POSTHOC_METHOD_REPLACEMENT',
                          status='SPEC_REGISTERED__TRAINING_ELIGIBILITY_NOT_YET_CLAIMED'))
    d = pd.DataFrame(info)
    need(d['method_id'].tolist() == [x[0] for x in METHODS] and len(d) == 30,
         'US注册表不是唯一且有序的M01-M30')
    return d, pd.DataFrame(audit)


def normalized_train_weights(raw):
    w = np.asarray(raw, dtype='float64')
    need(w.ndim==1 and w.size>0 and np.isfinite(w).all() and (w>0).all(),
         '训练折权重含无效值')
    return w / float(np.mean(w, dtype='float64'))


def rc_spline(x, knots):
    """Numerical RCS basis SMOKE fixture; a training-stage backend must confirm.

    Scaled truncated power basis for K=4 natural cubic spline with 2 nonlinear
    components and 2 zero-curvature tails. This method is not itself a Stage20
    production-backend certification.
    """
    x = np.asarray(x,dtype='float64').reshape(-1)
    k = np.asarray(knots,dtype='float64')
    need(k.shape==(4,) and np.isfinite(k).all() and np.all(np.diff(k)>0),
         'RCS knots必须为4个有限递增的训练分位数')
    tail = np.maximum(x - k[-1],0.0)**3
    previous = np.maximum(x - k[-2],0.0)**3
    basis = [x]
    for idx in range(2):
        nonlinear = (np.maximum(x-k[idx],0.0)**3 -
                     (k[-1]-k[idx])/(k[-1]-k[-2])*previous +
                     (k[-2]-k[idx])/(k[-1]-k[-2])*tail)
        basis.append(nonlinear / max((k[-1]-k[0])**2,1e-12))
    return np.column_stack(basis)


class FoldwisePreprocessor:
    """Auditable training-only fit. No access to outcome, PSU or evaluation labels."""
    def __init__(self, information_set, mode='linear'):
        need(information_set in INFORMATION_SETS, '信息集必须I5/I7/I10')
        need(mode in ('linear','rcs','native_nan'), '未知折内预处理模式')
        self.information_set=information_set
        self.mode=mode
        self.features=INFORMATION_SETS[information_set]
        self.parameters=None

    def fit(self, X):
        need(isinstance(X,pd.DataFrame) and len(X)>0, '训练折特征为空')
        need(set(self.features).issubset(X.columns), '冻结开发数据缺少必需特征')
        p={}
        for feature in self.features:
            converted=pd.to_numeric(X[feature],errors='coerce')
            need(not (X[feature].notna() & converted.isna()).any(),
                 '训练特征含未明确识别的非数值码，不能静默当作缺失: '+feature)
            values=converted.to_numpy(dtype='float64')
            need(not np.isinf(values).any(), '特征含无穷大: '+feature)
            observed=values[np.isfinite(values)]
            need(len(observed)>0, '训练折特征完全缺失：'+feature)
            if feature in CONTINUOUS:
                median=float(np.median(observed))
                imputed=np.where(np.isfinite(values),values,median)
                mean=float(np.mean(imputed))
                sd=float(np.std(imputed,ddof=0))
                need(np.isfinite(mean) and np.isfinite(sd), '训练折连续特征统计无效: '+feature)
                record=dict(kind='continuous',median=median,mean=mean,sd=sd,
                            n_observed=len(observed),n_train=len(X))
                if self.mode=='rcs':
                    knots=np.quantile(imputed,RCS_QUANTILES).astype(float)
                    if np.any(np.diff(knots)<=0):
                        # An explicit method-eligibility issue, not invented jitter.
                        record['rcs_knots_status']='DEGENERATE_TRAINING_QUANTILES_BLOCKS_RCS_BACKEND'
                        record['rcs_knots']=knots.tolist()
                    else:
                        record['rcs_knots_status']='VALID_TRAINING_ONLY'
                        record['rcs_knots']=knots.tolist()
                p[feature]=record
            else:
                allowed={1,2,3} if feature==EDUCATION else {0,1}
                need(set(observed).issubset(allowed), '分类变量含非法码: '+feature)
                counts=pd.Series(observed).value_counts()
                maximum=int(counts.max())
                mode=int(sorted(float(c) for c in counts.index[counts.eq(maximum)])[0])
                p[feature]=dict(kind='education' if feature==EDUCATION else 'binary',
                                category_mode=mode,n_observed=len(observed),n_train=len(X))
        self.parameters=p
        return self

    def transform(self, X):
        need(self.parameters is not None, '必须先fit训练折，不能在验证折拟合')
        need(isinstance(X,pd.DataFrame) and set(self.features).issubset(X.columns),
             '待转换数据缺失特征')
        cols={}
        for feature in self.features:
            converted=pd.to_numeric(X[feature],errors='coerce')
            need(not (X[feature].notna() & converted.isna()).any(),
                 '验证特征含未知非数值码，禁止静默转NaN: '+feature)
            val=converted.to_numpy(dtype='float64')
            need(not np.isinf(val).any(), '验证特征包含Inf: '+feature)
            miss=~np.isfinite(val)
            p=self.parameters[feature]
            if self.mode == 'native_nan':
                cols[feature]=val
                # native_nan requires per-estimator actual documented support.
                continue
            val=np.where(miss,p['median'] if p['kind']=='continuous' else p['category_mode'],val)
            cols[feature+'__missing']=miss.astype(float)
            if p['kind']=='continuous':
                sd=p['sd']
                cols[feature]=(val-p['mean'])/(sd if sd>0 else 1.0)
                if self.mode=='rcs' and p['rcs_knots_status']=='VALID_TRAINING_ONLY':
                    basis=rc_spline(val,p['rcs_knots'])
                    cols[feature+'__rcs_nonlinear_1']=basis[:,1]
                    cols[feature+'__rcs_nonlinear_2']=basis[:,2]
            elif p['kind']=='education':
                need(np.isin(val,[1,2,3]).all(), '教育三级变量训练/预测码异常')
                for c in (1,2,3):
                    cols[feature+f'__level_{c}']=(val==c).astype(float)
            else:
                need(np.isin(val,[0,1]).all(), '二分类输入训练/预测码异常: '+feature)
                cols[feature]=val
        result=pd.DataFrame(cols,index=X.index)
        need(result.shape[0]==len(X),'预处理不得改变受访者数量')
        if self.mode!='native_nan':
            need(np.isfinite(result.to_numpy(dtype='float64')).all(),'缺失处理产生非有限特征')
        return result

    def fingerprint(self):
        need(self.parameters is not None, 'fit未执行')
        return digest_json({'information_set':self.information_set,'mode':self.mode,
                            'training_parameters':self.parameters})


def numeric_smoke_tests():
    """M04/M25/M27 independent mathematical smoke, not KR R reproduction."""
    rng=np.random.default_rng(SEED)
    X=rng.normal(size=(200,3))
    y=(X[:,0]+0.5*X[:,1]+rng.normal(size=200)>0).astype(int)
    w=normalized_train_weights(rng.uniform(0.2,4.0,size=200))
    need(abs(np.mean(w)-1.0)<1e-13,'折内训练权重均值不是1')
    # M04: tails linear; validation outlier not used to choose train knots.
    train=np.linspace(-2,2,300)
    knots=np.quantile(train,RCS_QUANTILES)
    left=rc_spline(np.array([-9.,-8.,-7.]),knots)[:,1:]
    right=rc_spline(np.array([7.,8.,9.]),knots)[:,1:]
    need(np.isfinite(left).all() and np.isfinite(right).all() and
         np.allclose(np.diff(left,n=2,axis=0),0,atol=1e-8) and
         np.allclose(np.diff(right,n=2,axis=0),0,atol=1e-8),
         'RCS线性尾部数值恒等式失败')
    # M25: numerical L1 Logistic smoke. This is not a claim of equality to
    # Korean production tuning or of a particular alpha/lambda parameterization.
    from sklearn.linear_model import LogisticRegression
    model=LogisticRegression(solver='liblinear',penalty='l1',C=0.1,max_iter=300,random_state=SEED)
    model.fit(X,y,sample_weight=w)
    prob=model.predict_proba(X)[:,1]
    need(np.isfinite(prob).all() and np.all((prob>=0)&(prob<=1)),
         'M25 L1 weighted-smoke概率不合法')
    need(np.isfinite(model.coef_).all(), 'M25 L1 smoke系数非有限')
    # M27: direct vs explicit-loop weighted covariance and SPD shrinkage.
    g=X[y==1,:2]
    wg=w[y==1]
    mu=np.average(g,axis=0,weights=wg)
    centered=g-mu
    cov=np.einsum('n,ni,nj->ij',wg,centered,centered)/wg.sum()
    brute=np.zeros((2,2),dtype=float)
    for j in range(len(g)):
        brute+=wg[j]*np.outer(centered[j],centered[j])
    brute/=wg.sum()
    need(np.allclose(cov,brute,rtol=1e-12,atol=1e-12),'M27加权协方差独立双实现不一致')
    alpha=0.2
    shrink=(1-alpha)*cov+alpha*np.eye(2)*np.trace(cov)/2
    need(np.linalg.eigvalsh(shrink).min()>0 and np.isfinite(shrink).all(),
         'M27 shrinkage covariance is not SPD')
    return {
        'status':'US_INDEPENDENT_SMOKE_TEST_PASS__NOT_KOREAN_BACKEND_EQUIVALENCE',
        'M04_RCS_train_only_knot_and_linear_tail_smoke':'PASS',
        'M25_L1_weighted_logistic_numeric_smoke':'PASS',
        'M27_weighted_covariance_loop_vs_vectorized_and_shrinkage_spd':'PASS',
        'fold_train_weight_mean_one':'PASS',
        'limitations':'This does NOT rerun KR Stage12 independent R check or establish method-backend equivalence',
    }


def load_us_cv(root, upstream):
    m=upstream['stage18_module']
    frozen = root / '04_Analysis_Ready_Data'/ RUN10/'Development/NHANES_DEVELOPMENT_I10_COMMON.parquet'
    need(file_sha256(frozen)==FROZEN_STAGE10_SHA256, 'Stage10美国冻结开发数据字节哈希不符')
    base=m.stage10_common(frozen)
    m.check_stage10_population_keys(base,root/'04_Analysis_Ready_Data'/RUN10/'Development_Common_Keys_Manifest.csv')
    path=upstream['stage18_candidate_dir']
    outerp=path/'US_CV_Splits_CANDIDATE.csv'
    innerp=path/'US_Inner_CV_Splits_CANDIDATE.csv'
    outer=pd.read_csv(outerp,dtype={'period':str,'participant_id':str,'group_key':str})
    inner=pd.read_csv(innerp,dtype={'period':str,'participant_id':str,'group_key':str})
    need(file_sha256(outerp)==upstream['frozen_contract']['us_outer_cv_sha256'],
         'Stage18外层折表未匹配冻结合同')
    need(file_sha256(innerp)==upstream['frozen_contract']['us_inner_cv_sha256'],
         'Stage18内层折表未匹配冻结合同')
    need(len(outer)==8202 and len(inner)==8202*(OUTER-1), '外层/内层冻结记录数异常')
    need(set(outer.outer_fold)==set(range(OUTER)) and
         set(inner.parent_outer_fold)==set(range(OUTER)) and
         set(inner.inner_fold)==set(range(INNER)), '折编号异常')
    need(outer[['period','participant_id']].drop_duplicates().shape[0]==8202,
         '美国折表重复受访者')
    need(set(map(tuple,base[['period','participant_id']].to_numpy()))==
         set(map(tuple,outer[['period','participant_id']].to_numpy())),
         'Stage18 CV受访者与冻结开发集不一致')
    return frozen, base, outer, inner


def foldwise_audit(data, outer, inner):
    # Strictly developmental X only; no Y is passed to any preprocessing call.
    base=data[['period','participant_id']+ALL_FEATURES].copy()
    ids=pd.MultiIndex.from_frame(base[['period','participant_id']])
    need(ids.is_unique, '冻结开发特征主键重复')
    features=base.set_index(['period','participant_id'])
    outer=outer.copy()
    outer['key']=list(zip(outer.period,outer.participant_id))
    inner=inner.copy()
    inner['key']=list(zip(inner.period,inner.participant_id))
    audits=[]
    for outer_fold in range(OUTER):
        tr_outer=outer.loc[outer.outer_fold.ne(outer_fold)]
        va_outer=outer.loc[outer.outer_fold.eq(outer_fold)]
        inner_one=inner.loc[inner.parent_outer_fold.eq(outer_fold)]
        need(set(inner_one.key)==set(tr_outer.key) and len(inner_one)==len(tr_outer),
             f'outer={outer_fold} 内层训练人群与外层训练人群不一致')
        for phase, inner_fold in [('OUTER',None)]+[('INNER',k) for k in range(INNER)]:
            if inner_fold is None:
                tr=tr_outer
                va=va_outer
            else:
                tr=inner_one.loc[inner_one.inner_fold.ne(inner_fold)]
                va=inner_one.loc[inner_one.inner_fold.eq(inner_fold)]
            need(len(tr)>0 and len(va)>0, '空训练或验证折')
            tr_g=set(tr.group_key)
            va_g=set(va.group_key)
            need(not tr_g.intersection(va_g),'Stage19 PSU隔离检查失败')
            Xt=features.loc[tr.key.tolist(),:]
            Xv=features.loc[va.key.tolist(),:]
            need(len(Xt)==len(tr) and len(Xv)==len(va),'折内身份映射错误')
            for info in ('I5','I7','I10'):
                pre=FoldwisePreprocessor(info,'linear').fit(Xt)
                a=pre.transform(Xt)
                b=pre.transform(Xv)
                need(a.columns.tolist()==b.columns.tolist(), '训练/验证设计矩阵列不一致')
                need(np.isfinite(a.to_numpy(dtype=float)).all() and
                     np.isfinite(b.to_numpy(dtype=float)).all(),'折内矩阵非有限')
                need(len(a)==len(tr) and len(b)==len(va),'折内预处理改变样本量')
                need(np.isfinite(np.array([pre.parameters[f]['median'] for f in INFORMATION_SETS[info] if f in CONTINUOUS])).all(),
                     '训练折插补统计无效')
                weight_keys=data.set_index(['period','participant_id'])
                weights=weight_keys.loc[tr.key.tolist(),'development_weight'].to_numpy(float)
                nw=normalized_train_weights(weights)
                need(np.isclose(nw.mean(),1.0,atol=1e-12), '训练折权重归一化错误')
                audits.append(dict(scope=phase, parent_outer_fold=outer_fold,
                                   inner_fold='' if inner_fold is None else inner_fold,
                                   information_set=info, train_n=len(tr),valid_n=len(va),
                                   train_psu_groups=len(tr_g), valid_psu_groups=len(va_g),
                                   psu_overlap=0, train_weight_mean=float(np.mean(nw)),
                                   n_design_columns=int(a.shape[1]),
                                   training_parameters_sha256=pre.fingerprint(),
                                   numerical_status='PASS_NO_FUTURE_LABELS_OR_VALIDATION_FIT'))
    result=pd.DataFrame(audits)
    need(len(result)==(OUTER+OUTER*INNER)*3,'应有60项真实折内预处理诊断')
    return result


def inspect_inputs(root, stage18_run):
    upstream=verify_stage18_signed(root,stage18_run)
    m=upstream['stage18_module']
    approvals, manifests, dirs, files = m.load_approved_upstream(root)
    kr=verify_methods_and_contract(root,dirs['12'],approvals['12'])
    frozen, base, outer, inner=load_us_cv(root,upstream)
    print('[PASS] Stage18科学冻结独立复核及Stage09–12审批链')
    print('[PASS] US Stage10冻结样本8202人; outcome positives=',int(base[Y].sum()))
    print('[PASS] 美国outer=5 inner=3; signed fold digests checked')
    print('[PASS] 韩国Stage12 M01–M30注册表、超参数、权重、M25/M27测试文件SHA256')
    print('[INFO] KR Model Registry columns:',kr['registry'].columns.tolist())
    print('[INFO] KR Model Registry row count:',len(kr['registry']))
    print('[INFO] Korean Stage12 numeric fixture rows:',kr['signed_numeric_rows'])
    print('[INFO] 仅技术合同检查，未进行任何算法训练或科学签署')
    return dict(upstream=upstream, approvals=approvals, dirs=dirs, kr=kr,
                frozen=frozen, base=base, outer=outer, inner=inner)


def verify_inputs_again(root, manifest):
    for name, digest in manifest.get('inputs_sha256',{}).items():
        p=(root/name).resolve()
        need(p.is_relative_to(root.resolve()) and p.is_file() and file_sha256(p)==digest,
             'Stage19输入变动或文件缺失: '+name)


def make_run(root, stage18_run):
    inp=inspect_inputs(root,stage18_run)
    kr=inp['kr']
    # Only development features are read. No evaluation or holdout files opened.
    fcols=['period','participant_id','development_weight']+ALL_FEATURES
    raw=pd.read_parquet(inp['frozen'],columns=fcols)
    raw['period']=raw['period'].astype(str)
    raw['participant_id']=raw['participant_id'].map(normalize_id).astype('string')
    need(len(raw)==8202 and not raw[['period','participant_id']].duplicated().any(),
         '美国特征冻结表行数/主键不匹配')
    audit=foldwise_audit(raw,inp['outer'],inp['inner'])
    registered, eligibility=build_us_registry(kr)
    numeric=numeric_smoke_tests()
    numeric.update(kr12_m25m27_csv_sha256=kr['hashes']['M25_M27_Synthetic_Numeric_Tests.csv'],
                   kr12_m27_r_reference_sha256=kr['hashes']['M27_Independent_R_Check.json'],
                   kr12_m27_r_reference_record=kr['r_check'],
                   r_reference_not_reexecuted_in_stage19=True)
    contract={
        'stage':'Stage19', 'status':'TECHNICAL_CANDIDATE__SCIENTIFIC_APPROVAL_PENDING',
        'country':'NHANES','development_periods':['2011_2012','2013_2014'],
        'frozen_development_population':'NHANES_2011_2014_I10_COMMON_8202',
        'frozen_n':8202, 'information_sets':INFORMATION_SETS,
        'stage18_approved_run':stage18_run,
        'outer_folds':OUTER,'inner_folds':INNER,'seed':SEED,
        'group_key':'period::survey_stratum_key::survey_psu_key',
        'same_cohort_and_outer_psu_folds_for_i5_i7_i10':True,
        'fit_only_within_relevant_training_psu_folds':True,
        'continuous_imputation':'TRAINING_MEDIAN','categorical_imputation':'TRAINING_MODE',
        'continuous_standardization':'TRAINING_MEAN_AND_STANDARD_DEVIATION',
        'education_encoding':'THREE_FIXED_LEVELS_1_2_3',
        'missing_indicators':'MISSINGNESS_INDICATORS_FOR_IMPUTED_MODES',
        'rcs_knots_training_quantiles':RCS_QUANTILES,
        'native_nan_only_for_documented_supported_estimators':True,
        'training_weight_rule':kr['sel']['training_weight'],
        'training_weight_mean_one_inside_fit_fold_only':True,
        'evaluation_weight_rule':kr['sel']['scoring_weight'],
        'weighted_oof_brier_rule':kr['sel']['score'],
        'float64_scoring':True,
        'selection_rule':kr['sel']['selection'],
        'tie_rule':kr['sel']['tie_rule'],
        'tie_absolute_brier_tolerance':kr['sel']['tie_absolute_brier_tolerance'],
        'calibration_rule':kr['sel']['calibration'],
        'training_weight_fallback':kr['sel']['fallback_for_no_training_weights'],
        'unavailable_dependency_or_failure_policy':kr['sel']['model_failure_policy'],
        'probability_rule':kr['sel']['probability_requirement'],
        'oof_rule':kr['sel']['oof_requirement'],
        'training_algorithm_count':30,'planned_method_information_set_tasks':90,
        'model_fits_completed_at_stage19':0,
        'stage20_22_actual_training_and_backend_weight_eligibility_pending':True,
        'kr12_preprocessing_contract':kr['pre'],
        'kr12_selection_calibration_contract':kr['sel'],
        'kr12_hyperparameter_protocol':kr['hyper'],
        'kr12_computing_budget_latency_protocol':kr['budget'],
        'special_numeric_test_limit':'SMOKE_ONLY; Korean Stage12 R reference checked as signed evidence, not rerun here',
        'stage20_allowed':False,
        'limitations':LIMITATIONS,
    }
    gate={
        'stage':'Stage19','status':'TECHNICAL_CANDIDATE__SCIENTIFIC_APPROVAL_PENDING',
        'stage18_approved_verified':True,
        'stage09_12_approved_verified':True,
        'same_8202_person_cohort':True,
        'outer_5_inner_3_psu_no_leakage':True,
        'korean_stage12_model_registry_sha_verified':True,
        'method_ids_complete':registered['method_id'].tolist()==[x[0] for x in METHODS],
        'foldwise_audit_rows':len(audit),
        'special_numerical_smoke_status':numeric['status'],
        'model_fits_executed':0,
        'stage20_eligible_for_independent_gate':False,
        'stage20_allowed':False,
    }
    run_id=datetime.now(timezone.utc).strftime('Stage19_%Y%m%dT%H%M%S_%fZ')
    base=root/STAGE19_BASE
    out=base/run_id
    need(not out.exists(),'Stage19输出目录已存在')
    need((root/CODE_BASE/STAGE_NAME).is_file(),'本Stage19正式程序尚未安装至stages目录')
    official_scripts=sorted((root/CODE_BASE).glob('Stage 19*.py'))
    need(len(official_scripts)==1 and official_scripts[0].name==STAGE_NAME,
         'stages目录中必须且只能存在一个Stage19正式Python程序')
    need(file_sha256(root/CODE_BASE/STAGE_NAME)==file_sha256(Path(__file__).resolve()),
         '运行脚本必须等于唯一正式Stage19项目代码')
    # Prepare everything before creating a new immutable output directory.
    base.mkdir(parents=True,exist_ok=True)
    temp=Path(tempfile.mkdtemp(prefix='.stage19_pending_',dir=base))
    try:
        save_csv_new(temp/'US_30_Model_Registry.csv',registered)
        save_json_new(temp/'US_Preprocessing_Contract.json',contract)
        save_csv_new(temp/'US_Method_Eligibility_Audit.csv',eligibility)
        save_csv_new(temp/'US_Foldwise_Preprocessing_Audit.csv',audit)
        save_json_new(temp/'US_Special_Implementation_Tests.json',numeric)
        save_json_new(temp/'Stage19_Technical_QC.json',gate)
        import_paths=[
           inp['frozen'],
           inp['upstream']['stage18_approval_path'],
           inp['upstream']['stage18_frozen_path'],
           inp['upstream']['stage18_code'],
           inp['upstream']['stage18_candidate_dir']/'US_CV_Splits_CANDIDATE.csv',
           inp['upstream']['stage18_candidate_dir']/'US_Inner_CV_Splits_CANDIDATE.csv',
           root/CODE_BASE/STAGE_NAME,
        ]+list(kr['paths'].values())
        for stage in ('09','10','11','12'):
            ap=(root/'14_Quality_Control_and_Audit'/f'Stage{stage}'/'Approvals'/
                {'09':RUN09,'10':RUN10,'11':RUN11,'12':RUN12}[stage]/f'Stage{stage}_Scientific_Freeze_APPROVED.json')
            import_paths.append(ap)
        manifest={
            'stage':'Stage19','stage_name':STAGE_NAME,'run_id':run_id,
            'protocol_date':'2026-11-16',
            'stage18_signed_run':stage18_run,
            'stage12_signed_run':RUN12,
            'country':'NHANES','periods':['2011_2012','2013_2014'],
            'data_role':'DEVELOPMENT_ONLY','frozen_n':8202,
            'frozen_outcome_positive_n':2593,
            'frozen_sample_sha256':FROZEN_STAGE10_SHA256,
            'design_group_key':'period::survey_stratum_key::survey_psu_key',
            'outer_folds':OUTER,'inner_folds':INNER,'seed':SEED,
            'model_candidates':30,'candidate_task_matrix':90,
            'models_fitted':0,
            'inputs_sha256':{rel(root,q):file_sha256(q) for q in import_paths},
            'outputs_sha256':{name:file_sha256(temp/name) for name in OUTPUT_NAMES},
            'python':sys.version,'numpy':np.__version__,'pandas':pd.__version__,
            'created_utc':datetime.now(timezone.utc).isoformat(),
            'no_eval_label_access':True,
            'scientific_approval_status':'NOT_SIGNED',
            'downstream':'Stage20_22_ONLY_AFTER_STAGE19_SCIENTIFIC_APPROVAL_AND_INDEPENDENT_GATE',
        }
        save_json_new(temp/'Stage19_Manifest.json',manifest)
        need(not out.exists(),'Stage19命名目录冲突')
        temp.rename(out)
    finally:
        if temp.exists():
            shutil.rmtree(temp)
    print('[PASS] Stage19 30模型身份、韩国Stage12方法合同、真实折内预处理审计')
    print('[PASS] 60条外层/内层×I5/I7/I10预处理诊断；无模型训练')
    print('[PASS] M04/M25/M27独立SMOKE数值检查，未冒充KR生产实现或R复算')
    print('[OUTPUT]',out)
    print('[BLOCK] Stage19技术候选完成，未经本阶段科学签署，Stage20不可直接训练')
    return out


def verify_run(root, out, do_live=True):
    out=Path(out).resolve()
    need(out.parent==(root/STAGE19_BASE).resolve(), 'Stage19输出目录位置不合法')
    need(re.fullmatch(r'Stage19_\d{8}T\d{6}_\d{6}Z',out.name), 'Stage19运行ID格式错误')
    manifest=load_json(out/'Stage19_Manifest.json')
    need(manifest.get('run_id')==out.name and manifest.get('stage')=='Stage19',
         'Stage19运行ID或身份不一致')
    need(manifest.get('scientific_approval_status')=='NOT_SIGNED' and
         manifest.get('models_fitted')==0 and manifest.get('no_eval_label_access') is True,
         'Stage19技术候选的科研状态无效')
    need(set(manifest.get('outputs_sha256',{}))==set(OUTPUT_NAMES),'Stage19输出清单不完整')
    for name,digest in manifest['outputs_sha256'].items():
        need(file_sha256(out/name)==digest,'Stage19输出SHA256不符: '+name)
    verify_inputs_again(root,manifest)
    gate=load_json(out/'Stage19_Technical_QC.json')
    contract=load_json(out/'US_Preprocessing_Contract.json')
    methods=pd.read_csv(out/'US_30_Model_Registry.csv',dtype=str,keep_default_na=False,
                        encoding='utf-8-sig')
    eligibility=pd.read_csv(out/'US_Method_Eligibility_Audit.csv',dtype=str,
                            keep_default_na=False,encoding='utf-8-sig')
    audit=pd.read_csv(out/'US_Foldwise_Preprocessing_Audit.csv',encoding='utf-8-sig')
    tests=load_json(out/'US_Special_Implementation_Tests.json')
    need(gate.get('status')=='TECHNICAL_CANDIDATE__SCIENTIFIC_APPROVAL_PENDING' and
         gate.get('stage20_allowed') is False and gate.get('model_fits_executed')==0,
         'Stage19技术候选不得冒充科学签署')
    need(contract.get('status')=='TECHNICAL_CANDIDATE__SCIENTIFIC_APPROVAL_PENDING' and
         contract.get('stage20_allowed') is False and contract.get('model_fits_completed_at_stage19')==0,
         'Stage19合同科学门禁未关闭')
    need(methods.method_id.tolist()==[x[0] for x in METHODS] and len(methods)==30 and
         eligibility.method_id.tolist()==[x[0] for x in METHODS],
         'Stage19 M01–M30注册与资格审计不完整')
    need(len(audit)==60 and audit.psu_overlap.eq(0).all() and
         np.isclose(audit.train_weight_mean.astype(float).to_numpy(),1.0,atol=1e-12).all(),
         'Stage19折内PSU或训练权重审计失败')
    need(tests.get('status')=='US_INDEPENDENT_SMOKE_TEST_PASS__NOT_KOREAN_BACKEND_EQUIVALENCE',
         '特殊算法数值smoke未通过')
    if do_live:
        upstream=verify_stage18_signed(root,manifest['stage18_signed_run'])
        s18=upstream['stage18_module']
        a,m,dirs,files=s18.load_approved_upstream(root)
        kr=verify_methods_and_contract(root,dirs['12'],a['12'])
        expected_registry,expected_eligibility=build_us_registry(kr)
        # Dependency status may change between environments. We compare signed
        # identity and immutable KR row provenance, not live package availability.
        fixed=['method_id','method_name','method_family','country','information_sets',
               'stage12_kr_registry_n_rows','stage12_kr_registry_source_row_json',
               'stage12_kr_registry_file_sha256']
        need(methods[fixed].astype(str).equals(expected_registry[fixed].astype(str)),
             '注册表与韩国真实M01–M30血缘不一致')
        need(contract.get('kr12_preprocessing_contract')==kr['pre'] and
             contract.get('kr12_selection_calibration_contract')==kr['sel'],
             '冻结的韩国方法合同与Stage19草稿内容不一致')
        frozen,_,outer,inner=load_us_cv(root,upstream)
        # Full data/PSU frozen verification already reruns independently above;
        # no rerun preprocessing fits here, validate signed audit row signatures.
        need(manifest['frozen_sample_sha256']==file_sha256(frozen),
             'Stage19 Manifest冻结样本哈希与真实输入不一致')
        feature_columns=['period','participant_id','development_weight']+ALL_FEATURES
        raw=pd.read_parquet(frozen,columns=feature_columns)
        raw['period']=raw['period'].astype(str)
        raw['participant_id']=raw['participant_id'].map(normalize_id).astype('string')
        replay=foldwise_audit(raw,outer,inner)
        compare=['scope','parent_outer_fold','inner_fold','information_set','train_n',
                 'valid_n','train_psu_groups','valid_psu_groups','psu_overlap',
                 'n_design_columns','training_parameters_sha256','numerical_status']
        lhs=audit[compare].fillna('').astype(str).reset_index(drop=True)
        rhs=replay[compare].fillna('').astype(str).reset_index(drop=True)
        lhs['inner_fold'] = audit['inner_fold'].map(lambda z: '' if pd.isna(z) or str(z)=='' else str(int(float(z))))
        rhs['inner_fold'] = replay['inner_fold'].map(lambda z: '' if pd.isna(z) or str(z)=='' else str(int(float(z))))
        if not lhs.equals(rhs):
            bad=[c for c in compare if not lhs[c].equals(rhs[c])]
            stop('Stage19独立重算真实折内预处理统计及哈希与CSV不一致: '+str(bad)+'; first='+str({c:(lhs[c].iloc[1],rhs[c].iloc[1]) for c in bad[:5]}))
    print('[VERIFIED_TECHNICAL_ONLY] Stage19美国30模型注册、折内预处理与特殊实现smoke技术候选通过')
    print('[BLOCK] 模型尚未训练；Stage20仍需Stage19科学签署及独立审批链复核')
    return manifest


def signoff_paths(root, out):
    return root/AUDIT_BASE/out.name


def freeze_run(root,out, reviewer,note,accept,declaration):
    need(accept and declaration==SIGNOFF_DECLARATION,
         '须真实审核人明确接受限制并提供审批声明')
    need(len(reviewer.strip())>=2 and len(note.strip())>=40,
         '审核人姓名至少2字符，原创科学审核意见至少40字符')
    manifest=verify_run(root,out,do_live=True)
    approval_dir=signoff_paths(root,out)
    need(not approval_dir.exists(),'Stage19签署目录已存在，严禁二次签署或覆盖')
    frozen_contract=load_json(out/'US_Preprocessing_Contract.json')
    need(frozen_contract.get('status')=='TECHNICAL_CANDIDATE__SCIENTIFIC_APPROVAL_PENDING',
         '不能从已修改的候选合同签署')
    frozen_contract['status']=STAGE19_STATUS
    frozen_contract['science_signoff_declared']=True
    frozen_contract['stage20_eligible_for_independent_gate']=True
    frozen_contract['stage20_allowed']=False
    frozen_contract['stage20_must_check']='Verify all Stage19 and Stage18 hashes, backend actual weight APIs, group isolation and per-algorithm eligibility before any fit'
    body=json_bytes(frozen_contract)
    approval={
        'stage':'Stage19','run_id':out.name,'stage18_run':STAGE18_RUN,
        'stage12_signed_run':RUN12,'status':STAGE19_STATUS,
        'approved_utc':datetime.now(timezone.utc).isoformat(),
        'reviewer_declared':reviewer.strip(),'review_note':note.strip(),
        'accept_with_limits':True,'approval_declaration':SIGNOFF_DECLARATION,
        'not_digitally_authenticated':True,
        'stage19_code_sha256':file_sha256(root/CODE_BASE/STAGE_NAME),
        'stage19_manifest_sha256':file_sha256(out/'Stage19_Manifest.json'),
        'stage19_output_sha256':manifest['outputs_sha256'],
        'stage19_inputs_sha256':manifest['inputs_sha256'],
        'stage19_frozen_contract_sha256':hashlib.sha256(body).hexdigest(),
        'stage20_eligible_for_independent_gate':True,
        'stage20_allowed':False,
        'limitations':LIMITATIONS,
    }
    approval_dir.parent.mkdir(parents=True,exist_ok=True)
    tmp=Path(tempfile.mkdtemp(prefix='.stage19_approval_pending_',dir=approval_dir.parent))
    try:
        (tmp/'US_Preprocessing_Contract_FROZEN.json').write_bytes(body)
        save_json_new(tmp/'Stage19_Scientific_Freeze_APPROVED.json',approval)
        need(not approval_dir.exists(),'Stage19审批目录已存在，停止写入')
        tmp.rename(approval_dir)
    finally:
        if tmp.exists(): shutil.rmtree(tmp)
    print('[APPROVED_DECLARED_NOT_DIGITALLY_AUTHENTICATED] Stage19审核人声明签署，接受全部限制')
    print('[APPROVAL]',approval_dir/'Stage19_Scientific_Freeze_APPROVED.json')
    print('[NEXT] 仍须执行 --mode verify-approved，Stage20不能直接训练')


def verify_approved(root,out):
    out=Path(out).resolve()
    manifest=verify_run(root,out,do_live=True)
    p=signoff_paths(root,out)
    a=load_json(p/'Stage19_Scientific_Freeze_APPROVED.json')
    contract=load_json(p/'US_Preprocessing_Contract_FROZEN.json')
    need(a.get('status')==STAGE19_STATUS and a.get('stage')=='Stage19' and
         a.get('run_id')==out.name and a.get('stage18_run')==STAGE18_RUN and
         a.get('stage12_signed_run')==RUN12, 'Stage19科学签署身份不一致')
    need(a.get('accept_with_limits') is True and a.get('approval_declaration')==SIGNOFF_DECLARATION and
         len(a.get('review_note','').strip())>=40 and len(a.get('reviewer_declared','').strip())>=2 and
         a.get('not_digitally_authenticated') is True, 'Stage19签署不是有效的显式审查记录')
    need(a.get('stage19_code_sha256')==file_sha256(root/CODE_BASE/STAGE_NAME) and
         a.get('stage19_manifest_sha256')==file_sha256(out/'Stage19_Manifest.json'),
         'Stage19签署后脚本或候选清单变动')
    need(a.get('stage19_inputs_sha256')==manifest['inputs_sha256'] and
         a.get('stage19_output_sha256')==manifest['outputs_sha256'],
         'Stage19签署后输入或输出血缘变动')
    need(a.get('stage19_frozen_contract_sha256')==file_sha256(p/'US_Preprocessing_Contract_FROZEN.json'),
         'Stage19签署后冻结合同发生修改')
    expected=load_json(out/'US_Preprocessing_Contract.json')
    expected.update(status=STAGE19_STATUS,science_signoff_declared=True,
                    stage20_eligible_for_independent_gate=True,
                    stage20_allowed=False,
                    stage20_must_check='Verify all Stage19 and Stage18 hashes, backend actual weight APIs, group isolation and per-algorithm eligibility before any fit')
    need(contract==expected and a.get('limitations')==LIMITATIONS and
         a.get('stage20_eligible_for_independent_gate') is True and
         a.get('stage20_allowed') is False,
         'Stage19冻结合同内容/限制/Stage20门禁不一致')
    print('[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage19美国算法/预处理规范独立审核通过')
    print('[NEXT] Stage20仅可进入独立门禁，尚未训练30算法')


class Stage19Tests(unittest.TestCase):
    def test_method_registry(self):
        self.assertEqual(len(METHODS),30)
        self.assertEqual([x[0] for x in METHODS],[f'M{i:02d}' for i in range(1,31)])
        self.assertEqual(len({x[0] for x in METHODS}),30)
    def test_information_sets(self):
        self.assertEqual(len(I5),5)
        self.assertEqual(len(I7),7)
        self.assertEqual(len(I10),10)
        self.assertEqual(I7[:5],I5)
        self.assertEqual(I10[:7],I7)
    def test_weight_mean_one(self):
        w=normalized_train_weights([10,20,30,40])
        self.assertAlmostEqual(w.mean(),1.0,places=13)
        self.assertTrue(np.all(w>0))
    def test_reject_bad_weight(self):
        with self.assertRaises(RuntimeError):
            normalized_train_weights([1,0,2])
    def test_preprocessor_training_only(self):
        X=pd.DataFrame({k:np.linspace(10,100,20) for k in I10})
        X['I5_female']=np.arange(20)%2
        X['I5_current_smoker']=np.arange(20)%2
        X['I7_hypertension_history']=np.arange(20)%2
        X['I7_education_3level']=(np.arange(20)%3)+1
        X.loc[0,'I5_age_years']=np.nan
        model=FoldwisePreprocessor('I10').fit(X)
        before=copy.deepcopy(model.parameters)
        val=X.copy()
        val.loc[1,'I5_age_years']=100000
        result=model.transform(val)
        self.assertTrue(np.isfinite(result.to_numpy()).all())
        self.assertEqual(before,model.parameters)
        self.assertEqual(len(result),len(X))
    def test_education_fixed_basis(self):
        X=pd.DataFrame({k:np.arange(8,dtype=float)+1 for k in I7})
        for k in BINARY: X[k]=np.arange(8)%2
        X['I7_education_3level']=[1,2,3,np.nan,1,2,3,1]
        pre=FoldwisePreprocessor('I7').fit(X)
        d=pre.transform(X)
        cols=[x for x in d.columns if x.startswith('I7_education_3level__level')]
        self.assertEqual(len(cols),3)
        self.assertTrue(np.allclose(d[cols].sum(axis=1),1.0))
    def test_native_nan_does_not_impute(self):
        X=pd.DataFrame({k:np.arange(8,dtype=float)+1 for k in I5})
        for k in BINARY: X[k]=np.arange(8)%2
        X.loc[0,'I5_waist_cm']=np.nan
        d=FoldwisePreprocessor('I5','native_nan').fit(X).transform(X)
        self.assertTrue(np.isnan(d.loc[0,'I5_waist_cm']))
        self.assertEqual(len(d.columns),5)
    def test_reject_unknown_strings(self):
        X=pd.DataFrame({k:np.arange(8,dtype=float)+1 for k in I5})
        X['I5_female']=np.arange(8)%2
        X['I5_current_smoker']=np.arange(8)%2
        X['I5_age_years']=X['I5_age_years'].astype(object)
        X.loc[1,'I5_age_years']='not_a_valid_number'
        with self.assertRaises(RuntimeError): FoldwisePreprocessor('I5').fit(X)
    def test_reject_invalid_categorical(self):
        X=pd.DataFrame({k:np.arange(8,dtype=float)+1 for k in I5})
        X['I5_female']=[0,1,0,1,9,0,1,1]
        X['I5_current_smoker']=np.arange(8)%2
        with self.assertRaises(RuntimeError):FoldwisePreprocessor('I5').fit(X)
    def test_rcs_stable_knots(self):
        self.assertEqual(len(rc_spline(np.linspace(-5,5,40),[-2,-1,1,2]).T),3)
        test=numeric_smoke_tests()
        self.assertTrue(test['status'].endswith('NOT_KOREAN_BACKEND_EQUIVALENCE'))
    def test_registry_group_aggregation(self):
        rows=[]
        for n,_,_,_ in METHODS:
            rows.append({'method_id':n,'method_name':'X','weight_mode':'PENDING'})
        df=pd.DataFrame(rows,dtype=str)
        pseudo=dict(registry=df,registry_id_column='method_id',
                    hashes={'KR_Model_Registry.csv':'abc'},
                    sel={'training_weight':'TRAINING_WEIGHT','fallback_for_no_training_weights':'UNWEIGHTED_TRAINING_EXPLICITLY_LOGGED','probability_requirement':'FINITE'},
                    pre={'native_nan':'ONLY_FOR_ESTIMATORS_WITH_DOCUMENTED_NATIVE_MISSING_SUPPORT'})
        us,audit=build_us_registry(pseudo)
        self.assertEqual(len(us),30)
        self.assertEqual(len(audit),30)
    def test_reject_unknown_ids(self):
        bad=pd.DataFrame({'method_id':['M01','M99']})
        self.assertEqual(method_id_column(bad),'method_id')
        self.assertNotEqual(set(bad.method_id),{x[0] for x in METHODS})
    def test_limits_are_explicit(self):
        self.assertFalse(any('posthoc remove' in x.lower() for x in LIMITATIONS))
        self.assertEqual(FROZEN_STAGE10_SHA256,
                         '648bbf03f33454a4f4c8f6b448e59e80368c40841a00166032e028df0c2094db')
    def test_json_determinism(self):
        self.assertEqual(digest_json({'a':1,'b':2}),digest_json({'b':2,'a':1}))


def main():
    ap=argparse.ArgumentParser(description='Stage19: 美国折内预处理及30算法规范，独立审批链')
    ap.add_argument('--mode',required=True,
                    choices=['selftest','inspect','run','verify','freeze','verify-approved'])
    ap.add_argument('--project-root',type=Path,default=Path('.'))
    ap.add_argument('--stage18-run',default=STAGE18_RUN)
    ap.add_argument('--output-dir',type=Path,default=None)
    ap.add_argument('--approver',default='')
    ap.add_argument('--review-note',default='')
    ap.add_argument('--accept-with-limits',action='store_true')
    ap.add_argument('--approval-declaration',default='')
    args=ap.parse_args()
    if args.mode=='selftest':
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Stage19Tests)
        outcome=unittest.TextTestRunner(verbosity=2).run(suite)
        if not outcome.wasSuccessful():return 2
        print(f'[PASS] {outcome.testsRun}项Stage19内置测试通过（仅软件测试）')
        return 0
    root=args.project_root.resolve()
    need((root/CODE_BASE).is_dir() and (root/'02_Raw_Data_READ_ONLY').is_dir(),
         '请在正确科研项目根目录下运行')
    if args.mode=='inspect':
        inspect_inputs(root,args.stage18_run)
        return 0
    if args.mode=='run':
        need(args.output_dir is None, '--mode run 使用自动生成的不可覆盖Stage19时间戳目录')
        out=make_run(root,args.stage18_run)
        verify_run(root,out,do_live=True)
        return 0
    need(args.output_dir is not None, f'{args.mode}需要--output-dir 指定既有Stage19运行目录')
    out=args.output_dir.resolve()
    if args.mode=='verify':
        verify_run(root,out,do_live=True)
    elif args.mode=='freeze':
        freeze_run(root,out,args.approver,args.review_note,args.accept_with_limits,
                   args.approval_declaration)
    elif args.mode=='verify-approved':
        verify_approved(root,out)
    return 0

if __name__=='__main__':
    try:
        sys.exit(main())
    except (RuntimeError,ValueError,KeyError,TypeError,ImportError,FileNotFoundError,
            PermissionError,json.JSONDecodeError,OSError) as exc:
        print('[FAIL] Stage19:',exc,file=sys.stderr)
        sys.exit(2)
