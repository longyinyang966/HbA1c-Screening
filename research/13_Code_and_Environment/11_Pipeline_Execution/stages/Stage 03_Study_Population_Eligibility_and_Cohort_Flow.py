#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Stage 03 — Cohort eligibility and screening cascade (NHANES × KNHANES).

Run from any working directory:
    ./.venv/bin/python -u '13_Code_and_Environment/11_Pipeline_Execution/stages/Stage 03_Study_Population_Eligibility_and_Cohort_Flow.py'

Scientific contract:
- Depends on a signed, immutable Stage02 scientific freeze approval.
- Excludes age <20, physician-diagnosed diabetes and known pregnancy.
- Separates clinical eligibility from observed HbA1c labels.
- KR2024 holdout: NEVER reads HbA1c values; no outcomes or prevalence.
- I5/I7/I10 scoreability and survey-weighted summaries belong to later stages.
- Never changes inputs, Stage01, Stage02 files, or historical QC.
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
SCRIPT_NAME = "Stage 03_Study_Population_Eligibility_and_Cohort_Flow.py"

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

# Mutually exclusive primary reasons, applied in this pre-specified sequence.
EXCLUSION_ORDER = [
    "AGE_MISSING",
    "AGE_UNDER_20",
    "SEX_UNKNOWN",
    "PRIOR_DIABETES_DIAGNOSIS",
    "DIABETES_HISTORY_UNKNOWN",
    "CURRENT_PREGNANCY",
    "PREGNANCY_STATUS_UNDETERMINED",
]


def stop(message: str) -> None:
    raise RuntimeError(message)


def hash_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def project_root() -> Path:
    for candidate in Path(__file__).resolve().parents:
        if (candidate / "02_Raw_Data_READ_ONLY").is_dir():
            return candidate
    stop("无法定位项目根目录；请把此脚本放入项目的 stages 文件夹")


def verify_stage02(root: Path) -> tuple[pd.DataFrame, str]:
    qc = root / "14_Quality_Control_and_Audit/02_Harmonization_QC/Stage02" / STAGE02_RUN
    approval_file = qc / "Stage02_Scientific_Freeze_APPROVED.json"
    verification_file = qc / "Stage02_Verification.json"
    qc_file = qc / "Stage02_HbA1c_QC.csv"

    for path in [approval_file, verification_file, qc_file]:
        if not path.is_file():
            stop(f"缺少Stage02必需文件: {path}")

    approval = json.loads(approval_file.read_text(encoding="utf-8"))
    verification = json.loads(verification_file.read_text(encoding="utf-8"))

    if approval.get("scientific_freeze_status") != "SCIENTIFIC_METHOD_FREEZE_PASS":
        stop("Stage02尚无有效科学冻结批准")
    if approval.get("run_id") != STAGE02_RUN or verification.get("run_id") != STAGE02_RUN:
        stop("Stage02冻结运行编号与预设值不匹配")
    if approval.get("verification_sha256") != hash_file(verification_file):
        stop("Stage02原始验证文件的哈希发生变化")
    if verification.get("kr2024_outcome_accessed") is not False:
        stop("Stage02记录显示KR2024结局曾被访问；停止")
    if verification.get("kr2024_outcome_exported") is not False:
        stop("Stage02记录显示KR2024结局曾被导出；停止")

    entries = verification.get("files", [])
    if len(entries) != 7 or len(approval.get("outcome_hashes", {})) != 7:
        stop("Stage02结果文件/批准记录不是预期的7期")
    for entry in entries:
        if entry.get("country") == "KNHANES" and str(entry.get("period")) == "2024":
            stop("Stage02的7期数据中意外出现KR2024结局")
        out_path = root / entry["output_path"]
        expected_hash = entry["sha256"]
        if not out_path.is_file() or hash_file(out_path) != expected_hash:
            stop(f"Stage02结局输出哈希异常: {out_path.name}")
        if approval["outcome_hashes"].get(entry["output_path"]) != expected_hash:
            stop("Stage02批准记录与输出文件哈希不一致")

    counts = pd.read_csv(qc_file)
    required_columns = {"country", "period", "valid_candidate_hba1c_n"}
    if not required_columns.issubset(counts.columns) or len(counts) != 7:
        stop("Stage02_HbA1c_QC.csv的格式或期数不匹配")
    counts["period"] = counts["period"].astype(str)
    if int(counts["valid_candidate_hba1c_n"].sum()) != 47276:
        stop("Stage02确认的有效候选HbA1c总人数发生变化")

    print("STAGE03_PREFLIGHT_PASS | Stage02签署与7期输出哈希均已核验", flush=True)
    return counts, hash_file(approval_file)


