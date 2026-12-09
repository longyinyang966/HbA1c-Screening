# Data access

Obtain NHANES from the CDC official data portal: https://wwwn.cdc.gov/nchs/nhanes/continuousnhanes/ . Obtain KNHANES from the KDCA official portal: https://knhanes.kdca.go.kr/knhanes/main.do . Follow each provider's access and use conditions. Do not upload respondent-level survey data or individual prediction files.

Stage 01 expects five NHANES periods under `02_Raw_Data_READ_ONLY/NHANES/`: `2011_2012`, `2013_2014`, `2015_2016`, `2017_March2020` (or `2017_Mar2020`), `2021_2023`. For each period it requires DEMO, BMX, BPQ, BPX (BPXO for the last two periods), DIQ, GHB, PAQ, SMQ. Module naming follows the original Stage 01 source: suffix G, H, I, prefix P_, suffix L respectively. KNHANES annual SAS ZIP inputs are expected under `02_Raw_Data_READ_ONLY/KNHANES/2022`, `2023`, `2024`. This is the file layout encoded by Stage 01, not a claim that all downstream files are already available.

No credentials or data are provided. Do not infer access permission from this repository.
