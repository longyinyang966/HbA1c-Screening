#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage04: I5 basic non-laboratory predictor harmonization.

Exactly five predictors: age (years), female sex (0/1), BMI (kg/m2),
waist (cm), and current established cigarette smoking (0/1).

Dependencies: Stage03_20261112T052205_138610Z and its signed approval.
No HbA1c/other outcome fields are read by this script, including for 2024.
All outputs are new, hash-audited, with KNHANES2024 segregated.

Run from the project root:
  ./.venv/bin/python -u '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 04_I5_Basic_Predictor_Harmonization.py'
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

STAGE03_RUN = "Stage03_20261112T052205_138610Z"
STAGE02_RUN = "Stage02_20261111T185226_411002Z"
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
VARS = ["I5_age_years", "I5_female", "I5_bmi_kg_m2", "I5_waist_cm", "I5_current_smoker"]


def stop(message: str) -> None:
    raise RuntimeError(message)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / "02_Raw_Data_READ_ONLY").is_dir():
            return p
    stop("请把本脚本放在科研项目stages目录，不能在下载目录直接运行")


def stage01_source(root: Path, country: str, period: str) -> Path:
    base = root / "03_Joint_Data_Harmonization/00_Stage01_Linked_Source"
    if country == "NHANES":
        return base / f"NHANES_{period}_linked.csv.gz"
    if period == "2024":
        return base / "KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz"
    return base / f"KNHANES_{period}_source_bytes.csv.gz"


def preflight(root: Path):
    base = root / "14_Quality_Control_and_Audit/03_Cohort_QC/Stage03" / STAGE03_RUN
    stage03_verification_path = base / "Stage03_Verification.json"
    approval_path = base / "Stage03_Scientific_Freeze_APPROVED.json"
    if not stage03_verification_path.is_file():
        stop(f"Stage03技术QC缺失: {stage03_verification_path}")
    if not approval_path.is_file():
        stop("Stage03尚未正式签署；请先完成Stage03的 /dev/tty 审核，生成Stage03_Scientific_Freeze_APPROVED.json")

    verified = json.loads(stage03_verification_path.read_text(encoding="utf-8"))
    approved = json.loads(approval_path.read_text(encoding="utf-8"))
    if verified.get("run_id") != STAGE03_RUN or approved.get("run_id") != STAGE03_RUN:
        stop("Stage03运行编号与预设合同不一致")
    if approved.get("status") != "SCIENTIFIC_COHORT_FREEZE_PASS":
        stop("Stage03科学冻结未通过")
    if approved.get("stage03_verification_sha256") != sha256(stage03_verification_path):
        stop("Stage03验证记录已改变")
    if approved.get("stage03_output_sha256") != verified.get("output_sha256"):
        stop("Stage03签署记录与产出哈希合同不一致")
    if approved.get("stage02_approval_sha256") != verified.get("stage02_approval_sha256"):
        stop("Stage02冻结血缘不一致")
    if verified.get("stage02_run_id") != STAGE02_RUN:
        stop("Stage02上游运行编号改变")
    if verified.get("kr2024_outcome_accessed") is not False:
        stop("Stage03报告了KR2024结局访问；禁止继续")
    if approved.get("kr2024_outcome_access") != "FORBIDDEN":
        stop("Stage03签署未声明KR2024结局禁止访问")

    source_base = root / "03_Joint_Data_Harmonization/02_Cohort_Eligibility" / STAGE03_RUN
    for name, expected in verified.get("output_sha256", {}).items():
        path = source_base / name
        if not path.is_file() or sha256(path) != expected:
            stop(f"Stage03已签署输出文件哈希异常: {name}")

    entries = verified.get("input_sha256", {})
    if len(entries) != 8:
        stop("Stage03已记录的八期输入哈希不完整")
    for country, period in PERIODS:
        path = stage01_source(root, country, period)
        relative = str(path.relative_to(root))
        if not path.is_file() or sha256(path) != entries.get(relative):
            stop(f"Stage01数据与Stage03冻结基线不一致: {country} {period}")

    ids_file = source_base / "Eligible_Cohort_IDs.parquet"
    if not ids_file.is_file():
        stop("Stage03临床候选ID文件不存在")
    eligible = pd.read_parquet(ids_file)
    required = {"country", "period", "participant_id", "hba1c_observed", "holdout"}
    if not required.issubset(eligible.columns):
        stop("Stage03临床候选ID结构不符")
    eligible["period"] = eligible["period"].astype("string")
    eligible["participant_id"] = eligible["participant_id"].astype("string")
    if eligible["participant_id"].isna().any() or eligible.duplicated(["country", "period", "participant_id"]).any():
        stop("Stage03参与者ID缺失或重复")
    if set(zip(eligible["country"], eligible["period"])) - set(PERIODS):
        stop("Stage03包含未知的国家/调查时期")
    if (eligible["country"].eq("KNHANES") & eligible["period"].eq("2024") & eligible["hba1c_observed"].notna()).any():
        stop("KR2024候选队列含结局可用状态")

    cascade = pd.read_csv(source_base / "Screening_Cascade_by_Period.csv", dtype={"period": "string"})
    if len(cascade) != 8:
        stop("Stage03筛查级联不是八个时期")
    for country, period in PERIODS:
        n = int(((eligible.country == country) & (eligible.period == period)).sum())
        match = cascade.loc[cascade.country.eq(country) & cascade.period.eq(period)]
        if len(match) != 1 or n != int(match.iloc[0]["clinical_candidate_n"]):
            stop(f"Stage03临床候选数不闭合: {country} {period}")
    print("STAGE04_PREFLIGHT_PASS | Stage03 signed, inputs and outputs verified", flush=True)
    return eligible, cascade, sha256(approval_path)


