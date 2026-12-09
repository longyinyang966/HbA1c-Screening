#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage06: I7 -> I10 harmonization of SBP, DBP and daily sedentary minutes.

Scientific safeguards:
- Requires the exact signed Stage05 run + verification/output/source hashes.
- NHANES 2011-2016: BPXSY1-4 / BPXDI1-4 (auscultatory readings).
- NHANES 2017-Mar2020, Aug2021-Aug2023: BPXOSY1-3 / BPXODI1-3
  (oscillometric readings). Uses mean of available *valid paired* readings.
  For early US auscultatory readings, DBP=0 is permitted by CDC.
  Also stores a second/third-reading sensitivity candidate. The method is
  PROVISIONAL until Stage06 scientific review; do not assert equivalence.
- KNHANES: published HE_sbp / HE_dbp (mean of 2nd+3rd readings by KDCA);
  sedentary BE8_1 hours + BE8_2 minutes (88/99 invalid codes).
- NHANES PAD680 minutes per typical day (7777/9999 invalid codes).
- Only allowlisted non-laboratory feature columns are ever read. KNHANES
  2024 receives special restricted outputs, no descriptive reporting,
  HbA1c outcome access, calibration, selection or scoring.
- Prior Stage01-05 files are never altered. All results are run-specific
  and SHA-256 registered. No imputation, labels, or sample weights used.

Run at the project root:
./.venv/bin/python -u '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 06_I10_BP_and_Sedentary_Harmonization.py'
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

STAGE02_RUN = "Stage02_20261111T185226_411002Z"
STAGE03_RUN = "Stage03_20261112T052205_138610Z"
STAGE04_RUN = "Stage04_20261112T054546_218142Z"
STAGE05_RUN = "Stage05_20261112T061503_778028Z"
PERIODS = [
    ("NHANES", "2011_2012"),
    ("NHANES", "2013_2014"),
    ("NHANES", "2015_2016"),
    ("NHANES", "2017_March2020"),
    ("NHANES", "2021_2023"),
    ("KNHANES", "2022"),
    ("KNHANES", "2023"),
    ("KNHANES", "2024"),
]
I5_FIELDS = (
    "I5_age_years", "I5_female", "I5_bmi_kg_m2",
    "I5_waist_cm", "I5_current_smoker",
)
I7_FIELDS = (*I5_FIELDS, "I7_education_3level", "I7_hypertension_history")
I10_ADDITIONS = ("I10_sbp_mmHg", "I10_dbp_mmHg", "I10_sedentary_min_day")
I10_FIELDS = (*I7_FIELDS, *I10_ADDITIONS)
I7_FILE_COLUMNS = {
    "country", "period", "participant_id",
    "I5_age_years", "I5_female", "I5_bmi_kg_m2", "I5_waist_cm",
    "I5_current_smoker", "I5_smoking_recode_reason",
    "I5_age_80plus_topcoded_flag", "I5_complete", "I5_missing_predictors_n",
    "I7_education_3level", "I7_education_recode_reason",
    "I7_hypertension_history", "I7_complete", "I7_missing_predictors_n",
}
EXPECTED_I7 = {
    ("NHANES", "2011_2012"): (4712, 4257, 4078),
    ("NHANES", "2013_2014"): (4891, 4516, 4390),
    ("NHANES", "2015_2016"): (4716, 4282, 4101),
    ("NHANES", "2017_March2020"): (7550, 6707, 6409),
    ("NHANES", "2021_2023"): (6309, 4890, 4678),
    ("KNHANES", "2022"): (4614, 4208, 4104),
    ("KNHANES", "2023"): (5118, 4827, 4701),
    ("KNHANES", "2024"): (5164, None, None),
}
DISALLOWED_FEATURE_INPUTS = {
    "LBXGH", "HE_HbA1c", "HE_DM_hb", "HE_DM_HbA1c", "HE_GLU",
    "OGTT", "LBDGLUSI", "LBXGLU", "GHB", "DIAGNOSED_AFTER_EXAM",
}


def stop(message: str) -> None:
    raise RuntimeError(message)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for piece in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(piece)
    return digest.hexdigest()


