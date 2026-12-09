#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""NHANES × KNHANES | Stage18 — single-file terminal execution and verification.

Usage:
  python "Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py" --mode selftest
  python "Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py" --mode preflight --input-dir /path/to/02_Raw_Data_READ_ONLY/NHANES --output-dir /path/to/outputs
  python "Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py" --mode preflight --input-zip /path/to/美国nhanes数据.zip --output-dir /path/to/outputs
  python "Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py" --mode verify --verify-mode preflight --output-dir /path/to/outputs
  python "Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py" --mode formal --project-root . --output-dir Stage18_Local_Output/US2011_2014_FORMAL_CANDIDATE

Input XPT directory (preferred) / ZIP and upstream contracts are read-only. A successful preflight or
technical CV check is NOT Stage18 scientific sign-off / Stage19 authorization.
Formal CV is a line-faithful port of approved Korean Stage11 grouped_assign/create_cv;
never a generic StratifiedGroupKFold. The script reads and hashes the local
signed upstream records, without running their scripts or reading holdout rows.
Requires: numpy, pandas, scikit-learn; pyarrow for signed Stage10 Parquet.
"""
from __future__ import annotations
import argparse
import hashlib
import re
import shutil
import tempfile
import io
import json
import sys
import zipfile
import unittest
from pathlib import Path
from datetime import datetime, timezone
import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedGroupKFold

ALLOWED_PERIODS = ("2011-2012", "2013-2014")
REQUIRED = ("period", "participant_id", "country", "role", "Y", "strata", "psu", "eval_weight", "common_I10_eligible")
CYCLES = (('2011-2012', 'G', 7), ('2013-2014', 'H', 8))
MODULES = {
    'DEMO': ['SEQN', 'SDDSRVYR', 'RIDSTATR','RIAGENDR','RIDAGEYR','RIDEXPRG','DMDEDUC2','WTMEC2YR','SDMVSTRA','SDMVPSU'],
    'GHB': ['SEQN', 'LBXGH'],
    'DIQ': ['SEQN','DIQ010'],
    'BMX': ['SEQN','BMXBMI','BMXWAIST'],
    'SMQ': ['SEQN','SMQ020','SMQ040'],
    'BPQ': ['SEQN','BPQ020'],
    'BPX': ['SEQN', 'BPXSY1','BPXSY2','BPXSY3','BPXDI1','BPXDI2','BPXDI3'],
    'PAQ': ['SEQN','PAD680'],
}
SEED = 20261117
N_OUTER = 5
N_INNER = 4  # preserved raw-XPT preflight only; never a formal split
FORMAL_SEED = 20261116
FORMAL_OUTER = 5
FORMAL_INNER = 3
FORMAL_PERIODS = ("2011_2012", "2013_2014")
RUN09 = "Stage09_20261116T080947_596931Z"
RUN10 = "Stage10_20261116T083038_296643Z"
RUN11 = "Stage11_20261116T085707_571330Z"
RUN12 = "Stage12_20261116T103638_549956Z"
KOREAN_ASSIGNMENT = "DETERMINISTIC_YEAR_BALANCED_PSU_GROUP_WITH_DEV_LABEL_BALANCING"
SIGNOFF_STATUS = "STAGE18_US_PSU_CV_AND_TRAINING_CONTRACT_FREEZE_WITH_LIMITS_PASS"
SIGNOFF_DECLARATION = "I_APPROVE_STAGE18_US_CV_WITH_LIMITS"
SIGNOFF_LIMITATIONS = [
    "Stage18 approval covers US 2011-2014 development-only I10 common cohort and grouped folds, not model performance or external validation",
    "The source is a repeated cross-sectional survey, not longitudinal prospective follow-up",
    "I5/I7/I10 share a fixed 8202-person development cohort and the same outer folds; I9 remains sensitivity-only",
    "Outcome-assisted PSU balancing uses development-only outcome labels; no evaluation or 2024 outcome was accessed",
    "Fold counts and event balance are diagnostics, not guarantees of survey-representative balance or validated model performance",
    "Unequal fold weight totals remain documented; survey-design uncertainty must be assessed in subsequent analyses",
    "Training imputation, tuning, calibration, weight normalization, and model selection must be fitted within appropriate training folds at later stages",
    "Candidate-only QC documents remain immutable; approval is a separate provenance-linked record",
    "Stage09-12 medical comparability and survey-weight restrictions remain in force",
    "The declared reviewer identity is not cryptographically authenticated; later-stage pipeline must independently verify this approval and all bound hashes",
]
SIGNOFF_FILES = (
    "Stage18_Technical_QC.json",
    "Survey_Training_Contract_CANDIDATE.json",
    "US_CV_Splits_CANDIDATE.csv",
    "US_Inner_CV_Splits_CANDIDATE.csv",
    "US_Outer_Fold_QC.csv",
    "PSU_Leakage_Audit_CANDIDATE.csv",
)



def fail(message: str) -> None:
    raise RuntimeError(message)



def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()



def require_file(path: Path | None, label: str) -> Path:
    if path is None or not path.is_file():
        fail(f"HARD GATE: 缺少 {label} 文件: {path}")
    return path



def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        obj = json.load(f)
    if not isinstance(obj, dict):
        fail(f"JSON 应当是对象：{path}")
    return obj



def normalize_id(value):
    if pd.isna(value):
        return ""
    value = str(value).strip()
    if value.lower() in {"nan", "none", "<na>", ""}:
        return ""
    return value


def strict_bool(frame, col):
    values = frame[col].astype(str).str.strip().str.lower()
    if not values.isin({"true", "false", "1", "0"}).all():
        fail(f"冻结样本 {col} 存在无法识别的布尔值")
    return values.isin({"true", "1"})


def stage10_common(path: Path) -> pd.DataFrame:
    # Use the exact signed Stage10 I10 COMMON parquet as-is; no filtering that
    # silently changes the frozen population. Do not access evaluation parquet.
    cols = ["participant_id", "country", "period", "data_role",
            "survey_stratum_key", "survey_psu_key", "development_weight",
            "evaluation_weight", "Y_HbA1c_ge_5p7_candidate",
            "in_common", "paired_I10_eval", "I10_scoreable", "is_common_I10_measured"]
    require_file(path, "Stage10美国I10共同冻结数据")
    d = pd.read_parquet(path, columns=cols)
    if len(d) != 8202:
        fail(f"签署的Stage10美国共同开发人群应为8202人，实际 {len(d)}")
    d["period"] = d["period"].astype(str)
    counts = d.groupby("period").size().to_dict()
    if counts != {"2011_2012": 3942, "2013_2014": 4260}:
        fail(f"冻结开发周期/人数不符合Stage10实际清单: {counts}")
    if set(d["country"].astype(str)) != {"NHANES"} or set(d["data_role"].astype(str)) != {"DEVELOPMENT"}:
        fail("Stage10输入国家/角色异常，禁止接触任何评价期数据")
    for col in ("in_common", "paired_I10_eval", "I10_scoreable", "is_common_I10_measured"):
        if not strict_bool(d, col).all():
            fail(f"冻结共同开发表 {col} 并非全部有效，禁止自行筛除参与者")
    for col in ("participant_id", "survey_stratum_key", "survey_psu_key"):
        d[col] = d[col].map(normalize_id).astype("string")
        if d[col].isna().any() or d[col].eq("").any():
            fail(f"{col} 缺失，不能构建复合PSU")
    if d.duplicated(["period", "participant_id"]).any():
        fail("Stage10冻结受访者period+ID重复")
    outcome = "Y_HbA1c_ge_5p7_candidate"
    d[outcome] = pd.to_numeric(d[outcome], errors="coerce")
    if d[outcome].isna().any() or not d[outcome].isin([0, 1]).all():
        fail("Stage10开发期结局有缺失或非0/1标签")
    if int(d[outcome].sum()) != 2593:
        fail(f"Stage10冻结样本结局人数与已核对记录不一致: {int(d[outcome].sum())}")
    for weight in ("development_weight", "evaluation_weight"):
        d[weight] = pd.to_numeric(d[weight], errors="coerce")
        w = d[weight].to_numpy(dtype="float64")
        if not np.isfinite(w).all() or not (w > 0).all():
            fail(f"{weight} 必须为有限正数")
    d["group_key"] = (d["period"] + "::" + d["survey_stratum_key"] +
                      "::" + d["survey_psu_key"])
    d = d.sort_values(["period", "participant_id"], kind="mergesort").reset_index(drop=True)
    return d


def stable_int(text):
    return int(hashlib.sha256(str(text).encode("utf-8")).hexdigest()[:16], 16)


def grouped_assign(d, k, seed):
    """Line-faithful port of the SIGNED Korean Stage11 grouped_assign(), 172–196.

    Differences are intentionally NONE, apart from the US period labels.
    Balancing uses development_weight (NOT evaluation_weight) and dev outcomes.
    """
    Y = "Y_HbA1c_ge_5p7_candidate"
    stats = (d.groupby(["period", "group_key"], sort=True)
             .agg(n=("participant_id", "size"),
                  weight=("development_weight", "sum"),
                  events=(Y, "sum")).reset_index())
    assignment = {}
    for period, p in stats.groupby("period", sort=True):
        if len(p) < 2 * k:
            fail("Insufficient PSU groups in period " + period)
        if int(p.events.sum()) < k or int((p.n-p.events).sum()) < k:
            fail("Too few events or non-events for grouped CV: " + period)
        p = p.assign(tie=p.group_key.map(lambda s: stable_int(f"{seed}:{s}")))
        p = p.sort_values(["n", "weight", "tie"], ascending=[False, False, True])
        target = np.maximum(p[["n", "weight", "events"]].sum().to_numpy(float) / k, 1e-12)
        balance = np.zeros((k, 3), dtype=float)
        counts = np.zeros(k, dtype=int)
        for group in p.itertuples():
            scores = (balance / target).sum(axis=1) + 0.1 * counts
            idx = min(range(k), key=lambda i: (scores[i], counts[i],
                                               stable_int(f"{seed}:{period}:{i}")))
            assignment[group.group_key] = idx
            counts[idx] += 1
            balance[idx] += np.array([group.n, group.weight, group.events], dtype=float)
        if not np.all(counts > 0):
            fail("Empty PSU-grouped fold: " + period)
    return assignment


def formal_create_cv(d):
    """Line-faithful port of the Korean Stage11 create_cv(), 199–236."""
    Y = "Y_HbA1c_ge_5p7_candidate"
    data = d.copy()
    data["outer_fold"] = data.group_key.map(grouped_assign(data, FORMAL_OUTER, FORMAL_SEED)).astype(int)
    outer = data[["period", "participant_id", "group_key", "survey_stratum_key",
                  "survey_psu_key", "outer_fold"]].copy()
    outer["information_sets"] = "I5|I7|I10"
    outer["common_I10_development_population"] = 1
    inner_rows, audit_rows = [], []
    for o in range(FORMAL_OUTER):
        train = data.loc[data.outer_fold.ne(o)].copy()
        valid = data.loc[data.outer_fold.eq(o)]
        if not set(train.group_key).isdisjoint(set(valid.group_key)):
            fail(f"Outer-fold PSU leakage: {o}")
        if train[Y].nunique() != 2 or valid[Y].nunique() != 2:
            fail(f"Outer-fold class degeneration: {o}")
        audit_rows.append(dict(scope="OUTER", outer_fold=o, inner_fold="",
                               train_n=len(train), valid_n=len(valid), psu_overlap=0,
                               valid_events=int(valid[Y].sum())))
        mapping = grouped_assign(train, FORMAL_INNER, FORMAL_SEED + 1000 + o)
        train["inner_fold"] = train.group_key.map(mapping).astype(int)
        # Stage11 (2026-11-16) writes the PERSON'S outer validation fold
        # in its inner CSV, not the parent training context. Preserve its
        # original 5 columns EXACTLY and append an explicit context column.
        train["parent_outer_fold"] = o
        inner_rows.append(train[["period", "participant_id", "group_key",
                                 "outer_fold", "inner_fold", "parent_outer_fold"]].copy())
        for i in range(FORMAL_INNER):
            tr, va = train.loc[train.inner_fold.ne(i)], train.loc[train.inner_fold.eq(i)]
            if not set(tr.group_key).isdisjoint(set(va.group_key)):
                fail(f"Inner-fold PSU leakage: outer={o}, inner={i}")
            if tr[Y].nunique() != 2 or va[Y].nunique() != 2:
                fail(f"Inner-fold class degeneration: outer={o}, inner={i}")
            audit_rows.append(dict(scope="INNER", outer_fold=o, inner_fold=i,
                                   train_n=len(tr), valid_n=len(va), psu_overlap=0,
                                   valid_events=int(va[Y].sum())))
    inner = pd.concat(inner_rows, ignore_index=True)
    audit = pd.DataFrame(audit_rows)
    if len(outer) != len(d) or len(inner) != len(d) * (FORMAL_OUTER - 1) or len(audit) != FORMAL_OUTER * (FORMAL_INNER+1):
        fail("Stage18 CV覆盖人数或audit行数错误")
    if not outer.groupby("group_key")["outer_fold"].nunique().eq(1).all():
        fail("PSU assigned to multiple outer folds")
    return outer, inner, audit


def assert_cvs(d, outer, inner, audit):
    """Independently check identities/group separation/classes in generated CV."""
    Y = "Y_HbA1c_ge_5p7_candidate"
    if set(outer.outer_fold) != set(range(FORMAL_OUTER)) or not outer[["period", "participant_id"]].equals(d[["period", "participant_id"]]):
        fail("外层折编号或签署共同人群记录顺序不符")
    if not outer.groupby("group_key").outer_fold.nunique().eq(1).all():
        fail("外层PSU跨折")
    for fold in range(FORMAL_OUTER):
        valid = outer.loc[outer.outer_fold.eq(fold)]
        training = outer.loc[outer.outer_fold.ne(fold)]
        if set(valid.period) != set(FORMAL_PERIODS) or set(d.loc[outer.outer_fold.eq(fold), Y]) != {0, 1}:
            fail("外层验证折未包含双调查周期与双结局类别")
        one = inner.loc[inner.parent_outer_fold.eq(fold)]
        trkeys = set(map(tuple, training[["period", "participant_id"]].to_numpy()))
        onekeys = set(map(tuple, one[["period", "participant_id"]].to_numpy()))
        if len(one) != len(trkeys) or onekeys != trkeys or one[["period", "participant_id"]].duplicated().any():
            fail(f"outer={fold} 内层训练集成员不完整")
        if set(one.inner_fold) != set(range(FORMAL_INNER)) or not one.groupby("group_key").inner_fold.nunique().eq(1).all():
            fail(f"outer={fold} 内层PSU跨折或折编号缺失")
        for i in range(FORMAL_INNER):
            ix = one.loc[one.inner_fold.eq(i), ["period", "participant_id"]]
            linked = ix.merge(d[["period", "participant_id", Y]], on=["period", "participant_id"], validate="one_to_one")
            if set(linked.period) != set(FORMAL_PERIODS) or set(linked[Y]) != {0, 1}:
                fail(f"outer={fold}, inner={i} 结局/周期退化")
    if len(audit) != 20 or not (audit.psu_overlap == 0).all():
        fail("PSU审计不符合韩国Stage11结构")


def load_approved_upstream(root: Path):
    """Verify the recorded approval/manifests/contracts against local bytes.

    Signed here means historically APPROVED.json, not digital/cryptographic
    authentication. Stage18 cannot independently authenticate the approver.
    """
    stages = {
        "09": (RUN09, Path("03_Joint_Data_Harmonization/07_Survey_Design") / RUN09,
               Path("14_Quality_Control_and_Audit/Stage09/Approvals") / RUN09,
               "Stage09_Scientific_Freeze_APPROVED.json", "Stage09_Manifest.json", "Stage09_Scientific_Gate.json"),
        "10": (RUN10, Path("04_Analysis_Ready_Data") / RUN10,
               Path("14_Quality_Control_and_Audit/Stage10/Approvals") / RUN10,
               "Stage10_Scientific_Freeze_APPROVED.json", "Stage10_Manifest.json", "Stage10_Scientific_Gate.json"),
        "11": (RUN11, Path("05_Modeling_and_Validation/01_Korea_Experiments") / RUN11,
               Path("14_Quality_Control_and_Audit/Stage11/Approvals") / RUN11,
               "Stage11_Scientific_Freeze_APPROVED.json", "Stage11_Manifest.json", "Stage11_Scientific_Gate.json"),
        "12": (RUN12, Path("05_Modeling_and_Validation/01_Korea_Experiments") / RUN12,
               Path("14_Quality_Control_and_Audit/Stage12/Approvals") / RUN12,
               "Stage12_Scientific_Freeze_APPROVED.json", "Stage12_Manifest.json", "Stage12_Scientific_Gate.json"),
    }
    approvals, manifests, dirs, files = {}, {}, {}, {}
    for stage, (runid, reldir, approvaldir, approvalname, manifestname, gatename) in stages.items():
        p = root / reldir
        a = require_file(root / approvaldir / approvalname, f"Stage{stage}审批")
        ap = load_json(a)
        m = require_file(p / manifestname, f"Stage{stage}清单")
        g = require_file(p / gatename, f"Stage{stage}科学门禁")
        mn = load_json(m)
        gate = load_json(g)
        if ap.get("run_id") != runid or ap.get("stage") != f"Stage{stage}":
            fail(f"Stage{stage}审批身份不匹配")
        if mn.get("run_id") != runid or gate.get("run_id") != runid:
            fail(f"Stage{stage}清单或Gate运行ID不匹配")
        if ap.get(f"stage{stage}_manifest_sha256") != file_sha256(m):
            fail(f"Stage{stage}审批的清单哈希不匹配")
        # Stage10 approval and Stage09 approval record gate hash explicitly; later
        # approvals may not pin gate hash directly, but pin it via output list.
        digest_field = f"stage{stage}_gate_sha256"
        if digest_field in ap and ap[digest_field] != file_sha256(g):
            fail(f"Stage{stage}审批的Gate哈希不匹配")
        recorded = (ap.get("stage09_output_sha256") if stage == "09" else ap.get("output_sha256") if stage == "10" else ap.get(f"stage{stage}_output_sha256"))
        in_manifest = mn.get("outputs", mn.get("output_sha256")) if stage in ("09", "10") else mn.get("output_sha256")
        if not isinstance(recorded, dict) or not isinstance(in_manifest, dict) or recorded != in_manifest:
            fail(f"Stage{stage}审批与清单的产物哈希目录不匹配")
        approvals[stage], manifests[stage], dirs[stage], files[stage] = ap, mn, p, a
    if approvals["09"].get("r_survey_reference_status") != "R_SURVEY_REFERENCE_PASS":
        fail("Stage09 R survey参考验证未通过")
    if approvals["10"].get("status") != "STAGE10_SCIENTIFIC_ANALYSIS_DATA_FREEZE_WITH_LIMITS_PASS":
        fail("Stage10尚未科学冻结")
    if approvals["11"].get("status") != "STAGE11_CV_AND_PRECISION_PROTOCOL_FREEZE_WITH_LIMITS_PASS":
        fail("Stage11尚未正式批准")
    if not str(approvals["12"].get("status", "")).startswith("STAGE12_KR_METHOD"):
        fail("Stage12的科学审批状态异常")
    if manifests["10"].get("stage09_signed_run") != RUN09 or approvals["11"].get("stage10_signed_run") != RUN10 or approvals["12"].get("stage11_signed_run") != RUN11:
        fail("Stage09→Stage10→Stage11→Stage12上游血缘断链")
    stage10_code = root / "13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 10_Eight_Period_Analysis_Dataset_Freeze.py"
    stage11_code = root / "13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 11_Korea_Development_PSU_Grouped_Nested_CV_and_Precision.py"
    for stage, code in (("10", stage10_code), ("11", stage11_code)):
        require_file(code, f"Stage{stage}执行程序")
        if file_sha256(code) != approvals[stage].get(f"stage{stage}_code_sha256"):
            fail(f"Stage{stage}已签署代码哈希不符，不能以未知代码复刻")
    for stage in ("09", "12"):
        code_dir = root / "13_Code_and_Environment/11_Pipeline_Execution/stages"
        candidates = sorted(code_dir.glob(f"Stage {stage}*.py"))
        expected = approvals[stage].get(f"stage{stage}_code_sha256")
        if not expected or not any(file_sha256(q) == expected for q in candidates if q.is_file()):
            fail(f"Stage{stage}官方程序与已批准代码哈希未匹配，候选程序数量={len(candidates)}")
    required_outputs = {
        "09": ["Eight_Period_Survey_Contract.csv", "Pooled_Development_Design_Contract.csv"],
        "10": ["Development/NHANES_DEVELOPMENT_I10_COMMON.parquet", "Development_Common_Keys_Manifest.csv", "Eight_Period_Roles_and_Access.csv", "Frozen_Variable_Dictionary.csv"],
        "11": ["CV_Design_Contract.json", "KR_CV_Splits.csv", "KR_Inner_CV_Splits.csv"],
        "12": ["KR_Foldwise_Preprocessing_Contract.json", "KR_Selection_and_Calibration_Protocol.json", "Train_vs_Evaluation_Weight_Eligibility.csv"],
    }
    for stage, names in required_outputs.items():
        signed = (approvals[stage].get("stage09_output_sha256") if stage == "09" else approvals[stage].get("output_sha256") if stage == "10" else approvals[stage].get(f"stage{stage}_output_sha256"))
        for name in names:
            p = dirs[stage] / name
            rel = p.relative_to(root).as_posix()
            if not p.is_file() or signed.get(rel) != file_sha256(p):
                fail(f"Stage{stage}签署文件缺失或SHA256不一致: {rel}")
    stage11_contract = load_json(dirs["11"] / "CV_Design_Contract.json")
    if any([stage11_contract.get("assignment") != KOREAN_ASSIGNMENT,
            stage11_contract.get("outer_folds") != FORMAL_OUTER,
            stage11_contract.get("inner_folds") != FORMAL_INNER,
            stage11_contract.get("seed") != FORMAL_SEED,
            stage11_contract.get("group_key") != "period::survey_stratum_key::survey_psu_key"]):
        fail("韩国Stage11已签署CV方案与本Stage18内置实现不一致")
    preprocessing = load_json(dirs["12"] / "KR_Foldwise_Preprocessing_Contract.json")
    selection = load_json(dirs["12"] / "KR_Selection_and_Calibration_Protocol.json")
    if (preprocessing.get("fit_scope") != "ONLY_RELEVANT_TRAINING_PSU_GROUPS" or
        selection.get("psu_inner_folds") != FORMAL_INNER or
        selection.get("psu_outer_folds") != FORMAL_OUTER or
        selection.get("sample") != "KR2022_2023_I10_COMMON_8243" or
        selection.get("scoring_weight") != "FROZEN_LEGAL_EVALUATION_DESIGN_WEIGHT_NOT_TRAINING_NORMALIZED_WEIGHT"):
        fail("韩国Stage12已签署预处理/权重方案不匹配")
    return approvals, manifests, dirs, files


def check_stage10_population_keys(d, key_manifest_path: Path):
    km = pd.read_csv(key_manifest_path, dtype=str)
    us = km.loc[km.country.eq("NHANES")].copy()
    if len(us) != 2 or set(us.period) != set(FORMAL_PERIODS):
        fail("Stage10冻结共同样本key manifest缺失美国开发周期")
    for row in us.itertuples():
        ids = sorted(d.loc[d.period.eq(row.period), "participant_id"].astype(str).tolist())
        digest = hashlib.sha256(("\n".join(ids) + "\n").encode("utf-8")).hexdigest()
        if int(row.common_I10_n) != len(ids) or row.sample_key_sha256 != digest:
            fail(f"Stage10已签署样本主键哈希不一致: {row.period}")


def run_formal(args) -> int:
    root = args.project_root.resolve()
    if not (root / "13_Code_and_Environment/11_Pipeline_Execution/stages").is_dir():
        fail("当前目录不是HbA1c项目根目录，请使用 --project-root")
    approvals, manifests, dirs, files = load_approved_upstream(root)
    table = dirs["10"] / "Development/NHANES_DEVELOPMENT_I10_COMMON.parquet"
    recorded_hash = approvals["10"]["output_sha256"].get(table.relative_to(root).as_posix())
    actual_hash = file_sha256(table)
    if recorded_hash != actual_hash:
        fail("Stage10批准的美国开发共同数据哈希不匹配")
    data = stage10_common(table)
    check_stage10_population_keys(data, dirs["10"] / "Development_Common_Keys_Manifest.csv")
    outer, inner, audit = formal_create_cv(data)
    assert_cvs(data, outer, inner, audit)
    out = args.output_dir.resolve()
    if out.is_relative_to(root / "02_Raw_Data_READ_ONLY") or out.is_relative_to(dirs["10"]) or out.is_relative_to(dirs["11"]) or out.is_relative_to(dirs["12"]):
        fail("输出目录禁止设置在原始数据或签署上游目录内")
    out.mkdir(parents=True, exist_ok=True)
    output = {
        "outer": out / "US_CV_Splits_CANDIDATE.csv",
        "inner": out / "US_Inner_CV_Splits_CANDIDATE.csv",
        "audit": out / "PSU_Leakage_Audit_CANDIDATE.csv",
        "fold_qc": out / "US_Outer_Fold_QC.csv",
        "manifest": out / "Stage18_Technical_QC.json",
        "contract": out / "Survey_Training_Contract_CANDIDATE.json",
    }
    if any(p.exists() for p in output.values()):
        fail("Stage18同一输出目录已有正式候选产物，禁止覆盖；请提供新的--output-dir")
    outer.to_csv(output["outer"], index=False, encoding="utf-8-sig")
    inner.to_csv(output["inner"], index=False, encoding="utf-8-sig")
    audit.to_csv(output["audit"], index=False, encoding="utf-8-sig")
    qc_rows = []
    for f in range(FORMAL_OUTER):
        sub = data.loc[outer.outer_fold.eq(f)]
        qc_rows.append(dict(outer_fold=f, n=len(sub), n_positive=int(sub.Y_HbA1c_ge_5p7_candidate.sum()),
                            n_psu_groups=sub.group_key.nunique(),
                            n_2011_2012=int(sub.period.eq("2011_2012").sum()),
                            n_2013_2014=int(sub.period.eq("2013_2014").sum()),
                            sum_development_weight=float(sub.development_weight.sum()),
                            sum_evaluation_weight=float(sub.evaluation_weight.sum())))
    pd.DataFrame(qc_rows).to_csv(output["fold_qc"], index=False, encoding="utf-8-sig")
    hashes = {key: file_sha256(p) for key,p in output.items() if p.is_file()}
    report = dict(stage="Stage18", mode="formal_candidate", state="TECHNICAL_QC_PASS__SCIENTIFIC_SIGNOFF_PENDING__STAGE19_BLOCKED",
                  executed_utc=datetime.now(timezone.utc).isoformat(),
                  frozen_us_stage10_sha256=actual_hash, frozen_us_n=len(data), frozen_us_positive=int(data.Y_HbA1c_ge_5p7_candidate.sum()),
                  frozen_us_by_cycle=data.groupby("period").size().to_dict(),
                  stage10_approved_run=RUN10, stage11_approved_run=RUN11, stage12_approved_run=RUN12,
                  kr11_source_sha256=file_sha256(root / "13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 11_Korea_Development_PSU_Grouped_Nested_CV_and_Precision.py"),
                  group_key="period::survey_stratum_key::survey_psu_key", assignment=KOREAN_ASSIGNMENT,
                  seed=FORMAL_SEED, outer_folds=FORMAL_OUTER, inner_folds=FORMAL_INNER,
                  inner_seed="seed+1000+outer_fold", audit_rows=len(audit), outer_rows=len(outer), inner_rows=len(inner),
                  outputs_sha256=hashes, stage19_allowed=False, stage18_scientific_signoff=False,
                  upstream_approval_note="四份APPROVED.json为已声明审批文件，不是数字证书；已核对相关文件内容哈希和合同")
    output["manifest"].write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    contract = dict(stage="Stage18", status="CANDIDATE_NOT_SIGNED", stage19_allowed=False,
                    frozen_dev_population="NHANES_2011_2014_I10_COMMON_8202", approved_stage10_input_sha256=actual_hash,
                    information_sets=["I5", "I7", "I10"], same_frozen_sample_and_outer_psu_folds=True,
                    group_key=report["group_key"], algorithm=KOREAN_ASSIGNMENT,
                    cv_seed=FORMAL_SEED, outer_folds=FORMAL_OUTER, inner_folds=FORMAL_INNER,
                    inner_seed_rule=report["inner_seed"],
                    korean_stage11_approved_run=RUN11, korean_stage12_approved_run=RUN12,
                    data_weighting="Stage10 development_weight for grouped assignment; evaluation_weight for later survey design scoring",
                    foldwise_preprocessing="fit training fold only, per signed Stage12",
                    train_weight_normalization="mean one inside each fitting fold, per Stage12",
                    nested_selection="independent S5/S7/S10 by weighted OOF Brier",
                    calibration="inner-training only; do not use outer-validation labels",
                    holdout_and_future_labels_accessed=False,
                    scientific_approval_required_before_stage19=True,
                    us_outer_cv_sha256=hashes["outer"], us_inner_cv_sha256=hashes["inner"])
    output["contract"].write_text(json.dumps(contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"[PASS] 上游 Stage09/10/11/12 审批哈希/关键合同核验通过")
    print(f"[PASS] Stage10美国冻结 I10 共同开发样本: {len(data)}人，阳性 {int(data.Y_HbA1c_ge_5p7_candidate.sum())}人")
    print(f"[PASS] 复刻韩国Stage11分折：外层{FORMAL_OUTER} / 内层{FORMAL_INNER}，种子{FORMAL_SEED}，复合PSU无泄漏")
    print(f"[OUTPUT] {out}")
    print("[BLOCK] Stage18技术候选已生成；未经本阶段科学签署，Stage19不可放行")
    return 0


def stage18_approval_location(project_root: Path, candidate_dir: Path) -> Path:
    root = project_root.resolve()
    candidate = candidate_dir.resolve()
    expected_parent = (root / "Stage18_Local_Output").resolve()
    if candidate.parent != expected_parent or not re.fullmatch(
            r"US2011_2014_FORMAL_CANDIDATE_\d{8}_\d{6}", candidate.name):
        fail("科学签署只接受项目Stage18_Local_Output中带时间戳的正式技术候选目录")
    return root / "14_Quality_Control_and_Audit" / "Stage18" / "Approvals" / candidate.name


def approved_training_contract(candidate_contract: dict, run_id: str) -> dict:
    if candidate_contract.get("status") != "CANDIDATE_NOT_SIGNED" or candidate_contract.get("stage19_allowed") is not False:
        fail("仅可从未签署的技术候选合同生成冻结合同")
    expected_core = {
        "frozen_dev_population": "NHANES_2011_2014_I10_COMMON_8202",
        "information_sets": ["I5", "I7", "I10"],
        "same_frozen_sample_and_outer_psu_folds": True,
        "group_key": "period::survey_stratum_key::survey_psu_key",
        "algorithm": KOREAN_ASSIGNMENT,
        "cv_seed": FORMAL_SEED,
        "outer_folds": FORMAL_OUTER,
        "inner_folds": FORMAL_INNER,
        "holdout_and_future_labels_accessed": False,
        "scientific_approval_required_before_stage19": True,
    }
    for key, expected in expected_core.items():
        if candidate_contract.get(key) != expected:
            fail("Stage18待签署训练合同核心字段不符合已冻结设计: " + key)
    frozen = dict(candidate_contract)
    frozen.update(status=SIGNOFF_STATUS,
                  stage18_approved_run=run_id,
                  stage18_scientific_signoff=True,
                  stage19_eligible_for_independent_gate=True,
                  stage19_allowed=False,
                  stage19_gate_instruction="Stage19 must independently verify Stage18 approval, frozen contract, frozen Stage10 data and both CV SHA256; do not trust a free-standing flag")
    return frozen


def stage18_provenance(project_root: Path, candidate_dir: Path) -> dict:
    root = project_root.resolve()
    candidate = candidate_dir.resolve()
    official_script = root / "13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 18_US_Common_Development_Cohort_and_PSU_Grouped_CV.py"
    require_file(official_script, "Stage18唯一正式Python代码")
    if file_sha256(official_script) != file_sha256(Path(__file__).resolve()):
        fail("实际执行的Stage18程序与项目stages中的唯一正式程序不一致")
    for name in SIGNOFF_FILES:
        require_file(candidate / name, "Stage18技术候选/" + name)
    approval_paths = {
        "09": root / f"14_Quality_Control_and_Audit/Stage09/Approvals/{RUN09}/Stage09_Scientific_Freeze_APPROVED.json",
        "10": root / f"14_Quality_Control_and_Audit/Stage10/Approvals/{RUN10}/Stage10_Scientific_Freeze_APPROVED.json",
        "11": root / f"14_Quality_Control_and_Audit/Stage11/Approvals/{RUN11}/Stage11_Scientific_Freeze_APPROVED.json",
        "12": root / f"14_Quality_Control_and_Audit/Stage12/Approvals/{RUN12}/Stage12_Scientific_Freeze_APPROVED.json",
    }
    provenance = {
        "stage18_code_sha256": file_sha256(official_script),
        "stage18_candidate_file_sha256": {name: file_sha256(candidate / name) for name in SIGNOFF_FILES},
        "upstream_approvals_sha256": {stage: file_sha256(require_file(path, "上游批准" + stage)) for stage, path in approval_paths.items()},
    }
    qc = load_json(candidate / "Stage18_Technical_QC.json")
    if qc.get("state") != "TECHNICAL_QC_PASS__SCIENTIFIC_SIGNOFF_PENDING__STAGE19_BLOCKED":
        fail("签署源必须为通过验证的正式技术候选")
    provenance["stage10_frozen_us_parquet_sha256"] = qc["frozen_us_stage10_sha256"]
    return provenance


def freeze_stage18(args) -> None:
    """An explicit *human* decision. Never auto-approve from a passing test."""
    if not args.accept_with_limits or args.approval_declaration != SIGNOFF_DECLARATION:
        fail("科学签署需本人明确确认 --accept-with-limits 与指定 --approval-declaration")
    reviewer = (args.approver or "").strip()
    note = (args.review_note or "").strip()
    if len(reviewer) < 2 or len(note) < 40:
        fail("需要真实审核人署名（至少2字符）及本人原创的科学审查意见（至少40字符）")
    root = args.project_root.resolve()
    candidate = args.output_dir.resolve()
    out = stage18_approval_location(root, candidate)
    if out.exists():
        fail("Stage18审批记录已存在，禁止覆盖或二次签署: " + str(out))
    # Independent full replay and upstream file+code checks before writing.
    validate_formal(candidate, root)
    provenance = stage18_provenance(root, candidate)
    candidate_contract = load_json(candidate / "Survey_Training_Contract_CANDIDATE.json")
    frozen_contract = approved_training_contract(candidate_contract, candidate.name)
    frozen_json = json.dumps(frozen_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    frozen_digest = hashlib.sha256(frozen_json.encode("utf-8")).hexdigest()
    approval = dict(stage="Stage18", run_id=candidate.name,
                    status=SIGNOFF_STATUS, approved_utc=datetime.now(timezone.utc).isoformat(),
                    approver_declared=reviewer, review_note=note,
                    approval_declaration=SIGNOFF_DECLARATION, accept_with_limits=True,
                    not_digitally_authenticated=True, holdout_labels_accessed=False,
                    frozen_us_development_n=8202, frozen_us_positive_n=2593,
                    cv_assignment=KOREAN_ASSIGNMENT,
                    cv_outer_folds=FORMAL_OUTER, cv_inner_folds=FORMAL_INNER, cv_seed=FORMAL_SEED,
                    frozen_training_contract_sha256=frozen_digest,
                    stage19_eligible_for_independent_gate=True,
                    limitations=SIGNOFF_LIMITATIONS, **provenance)
    out.parent.mkdir(parents=True, exist_ok=True)
    # Write to a private temporary dir, then atomically rename into the approval directory.
    temporary = Path(tempfile.mkdtemp(prefix=".stage18_approval_pending_", dir=out.parent))
    try:
        (temporary / "Survey_Training_Contract_FROZEN.json").write_text(frozen_json, encoding="utf-8")
        (temporary / "Stage18_Scientific_Freeze_APPROVED.json").write_text(
            json.dumps(approval, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        if file_sha256(temporary / "Survey_Training_Contract_FROZEN.json") != frozen_digest:
            fail("Stage18冻结合同写入后SHA256不符")
        if out.exists():
            fail("签署目标在准备过程中已存在，不得覆盖")
        temporary.rename(out)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    print("[APPROVED_DECLARED_NOT_DIGITALLY_AUTHENTICATED] Stage18科学审核人已明确签署并接受限制")
    print("[APPROVAL]", out / "Stage18_Scientific_Freeze_APPROVED.json")
    print("[FROZEN CONTRACT]", out / "Survey_Training_Contract_FROZEN.json")
    print("[NEXT] 必须运行 --mode verify --verify-mode approved；Stage19仍需独立验证审批链")


def validate_approved_stage18(candidate_dir: Path, project_root: Path) -> None:
    root = project_root.resolve()
    candidate = candidate_dir.resolve()
    approval_dir = stage18_approval_location(root, candidate)
    approval_path = require_file(approval_dir / "Stage18_Scientific_Freeze_APPROVED.json", "Stage18科学审批")
    frozen_path = require_file(approval_dir / "Survey_Training_Contract_FROZEN.json", "Stage18冻结训练合同")
    # Execute full technical replay and verify all upstream approvals again.
    validate_formal(candidate, root)
    provenance = stage18_provenance(root, candidate)
    approval = load_json(approval_path)
    if any([
        approval.get("stage") != "Stage18",
        approval.get("run_id") != candidate.name,
        approval.get("status") != SIGNOFF_STATUS,
        approval.get("approval_declaration") != SIGNOFF_DECLARATION,
        approval.get("accept_with_limits") is not True,
        approval.get("not_digitally_authenticated") is not True,
        approval.get("holdout_labels_accessed") is not False,
        approval.get("stage19_eligible_for_independent_gate") is not True,
        approval.get("limitations") != SIGNOFF_LIMITATIONS,
        len(str(approval.get("approver_declared", "")).strip()) < 2,
        len(str(approval.get("review_note", "")).strip()) < 40,
        approval.get("frozen_us_development_n") != 8202,
        approval.get("frozen_us_positive_n") != 2593,
        approval.get("cv_assignment") != KOREAN_ASSIGNMENT,
        (approval.get("cv_outer_folds"), approval.get("cv_inner_folds"), approval.get("cv_seed")) != (FORMAL_OUTER, FORMAL_INNER, FORMAL_SEED),
    ]):
        fail("Stage18科学审批字段、限制接受记录或方法参数不符合预先规定的合同")
    for key, value in provenance.items():
        if approval.get(key) != value:
            fail("Stage18科学签署后输入/代码/上游/候选输出发生变化: " + key)
    contract = load_json(candidate / "Survey_Training_Contract_CANDIDATE.json")
    expected_frozen = approved_training_contract(contract, candidate.name)
    actual_frozen = load_json(frozen_path)
    if actual_frozen != expected_frozen:
        fail("Stage18冻结训练合同内容与候选合同及签署规则不一致")
    if file_sha256(frozen_path) != approval.get("frozen_training_contract_sha256"):
        fail("Stage18冻结训练合同SHA256与签署记录不一致")
    print("[VERIFIED_SCIENTIFIC_FREEZE_WITH_LIMITS] Stage18独立复核通过；美国2011–2014开发CV科学签署已登记")
    print("[NEXT] Stage19可以进入独立输入门禁检查；训练尚未开展，不可跳过Stage19的审批链复核")


def sha256(data:bytes)->str: return hashlib.sha256(data).hexdigest()



class DevelopmentDirectorySource:
    """ZIP-compatible read-only view over only the 2011_2012 and 2013_2014 XPTs.

    No files from later NHANES periods are opened, even if they are beside the
    two development period directories. This class does not create a new ZIP.
    """
    def __init__(self, root: Path):
        self.root = root
        self.members = {}
        if not root.is_dir():
            fail(f"NHANES原始数据目录不存在: {root}")
        for cycle, suffix, _ in CYCLES:
            dirs = [root / cycle.replace("-", "_"), root / cycle]
            found_dirs = [d for d in dirs if d.is_dir()]
            if len(found_dirs) != 1:
                fail(f"必须找到唯一的 {cycle} 目录（可使用下划线命名），实际: {found_dirs}")
            folder = found_dirs[0]
            for module in MODULES:
                expected = f"{module}_{suffix}.xpt".lower()
                found = [q for q in folder.iterdir() if q.is_file() and q.name.lower() == expected]
                if len(found) != 1:
                    fail(f"HARD GATE: {folder} 中应有唯一 {module}_{suffix}.xpt，实际找到 {len(found)} 个")
                self.members[f"NHANES/{cycle}/{module}_{suffix}.xpt"] = found[0]

    def namelist(self):
        return list(self.members)

    def read(self, name):
        return self.members[name].read_bytes()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def source(z, cycle, suffix, module, manifest):
    targets = [nm for nm in z.namelist()
               if nm.lower().endswith(f'/{module.lower()}_{suffix.lower()}.xpt')
               and f'/{cycle}/' in nm]
    if len(targets)!=1: raise RuntimeError(f'Expected one {module} {cycle} XPT, got {targets}')
    raw = z.read(targets[0])
    df = pd.read_sas(io.BytesIO(raw), format='xport')
    expect = MODULES[module]
    absent = sorted(set(expect)-set(df.columns))
    if absent: raise RuntimeError(f'{targets[0]} missing required raw variables: {absent}')
    assert df['SEQN'].notna().all(), targets[0]
    assert not df['SEQN'].duplicated().any(), targets[0]
    manifest.append({'archive_member':targets[0], 'module':module, 'cycle':cycle,
                     'bytes':len(raw), 'sha256':sha256(raw), 'n_rows':int(len(df)),
                     'n_columns_raw':int(df.shape[1])})
    return df[expect].copy()



def build(input_zip:Path, output_dir:Path):
    output_dir.mkdir(parents=True,exist_ok=True)
    from_directory = input_zip.is_dir()
    if not from_directory and not input_zip.is_file():
        fail(f"原始数据ZIP或NHANES目录不存在: {input_zip}")
    raw_hash = None if from_directory else file_sha256(input_zip)
    manifest=[]
    frames=[]
    input_reader = DevelopmentDirectorySource(input_zip) if from_directory else zipfile.ZipFile(input_zip)
    with input_reader as z:
        for cycle,suffix,cycle_code in CYCLES:
            base=source(z,cycle,suffix,'DEMO',manifest)
            if not (base['SDDSRVYR'].dropna() ==cycle_code).all():
                raise RuntimeError('SDDSRVYR mismatch: '+cycle)
            for module in MODULES:
                if module=='DEMO':continue
                mod=source(z,cycle,suffix,module,manifest)
                base=base.merge(mod,on='SEQN',how='left',validate='one_to_one')
            base.insert(0,'period',cycle)
            frames.append(base)
    if from_directory:
        # Stable digest of ONLY the 16 development XPT member names and hashes.
        # This is a source-manifest fingerprint, not a ZIP archive digest.
        items=sorted((entry["archive_member"], entry["sha256"]) for entry in manifest)
        raw_hash=sha256(json.dumps(items,ensure_ascii=False,separators=(",", ":")).encode("utf-8"))
    data=pd.concat(frames,ignore_index=True)
    # NHANES XPT zero can appear as smallest positive SAS transport float.
    for c in ['WTMEC2YR','LBXGH','BMXBMI','BMXWAIST','PAD680']:
        data.loc[(data[c].notna()) & (data[c].abs()<1e-60),c] = 0.0
    if data[['period','SEQN']].duplicated().any(): raise RuntimeError('duplicate candidate ID')
    tests={
        'adult_age_ge20':data['RIDAGEYR'].ge(20),
        'mec_examined':data['RIDSTATR'].eq(2),
        'non_diabetes_self_report':data['DIQ010'].isin([2,3]),
        'no_confirmed_or_uncertain_pregnancy':~data['RIDEXPRG'].isin([1,3,7,9]),
        'valid_observed_hba1c_positive':data['LBXGH'].gt(0) & np.isfinite(data['LBXGH']),
        'positive_mec_weight':data['WTMEC2YR'].gt(0) & np.isfinite(data['WTMEC2YR']),
        'design_fields_observed':data['SDMVSTRA'].notna() & data['SDMVPSU'].notna(),
    }
    # This sequential flow is a PROXY. It cannot replace Stage03/09/10 signatures.
    flow=[]
    keep=pd.Series(True,index=data.index)
    flow.append({'stage':'F0_DEMO_ALL','count':int(keep.sum())})
    for name,t in tests.items():
        before=int(keep.sum());keep &=t
        flow.append({'stage':name,'count':int(keep.sum()),'excluded_at_step':before-int(keep.sum())})
    c=data.loc[keep].copy().sort_values(['period','SEQN']).reset_index(drop=True)
    c['Y_HBA1C_GE_5_7']=(c['LBXGH']>=5.7).astype(int)
    c['WTMEC4YR_CANDIDATE']=c['WTMEC2YR']/2.0
    c['participant_key']=c['period']+':'+c['SEQN'].astype('int64').astype(str)
    c['PSU_GROUP_KEY']=c['period']+':'+c['SDMVSTRA'].astype('int64').astype(str)+':'+c['SDMVPSU'].astype('int64').astype(str)
    assert c['participant_key'].is_unique
    assert c['PSU_GROUP_KEY'].nunique()>=N_OUTER*N_INNER
    # Proxy-only sample and folds. Stage18 must regenerate/approve after Stage10.
    # Split separately within each two-year cycle to ensure every validation
    # fold contains both survey cycles. Then combine the same fold number.
    outer=np.full(len(c),-1,int)
    group=c['PSU_GROUP_KEY'].to_numpy()
    y=c['Y_HBA1C_GE_5_7'].to_numpy()
    periods=c['period'].to_numpy()
    inner_rows=[]
    for period in sorted(c.period.unique()):
        take=np.flatnonzero(periods==period)
        splitter=StratifiedGroupKFold(n_splits=N_OUTER,shuffle=True,random_state=SEED)
        for fold,(_,valid) in enumerate(splitter.split(c.iloc[take],y[take],groups=group[take]),start=1):
            outer[take[valid]]=fold
    for fold in range(1,N_OUTER+1):
        train=np.flatnonzero(outer!=fold)
        for period in sorted(c.period.unique()):
            local_train=train[periods[train]==period]
            insplit=StratifiedGroupKFold(n_splits=N_INNER,shuffle=True,random_state=SEED+fold)
            for ifold,(_,ivalid) in enumerate(insplit.split(c.iloc[local_train],y[local_train],groups=group[local_train]),start=1):
                for idx in local_train[ivalid]:
                    inner_rows.append((str(c.at[idx,'period']),int(c.at[idx,'SEQN']),fold,ifold))
    if (outer<0).any(): raise RuntimeError('unassigned outer rows')
    c['outer_fold']=outer
    # Check grouped separation for any outer and inner fold across validation and training.
    assert (c.groupby('PSU_GROUP_KEY')['outer_fold'].nunique()==1).all()
    for fold in range(1,N_OUTER+1):
        a=set(c.loc[c['outer_fold']==fold,'PSU_GROUP_KEY'])
        b=set(c.loc[c['outer_fold']!=fold,'PSU_GROUP_KEY'])
        assert not a.intersection(b)
    # Guard against inner fold group mixing in the same outer-training subset
    inner=pd.DataFrame(inner_rows,columns=['period','SEQN','outer_training_fold','inner_validation_fold'])
    for fold in range(1,N_OUTER+1):
        subset=inner.loc[inner.outer_training_fold==fold]
        assert subset[['period','SEQN']].duplicated().sum()==0
        assert len(subset)==len(c)-int((outer==fold).sum())
        joined=subset.merge(c[['period','SEQN','PSU_GROUP_KEY']],on=['period','SEQN'],validate='one_to_one')
        assert (joined.groupby('PSU_GROUP_KEY')['inner_validation_fold'].nunique()==1).all()
    foldd=[]
    for f in range(1,N_OUTER+1):
        sub=c[c.outer_fold==f]
        classes=sorted(sub.Y_HBA1C_GE_5_7.unique().tolist())
        if classes!=[0,1]: raise RuntimeError(f'outer fold {f} missing class: {classes}')
        foldd.append({'fold':f,'n':int(len(sub)),'n_positive':int(sub.Y_HBA1C_GE_5_7.sum()),
                      'prevalence_unweighted':round(float(sub.Y_HBA1C_GE_5_7.mean()),6),
                      'n_psu_groups':int(sub.PSU_GROUP_KEY.nunique()),
                      'n_2011_2012':int((sub.period=='2011-2012').sum()),
                      'n_2013_2014':int((sub.period=='2013-2014').sum()),
                      'sum_candidate_4y_mec_weight':round(float(sub.WTMEC4YR_CANDIDATE.sum()),3)})
    # Candidate availability rates; DON'T turn these into official feature coding.
    availability={
        'BMI':c['BMXBMI'].gt(0),
        'waist_cm':c['BMXWAIST'].gt(0),
        'smoking_ever_100':c['SMQ020'].isin([1,2]),
        'smoking_current_conditional':(c['SMQ020'].eq(2) | (c['SMQ020'].eq(1) & c['SMQ040'].isin([1,2,3]))),
        'education_raw_valid':c['DMDEDUC2'].isin([1,2,3,4,5]),
        'hypertension_history_raw_valid':c['BPQ020'].isin([1,2]),
        'SBP_any_raw_reading':c[['BPXSY1','BPXSY2','BPXSY3']].gt(0).any(axis=1),
        'DBP_any_raw_reading':c[['BPXDI1','BPXDI2','BPXDI3']].ge(0).any(axis=1),
        'sedentary_raw_0_to_1440':c['PAD680'].between(0,1440),
    }
    avail={name:{'observed':int(valid.sum()),'missing_or_other':int((~valid).sum()),
                 'observed_pct':round(100*float(valid.mean()),2)} for name,valid in availability.items()}
    # Demonstrates consequence of complete-case I10; not a Stage10 inclusion rule.
    core=pd.Series(True,index=c.index)
    for v in availability.values():core &=v
    flow.append({'stage':'provisional_F2_Y_and_design','count':int(len(c))})
    flow.append({'stage':'all_raw_feature_availability_proxy_not_formal_sample','count':int(core.sum())})
    strata_psus=c.groupby(['period','SDMVSTRA'])['SDMVPSU'].nunique()
    period_stats=[]
    for per,s in c.groupby('period',sort=True):
        period_stats.append({'period':per,'n':int(len(s)), 'n_positive':int(s.Y_HBA1C_GE_5_7.sum()),
                             'n_psu':int(s.PSU_GROUP_KEY.nunique()),
                             'n_strata':int(s.SDMVSTRA.nunique()),
                             'candidate_4y_weight_sum':float(s.WTMEC4YR_CANDIDATE.sum())})
    qc={
        'run_utc':datetime.now(timezone.utc).isoformat(),
        'status':'PROVISIONAL_PREFLIGHT_ONLY__STAGE18_FREEZE_BLOCKED',
        'sources':{
                   'input_type':'extracted_xpt_directory' if from_directory else 'zip_archive',
                   'input_archive':input_zip.name if not from_directory else None,
                   'input_directory':str(input_zip) if from_directory else None,
                   'archive_sha256':raw_hash if not from_directory else None,
                   'development_xpt_manifest_sha256':raw_hash if from_directory else None,
                   'periods_read':['2011-2012','2013-2014'],
                   'later_cycles_read':False},
        'missing_upstream_contracts':['Stage09 Survey_Contract and Design_Objects',
               'Stage10 US2011-2014 Analysis_Ready_Data and frozen Role_Manifest/Sample_Hashes',
               'Korean Stage11 PSU CV/Stage12 training contract reference from 04 folder'],
        'proxy_rules':{x:'true' for x in tests},
        'proxy_diabetes_rule_note':'DIQ010=2 or 3 included; 3 (borderline) MUST be reconciled against frozen Stage03',
        'proxy_pregnancy_rule_note':'RIDEXPRG=1,3,7,9 excluded; non-eligible survey subjects have null; verify Stage03',
        'hba1c_rule_note':'Y=(LBXGH >=5.7) only for lab observed positive; confirm lab eligibility and invalid code handling',
        'survey_weight_note':'Candidate 4yr MEC weight = WTMEC2YR/2, only conditional upon HbA1c eligible MEC sample and signed Stage09',
        'psu_key_note':'Composite period:SDMVSTRA:SDMVPSU, not SDMVPSU alone',
        'folds':{'outer':N_OUTER,'inner':N_INNER,'seed_outer':SEED, 'seed_inner':'20261117 + outer_fold',
                 'generator':'sklearn StratifiedGroupKFold, separately within each two-year cycle',
                 'not_signed':'regenerate when Stage10 officially signed'},
        'n_candidate':int(len(c)), 'n_positive':int(c.Y_HBA1C_GE_5_7.sum()),
        'unweighted_prevalence':float(c.Y_HBA1C_GE_5_7.mean()),
        'candidate_psu_groups':int(c.PSU_GROUP_KEY.nunique()),
        'candidate_strata':int(strata_psus.shape[0]),
        'single_psu_strata_after_eligibility':int((strata_psus==1).sum()),
        'period_breakdown':period_stats,
        'flow':flow,
        'raw_feature_availability':avail,
        'outer_fold_summary':foldd,
        'checks':{'unique_participant_keys':bool(c.participant_key.is_unique),
                  'five_nonempty_outer_folds':len(foldd)==5 and all(e['n']>0 for e in foldd),
                  'both_cycles_present_in_every_fold':all(e['n_2011_2012']>0 and e['n_2013_2014']>0 for e in foldd),
                  'all_outer_folds_two_outcomes':all(e['n_positive']>0 and e['n_positive']<e['n'] for e in foldd),
                  'no_cross_fold_psu_leakage':bool((c.groupby('PSU_GROUP_KEY').outer_fold.nunique()==1).all()),
                  'all_inner_folds_same_psu_group':True,
                  'no_later_outcomes_accessed':True,
                  'ready_for_stage19':False,
                  'formal_stage18_accepted':False}
    }
    # deliberately write candidate raw fields without any imputation or harmonization
    c[['period','SEQN','participant_key','Y_HBA1C_GE_5_7','WTMEC2YR','WTMEC4YR_CANDIDATE',
       'SDMVSTRA','SDMVPSU','PSU_GROUP_KEY','RIDAGEYR','RIAGENDR','BMXBMI','BMXWAIST',
       'SMQ020','SMQ040','DMDEDUC2','BPQ020','BPXSY1','BPXSY2','BPXSY3','BPXDI1','BPXDI2','BPXDI3','PAD680']].to_csv(
        output_dir/'US_Candidate_Cohort_DRAFT.csv',index=False,float_format='%.10g')
    c[['period','SEQN','participant_key','SDMVSTRA','SDMVPSU','PSU_GROUP_KEY','outer_fold']].to_csv(
        output_dir/'US_CV_Splits_DRAFT.csv',index=False)
    inner.to_csv(output_dir/'US_Inner_CV_Splits_DRAFT.csv',index=False)
    pd.DataFrame(manifest).to_csv(output_dir/'Input_Module_Manifest.csv',index=False)
    pd.DataFrame(flow).to_csv(output_dir/'Cohort_Flow_DRAFT.csv',index=False)
    pd.DataFrame(foldd).to_csv(output_dir/'Outer_Fold_QC_DRAFT.csv',index=False)
    with open(output_dir/'US_Stage18_Preflight_QC.json','w',encoding='utf-8') as f:json.dump(qc,f,ensure_ascii=False,indent=2)
    contract={
        'contract':'Survey_Training_Contract_DRAFT', 'freeze_status':'NOT_FROZEN',
        'train_population':'US2011-2014 only; Stage10 US frozen common development sample REQUIRED',
        'information_sets':['I5','I7','I10'],
        'same_comparison_population_and_outer_psu_folds':True,
        'weight_candidates':{'MEC_4y':'WTMEC2YR/2', 'training_weight_consumption':'PENDING Stage12/19 contract',
          'evaluation_design':'Stage09 survey_design to be linked BEFORE approval'},
        'group_key':'cycle+SDMVSTRA+SDMVPSU', 'outer_folds':5, 'inner_folds':4,
        'split_cycle_handling':'StratifiedGroupKFold generated separately per 2-year cycle and aligned fold ID',
        'preprocessing':'MUST be fitted inside each training fold in Stage19',
        'target_period_labels_allowed_for_model_development':False,
        'Korean_04_reference_status':'NOT PROVIDED IN CURRENT SESSION',
        'HARD_GATE':['Stage09 design signed','Stage10 US sample signed',
           'Korean Stage11/12 method reference inspected','CV grouping/QC rerun','source/data/sample hashes sealed'],
        'can_advance_to_stage19':False
    }
    with open(output_dir/'Survey_Training_Contract_DRAFT.json','w',encoding='utf-8') as f:json.dump(contract,f,ensure_ascii=False,indent=2)
    print(json.dumps({'status':qc['status'],'n_candidate':qc['n_candidate'],'n_positive':qc['n_positive'],
           'n_psu':qc['candidate_psu_groups'],'n_strata':qc['candidate_strata'],
           'single_psu_strata':qc['single_psu_strata_after_eligibility'],'folds':foldd},ensure_ascii=False,indent=2))
    return qc



def sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1024*1024), b""):
            h.update(b)
    return h.hexdigest()



def check(cond, message):
    if not cond:
        raise ValueError(message)
    print(f"[PASS] {message}")



def validate_formal(p: Path, project_root: Path) -> None:
    """Reopen every candidate output, compare hashes, cohort keys and fold coverage."""
    outerp = p / "US_CV_Splits_CANDIDATE.csv"
    innerp = p / "US_Inner_CV_Splits_CANDIDATE.csv"
    auditp = p / "PSU_Leakage_Audit_CANDIDATE.csv"
    report = load_json(p / "Stage18_Technical_QC.json")
    outer = pd.read_csv(outerp, dtype={"period":str, "participant_id":str, "group_key":str})
    inner = pd.read_csv(innerp, dtype={"period":str, "participant_id":str, "group_key":str})
    audit = pd.read_csv(auditp)
    check(report.get("state") == "TECHNICAL_QC_PASS__SCIENTIFIC_SIGNOFF_PENDING__STAGE19_BLOCKED", "候选状态不能冒充科学签署")
    check(report.get("stage19_allowed") is False and report.get("stage18_scientific_signoff") is False, "Stage19硬门禁关闭")
    check(report.get("assignment") == KOREAN_ASSIGNMENT and report.get("seed") == FORMAL_SEED and
          report.get("outer_folds") == FORMAL_OUTER and report.get("inner_folds") == FORMAL_INNER, "韩国实际CV方法参数正确")
    check(len(outer) == report["frozen_us_n"] == 8202 and len(inner) == 8202 * 4 and len(audit) == 20, "人群及内外层行数正确")
    check(outer[["period", "participant_id"]].drop_duplicates().shape[0] == len(outer), "受访者period+ID唯一")
    check(set(outer.period) == set(FORMAL_PERIODS) and set(outer.outer_fold) == set(range(FORMAL_OUTER)), "只含美国冻结开发周期且外层编号完整")
    check(outer.groupby("group_key").outer_fold.nunique().eq(1).all(), "复合PSU在外层不跨折")
    check(outer.groupby("period").size().to_dict() == {"2011_2012":3942, "2013_2014":4260}, "冻结样本开发期人数吻合")
    for o in range(FORMAL_OUTER):
        training = outer.loc[outer.outer_fold.ne(o)]
        valid = outer.loc[outer.outer_fold.eq(o)]
        ins = inner.loc[inner.parent_outer_fold.eq(o)]
        trkeys = set(map(tuple, training[["period", "participant_id"]].to_numpy()))
        inkeys = set(map(tuple, ins[["period", "participant_id"]].to_numpy()))
        check(len(ins) == len(trkeys) and inkeys == trkeys and not ins[["period", "participant_id"]].duplicated().any(), f"outer={o} 内层人群=外层训练人群")
        check(ins.merge(outer[["period", "participant_id", "outer_fold"]], on=["period", "participant_id"], suffixes=("", "_source"), validate="one_to_one").eval("outer_fold == outer_fold_source").all() and ins.outer_fold.ne(o).all(), f"outer={o} 保留韩国Stage11原始outer_fold列语义")
        check(set(valid.period) == set(FORMAL_PERIODS), f"outer={o} 覆盖双周期")
        check(set(ins.inner_fold) == set(range(FORMAL_INNER)) and ins.groupby("group_key").inner_fold.nunique().eq(1).all(), f"outer={o} 内层3折PSU无泄漏")
        check(all(set(s.period) == set(FORMAL_PERIODS) for _,s in ins.groupby("inner_fold")), f"outer={o} 每个内层折包含双周期")
    output_map = {"outer":"US_CV_Splits_CANDIDATE.csv", "inner":"US_Inner_CV_Splits_CANDIDATE.csv",
                  "audit":"PSU_Leakage_Audit_CANDIDATE.csv", "fold_qc":"US_Outer_Fold_QC.csv"}
    check(set(report["outputs_sha256"]) == set(output_map) and all(file_sha256(p / name) == report["outputs_sha256"][key] for key, name in output_map.items()), "CSV输出SHA-256与记录一致")
    # Independently recalculate from the exact approved frozen Stage10 source,
    # rather than trusting that the generator's report and its CSV agree.
    source_root = project_root.resolve()
    approvals, manifests, dirs, files = load_approved_upstream(source_root)
    frozen = dirs["10"] / "Development/NHANES_DEVELOPMENT_I10_COMMON.parquet"
    check(file_sha256(frozen) == report["frozen_us_stage10_sha256"], "重复读取并核对Stage10冻结数据字节哈希")
    d = stage10_common(frozen)
    check_stage10_population_keys(d, dirs["10"] / "Development_Common_Keys_Manifest.csv")
    expected_o, expected_i, expected_a = formal_create_cv(d)
    main_columns = ["period", "participant_id", "group_key", "outer_fold"]
    inner_columns = main_columns + ["inner_fold", "parent_outer_fold"]
    check(expected_o[main_columns].astype(str).reset_index(drop=True).equals(outer[main_columns].astype(str).reset_index(drop=True)), "独立重算外层PSU分配与CSV逐行一致")
    check(expected_i[inner_columns].astype(str).reset_index(drop=True).equals(inner[inner_columns].astype(str).reset_index(drop=True)), "独立重算内层PSU分配及parent context与CSV逐行一致")
    contract = load_json(p / "Survey_Training_Contract_CANDIDATE.json")
    check(contract.get("status") == "CANDIDATE_NOT_SIGNED" and contract.get("stage19_allowed") is False, "训练合同保留未签署状态")
    check(contract.get("us_outer_cv_sha256") == file_sha256(outerp) and contract.get("us_inner_cv_sha256") == file_sha256(innerp), "训练合同引用精确外层/内层折哈希")
    print("[VERIFIED_TECHNICAL_ONLY] Stage18美国正式数据技术候选复核通过；Stage19继续阻断")


def validate_preflight(p: Path) -> None:
    outerp=p / "US_CV_Splits_DRAFT.csv"
    innerp=p / "US_Inner_CV_Splits_DRAFT.csv"
    report=json.loads((p / "US_Stage18_Preflight_QC.json").read_text(encoding="utf8"))
    outer=pd.read_csv(outerp,dtype=str)
    inner=pd.read_csv(innerp,dtype=str)
    outer["outer_fold"] = pd.to_numeric(outer["outer_fold"]).astype(int)
    inner["outer_training_fold"] = pd.to_numeric(inner["outer_training_fold"]).astype(int)
    inner["inner_validation_fold"] = pd.to_numeric(inner["inner_validation_fold"]).astype(int)
    inner["participant_key"]=inner["period"].astype(str)+":"+inner["SEQN"].astype(str).str.replace(r"\.0$","",regex=True)
    check(report["status"].startswith("PROVISIONAL_PREFLIGHT_ONLY"),"预检标记正确")
    check(not report.get("checks",{}).get("ready_for_stage19", True),"禁止将预检当正式签署")
    check(len(outer)==report["n_candidate"],"预检受访者数匹配")
    check(outer.participant_key.is_unique,"预检受访者唯一")
    check(set(outer.period)=={"2011-2012","2013-2014"},"只含两个美国开发周期")
    check((outer.groupby("PSU_GROUP_KEY").outer_fold.nunique()==1).all(),"预检外层复合PSU无泄漏")
    n_outer=report["folds"]["outer"]
    n_inner=report["folds"]["inner"]
    check(set(outer.outer_fold)==set(range(1,n_outer+1)),"预检外层编号完整")
    check(len(inner)==len(outer)*(n_outer-1),"预检内层记录数正确")
    check(not inner[["participant_key","outer_training_fold"]].duplicated().any(),"预检内层名单无重复")
    for f in range(1,n_outer+1):
        train=set(outer.loc[outer.outer_fold!=f,"participant_key"])
        test=set(outer.loc[outer.outer_fold==f,"participant_key"])
        sub=inner.loc[inner.outer_training_fold==f]
        check(set(sub.participant_key)==train and not set(sub.participant_key)&test,f"预检 outer={f} 不跨外层训练/验证")
        joined=sub.merge(outer[["participant_key","PSU_GROUP_KEY"]],on="participant_key",validate="one_to_one")
        check((joined.groupby("PSU_GROUP_KEY").inner_validation_fold.nunique()==1).all(),f"预检 outer={f} 内层PSU无泄漏")
        check(set(joined.inner_validation_fold)==set(range(1,n_inner+1)), f"预检 outer={f} 内层编号完整")
    if "output_hashes" in report:
        for filename in ("US_CV_Splits_DRAFT.csv", "US_Inner_CV_Splits_DRAFT.csv", "US_Candidate_Cohort_DRAFT.csv"):
            check(sha(p / filename) == report["output_hashes"][filename],
                  f"预检 {filename} SHA256 与本次生成记录一致")
    # Preserve code-supplied file SHA manifests as a *third-party record* but
    # never claim that they are independently validated upstream signatures.
    print("[VERIFIED_PREFLIGHT_ONLY] 预检技术QC通过 ≠ Stage18正式冻结")




class TerminalLog:
    """Terminal + persisted log; prints real local execution, not chat results."""
    def __init__(self, terminal, logfile):
        self.terminal, self.logfile = terminal, logfile
    def write(self, text):
        self.terminal.write(text)
        self.logfile.write(text)
        self.logfile.flush()
    def flush(self):
        self.terminal.flush()
        self.logfile.flush()


def synthetic(n_psu_per_cycle=20, n_per_psu=12):
    rows=[]
    for period in ALLOWED_PERIODS:
        for psu in range(n_psu_per_cycle):
            for i in range(n_per_psu):
                rows.append(dict(period=period,participant_id=f"{period}-{psu}-{i}",
                    country="US",role="development",Y=(i+psu)%2,strata=str(psu//2),
                    psu=str(psu%2+1),eval_weight=100+i,common_I10_eligible=1))
    return pd.DataFrame(rows)


class Stage18Tests(unittest.TestCase):
    def reference_input(self):
        raw = synthetic(n_psu_per_cycle=20, n_per_psu=12)
        raw["period"] = raw["period"].str.replace("-", "_", regex=False)
        raw["data_role"] = raw["role"].str.upper()
        raw["survey_stratum_key"] = raw["strata"].astype("string")
        raw["survey_psu_key"] = raw["psu"].astype("string")
        raw["development_weight"] = raw["eval_weight"]
        raw["evaluation_weight"] = raw["eval_weight"]
        raw["Y_HbA1c_ge_5p7_candidate"] = raw["Y"]
        raw["group_key"] = (raw.period + "::" + raw.survey_stratum_key + "::" + raw.survey_psu_key)
        return raw.sort_values(["period", "participant_id"], kind="mergesort").reset_index(drop=True)
    def test_nested_psu_no_leakage(self):
        d = self.reference_input()
        o, i, a = formal_create_cv(d)
        assert_cvs(d, o, i, a)
        self.assertEqual(len(i), len(d)*4)
    def test_cv_determinism(self):
        d = self.reference_input()
        o,i,a=formal_create_cv(d)
        o2,i2,a2=formal_create_cv(d)
        pd.testing.assert_frame_equal(o,o2)
        pd.testing.assert_frame_equal(i,i2)
        pd.testing.assert_frame_equal(a,a2)
    def test_signed_korean_parameters(self):
        self.assertEqual((FORMAL_SEED,FORMAL_OUTER,FORMAL_INNER),(20261116,5,3))
        self.assertEqual(KOREAN_ASSIGNMENT,"DETERMINISTIC_YEAR_BALANCED_PSU_GROUP_WITH_DEV_LABEL_BALANCING")
        # Golden deterministic fingerprints were generated by running the
        # user's signed Stage11 source itself on this shared synthetic fixture.
        d = self.reference_input()
        o, i, _ = formal_create_cv(d)
        for frame, cols, expected in [
            (o, ["period","participant_id","group_key","outer_fold"], "77200fb64023df2ea139974105574b949a7f3317d34c3dd3d2e8ab189ebba942"),
            (i, ["period","participant_id","group_key","outer_fold","inner_fold"], "cd912c87f006c0fc326c2973176771baab4c58b7ad13551fc5d3291a551b0cd1")
        ]:
            content = "\n".join("|".join(map(str,row)) for row in frame[cols].itertuples(index=False,name=None))+"\n"
            self.assertEqual(hashlib.sha256(content.encode()).hexdigest(), expected)
    def test_reject_wrong_population(self):
        d = self.reference_input()
        with self.assertRaises(RuntimeError):
            stage10_common(Path("nonexistent_stage10.parquet"))
    def test_reject_invalid_groups(self):
        d = self.reference_input()
        d["group_key"] = "single_group"
        with self.assertRaises(RuntimeError):
            formal_create_cv(d)
    def test_reject_invalid_y(self):
        d=self.reference_input()
        d["Y_HbA1c_ge_5p7_candidate"] = 0
        with self.assertRaises(RuntimeError):
            formal_create_cv(d)
    def test_split_order_and_labels(self):
        d = self.reference_input()
        o,i,_ = formal_create_cv(d)
        self.assertEqual(set(o.outer_fold),set(range(5)))
        self.assertEqual(set(i.inner_fold),set(range(3)))
        self.assertEqual(set(o.period),set(FORMAL_PERIODS))
    def test_stable_int(self):
        self.assertEqual(stable_int("20261116:one"), int(hashlib.sha256(b"20261116:one").hexdigest()[:16],16))
    def test_preflight_still_distinct(self):
        self.assertEqual((SEED,N_OUTER,N_INNER),(20261117,5,4))
    def test_scientific_signoff_is_not_automatic(self):
        from types import SimpleNamespace
        args=SimpleNamespace(accept_with_limits=False,approval_declaration=SIGNOFF_DECLARATION,
                             approver="A researcher",review_note="reviewed"*10)
        with self.assertRaises(RuntimeError):
            freeze_stage18(args)
    def test_freeze_contract_preserves_historic_candidate_status(self):
        initial={"status":"CANDIDATE_NOT_SIGNED","stage19_allowed":False,"x":123,
                 "frozen_dev_population":"NHANES_2011_2014_I10_COMMON_8202",
                 "information_sets":["I5","I7","I10"],
                 "same_frozen_sample_and_outer_psu_folds":True,
                 "group_key":"period::survey_stratum_key::survey_psu_key",
                 "algorithm":KOREAN_ASSIGNMENT,"cv_seed":FORMAL_SEED,
                 "outer_folds":FORMAL_OUTER,"inner_folds":FORMAL_INNER,
                 "holdout_and_future_labels_accessed":False,
                 "scientific_approval_required_before_stage19":True}
        frozen=approved_training_contract(initial,"US2011_2014_FORMAL_CANDIDATE_20261117_214018")
        self.assertEqual(initial["status"],"CANDIDATE_NOT_SIGNED")
        self.assertFalse(frozen["stage19_allowed"])
        self.assertTrue(frozen["stage19_eligible_for_independent_gate"])
    def test_approval_path_blocks_other_directories(self):
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as td:
            root=Path(td)
            with self.assertRaises(RuntimeError):
                stage18_approval_location(root,root/"Other"/"US2011_2014_FORMAL_CANDIDATE_20261117_214018")



def execute(args):
    if args.mode=="selftest":
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(Stage18Tests)
        result=unittest.TextTestRunner(verbosity=2,stream=sys.stdout).run(suite)
        if not result.wasSuccessful():return 2
        print(f"[PASS] {result.testsRun}项Stage18内置测试通过；正式CV采用韩国Stage11原始算法，非科学签署")
        return 0
    if args.mode=="verify":
        if not args.output_dir.is_dir():fail(f"输出目录不存在: {args.output_dir}")
        if args.verify_mode=="formal":validate_formal(args.output_dir, args.project_root)
        elif args.verify_mode=="approved":validate_approved_stage18(args.output_dir, args.project_root)
        else:validate_preflight(args.output_dir)
        return 0
    if args.mode=="preflight":
        if (args.input_zip is None) == (args.input_dir is None):
            fail("preflight 必须且只能指定 --input-dir 或 --input-zip 之一")
        if args.input_dir is not None:
            if not args.input_dir.is_dir():
                fail(f"美国NHANES原始XPT目录不存在: {args.input_dir}")
            raw_input=args.input_dir
        else:
            raw_input=require_file(args.input_zip,"美国NHANES原始ZIP")
        q=build(raw_input,args.output_dir)
        if not q["status"].startswith("PROVISIONAL_PREFLIGHT_ONLY"):
            fail("预检状态字段异常")
        qc_path=args.output_dir/"US_Stage18_Preflight_QC.json"
        # Persist input/output provenance and verify by REOPENING CSV from disk.
        q["output_hashes"]={name:file_sha256(args.output_dir/name) for name in (
            "US_CV_Splits_DRAFT.csv","US_Inner_CV_Splits_DRAFT.csv","US_Candidate_Cohort_DRAFT.csv")}
        qc_path.write_text(json.dumps(q,ensure_ascii=False,indent=2),encoding="utf-8")
        print("[CHECK] 重读磁盘中的输出CSV，执行独立于划折函数的QC逻辑")
        validate_preflight(args.output_dir)
        print("[BLOCK] 仅预检；未取得 Stage09/10及韩国Stage11/12 实际签署合同，Stage19不放行")
        return 0
    if args.mode=="formal":
        # Scientific authenticity of signed external input still requires human review.
        ret=run_formal(args)
        if ret: return ret
        print("[CHECK] 重读磁盘CSV与SHA256进行独立技术复核")
        validate_formal(args.output_dir, args.project_root)
        print("[BLOCK] 技术候选通过但尚未取得Stage18科学签署；不放行Stage19")
        return 0
    if args.mode=="freeze":
        freeze_stage18(args)
        return 0
    fail(f"未知运行模式: {args.mode}")


def cli():
    parser=argparse.ArgumentParser(description="Stage18 单文件（美国开发样本/嵌套PSU CV/终端核验）")
    parser.add_argument("--mode",choices=("selftest","preflight","formal","verify","freeze"),required=True)
    parser.add_argument("--verify-mode",choices=("preflight","formal","approved"),default="preflight")
    parser.add_argument("--input-zip",type=Path)
    parser.add_argument("--input-dir",type=Path,help="已解压NHANES目录，内含2011_2012/2013_2014文件夹，优先使用")
    parser.add_argument("--output-dir",type=Path)
    parser.add_argument("--project-root",type=Path,default=Path("."),help="HbA1c项目根目录；formal默认当前工作目录")
    parser.add_argument("--approver",default="",help="真实科学审核人姓名；用于freeze")
    parser.add_argument("--review-note",default="",help="审核人本人科学审核意见，至少40字符")
    parser.add_argument("--accept-with-limits",action="store_true",help="明确接受本阶段已列出的科研限制")
    parser.add_argument("--approval-declaration",default="",help=f"明确签署声明：{SIGNOFF_DECLARATION}")
    args=parser.parse_args()
    if args.mode != "selftest" and args.output_dir is None:
        parser.error("运行 preflight/formal/verify/freeze 必须提供 --output-dir")
    # In verify mode preserve the prior log; include new check rather than overwriting.
    logfile=None
    stdout,stderr=sys.stdout,sys.stderr
    try:
        if args.mode in ("preflight","formal","verify","freeze"):
            if args.mode == "formal":
                root = args.project_root.resolve()
                out = args.output_dir.resolve()
                disallowed = [root / "02_Raw_Data_READ_ONLY", root / "04_Analysis_Ready_Data",
                              root / "03_Joint_Data_Harmonization", root / "05_Modeling_and_Validation",
                              root / "14_Quality_Control_and_Audit", root / "13_Code_and_Environment"]
                if any(out.is_relative_to(b) for b in disallowed):
                    fail("正式Stage18输出目录禁止在上游代码、数据及审计目录内部")
            if args.mode in ("preflight","formal"):args.output_dir.mkdir(parents=True,exist_ok=True)
            logfile=(args.output_dir/"Stage18_Terminal_Run.log").open("a",encoding="utf-8")
            print(f"\n===== Stage18 {args.mode} {datetime.now(timezone.utc).isoformat()} =====",file=logfile)
            sys.stdout=TerminalLog(stdout,logfile)
            sys.stderr=TerminalLog(stderr,logfile)
        return execute(args)
    except (RuntimeError,FileNotFoundError,ValueError,KeyError,ImportError,AssertionError,zipfile.BadZipFile) as exc:
        print(f"[FAIL] Stage18 HARD GATE: {exc}",file=sys.stderr)
        return 2
    finally:
        sys.stdout,sys.stderr=stdout,stderr
        if logfile:logfile.close()

if __name__=="__main__":
    sys.exit(cli())