def read_only_i5(root: Path, country: str, period: str) -> tuple[pd.DataFrame, str]:
    us = country == "NHANES"
    fields = (
        ["SEQN", "RIDAGEYR", "RIAGENDR", "BMXBMI", "BMXWAIST", "SMQ020", "SMQ040"]
        if us else
        ["ID", "age", "sex", "HE_BMI", "HE_wc", "BS1_1", "BS3_1"]
    )
    path = stage01_source(root, country, period)
    headers = pd.read_csv(path, nrows=0, encoding="latin1").columns
    if not set(fields).issubset(set(headers)):
        stop(f"{country} {period}缺少I5源字段: {sorted(set(fields) - set(headers))}")
    if country == "KNHANES" and period == "2024":
        # Fail closed before accessing rows if this file includes outcomes.
        banned = {"HE_HbA1c", "HE_DM_HbA1c", "LBXGH"}
        if banned.intersection(set(headers)):
            stop("KR2024受控输入表含实验室结局字段；拒绝读取")
    df = pd.read_csv(
        path, usecols=fields, dtype={fields[0]: "string"},
        encoding="latin1", low_memory=False
    )
    if df[fields[0]].isna().any() or df[fields[0]].duplicated().any():
        stop(f"{country} {period}原始ID无效")
    return df, fields[0]


def harmonize_smoking(us: bool, a: pd.Series, b: pd.Series) -> tuple[pd.Series, pd.Series]:
    first = pd.to_numeric(a, errors="coerce")
    current = pd.to_numeric(b, errors="coerce")
    status = pd.Series(pd.NA, index=a.index, dtype="Int64")
    reason = pd.Series("UNKNOWN_OR_MISSING", index=a.index, dtype="string")

    if us:
        # NHANES SMQ020: 1 >=100 lifetime; 2 <100; 7/9 unreported.
        # SMQ040: 1 every day, 2 some days, 3 not at all, 7/9 unreported.
        status.loc[first.eq(2)] = 0
        reason.loc[first.eq(2)] = "LESS_THAN_100_LIFETIME"
        active = first.eq(1) & current.isin([1, 2])
        former = first.eq(1) & current.eq(3)
        status.loc[active] = 1
        status.loc[former] = 0
        reason.loc[active] = "AT_LEAST_100_AND_CURRENT"
        reason.loc[former] = "AT_LEAST_100_NOT_CURRENT"
        reason.loc[first.eq(1) & ~current.isin([1, 2, 3])] = "CURRENT_QUESTION_UNKNOWN"
        inconsistent = first.eq(2) & current.isin([1, 2, 3])
    else:
        # KDCA Wave IX guide p164: BS1_1 1=<100, 2=>=100, 3=never,
        # 8=not applicable (child), 9=unknown. BS3_1 1=daily,
        # 2=occasional, 3=former, 8=skip, 9=unknown.
        status.loc[first.isin([1, 3])] = 0
        reason.loc[first.isin([1, 3])] = "LESS_THAN_100_OR_NEVER"
        active = first.eq(2) & current.isin([1, 2])
        former = first.eq(2) & current.eq(3)
        status.loc[active] = 1
        status.loc[former] = 0
        reason.loc[active] = "AT_LEAST_100_AND_CURRENT"
        reason.loc[former] = "AT_LEAST_100_NOT_CURRENT"
        reason.loc[first.eq(2) & ~current.isin([1, 2, 3])] = "CURRENT_QUESTION_UNKNOWN"
        # BS1_1=1 (<100) may still currently smoke, but does not
        # meet the >=100 criterion. BS1_1=3 (never) with active
        # smoking is truly logically inconsistent.
        inconsistent = first.eq(3) & current.isin([1, 2, 3])

    if inconsistent.any():
        stop(f"吸烟跳题逻辑矛盾：{int(inconsistent.sum())}例。请核验原始代码本后再运行")
    return status, reason