def find_root() -> Path:
    for folder in Path(__file__).resolve().parents:
        if (folder / "02_Raw_Data_READ_ONLY").is_dir():
            return folder
    stop("请先将Stage06 .py放入科研项目stages目录，不要直接在下载目录运行")


def check_hashes(folder: Path, outputs: dict) -> None:
    if not isinstance(outputs, dict) or not outputs:
        stop("上游输出SHA注册表为空")
    for name, expected in outputs.items():
        rel = Path(name)
        if rel.is_absolute() or ".." in rel.parts:
            stop(f"上游SHA记录存在不安全文件路径: {name}")
        p = folder / rel
        if not p.is_file() or sha256(p) != expected:
            stop(f"已签署上游输出哈希不一致: {p}")


def base_source(root: Path, country: str, period: str) -> Path:
    folder = root / "03_Joint_Data_Harmonization/00_Stage01_Linked_Source"
    if country == "NHANES":
        return folder / f"NHANES_{period}_linked.csv.gz"
    if period == "2024":
        return folder / "KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz"
    return folder / f"KNHANES_{period}_source_bytes.csv.gz"


def i7_path(root: Path, country: str, period: str) -> Path:
    folder = root / "03_Joint_Data_Harmonization/03_I7_Harmonization" / STAGE05_RUN
    if country == "KNHANES" and period == "2024":
        return folder / "HOLDOUT_2024_RESTRICTED/I7_KNHANES_2024.parquet"
    return folder / f"I7_{country}_{period}.parquet"


def preflight(root: Path):
    qc_base = root / "14_Quality_Control_and_Audit/02_Harmonization_QC"
    qc5 = qc_base / "Stage05" / STAGE05_RUN
    v5_path = qc5 / "Stage05_Verification.json"
    a5_path = qc5 / "Stage05_Scientific_Freeze_APPROVED.json"
    if not v5_path.is_file() or not a5_path.is_file():
        stop("Stage05科学冻结批准文件/技术QC缺失；请先确认STAGE05_SCIENTIFIC_I7_FREEZE_PASS")
    v5 = json.loads(v5_path.read_text(encoding="utf-8"))
    a5 = json.loads(a5_path.read_text(encoding="utf-8"))
    if v5.get("run_id") != STAGE05_RUN or a5.get("run_id") != STAGE05_RUN:
        stop("Stage05运行编号与预先冻结的版本不符")
    if a5.get("status") != "SCIENTIFIC_I7_FREEZE_PASS":
        stop("Stage05科学审核不是明确的PASS")
    if a5.get("stage05_verification_sha256") != sha256(v5_path):
        stop("Stage05批准后技术QC文件发生变化")
    if a5.get("stage05_output_sha256") != v5.get("output_sha256"):
        stop("Stage05批准记录与输出哈希注册表不一致")
    if a5.get("stage04_approval_sha256") != v5.get("stage04_approval_sha256"):
        stop("Stage05批准记录与Stage04批准哈希不一致")
    if v5.get("stage04_run_id") != STAGE04_RUN:
        stop("Stage05引用的Stage04运行编号不正确")
    if a5.get("KR2024_outcome_access_prohibited") is not True:
        stop("Stage05批准文件未明确禁止KR2024结局访问")
    for flag in (
        "KR2024_outcome_accessed",
        "KR2024_feature_distribution_reported",
        "KR2024_used_for_method_or_model_selection",
        "outcomes_read_by_this_stage",
    ):
        if v5.get(flag) is not False:
            stop(f"Stage05保留集/结局保护异常: {flag}")

    a4_path = qc_base / "Stage04" / STAGE04_RUN / "Stage04_Scientific_Freeze_APPROVED.json"
    if not a4_path.is_file() or sha256(a4_path) != v5.get("stage04_approval_sha256"):
        stop("Stage04已批准文件与Stage05血缘不一致")
    data5 = root / "03_Joint_Data_Harmonization/03_I7_Harmonization" / STAGE05_RUN
    output_sha = v5.get("output_sha256", {})
    if len(output_sha) < 12:
        stop("Stage05输出文件SHA清单不完整")
    check_hashes(data5, output_sha)
    for country, period in PERIODS:
        rel = str(i7_path(root, country, period).relative_to(data5))
        if rel not in output_sha:
            stop(f"Stage05缺失该期I7 SHA: {country} {period}")
        path = base_source(root, country, period)
        if not path.is_file():
            stop(f"Stage01对应源文件不存在: {country} {period}")
        if sha256(path) != v5.get("source_sha256", {}).get(str(path.relative_to(root))):
            stop(f"Stage01源文件在Stage05之后被修改: {country} {period}")

    qc3 = root / "14_Quality_Control_and_Audit/03_Cohort_QC/Stage03" / STAGE03_RUN
    v3_path = qc3 / "Stage03_Verification.json"
    a3_path = qc3 / "Stage03_Scientific_Freeze_APPROVED.json"
    if not v3_path.is_file() or not a3_path.is_file():
        stop("Stage03审核文件缺失")
    v3 = json.loads(v3_path.read_text(encoding="utf-8"))
    if v3.get("run_id") != STAGE03_RUN or v3.get("stage02_run_id") != STAGE02_RUN:
        stop("Stage03与Stage02运行编号不一致")
    if v3.get("kr2024_outcome_accessed") is not False:
        stop("Stage03 KR2024结局隔离状态异常")
    ids_path = root / "03_Joint_Data_Harmonization/02_Cohort_Eligibility" / STAGE03_RUN / "Eligible_Cohort_IDs.parquet"
    if not ids_path.is_file() or sha256(ids_path) != v3.get("output_sha256", {}).get(ids_path.name):
        stop("Stage03冻结队列ID文件哈希变化")
    cohort = pd.read_parquet(ids_path)
    if not {"country", "period", "participant_id", "hba1c_observed"}.issubset(cohort.columns):
        stop("Stage03队列ID缺少必要字段")
    cohort["participant_id"] = cohort["participant_id"].astype("string")
    cohort["period"] = cohort["period"].astype("string")
    if cohort.duplicated(["country", "period", "participant_id"]).any():
        stop("Stage03队列ID重复")
    if cohort.loc[cohort.country.eq("KNHANES") & cohort.period.eq("2024"), "hba1c_observed"].notna().any():
        stop("韩国2024结局可用标记不应存在")
    print("STAGE06_PREFLIGHT_PASS | Stage05 signed; eight I7 files and source hashes verified", flush=True)
    return cohort, sha256(a5_path), output_sha


