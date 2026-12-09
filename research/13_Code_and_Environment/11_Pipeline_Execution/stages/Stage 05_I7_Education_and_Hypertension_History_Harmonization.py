#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage05 -- harmonize two non-laboratory predictors (I5 -> I7).

The signed Stage04 output is immutable. Stage05 adds:
  I7_education_3level: 1 below upper secondary/high school; 2 high school;
                        3 post-secondary exposure / college level
  I7_hypertension_history: 1 yes, 0 no, NA unanswered/not eligible.

The education category 3 is a *pragmatic* harmonization, NOT a perfectly
comparable educational attainment measure: NHANES DMDEDUC2=4 includes
"some college or AA degree", whereas KNHANES edu=4 is college graduate+.
NHANES BPQ020 asks about a doctor or other health professional telling the
respondent of high BP; KNHANES DI1_dg asks physician-diagnosed hypertension.
These construct differences require signoff and sensitivity review.

KNHANES 2024: only Stage04-approved restricted I5 data + ID/edu/DI1_dg
read, no HbA1c or any other laboratory data, no distribution exported,
no use for method choice or model selection.

Run at the project root, after the Stage04 SCIENTIFIC_I5_FREEZE_PASS signature:
  ./.venv/bin/python -u '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 05_I7_Education_and_Hypertension_History_Harmonization.py'
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

STAGE02_RUN = "Stage02_20261111T185226_411002Z"
STAGE03_RUN = "Stage03_20261112T052205_138610Z"
STAGE04_RUN = "Stage04_20261112T054546_218142Z"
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
NEW_FIELDS = ("I7_education_3level", "I7_hypertension_history")
I7_FIELDS = (*I5_FIELDS, *NEW_FIELDS)
I5_FILE_COLUMNS = {
    "country", "period", "participant_id",
    "I5_age_years", "I5_female", "I5_bmi_kg_m2", "I5_waist_cm",
    "I5_current_smoker", "I5_smoking_recode_reason",
    "I5_age_80plus_topcoded_flag", "I5_complete",
    "I5_missing_predictors_n",
}


def stop(message: str) -> None:
    raise RuntimeError(message)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for data in iter(lambda: f.read(1024 * 1024), b""):
            h.update(data)
    return h.hexdigest()


def find_root() -> Path:
    for p in Path(__file__).resolve().parents:
        if (p / "02_Raw_Data_READ_ONLY").is_dir():
            return p
    stop("请将脚本放到项目stages文件夹，在项目内运行；下载目录不是项目根目录")


def stage01_path(root: Path, country: str, period: str) -> Path:
    base = root / "03_Joint_Data_Harmonization/00_Stage01_Linked_Source"
    if country == "NHANES":
        return base / f"NHANES_{period}_linked.csv.gz"
    if period == "2024":
        return base / "KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz"
    return base / f"KNHANES_{period}_source_bytes.csv.gz"


def stage04_path(root: Path, country: str, period: str) -> Path:
    base = root / "03_Joint_Data_Harmonization/02_I5_Harmonization" / STAGE04_RUN
    if country == "KNHANES" and period == "2024":
        return base / "HOLDOUT_2024_RESTRICTED/I5_KNHANES_2024.parquet"
    return base / f"I5_{country}_{period}.parquet"


def check_bool(value, key):
    if value is not False:
        stop(f"Stage04 {key}不是明确的False，停止保护韩国2024")