def harmonize(df: pd.DataFrame, fields: list[str], country: str) -> pd.DataFrame:
    us = country == "NHANES"
    idcol, agecol, sexcol, bmicol, waistcol, smoke1, smoke2 = fields
    age = pd.to_numeric(df[agecol], errors="coerce")
    sex = pd.to_numeric(df[sexcol], errors="coerce")
    bmi = pd.to_numeric(df[bmicol], errors="coerce")
    waist = pd.to_numeric(df[waistcol], errors="coerce")
    if age.isna().any() or (~age.between(20, 120)).any():
        stop(f"{country}: 已入选成人的年龄缺失或超出审核范围")
    if (~sex.isin([1, 2])).any():
        stop(f"{country}: 已入选成人性别编码异常")
    # Never silently turn pathological values into missing.
    if (bmi.notna() & ~bmi.between(5, 150)).any():
        stop(f"{country}: BMI出现异常数值，需先开展数值审计")
    if (waist.notna() & ~waist.between(20, 300)).any():
        stop(f"{country}: 腰围出现异常数值，需先开展数值审计")
    smoke, smoke_reason = harmonize_smoking(us, df[smoke1], df[smoke2])
    result = pd.DataFrame({
        "participant_id": df[idcol].astype("string"),
        "I5_age_years": age.astype("Float64"),
        "I5_female": sex.eq(2).astype("Int64"),
        "I5_bmi_kg_m2": bmi.astype("Float64"),
        "I5_waist_cm": waist.astype("Float64"),
        "I5_current_smoker": smoke,
        "I5_smoking_recode_reason": smoke_reason,
        "I5_age_80plus_topcoded_flag": age.eq(80).astype("boolean"),
    })
    result["I5_complete"] = result[VARS].notna().all(axis=1).astype("boolean")
    result["I5_missing_predictors_n"] = result[VARS].isna().sum(axis=1).astype("Int64")
    return result