def original_columns(country: str, period: str) -> list[str]:
    if country == "KNHANES":
        return ["ID", "HE_sbp", "HE_dbp", "BE8_1", "BE8_2"]
    if period in ("2017_March2020", "2021_2023"):
        bp = [f"BPXOSY{j}" for j in (1, 2, 3)] + [f"BPXODI{j}" for j in (1, 2, 3)]
    else:
        bp = [f"BPXSY{j}" for j in (1, 2, 3, 4)] + [f"BPXDI{j}" for j in (1, 2, 3, 4)]
    return ["SEQN", "PAD680", *bp]


def read_source(root: Path, country: str, period: str) -> tuple[pd.DataFrame, str]:
    source = base_source(root, country, period)
    cols = original_columns(country, period)
    header = set(pd.read_csv(source, nrows=0, encoding="latin1").columns)
    missing = set(cols) - header
    if missing:
        stop(f"{country} {period}必要I10字段缺失：{sorted(missing)}；请核对Stage01，不得默认填空")
    if set(cols) & DISALLOWED_FEATURE_INPUTS:
        stop("Stage06白名单意外包含标签或诊断后变量")
    if country == "KNHANES" and period == "2024":
        if header & {"HE_HbA1c", "HE_DM_HbA1c", "HE_DM_hb", "LBXGH"}:
            stop("韩国2024受限源文件包含HbA1c结局，禁止任何行级读取")
        # Apart from the pre-existing Stage05 restricted predictors, only
        # these five known non-laboratory fields are read from the holdout.
    raw = pd.read_csv(source, usecols=cols, dtype={cols[0]: "string"},
                      low_memory=False, encoding="latin1")
    key = cols[0]
    if raw[key].isna().any() or raw[key].duplicated().any():
        stop(f"{country} {period} Stage01源文件ID缺失或重复")
    if set(raw.columns) != set(cols):
        stop("Stage06读入的源变量与事前allowlist不同")
    return raw, key