def preflight(root: Path):
    qc4 = root / "14_Quality_Control_and_Audit/02_Harmonization_QC/Stage04" / STAGE04_RUN
    ver4_path = qc4 / "Stage04_Verification.json"
    approval_path = qc4 / "Stage04_Scientific_Freeze_APPROVED.json"
    if not ver4_path.is_file():
        stop("STOP: Stage04_Verification.json未找到；请核实Stage04运行编号")
    if not approval_path.is_file():
        stop("STOP: Stage04科学冻结尚未签署。请先执行上一条Stage04 /dev/tty 审核签署命令，确认出现STAGE04_SCIENTIFIC_I5_FREEZE_PASS")
    v4 = json.loads(ver4_path.read_text(encoding="utf-8"))
    ap4 = json.loads(approval_path.read_text(encoding="utf-8"))
    if v4.get("run_id") != STAGE04_RUN or ap4.get("run_id") != STAGE04_RUN:
        stop("Stage04签署记录与预定运行不一致")
    if ap4.get("status") != "SCIENTIFIC_I5_FREEZE_PASS":
        stop("Stage04没有正式科学冻结PASS状态")
    if ap4.get("stage04_verification_sha256") != sha256(ver4_path):
        stop("Stage04签署后技术QC文件已发生变化")
    if ap4.get("stage03_approval_sha256") != v4.get("stage03_approval_sha256"):
        stop("Stage04签署文件与Stage03批准血缘不符")
    if v4.get("stage03_run_id") != STAGE03_RUN:
        stop("Stage04上游Stage03运行编号不符")
    check_bool(v4.get("KR2024_outcome_accessed"), "KR2024_outcome_accessed")
    check_bool(v4.get("KR2024_feature_distribution_reported"), "KR2024_feature_distribution_reported")
    check_bool(v4.get("KR2024_used_for_model_selection"), "KR2024_used_for_model_selection")
    if ap4.get("kr2024_outcome_protected") is not True:
        stop("Stage04批准记录未明确声明韩国2024结局保护")
    if ap4.get("kr2024_model_selection_prohibited") is not True:
        stop("Stage04批准记录未明确禁止韩国2024模型选择")

    outputs = v4.get("output_sha256", {})
    if len(outputs) < 11:  # 8 participant files + 3 public QC/dictionary files
        stop("Stage04记录的输出文件不足")
    base4 = root / "03_Joint_Data_Harmonization/02_I5_Harmonization" / STAGE04_RUN
    for name, expected in outputs.items():
        if Path(name).is_absolute() or ".." in Path(name).parts:
            stop("Stage04输出存在不安全文件名")
        path = base4 / name
        if not path.is_file() or sha256(path) != expected:
            stop(f"Stage04已签署输出文件哈希变化: {name}")

    for country, period in PERIODS:
        expected = stage04_path(root, country, period)
        rel = str(expected.relative_to(base4))
        if rel not in outputs:
            stop(f"Stage04缺少该期I5哈希: {country} {period}")
        source = stage01_path(root, country, period)
        if not source.is_file():
            stop(f"Stage01上游数据文件不存在: {country} {period}")

    qc3 = root / "14_Quality_Control_and_Audit/03_Cohort_QC/Stage03" / STAGE03_RUN
    ver3_path = qc3 / "Stage03_Verification.json"
    app3_path = qc3 / "Stage03_Scientific_Freeze_APPROVED.json"
    if not ver3_path.is_file() or not app3_path.is_file():
        stop("Stage03签署文件缺失")
    ver3 = json.loads(ver3_path.read_text(encoding="utf-8"))
    if sha256(app3_path) != v4.get("stage03_approval_sha256"):
        stop("Stage03签署文件在Stage04运行后发生变化")
    if ver3.get("stage02_run_id") != STAGE02_RUN or ver3.get("kr2024_outcome_accessed") is not False:
        stop("Stage03上游签署合同或2024结局保护异常")

    ids_path = root / "03_Joint_Data_Harmonization/02_Cohort_Eligibility" / STAGE03_RUN / "Eligible_Cohort_IDs.parquet"
    if not ids_path.is_file() or sha256(ids_path) != ver3.get("output_sha256", {}).get("Eligible_Cohort_IDs.parquet"):
        stop("Stage03队列ID文件哈希变化")
    eligible = pd.read_parquet(ids_path)
    required = {"country", "period", "participant_id", "hba1c_observed", "holdout"}
    if not required.issubset(eligible.columns):
        stop("Stage03队列字段不完整")
    eligible["period"] = eligible["period"].astype("string")
    eligible["participant_id"] = eligible["participant_id"].astype("string")
    if eligible.duplicated(["country", "period", "participant_id"]).any():
        stop("Stage03队列ID重复")
    print("STAGE05_PREFLIGHT_PASS | Stage04 signed; eight I5 file hashes verified", flush=True)
    return eligible, sha256(approval_path), outputs