def main() -> None:
    root = find_root()
    eligible, cascade, stage03_approval_hash = preflight(root)
    out_files: dict[str, pd.DataFrame] = {}
    nonholdout_rows = []
    covered_rows = []
    for country, period in PERIODS:
        holdout = country == "KNHANES" and period == "2024"
        selected = eligible.loc[eligible.country.eq(country) & eligible.period.eq(period)].copy().reset_index(drop=True)
        frame, idcol = read_only_i5(root, country, period)
        required_fields = (
            ["SEQN", "RIDAGEYR", "RIAGENDR", "BMXBMI", "BMXWAIST", "SMQ020", "SMQ040"]
            if country == "NHANES" else
            ["ID", "age", "sex", "HE_BMI", "HE_wc", "BS1_1", "BS3_1"]
        )
        # Left join enforces exactly the Stage03 eligible population.
        merged = selected[["participant_id"]].merge(
            frame, left_on="participant_id", right_on=idcol,
            how="left", validate="one_to_one", indicator=True,
            sort=False
        )
        if not merged["_merge"].eq("both").all() or len(merged) != len(selected):
            stop(f"{country} {period}与Stage03候选参与者ID对齐失败")
        harmonized = harmonize(merged, required_fields, country)
        harmonized.insert(0, "period", period)
        harmonized.insert(0, "country", country)
        if len(harmonized) != int(cascade.loc[
            cascade.country.eq(country) & cascade.period.eq(period),
            "clinical_candidate_n"
        ].iloc[0]):
            stop(f"{country} {period}候选人数与Stage03不符")

        relative = (
            f"HOLDOUT_2024_RESTRICTED/I5_KNHANES_2024.parquet"
            if holdout else f"I5_{country}_{period}.parquet"
        )
        out_files[relative] = harmonized
        if holdout:
            print("KNHANES 2024: schema+ID PASS; I5 distribution REDACTED; outcome FORBIDDEN", flush=True)
            continue

        # These are unweighted availability statistics, never model scores.
        measured = selected["hba1c_observed"].astype("boolean")
        if measured.isna().any():
            stop(f"{country} {period}标签是否检测状态缺失")
        covered_rows.append({
            "country": country, "period": period,
            "clinical_candidate_n": len(selected),
            "lab_measured_n": int(measured.sum()),
            "clinical_I5_complete_n": int(harmonized["I5_complete"].sum()),
            "measured_I5_complete_n": int((harmonized["I5_complete"].fillna(False) & measured.fillna(False)).sum()),
            "holdout": False,
            "survey_weight_applied": False,
        })
        for v in VARS:
            nonholdout_rows.append({
                "country": country, "period": period,
                "predictor": v, "clinical_n": len(harmonized),
                "observed_n": int(harmonized[v].notna().sum()),
                "missing_n": int(harmonized[v].isna().sum()),
                "unknown_special_codes_converted_to_negative": False,
                "survey_weight_applied": False,
            })
        print(
            f"{country} {period}: clinical={len(harmonized)} "
            f"I5_complete={int(harmonized['I5_complete'].sum())} "
            f"measured_I5_complete={covered_rows[-1]['measured_I5_complete_n']}",
            flush=True
        )

    run = datetime.now(timezone.utc).strftime("Stage04_%Y%m%dT%H%M%S_%fZ")
    out = root / "03_Joint_Data_Harmonization/02_I5_Harmonization" / run
    qc = root / "14_Quality_Control_and_Audit/02_Harmonization_QC/Stage04" / run
    if out.exists() or qc.exists():
        stop("新Stage04运行编号发生冲突，禁止覆盖")
    out.mkdir(parents=True, exist_ok=False)
    qc.mkdir(parents=True, exist_ok=False)
    for relative, data in out_files.items():
        path = out / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data.to_parquet(path, index=False)

    pd.DataFrame(nonholdout_rows).to_csv(out / "I5_Missingness_by_Period.csv", index=False)
    pd.DataFrame(covered_rows).to_csv(out / "I5_Clinical_and_Measured_Coverage.csv", index=False)
    dictionary = [
        {"predictor":"I5_age_years","US_fields":"RIDAGEYR","KR_fields":"age","unit":"years","code_rule":"Age as released; 80+ top-coded represented as 80; no age extrapolation"},
        {"predictor":"I5_female","US_fields":"RIAGENDR","KR_fields":"sex","unit":"binary","code_rule":"1=male->0, 2=female->1"},
        {"predictor":"I5_bmi_kg_m2","US_fields":"BMXBMI","KR_fields":"HE_BMI","unit":"kg/m2","code_rule":"Numeric observed value only; missing stays missing"},
        {"predictor":"I5_waist_cm","US_fields":"BMXWAIST","KR_fields":"HE_wc","unit":"cm","code_rule":"Numeric observed value only; missing stays missing"},
        {"predictor":"I5_current_smoker","US_fields":"SMQ020+SMQ040","KR_fields":"BS1_1+BS3_1","unit":"binary","code_rule":"1=100+ lifetime and daily/occasional current cigarette use; 0=<100/never/former; unanswered remains missing"},
    ]
    pd.DataFrame(dictionary).to_csv(out / "I5_Coding_Dictionary.csv", index=False)
    verification = {
        "stage": "Stage04", "run_id": run,
        "status": "TECHNICAL_QC_PASS_I5_SCIENTIFIC_REVIEW_PENDING",
        "stage03_run_id": STAGE03_RUN,
        "stage03_approval_sha256": stage03_approval_hash,
        "period_count": 8,
        "predictors": VARS,
        "smoking_definition": "current cigarette smoking AND >=100 lifetime cigarettes",
        "missing_responses_imputed": False,
        "KR2024_holdout_schema_applied": True,
        "KR2024_outcome_accessed": False,
        "KR2024_feature_distribution_reported": False,
        "KR2024_used_for_model_selection": False,
        "I7_I10_not_finalized": True,
        "survey_weights_applied": False,
        "output_sha256": {str(path.relative_to(out)):sha256(path) for path in sorted(out.rglob("*")) if path.is_file()},
        "script_sha256": sha256(Path(__file__)),
    }
    (qc / "Stage04_Verification.json").write_text(
        json.dumps(verification, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nSTAGE04_TECHNICAL_QC_PASS | I5 SCIENTIFIC_REVIEW_PENDING", flush=True)
    print("KR2024: OUTCOME_NOT_ACCESSED | HOLDOUT_RESTRICTED", flush=True)
    print("Output:", out.relative_to(root), flush=True)
    print("QC:", qc.relative_to(root), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"STAGE04_FAILED | {type(error).__name__}: {error}", file=sys.stderr, flush=True)
        raise