def checked_i7(path: Path, country: str, period: str) -> pd.DataFrame:
    df = pd.read_parquet(path)
    if set(df.columns) != I7_FILE_COLUMNS:
        stop(f"Stage05 {country} {period} I7字段不符合非实验室白名单")
    if not df["country"].astype("string").eq(country).all() or not df["period"].astype("string").eq(period).all():
        stop(f"Stage05 {country} {period} 行内国家/时期不一致")
    df["participant_id"] = df["participant_id"].astype("string")
    if df["participant_id"].isna().any() or df["participant_id"].duplicated().any():
        stop(f"Stage05 {country} {period} I7参与者ID异常")
    check_i7 = df[list(I7_FIELDS)].notna().all(axis=1)
    if not check_i7.eq(df["I7_complete"].astype("boolean")).all():
        stop(f"Stage05 {country} {period} I7完整标记错误")
    return df


def safe_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").astype("Float64")


def as_float_series(data, index) -> pd.Series:
    return pd.Series(data, index=index, dtype="Float64")


def harmonize_sedentary(country: str, df: pd.DataFrame):
    if country == "NHANES":
        value = safe_numeric(df["PAD680"])
        status = pd.Series("VALID_MINUTES", index=df.index, dtype="string")
        status.loc[value.isna()] = "MISSING_NOT_COLLECTED_OR_NOT_RECORDED"
        status.loc[value.eq(7777)] = "REFUSED_7777"
        status.loc[value.eq(9999)] = "UNKNOWN_9999"
        invalid = value.notna() & ~value.isin([7777, 9999]) & ~value.between(0, 1440)
        if invalid.any():
            stop(f"NHANES PAD680发现{int(invalid.sum())}个未支持的特殊码/异常数值")
        result = value.where(value.between(0, 1440))
        return result, status

    h = safe_numeric(df["BE8_1"])
    m = safe_numeric(df["BE8_2"])
    status = pd.Series("VALID_HOURS_PLUS_MINUTES", index=df.index, dtype="string")
    skipped = h.eq(88) & m.eq(88)
    unknown = h.eq(99) | m.eq(99)
    missing = h.isna() | m.isna()
    status.loc[skipped] = "CHILD_NOT_APPLICABLE_88"
    status.loc[unknown] = "UNKNOWN_OR_REFUSED_99"
    status.loc[missing] = "PARTIAL_OR_BOTH_COMPONENTS_MISSING"
    ok = h.between(0, 24) & m.between(0, 59) & ((h * 60 + m) <= 1440)
    invalid = ~(ok | skipped | unknown | missing)
    if invalid.any():
        stop(f"KNHANES BE8_1/BE8_2出现{int(invalid.sum())}个无效编码组合，需要人工审核")
    value = (60 * h + m).where(ok).astype("Float64")
    return value, status