def read_two_variables(root: Path, country: str, period: str) -> tuple[pd.DataFrame, str]:
    us = country == "NHANES"
    cols = ["SEQN", "DMDEDUC2", "BPQ020"] if us else ["ID", "edu", "DI1_dg"]
    path = stage01_path(root, country, period)
    headers = set(pd.read_csv(path, nrows=0, encoding="latin1").columns)
    missing = set(cols) - headers
    if missing:
        stop(f"{country} {period}缺少I7字段: {sorted(missing)}，请先核对Stage01输入，不得默认缺失")
    if country == "KNHANES" and period == "2024":
        banned = {"HE_HbA1c", "HE_DM_HbA1c", "LBXGH"}
        if banned & headers:
            stop("STOP: 韩国2024受控文件包含HbA1c结局；拒绝读取")
    raw = pd.read_csv(
        path, usecols=cols, dtype={cols[0]: "string"},
        encoding="latin1", low_memory=False,
    )
    if raw[cols[0]].isna().any() or raw[cols[0]].duplicated().any():
        stop(f"{country} {period}源文件ID存在缺失或重复")
    return raw, cols[0]


def harmonize_education(country: str, raw: pd.Series) -> tuple[pd.Series, pd.Series]:
    x = pd.to_numeric(raw, errors="coerce")
    out = pd.Series(pd.NA, index=raw.index, dtype="Int64")
    reason = pd.Series("UNKNOWN_OR_MISSING", index=raw.index, dtype="string")
    if country == "NHANES":
        # CDC DMDEDUC2: 1 below 9th, 2 grades 9-11, 3 HS/GED,
        # 4 some college/AA, 5 college graduate+; 7/9 unanswered.
        mapping = {1: 1, 2: 1, 3: 2, 4: 3, 5: 3}
        reason.loc[x.eq(4)] = "SOME_COLLEGE_OR_ASSOCIATE_US_CONSTRUCT_DIFFERENCE"
    else:
        # KDCA edu: 1 primary or less, 2 middle, 3 HS, 4 college+.
        # Missing codes stay missing; do not reprocess educ/graduat.
        mapping = {1: 1, 2: 1, 3: 2, 4: 3}
        reason.loc[x.eq(4)] = "COLLEGE_GRADUATE_KR_CONSTRUCT_DIFFERENCE"
    mapped = x.map(mapping)
    out.loc[mapped.notna()] = mapped[mapped.notna()].astype("int64")
    reason.loc[mapped.notna() & reason.eq("UNKNOWN_OR_MISSING")] = "DIRECT_GROUP_MAPPING"
    return out, reason


def harmonize_hypertension(country: str, raw: pd.Series) -> pd.Series:
    x = pd.to_numeric(raw, errors="coerce")
    y = pd.Series(pd.NA, index=raw.index, dtype="Int64")
    if country == "NHANES":
        # BPQ020: 1 ever told by doctor/other health professional, 2 no;
        # 7 refused / 9 don't know, absent interview -> missing.
        y.loc[x.eq(1)] = 1
        y.loc[x.eq(2)] = 0
    else:
        # DI1_dg: 1 physician diagnosed; 0 no; 8 not applicable,
        # 9 don't know / non-response.
        y.loc[x.eq(1)] = 1
        y.loc[x.eq(0)] = 0
    return y


def checked_i5(path: Path, country: str, period: str) -> pd.DataFrame:
    i5 = pd.read_parquet(path)
    if set(i5.columns) != I5_FILE_COLUMNS:
        stop(f"Stage04 {country} {period} I5字段异常或可能存在意外变量")
    if not i5["country"].astype("string").eq(country).all() or not i5["period"].astype("string").eq(period).all():
        stop(f"Stage04 {country} {period} 行内国家或时期不一致")
    i5["participant_id"] = i5["participant_id"].astype("string")
    if i5["participant_id"].isna().any() or i5["participant_id"].duplicated().any():
        stop("Stage04 I5 ID异常")
    observed_complete = i5[list(I5_FIELDS)].notna().all(axis=1)
    if not observed_complete.eq(i5["I5_complete"].astype("boolean")).all():
        stop(f"{country} {period} I5完整标记与五项字段不一致")
    return i5