def period_source(root: Path, country: str, period: str) -> Path:
    base = root / "03_Joint_Data_Harmonization/00_Stage01_Linked_Source"
    if country == "NHANES":
        return base / f"NHANES_{period}_linked.csv.gz"
    if period == "2024":
        return base / "KNHANES_2024_ID_DESIGN_ONLY_HOLDOUT.csv.gz"
    return base / f"KNHANES_{period}_source_bytes.csv.gz"


def read_period(root: Path, country: str, period: str):
    source = period_source(root, country, period)
    if not source.is_file():
        stop(f"找不到Stage01输入文件: {source}")

    american = country == "NHANES"
    holdout = country == "KNHANES" and period == "2024"

    fields = {
        "id": "SEQN" if american else "ID",
        "age": "RIDAGEYR" if american else "age",
        "sex": "RIAGENDR" if american else "sex",
        "diabetes": "DIQ010" if american else "DE1_dg",
        "pregnancy": "RIDEXPRG" if american else "HE_prg",
        "bmi": "BMXBMI" if american else "HE_BMI",
        "waist": "BMXWAIST" if american else "HE_wc",
        "hba1c": "LBXGH" if american else "HE_HbA1c",
    }
    required_keys = ["id", "age", "sex", "diabetes", "pregnancy"]
    if not holdout:
        required_keys.append("hba1c")

    # Header inspection reads zero data rows. Never add 2024 HbA1c
    # to usecols, even if it accidentally appears in a future source.
    headers = pd.read_csv(source, nrows=0, encoding="latin1").columns.tolist()
    if holdout and fields["hba1c"] in headers:
        stop("KR2024 Stage01受控源文件出现结局字段；拒绝访问")
    missing = [fields[key] for key in required_keys if fields[key] not in headers]
    if missing:
        stop(f"{country} {period} 缺少关键变量: {missing}")

    wanted = {val for key, val in fields.items() if key != "hba1c" or not holdout}
    frame = pd.read_csv(
        source,
        encoding="latin1",
        usecols=lambda name: name in wanted,
        dtype={fields["id"]: "string"},
        low_memory=False,
    )
    if holdout and fields["hba1c"] in frame.columns:
        stop("KR2024结局字段访问防线失效")
    if frame[fields["id"]].isna().any() or frame[fields["id"]].duplicated().any():
        stop(f"{country} {period} 参与者ID缺失或重复")
    return frame, fields, source, holdout


def eligibility_reasons(df: pd.DataFrame, f: dict, country: str):
    age = pd.to_numeric(df[f["age"]], errors="coerce")
    sex = pd.to_numeric(df[f["sex"]], errors="coerce")
    diabetes = pd.to_numeric(df[f["diabetes"]], errors="coerce")
    pregnancy = pd.to_numeric(df[f["pregnancy"]], errors="coerce")

    reasons = pd.Series("CLINICAL_ELIGIBLE", index=df.index, dtype="string")

    def assign(mask: pd.Series, code: str):
        still_eligible = reasons.eq("CLINICAL_ELIGIBLE")
        reasons.loc[still_eligible & mask.fillna(False)] = code

    assign(age.isna(), "AGE_MISSING")
    assign(age < 20, "AGE_UNDER_20")
    assign(~sex.isin([1, 2]), "SEX_UNKNOWN")
    assign(diabetes.eq(1), "PRIOR_DIABETES_DIAGNOSIS")

    if country == "NHANES":
        # DIQ010: 1=yes, 2=no, 3=borderline, 7=refused, 9=unknown.
        # Borderline is NOT a reported physician diagnosis of diabetes.
        no_prior_diabetes = diabetes.isin([2, 3])
    else:
        # KNHANES DE1_dg: 0=no, 1=diagnosed, 9=unknown.
        no_prior_diabetes = diabetes.eq(0)

    assign(~(diabetes.eq(1) | no_prior_diabetes), "DIABETES_HISTORY_UNKNOWN")
    assign(pregnancy.eq(1), "CURRENT_PREGNANCY")

    if country == "NHANES":
        # RIDEXPRG: relevant female participants aged 20–44 only;
        # blanks in males and other age groups are structurally inapplicable.
        pregnancy_relevant = sex.eq(2) & age.between(20, 44)
        pregnancy_unknown = pregnancy_relevant & ~pregnancy.isin([1, 2])
    else:
        # HE_prg: 0=not pregnant, 1=pregnant, 8=male/not applicable.
        pregnancy_unknown = (
            (sex.eq(2) & ~pregnancy.isin([0, 1]))
            | (sex.eq(1) & ~pregnancy.eq(8))
        )
    assign(pregnancy_unknown, "PREGNANCY_STATUS_UNDETERMINED")
    return reasons, age, sex