def harmonize_bp(country: str, period: str, df: pd.DataFrame):
    if country == "KNHANES":
        sbp, dbp = safe_numeric(df["HE_sbp"]), safe_numeric(df["HE_dbp"])
        invalid = (sbp.notna() & ~sbp.between(40, 300)) | (dbp.notna() & ~dbp.between(20, 200))
        if invalid.any():
            stop(f"KNHANES {period} HE_sbp/HE_dbp有{int(invalid.sum())}条数值异常")
        n = pd.Series(pd.NA, index=df.index, dtype="Int64")
        status = pd.Series("KDCA_PUBLISHED_SECOND_THIRD_MEAN", index=df.index, dtype="string")
        status.loc[sbp.isna() & dbp.isna()] = "BOTH_BP_MISSING"
        status.loc[sbp.isna() ^ dbp.isna()] = "ONE_BP_COMPONENT_MISSING"
        return sbp, dbp, sbp.copy(), dbp.copy(), n, status, []

    oscillometric = period in ("2017_March2020", "2021_2023")
    prefix_s = "BPXOSY" if oscillometric else "BPXSY"
    prefix_d = "BPXODI" if oscillometric else "BPXDI"
    indices = (1, 2, 3) if oscillometric else (1, 2, 3, 4)
    systolic, diastolic = [], []
    # CDC BPX_G/H/I specifically permits diastolic 0 mmHg.
    # The oscillometric series uses a positive reading range.
    min_diastolic = 20 if oscillometric else 0
    reading_rows = []
    valid_count = pd.Series(0, index=df.index, dtype="Int64")
    for j in indices:
        a = safe_numeric(df[f"{prefix_s}{j}"])
        b = safe_numeric(df[f"{prefix_d}{j}"])
        unexpected = (
            (a.notna() & ~a.between(40, 300))
            | (b.notna() & ~b.between(min_diastolic, 200))
        )
        if unexpected.any():
            stop(f"NHANES {period} 第{j}次血压有{int(unexpected.sum())}条异常；请先审核原值")
        valid_pair = a.notna() & b.notna()
        systolic.append(a.where(valid_pair).astype("Float64"))
        diastolic.append(b.where(valid_pair).astype("Float64"))
        valid_count = valid_count + valid_pair.astype("Int64")
        reading_rows.append(pd.DataFrame({
            "country": country, "period": period,
            "participant_id": df["participant_id"].astype("string"),
            "reading_number": j,
            "raw_sbp_mmHg": a,
            "raw_dbp_mmHg": b,
            "valid_paired_reading": valid_pair,
            "protocol": "OSCILLOMETRIC" if oscillometric else "AUSCULTATORY",
        }))
    s_arr = pd.concat(systolic, axis=1)
    d_arr = pd.concat(diastolic, axis=1)
    s_arr.columns = list(indices)
    d_arr.columns = list(indices)
    sbp = s_arr.mean(axis=1, skipna=True).astype("Float64")
    dbp = d_arr.mean(axis=1, skipna=True).astype("Float64")
    # Sensitivity candidate. The main estimate uses all available paired
    # readings; these two fields expose 2nd+3rd for subsequent protocol review.
    second_third_s = s_arr[[2, 3]].mean(axis=1, skipna=True).astype("Float64")
    second_third_d = d_arr[[2, 3]].mean(axis=1, skipna=True).astype("Float64")
    second_third_s.loc[s_arr[[2, 3]].notna().sum(axis=1).lt(2)] = pd.NA
    second_third_d.loc[d_arr[[2, 3]].notna().sum(axis=1).lt(2)] = pd.NA
    status = pd.Series("VALID_PAIRED_MEAN", index=df.index, dtype="string")
    status.loc[valid_count.eq(0)] = "NO_VALID_PAIRED_READING"
    status.loc[valid_count.eq(1)] = "ONE_VALID_PAIRED_READING"
    return sbp, dbp, second_third_s, second_third_d, valid_count, status, reading_rows