def main() -> None:
    root = find_root()
    eligible, upstream_approval_hash, previous_hashes = preflight(root)
    processed = {}
    missing_rows = []
    coverage_rows = []
    education_rows = []
    raw_hashes = {}
    count = 0
    for country, period in PERIODS:
        holdout = country == "KNHANES" and period == "2024"
        i5_path = stage04_path(root, country, period)
        i5 = checked_i5(i5_path, country, period)
        source_path = stage01_path(root, country, period)
        raw, key = read_two_variables(root, country, period)
        raw_hashes[str(source_path.relative_to(root))] = sha256(source_path)

        merged = i5[["participant_id"]].merge(
            raw, left_on="participant_id", right_on=key,
            how="left", sort=False, validate="one_to_one", indicator=True,
        )
        if len(merged) != len(i5) or not merged["_merge"].eq("both").all():
            stop(f"{country} {period} I5与新增I7字段联接失败")

        edu_field = "DMDEDUC2" if country == "NHANES" else "edu"
        ht_field = "BPQ020" if country == "NHANES" else "DI1_dg"
        edu, reason = harmonize_education(country, merged[edu_field])
        ht = harmonize_hypertension(country, merged[ht_field])
        # No automatic imputation or low-category substitution for unknown.
        enriched = i5.copy()
        enriched["I7_education_3level"] = edu
        enriched["I7_education_recode_reason"] = reason
        enriched["I7_hypertension_history"] = ht
        enriched["I7_complete"] = enriched[list(I7_FIELDS)].notna().all(axis=1).astype("boolean")
        enriched["I7_missing_predictors_n"] = enriched[list(I7_FIELDS)].isna().sum(axis=1).astype("Int64")
        if (enriched["I7_complete"] & ~enriched["I5_complete"]).any():
            stop("I7完整病例不可能多于I5完整病例")
        ids = eligible.loc[eligible.country.eq(country) & eligible.period.eq(period)].copy()
        ids["participant_id"] = ids["participant_id"].astype("string")
        if len(ids) != len(enriched) or set(ids.participant_id) != set(enriched.participant_id):
            stop(f"{country} {period} I7队列与Stage03人群不一致")

        relative = (
            "HOLDOUT_2024_RESTRICTED/I7_KNHANES_2024.parquet"
            if holdout else f"I7_{country}_{period}.parquet"
        )
        processed[relative] = enriched
        count += len(enriched)
        if holdout:
            if ids["hba1c_observed"].notna().any():
                stop("韩国2024 Stage03记录包含不应有的HbA1c可用状态")
            print("KNHANES 2024: ID+schema PASS; I7 distributions REDACTED; outcome FORBIDDEN", flush=True)
            continue

        lab = ids[["participant_id", "hba1c_observed"]]
        if lab["hba1c_observed"].isna().any():
            stop(f"{country} {period} 非保留期HbA1c可用性标记缺失")
        aligned = enriched[["participant_id", "I5_complete", "I7_complete"]].merge(
            lab, on="participant_id", validate="one_to_one", sort=False,
        )
        measured = aligned["hba1c_observed"].astype("boolean")
        c5 = int(aligned["I5_complete"].sum())
        c7 = int(aligned["I7_complete"].sum())
        m5 = int((aligned["I5_complete"] & measured).sum())
        m7 = int((aligned["I7_complete"] & measured).sum())
        if c7 > c5 or m7 > m5:
            stop("I7完整数超过I5完整数")
        coverage_rows.append({
            "country": country, "period": period,
            "clinical_candidate_n": len(enriched),
            "lab_measured_n": int(measured.sum()),
            "clinical_I5_complete_n": c5, "clinical_I7_complete_n": c7,
            "measured_I5_complete_n": m5, "measured_I7_complete_n": m7,
            "survey_weight_applied": False,
        })
        for col in I7_FIELDS:
            missing_rows.append({
                "country": country, "period": period,
                "predictor": col,
                "clinical_n": len(enriched),
                "observed_n": int(enriched[col].notna().sum()),
                "missing_n": int(enriched[col].isna().sum()),
                "survey_weight_applied": False,
            })
        # Explicitly retain the ambiguous US education value=4 frequency,
        # but never compute this for KR2024 holdout.
        education_rows.append({
            "country": country, "period": period,
            "educ_missing_n": int(edu.isna().sum()),
            "us_some_college_aa_n": int(merged[edu_field].eq(4).sum()) if country == "NHANES" else None,
            "kr_college_grad_n": int(merged[edu_field].eq(4).sum()) if country == "KNHANES" else None,
        })
        print(
            f"{country} {period}: clinical={len(enriched)} "
            f"I5_complete={c5} I7_complete={c7} "
            f"measured_I7_complete={m7}", flush=True,
        )

    run = datetime.now(timezone.utc).strftime("Stage05_%Y%m%dT%H%M%S_%fZ")
    base_out = root / "03_Joint_Data_Harmonization/03_I7_Harmonization" / run
    base_qc = root / "14_Quality_Control_and_Audit/02_Harmonization_QC/Stage05" / run
    if base_out.exists() or base_qc.exists():
        stop("Stage05运行编号已存在，禁止覆盖")
    base_out.mkdir(parents=True, exist_ok=False)
    base_qc.mkdir(parents=True, exist_ok=False)
    for relative, frame in processed.items():
        p = base_out / relative
        p.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(p, index=False)

    pd.DataFrame(missing_rows).to_csv(base_out / "I7_Missingness_by_Period.csv", index=False)
    pd.DataFrame(coverage_rows).to_csv(base_out / "I7_Clinical_and_Measured_Coverage.csv", index=False)
    pd.DataFrame(education_rows).to_csv(base_out / "I7_Education_Comparability_Review.csv", index=False)
    dictionary = [
        {"predictor": "I7_education_3level", "NHANES_field": "DMDEDUC2", "KNHANES_field": "edu",
         "codes": "1=below high school; 2=high school; 3=post-secondary group",
         "NHANES_rule": "1,2->1; 3->2; 4,5->3; 7,9,missing->NA",
         "KNHANES_rule": "1,2->1; 3->2; 4->3; other/missing->NA",
         "clinical_note": "US=4 includes some college or AA, Korea=4 means college graduated; imperfect equivalence; scientific review required"},
        {"predictor": "I7_hypertension_history", "NHANES_field": "BPQ020", "KNHANES_field": "DI1_dg",
         "codes": "0=no, 1=yes; unknown=NA",
         "NHANES_rule": "1->1;2->0;7/9/missing->NA",
         "KNHANES_rule": "1->1;0->0;8/9/missing->NA",
         "clinical_note": "US doctor/health professional told; KR physician diagnosis; self-report, not measured BP"},
    ]
    pd.DataFrame(dictionary).to_csv(base_out / "I7_Coding_Dictionary.csv", index=False)

    out_hashes = {
        str(p.relative_to(base_out)): sha256(p)
        for p in sorted(base_out.rglob("*")) if p.is_file()
    }
    v5 = {
        "stage": "Stage05", "run_id": run,
        "status": "TECHNICAL_QC_PASS_I7_SCIENTIFIC_REVIEW_PENDING",
        "stage04_run_id": STAGE04_RUN,
        "stage04_approval_sha256": upstream_approval_hash,
        "stage04_output_sha256": previous_hashes,
        "participant_period_count": 8,
        "total_clinical_candidates_including_holdout": count,
        "I7_predictors": list(I7_FIELDS),
        "education_crosscountry_construct_equivalence": "IMPERFECT_REVIEW_REQUIRED",
        "hypertension_crosscountry_construct_equivalence": "IMPERFECT_REVIEW_REQUIRED",
        "KR2024_holdout_schema_applied": True,
        "KR2024_outcome_accessed": False,
        "KR2024_feature_distribution_reported": False,
        "KR2024_used_for_method_or_model_selection": False,
        "outcomes_read_by_this_stage": False,
        "missing_values_imputed": False,
        "survey_weights_applied": False,
        "source_sha256": raw_hashes,
        "output_sha256": out_hashes,
        "script_sha256": sha256(Path(__file__).resolve()),
        "finished_utc": datetime.now(timezone.utc).isoformat(),
    }
    (base_qc / "Stage05_Verification.json").write_text(
        json.dumps(v5, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nSTAGE05_TECHNICAL_QC_PASS | I7 SCIENTIFIC_REVIEW_PENDING", flush=True)
    print("KR2024: OUTCOME_NOT_ACCESSED | HOLDOUT_RESTRICTED", flush=True)
    print("Education/HTN cross-national construct equivalence: REVIEW_REQUIRED", flush=True)
    print("Output:", base_out.relative_to(root), flush=True)
    print("QC:", base_qc.relative_to(root), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"STAGE05_FAILED | {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        raise