def main():
    root = project_root()
    qc_counts, approval_hash = verify_stage02(root)

    flows, cascades, eligible_parts, detail_parts, selection = [], [], [], [], []
    source_hashes = {}

    for country, period in PERIODS:
        df, f, source, holdout = read_period(root, country, period)
        source_hashes[str(source.relative_to(root))] = hash_file(source)
        reason, age, sex = eligibility_reasons(df, f, country)
        clinically_eligible = reason.eq("CLINICAL_ELIGIBLE")

        if holdout:
            # Do not attempt to infer even a proxy for 2024 HbA1c status.
            observed = pd.Series(pd.NA, index=df.index, dtype="boolean")
        else:
            lab = pd.to_numeric(df[f["hba1c"]], errors="coerce")
            # The 2–20% window is an AUDIT safety gate, never an exclusion.
            if (lab.notna() & ~lab.between(2, 20)).any():
                stop(f"{country} {period} 出现未经Stage02复核的实验室数值")
            observed = lab.notna().astype("boolean")
            match = qc_counts.loc[
                qc_counts["country"].eq(country)
                & qc_counts["period"].eq(period)
            ]
            if len(match) != 1 or int(observed.sum()) != int(
                match.iloc[0]["valid_candidate_hba1c_n"]
            ):
                stop(f"{country} {period} 与Stage02有效HbA1c数不一致")

        source_n = len(df)
        remaining = source_n
        flows.append({
            "country": country, "period": period,
            "step": "SOURCE_PARTICIPANTS", "excluded_at_step": 0,
            "remaining_n": remaining,
        })
        for code in EXCLUSION_ORDER:
            excluded = int(reason.eq(code).sum())
            remaining -= excluded
            flows.append({
                "country": country, "period": period,
                "step": code, "excluded_at_step": excluded,
                "remaining_n": remaining,
            })

        clinical_n = int(clinically_eligible.sum())
        if remaining != clinical_n:
            stop(f"{country} {period} 纳排人数未闭合")

        eligible_parts.append(pd.DataFrame({
            "country": country,
            "period": period,
            "participant_id": df.loc[clinically_eligible, f["id"]],
            "hba1c_observed": observed.loc[clinically_eligible],
            "holdout": holdout,
        }))
        detail_parts.append(pd.DataFrame({
            "country": country,
            "period": period,
            "participant_id": df[f["id"]],
            "eligibility_reason": reason,
            "hba1c_observed": observed,
        }))

        labelled_n = (
            None if holdout else int((clinically_eligible & observed.fillna(False)).sum())
        )
        cascades.append({
            "country": country, "period": period,
            "source_n": source_n,
            "clinical_candidate_n": clinical_n,
            "valid_hba1c_n": labelled_n,
            "I5_scorable_n": None,
            "I7_scorable_n": None,
            "I10_complete_n": None,
            "scoring_status": "PENDING_STAGE04_TO_STAGE07",
            "holdout": holdout,
        })

        if not holdout:
            bmi = (
                pd.to_numeric(df[f["bmi"]], errors="coerce")
                if f["bmi"] in df.columns
                else pd.Series(np.nan, index=df.index)
            )
            measured = observed.fillna(False)
            for label, mask in [
                ("HbA1c_MEASURED", clinically_eligible & measured),
                ("HbA1c_NOT_MEASURED", clinically_eligible & ~measured),
            ]:
                a, s, b = age.loc[mask], sex.loc[mask], bmi.loc[mask]
                selection.append({
                    "country": country,
                    "period": period,
                    "group": label,
                    "n": int(mask.sum()),
                    "mean_age_unweighted": a.mean(),
                    "female_fraction_unweighted": s.eq(2).mean(),
                    "bmi_observed_n": int(b.notna().sum()),
                    "survey_weighted": False,
                })

        print(
            f"{country} {period}: source={source_n} "
            f"clinical={clinical_n} "
            f"valid_HbA1c={'HOLDOUT_REDACTED' if holdout else labelled_n}",
            flush=True,
        )

    run_id = datetime.now(timezone.utc).strftime("Stage03_%Y%m%dT%H%M%S_%fZ")
    output = root / "03_Joint_Data_Harmonization/02_Cohort_Eligibility" / run_id
    qc_dir = root / "14_Quality_Control_and_Audit/03_Cohort_QC/Stage03" / run_id
    if output.exists() or qc_dir.exists():
        stop("Stage03运行编号已存在，禁止覆盖")
    output.mkdir(parents=True, exist_ok=False)
    qc_dir.mkdir(parents=True, exist_ok=False)

    pd.DataFrame(flows).to_csv(output / "Cohort_Flow.csv", index=False)
    pd.DataFrame(cascades).to_csv(
        output / "Screening_Cascade_by_Period.csv", index=False
    )
    pd.concat(eligible_parts, ignore_index=True).to_parquet(
        output / "Eligible_Cohort_IDs.parquet", index=False
    )
    pd.concat(detail_parts, ignore_index=True).to_csv(
        output / "Exclusion_Reason_Detail.csv.gz", index=False,
        encoding="utf-8", compression="gzip"
    )
    pd.DataFrame(selection).to_csv(
        output / "Missing_Lab_Selection_Profile.csv", index=False
    )

    # This is a proposed variable mapping, not final validated predictors.
    proposed = [
        ("X01", "Age", "RIDAGEYR", "age"),
        ("X02", "Sex", "RIAGENDR", "sex"),
        ("X03", "BMI", "BMXBMI", "HE_BMI"),
        ("X04", "Waist", "BMXWAIST", "HE_wc"),
        ("X05", "Smoking", "SMQ020/SMQ040", "BS1_1/BS3_1"),
        ("X06", "Education", "DMDEDUC2", "edu"),
        ("X07", "Hypertension history", "BPQ020", "DI1_dg"),
        ("X08", "SBP", "BPX/BPXO", "HE_sbp"),
        ("X09", "DBP", "BPX/BPXO", "HE_dbp"),
        ("X10", "Sedentary time", "PAD680", "BE8_1/BE8_2"),
    ]
    pd.DataFrame(
        proposed,
        columns=["predictor_id", "concept", "NHANES_raw", "KNHANES_raw"],
    ).assign(
        harmonization_status="PENDING",
        weighted_baseline_status="PENDING_STAGE10",
    ).to_csv(output / "Clinical_Baseline_Profile_Spec.csv", index=False)

    result_hashes = {p.name: hash_file(p) for p in output.iterdir() if p.is_file()}
    report = {
        "stage": "Stage03",
        "run_id": run_id,
        "status": "TECHNICAL_QC_PASS_HARMONIZATION_PENDING",
        "stage02_run_id": STAGE02_RUN,
        "stage02_approval_sha256": approval_hash,
        "period_count": len(PERIODS),
        "kr2024_outcome_accessed": False,
        "kr2024_outcome_distribution_generated": False,
        "clinical_cohort_not_equivalent_to_lab_cohort": True,
        "I5_I7_I10_final_scoreability": "PENDING",
        "input_sha256": source_hashes,
        "output_sha256": result_hashes,
        "script_sha256": hash_file(Path(__file__)),
    }
    (qc_dir / "Stage03_Verification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("\nSTAGE03_TECHNICAL_QC_PASS", flush=True)
    print("Scientific predictor harmonization: PENDING", flush=True)
    print("Output:", output.relative_to(root), flush=True)
    print("QC:", qc_dir.relative_to(root), flush=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"STAGE03_FAILED | {type(error).__name__}: {error}", file=sys.stderr)
        raise