def main():
    root = find_root()
    eligible, upstream_approval_hash, stage05_hashes = preflight(root)
    tables = {}
    coverage = []
    missingness = []
    bp_protocol = []
    sedentary_audit = []
    raw_bp_rows = []
    total = 0
    measured_complete_total = 0
    complete_total = 0

    for country, period in PERIODS:
        holdout = (country == "KNHANES" and period == "2024")
        i7 = checked_i7(i7_path(root, country, period), country, period)
        raw, key = read_source(root, country, period)
        joined = i7[["participant_id"]].merge(
            raw, left_on="participant_id", right_on=key, how="left",
            sort=False, validate="one_to_one", indicator=True,
        )
        if len(joined) != len(i7) or not joined["_merge"].eq("both").all():
            stop(f"{country} {period} I7与I10输入参与者ID联接异常")
        known = eligible.loc[eligible.country.eq(country) & eligible.period.eq(period),
                             ["participant_id", "hba1c_observed"]].copy()
        known["participant_id"] = known["participant_id"].astype("string")
        if len(known) != len(i7) or set(known.participant_id) != set(i7.participant_id):
            stop(f"{country} {period} Stage03队列与I7行不一致")
        if not holdout and len(i7) != EXPECTED_I7[(country, period)][0]:
            stop(f"{country} {period} Stage05临床候选人数与签署结果不一致")
        if holdout and len(i7) != 5164:
            stop("KR2024冻结临床候选人数不符")

        sbp, dbp, sbp_sens, dbp_sens, n_pairs, bp_status, reads = harmonize_bp(country, period, joined)
        sitting, sitting_status = harmonize_sedentary(country, joined)
        processed = i7.copy()
        processed["I10_sbp_mmHg"] = sbp
        processed["I10_dbp_mmHg"] = dbp
        processed["I10_sedentary_min_day"] = sitting
        processed["I10_bp_second_third_mean_sbp_sensitivity"] = sbp_sens
        processed["I10_bp_second_third_mean_dbp_sensitivity"] = dbp_sens
        processed["I10_bp_valid_paired_readings_n"] = n_pairs
        processed["I10_bp_status"] = bp_status
        processed["I10_sedentary_recode_status"] = sitting_status
        processed["I9_complete"] = processed[[*I7_FIELDS, "I10_sbp_mmHg", "I10_dbp_mmHg"]].notna().all(axis=1).astype("boolean")
        processed["I10_complete"] = processed[list(I10_FIELDS)].notna().all(axis=1).astype("boolean")
        processed["I10_missing_predictors_n"] = processed[list(I10_FIELDS)].isna().sum(axis=1).astype("Int64")
        if (processed["I10_complete"] & ~processed["I7_complete"]).any():
            stop(f"{country} {period} I10完整不可能超出I7完整")
        if (processed["I10_complete"] & ~processed["I9_complete"]).any():
            stop(f"{country} {period} I10完整不可能超出I9完整")
        rel = ("HOLDOUT_2024_RESTRICTED/I10_KNHANES_2024.parquet"
               if holdout else f"I10_{country}_{period}.parquet")
        tables[rel] = processed
        total += len(processed)
        if holdout:
            if known["hba1c_observed"].notna().any():
                stop("韩国2024 Stage03结局可用性不应记录")
            print("KNHANES 2024: ID+schema PASS; I10 distributions REDACTED; outcome FORBIDDEN", flush=True)
            continue

        if reads:
            raw_bp_rows.extend(reads)
        known_lab = processed[["participant_id", "I5_complete", "I7_complete", "I9_complete", "I10_complete"]].merge(
            known, on="participant_id", validate="one_to_one", sort=False,
        )
        if known_lab["hba1c_observed"].isna().any():
            stop(f"{country} {period} 非保留期测量状态缺失")
        measured = known_lab["hba1c_observed"].astype("boolean")
        n_i7 = int(known_lab["I7_complete"].sum())
        n_measured_i7 = int((known_lab["I7_complete"] & measured).sum())
        exp_clinical, exp_i7, exp_mi7 = EXPECTED_I7[(country, period)]
        if len(processed) != exp_clinical or n_i7 != exp_i7 or n_measured_i7 != exp_mi7:
            stop(f"{country} {period} I7冻结样本量不匹配")
        n_i9 = int(known_lab["I9_complete"].sum())
        n_i10 = int(known_lab["I10_complete"].sum())
        n_measured_i10 = int((known_lab["I10_complete"] & measured).sum())
        measured_complete_total += n_measured_i10
        complete_total += n_i10
        coverage.append({
            "country": country, "period": period,
            "clinical_candidate_n": len(processed),
            "lab_measured_n": int(measured.sum()),
            "clinical_I5_complete_n": int(known_lab["I5_complete"].sum()),
            "clinical_I7_complete_n": n_i7,
            "clinical_I9_complete_n": n_i9,
            "clinical_I10_complete_n": n_i10,
            "measured_I7_complete_n": n_measured_i7,
            "measured_I10_complete_n": n_measured_i10,
            "survey_weight_applied": False,
        })
        for field in I10_FIELDS:
            missingness.append({
                "country": country, "period": period, "predictor": field,
                "clinical_n": len(processed),
                "observed_n": int(processed[field].notna().sum()),
                "missing_n": int(processed[field].isna().sum()),
                "survey_weight_applied": False,
            })
        if country == "NHANES":
            protocol = ("OSCILLOMETRIC_3_READINGS" if period in
                        ("2017_March2020", "2021_2023") else "AUSCULTATORY_UP_TO_4_READINGS")
            main_method = "MEAN_ALL_AVAILABLE_VALID_PAIRED_READINGS_PROVISIONAL"
        else:
            protocol = "KDCA_PUBLISHED_FINAL_MEAN_2ND_3RD"
            main_method = "HE_sbp_AND_HE_dbp_PUBLISHED_FINAL"
        bp_protocol.append({
            "country": country, "period": period,
            "protocol": protocol, "aggregation": main_method,
            "clinical_n": len(processed),
            "both_bp_observed_n": int((sbp.notna() & dbp.notna()).sum()),
            "both_bp_missing_n": int((sbp.isna() & dbp.isna()).sum()),
            "bp_second_third_candidate_observed_n": int((sbp_sens.notna() & dbp_sens.notna()).sum()),
            "same_protocol_as_other_countries": False,
            "method_equivalence": "SCIENTIFIC_REVIEW_REQUIRED",
        })
        for reason, n in sitting_status.value_counts(dropna=False).items():
            sedentary_audit.append({
                "country": country, "period": period,
                "recode_status": str(reason), "clinical_n": len(processed),
                "n": int(n),
            })
        print(
            f"{country} {period}: clinical={len(processed)} "
            f"I7_complete={n_i7} I9_complete={n_i9} "
            f"I10_complete={n_i10} measured_I10_complete={n_measured_i10}", flush=True,
        )

    if total != 43074 or len(coverage) != 7 or sum(x["clinical_I7_complete_n"] for x in coverage) != 33687:
        stop("八期临床候选或七期I7冻结总人数不一致")
    if sum(x["measured_I7_complete_n"] for x in coverage) != 32461:
        stop("七期I7有效HbA1c完整病例数不一致")

    run_id = datetime.now(timezone.utc).strftime("Stage06_%Y%m%dT%H%M%S_%fZ")
    out = root / "03_Joint_Data_Harmonization/04_I10_Harmonization" / run_id
    qc = root / "14_Quality_Control_and_Audit/02_Harmonization_QC/Stage06" / run_id
    if out.exists() or qc.exists():
        stop("Stage06运行编号已存在，禁止覆盖或重复写入")
    out.mkdir(parents=True, exist_ok=False)
    qc.mkdir(parents=True, exist_ok=False)
    for relative, frame in tables.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, index=False)
    pd.DataFrame(coverage).to_csv(out / "I10_Clinical_and_Measured_Coverage.csv", index=False)
    pd.DataFrame(missingness).to_csv(out / "I10_Missingness_by_Period.csv", index=False)
    pd.DataFrame(bp_protocol).to_csv(out / "I10_Blood_Pressure_Method_Register.csv", index=False)
    pd.DataFrame(sedentary_audit).to_csv(out / "I10_Sedentary_Recode_Audit.csv", index=False)
    pd.concat(raw_bp_rows, ignore_index=True).to_csv(
        out / "I10_Blood_Pressure_Raw_Readings.csv.gz", index=False, compression="gzip"
    )
    dictionary = [
        {"predictor": "I10_sbp_mmHg", "NHANES_fields": "BPXSY1-4 (2011-16) or BPXOSY1-3 (2017-20, 2021-23)",
         "KNHANES_fields": "HE_sbp", "units": "mmHg",
         "mapping": "NHANES mean available nonmissing paired BP readings; KDCA published 2nd/3rd mean",
         "cross_period_note": "US auscultatory -> oscillometric transition; paired reading definition and KDCA protocol require Stage06 scientific review"},
        {"predictor": "I10_dbp_mmHg", "NHANES_fields": "BPXDI1-4 or BPXODI1-3",
         "KNHANES_fields": "HE_dbp", "units": "mmHg",
         "mapping": "Same reading policy as SBP; preserve all NHANES raw readings separately",
         "cross_period_note": "Not assumed method-identical across countries or US periods"},
        {"predictor": "I10_sedentary_min_day", "NHANES_fields": "PAD680",
         "KNHANES_fields": "BE8_1,BE8_2", "units": "minutes/day",
         "mapping": "US PAD680 0..1440; 7777 refused, 9999 unknown => NA; KR hours*60+minutes, 88/99 => NA",
         "cross_period_note": "Typical day sitting vs Korean usual sitting/lying excluding sleep; semantic equivalence review required"},
    ]
    pd.DataFrame(dictionary).to_csv(out / "I10_Coding_Dictionary.csv", index=False)
    leakage = pd.DataFrame([
        {"field": f, "role": "NONLAB_PREDICTOR", "input_authorization": "ALLOWLIST",
         "label_or_postdiagnosis_proxy": False, "clinical_available_before_HbA1c_result": True,
         "review_status": "TIMING_REVIEW_REQUIRED" if f in I10_ADDITIONS else "PRIOR_STAGE_FROZEN"}
        for f in I10_FIELDS
    ] + [
        {"field": name, "role": "BANNED_OUTCOME_OR_CLINICAL_LEAKAGE",
         "input_authorization": "FORBIDDEN", "label_or_postdiagnosis_proxy": True,
         "clinical_available_before_HbA1c_result": False, "review_status": "NOT_READ"}
        for name in sorted(DISALLOWED_FEATURE_INPUTS)
    ])
    leakage.to_csv(out / "Clinical_Leakage_Audit.csv", index=False)
    availability = pd.DataFrame([
        {"feature": "I10_sbp_mmHg", "collection_mode": "clinic blood pressure measurement",
         "burden": "device and staff time", "status": "PRELAB_POSSIBLE_METHOD_REVIEW_REQUIRED"},
        {"feature": "I10_dbp_mmHg", "collection_mode": "clinic blood pressure measurement",
         "burden": "device and staff time", "status": "PRELAB_POSSIBLE_METHOD_REVIEW_REQUIRED"},
        {"feature": "I10_sedentary_min_day", "collection_mode": "brief recalled sitting behavior questionnaire",
         "burden": "interview and recall", "status": "PRELAB_POSSIBLE_SEMANTIC_REVIEW_REQUIRED"},
    ])
    availability.to_csv(out / "I10_Clinical_Availability_Review.csv", index=False)
    hashes = {str(p.relative_to(out)): sha256(p) for p in sorted(out.rglob("*")) if p.is_file()}
    record = {
        "stage": "Stage06", "run_id": run_id,
        "status": "TECHNICAL_QC_PASS_I10_SCIENTIFIC_REVIEW_PENDING",
        "stage05_run_id": STAGE05_RUN,
        "stage05_approval_sha256": upstream_approval_hash,
        "stage05_output_sha256": stage05_hashes,
        "participant_period_count": 8,
        "total_clinical_candidates_including_holdout": total,
        "total_clinical_I10_complete_excluding_holdout": complete_total,
        "total_measured_I10_complete_excluding_holdout": measured_complete_total,
        "I10_predictors": list(I10_FIELDS),
        "I9_sensitivity_definition": "I7+SBP+DBP; NOT fourth main information set",
        "US_BP_aggregation": "MEAN_ALL_AVAILABLE_VALID_PAIRED_READINGS_PROVISIONAL",
        "KDCA_BP_aggregation": "HE_sbp_HE_dbp_FINAL_SECOND_THIRD_MEAN",
        "BP_protocol_equivalence": "REVIEW_REQUIRED",
        "sedentary_semantic_equivalence": "REVIEW_REQUIRED",
        "clinical_timing_review": "REQUIRED",
        "KR2024_holdout_schema_applied": True,
        "KR2024_outcome_accessed": False,
        "KR2024_feature_distribution_reported": False,
        "KR2024_used_for_method_or_model_selection": False,
        "outcomes_read_by_this_stage": False,
        "missing_values_imputed": False,
        "survey_weights_applied": False,
        "raw_readings_saved_for_nonholdout_only": True,
        "output_sha256": hashes,
        "script_sha256": sha256(Path(__file__).resolve()),
        "finished_utc": datetime.now(timezone.utc).isoformat(),
    }
    (qc / "Stage06_Verification.json").write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    print("\nSTAGE06_TECHNICAL_QC_PASS | I10 SCIENTIFIC_REVIEW_PENDING", flush=True)
    print("KR2024: OUTCOME_NOT_ACCESSED | HOLDOUT_RESTRICTED", flush=True)
    print("BP method and sedentary construct equivalence: REVIEW_REQUIRED", flush=True)
    print("I10 clinical candidates, seven periods:", complete_total, flush=True)
    print("I10 HbA1c-measured and complete, seven periods:", measured_complete_total, flush=True)
    print("Output:", out.relative_to(root), flush=True)
    print("QC:", qc.relative_to(root), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"STAGE06_FAILED | {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        raise
