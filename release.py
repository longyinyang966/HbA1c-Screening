"""Check/export a curated candidate; never publish or include unlisted local files."""
from pathlib import Path, PurePosixPath
import argparse, ast, csv, hashlib, json, shutil, subprocess, sys, tempfile
ROOT=Path(__file__).resolve().parent
MANIFEST='RELEASE_MANIFEST.json'
FORBIDDEN={'.git','.venv','02_Raw_Data_READ_ONLY','03_Joint_Data_Harmonization','04_Analysis_Ready_Data','05_Modeling_and_Validation','14_Quality_Control_and_Audit','private_inputs','Reproduction_Output','__pycache__'}
RECOVERED_REFERENCE_PINS = {'research/03_Joint_Data_Harmonization/02_Cohort_Eligibility/Stage03_20261112T052205_138610Z/Cohort_Flow.csv': '57ba9f458c2d74233d9cdfcbf654939da3cc62d7223001da54e2e58f39cea0f4', 'research/03_Joint_Data_Harmonization/02_Cohort_Eligibility/Stage03_20261112T052205_138610Z/Screening_Cascade_by_Period.csv': 'dedf7805a2270cd278a1a4ff6df6c308861dff98192c5d355335b8b8f95fa12c', 'research/03_Joint_Data_Harmonization/02_I5_Harmonization/Stage04_20261112T054546_218142Z/I5_Coding_Dictionary.csv': '754506dd963025258ebbda005d6eab94a83d739d4e4891b992cdd14c95136574', 'research/03_Joint_Data_Harmonization/03_I7_Harmonization/Stage05_20261112T061503_778028Z/I7_Coding_Dictionary.csv': 'f2f042ebf729e361a5c1431c797cacecfd56130493028fed53a06ffb5e39e8e6', 'research/03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Blood_Pressure_Method_Register.csv': 'abe6ec33fc7d55e706452e01c38563f4582866dc4a6ff15afef226f1489df318', 'research/03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Coding_Dictionary.csv': '9c48c46f09bb4d648a5a89636e07b173dcbbad792dc05dc4e99c04a17bd2c8e9', 'research/03_Joint_Data_Harmonization/04_I10_Harmonization/Stage06_20261112T065538_184009Z/I10_Missingness_by_Period.csv': 'dab461ae6170547b16e4b1b54ecf88ff63b7ea1bbc44c9e9dcd0a5028787ab56', 'research/03_Joint_Data_Harmonization/05_Missingness_and_Scoreability/Stage07_20261113T071947_811990Z/Stage07_Scoreability_and_Fallback_Coverage.csv': '1146a58b551ce31bd476bfc4f459bf4891b988cb1963d9a1c2842c4da67bd1d2', 'research/03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/Eight_Period_Survey_Contract.csv': '5302d0c73dd86c49d63fc7ed2a7ee2e8ad34a7d500279f8eee8e7b720d413b7c', 'research/03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/R_survey_reference_checks.csv': 'a26dbc60112e552868506bb6827c46e0e846f5620c9c579ed0f7d0899132bada', 'research/03_Joint_Data_Harmonization/07_Survey_Design/Stage09_20261116T080947_596931Z/Seven_Period_Design_QC.csv': 'ab3ae06db9b7091862a4b39d3632d37b3f1834f73e5a68c79ddbe5f4d534dd64', 'research/04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Seven_Period_Freeze_Cascade.csv': '04a791855a0cdbadb2c5528ef9e3ac0452719a6ac514583638fa96fb9ad3f07d', 'research/04_Analysis_Ready_Data/Stage10_20261116T083038_296643Z/Stage10_Manifest.json': 'e9f393b174eafeb7034a53d311ede7297b6dd47b1586003275949a66fa9fcd99', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Foldwise_Preprocessing_Contract.json': 'cc24c5afb85f29f23c6bab4d0233f4da58fd905464b42e9eba428c2ced03b775', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Hyperparameter_Protocol.json': 'c0f6b8cf33da0f6e2564ae9f5e89c556b7af4b67407a3f5008d3354416d4240c', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage12_20261116T103638_549956Z/KR_Model_Registry.csv': '1c956a8aef9315cc6693060629a95dcd01f778672cb271e87ef5337b050017ab', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage13_20261116T124559_774436Z/KR_I5_Thirty_Model_Status.csv': '53508bed5a184363ae4f22b374a2c6827d2bb8fb82430bd93d45bdda906d606f', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage14_20261116T160727_292441Z/KR_I7_Thirty_Model_Status.csv': '40d0341a853462bb599358a27a30e7c9789b402410c5be6ed686b93431dae730', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage15_20261117T044605_373246Z/KR_I10_Thirty_Model_Status.csv': 'f0f64ab4395d5d15d60956d4b63782c3f042c818ac6085538ea05c12c722da5a', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage16_20261117T083025745168Z/Winner_RunnerUp.csv': '1e15cab3ebb7e3c5552a0059d381492b4ae9f7ce4dd959660e1a04f7606ffed2', 'research/05_Modeling_and_Validation/01_Korea_Experiments/Stage16_20261117T083025745168Z/Winner_Stability.csv': '556a45ef80446ee79efa0b4680a0ff61053cc2140126a332b7a2d320f4a88587', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage19_20261117T141341_573868Z/US_30_Model_Registry.csv': '708c06d40abb040eb58b11f4c83ddd14a847479b66ab9b23f951d9af7cc6621b', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage19_20261117T141341_573868Z/US_Preprocessing_Contract.json': '53e154ac46cf266a3d801783b830dfc4837ba3979bd9244c396644226f302a7b', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_All_90_Methods_Scores.csv': 'b829bb6569711697665acd85ecd946140bf47039d436a203f04a134f1c286dea', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_PSU_Bootstrap_Winner_Draws.csv': '447bc1960972de87f0e79daaa16ec50f022256df37afede1ab76bf408409528d', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_PSU_Rank_Stability.csv': 'ae2bc3e638a0850336e31423ade387e227fcb8e8fb735384337985f3291a69da', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_Winner_RunnerUp.csv': 'f7776ae63bf2070554191ed5c766eb29ac768f8b5647cf876d6724acacfe2b46', 'research/05_Modeling_and_Validation/02_US_Experiments/Stage23_20261118T114530_223474Z/US_Winner_Stability.csv': '1271031467dde387cb550e384f13eb26af6b2bda0dc133a5c2904430a1f28a66', 'research/05_Modeling_and_Validation/Stage38D/Stage38D_20261125T065532_200660Z/Model_Manifest.json': 'f552cf7079952b85cbc6da477b54bcd406957e6f9c4b952015e66f44b076ac20', 'research/07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/Controlled_Release/Stage25_Release_Denominator_Manifest.json': '34cab522b19fb61d334ed50742c74c69a5d6f2645ce0c271a09f4779d6a7859a', 'research/07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/Python_Independent_Point_Estimates.json': 'b2cce8cd6e5827b5b6b65ce89ba0b9685209d949e3a3865bf8872a13ed46ae43', 'research/07_Statistical_Results/Stage25/Stage25_20261119T021331_983705Z/R_Design_Metrics.csv': '78bf7337b9c385f7ce2f0b17931546f0eafd0220d0d2cf5098a22191fe8e7074', 'research/07_Statistical_Results/Stage26/Stage26_20261119T043231_137829Z/R_Design_Metrics.csv': '6a2f2d4394ac65233cdd68ccb1cdcdc728b703436fff9d9b0b6fceeb165fbba0', 'research/07_Statistical_Results/Stage26/Stage26_20261119T043231_137829Z/Stage26_Cohort_Denominator.json': 'df95d76024ba3e1e0b7326f3fad14a0a32c300cf98a4c3733403cbc86bcddf1c', 'research/07_Statistical_Results/Stage27/Stage27_20261119T070147_720747Z/R_Design_Metrics.csv': '1b785d14623ee0b84e6feeb5a1c70152ab6181cd70f3337f2a25caed1d85f9ac', 'research/07_Statistical_Results/Stage27/Stage27_20261119T070147_720747Z/Stage27_Cohort_Denominator.json': 'd504daccc653a3851e2f2c61a7f45df1485eee2a6ca75e41044e5371397d9df9', 'research/07_Statistical_Results/Stage28/Stage28_20261119T081933_755689Z/Stage28_Cohort_Denominator.json': '9079e973bc34fd081d7632990c72c8fa4a8674822920d0c1884dd9090bced1aa', 'research/07_Statistical_Results/Stage29/Stage29_20261119T124845_152538Z/Overlap_Analysis.json': '9e2710474b63109977c6bd8b3bddc8d28a7de24bfe9badab1be1d03bd33d9a1c', 'research/07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/Descriptive_Calibration_Comparison.csv': '829c6bf672c4bf406aef4e175941c43f0684c04240d0a4d18d89a93e3f932b5f', 'research/07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/KR2024_R_Design_Contrasts.csv': 'eafd973e5cf827e4672ae8cc0b8465380c91f81f7f22037fbb7a0face91eebd1', 'research/07_Statistical_Results/Stage32/Stage32_20261119T142131_210357Z/Target_Paired_Comparison.csv': '6042bd3bfbbecd9b691ff6fc62d86f4a5b2cedc8c2d34e23019b072da45430e7', 'research/07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/KR2024_Stage33_R_Design_Metrics.csv': 'e67d584a232e726f6e51fe55cce8d8d72b61e84c99ffdbcfaa925f6e81a9bd3e', 'research/07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/M1_M2_Parameters.csv': '28d8c742b955dcf7d9dedd36c8b29c0b4db55c10cafc94443a2ac57d4c6b17dd', 'research/07_Statistical_Results/Stage33/Stage33_20261119T160045_419235Z/Update_Validation.csv': '72990661fcbd514baecbbf10e4176060235be2d24aa63ef114d83ee0d219d68e', 'research/07_Statistical_Results/Stage34/Stage34_20261120T045956_241879Z/Same_Algorithm_I7_I9_I10_Performance.csv': 'cad44409b91335371326af89b9cb984604cb38acf4022efed316f4f382dcd85a', 'research/07_Statistical_Results/Stage34/Stage34_20261120T045956_241879Z/Transport_Robustness.csv': '11a20127f695a27533734441db845f28d251898b02fb073cac812240664418db', 'research/07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/DCA_Data.csv': '8557b223be075a4cda3e75564b2d6ab94cf911b5b1373b3f151b0a5d015c8d9b', 'research/07_Statistical_Results/Stage35/Stage35_20261120T065427_246053Z/Risk_Stratification.csv': 'bb8c13de88b383c8a71ced9149f0efd5fee5ec9c86d6df359a1cf7456a195057', 'research/07_Statistical_Results/Stage38A/Stage38A_20261121T004949_644299Z/Grouped_Permutation_Importance.csv': '4567c40f260391328c37af7ef98c203cfe6487b517bc7774113acf00b0416943', 'research/07_Statistical_Results/Stage38A/Stage38A_20261121T004949_644299Z/SHAP_Global_Probability_Contribution.csv': '11fc0d512b78c8a92246396345879c81ae562290a5a9a629f65a178c51512048', 'research/07_Statistical_Results/Stage38B/Evaluation_Recovery_R4/Stage38B_R4_20261121T060618_258933Z/I3_and_Original_Performance_F4.csv': 'f508f8e80e96e622990826cb78cf5f239f9e237df4422b8883c0696c58bc353b', 'research/07_Statistical_Results/Stage38B/Evaluation_Recovery_R4/Stage38B_R4_20261121T060618_258933Z/I3_vs_Original_Six_Strategies_Paired_Contrasts.csv': 'a39a99011c57734371660ddde99e91fda22e200030b0188710c4c8f28a174bb8', 'research/07_Statistical_Results/Stage38E/Stage38E_20261125T100115_582456Z/Result_Manifest.json': 'a700514e7a9b8a5173ef93c5ef9e8769b776cdd5a8531dd68fec0cdcd480080b', 'research/07_Statistical_Results/Stage39/Current/Exploratory/Stage38G_Brier_Decomposition_Calibration.csv': '0b38f8e9a4d7046bfba8173b6c773a846d58938398c1c155aa70cc694dc1f213', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Age_Benchmark/Capacity_Benchmark.csv': '42745f168b786fe09f9cd483f1f57fdb2b016d6591aa32a665025eb0780beac8', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Age_Benchmark/Top20_Inference.csv': '6bef83ad8952eda0b723b9815e1f2af34eb81a31ddc92c848cccc438033fe97c', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/S7_S10/S7_vs_S10_Top20_Recheck.csv': 'b7616d3de55e5ae07bcbb5de9af003a53b7a7badc2382b96c0c3e520fb6caf16', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Education_Ablation.csv': '039fd2167cfda2ea8aead3d0625b9f86576a833a62579872619317d65d94376f', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Equity_Gap_Contrasts.csv': 'b2b0141f31b0ea4c6281535065a4c21467d290fd70274dd802759606353ea783', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Health_Equity_Subgroup_Metrics.csv': '438006f41c499596416f0766069d1f29222e99415768b3909c4fdf60eeb4ba34', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Phenotype_Analysis.csv': '9923705ab691f01235165839b45a1f264361b7fb9cb645d1509a4afe121bf153', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Subgroup_DCA.csv': '4b85992dd9e02e68670d588feb9a84338ebc4d837397ffd63151a7da51169fe0', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage36_Subgroup_Precision_Report.csv': '3ba9359eed8159898be9bcbca40c7640473ce3398aace3ac025b49d520816273', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Fallback_Coverage.csv': '4ba89fb5e0edb3f7f5bf54255bbef070a8d34dfdba2420a6f898b3c1b2a18323', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Forced_Tier_Sensitivity.csv': '68a4bfa08b650ae585612179624ae3efc28f9be47d62280f0e519b15006f83f8', 'research/07_Statistical_Results/Stage39/Final_Reporting_Evidence/20261127T130124_011989Z/Stage36_37/Stage37_Measurement_Robustness.csv': '9a276d0f5e9a96e84235159217b46d783483c579563bad1802090b830de1e254', 'research/14_Quality_Control_and_Audit/Stage38E/Stage38E_20261125T100115_582456Z/Independent_Replay_Audit.json': '8083883eda18291df929e6b6a90d4374be8881b6c05af9a2c972705633151f6e', 'research/14_Quality_Control_and_Audit/Stage38E/Stage38E_20261125T100115_582456Z/Scientific_Freeze_APPROVED.json': 'bff5276f44a3042a3606f46dee4c645d080fd6423db149a9d467d6ad31437862', 'research/14_Quality_Control_and_Audit/Stage40/Stage40_For_20261127T130124_011989Z/Stage40_Audit_Report.json': 'd365d571b61f03c49a50cc74f5c70348b972a4d9fd32905a14a49bb4a265b552'}
# Reviewed Stage 42 aggregate software verification records only.
RECOVERED_REFERENCE_PINS.update({'research/14_Quality_Control_and_Audit/Stage42/Repository_Evidence/Evidence_Manifest.json': 'b7310d43dd70e5fa80779627bf32f349bad405d489c04d57b41c91c2bed09a77', 'research/14_Quality_Control_and_Audit/Stage42/Repository_Evidence/Software_Validation_Summary.json': '46c457cceae5f0fa95ee9d9426f70c818471e79d89f7879ed0edc25deb3690fa'})
SUFFIXES={'.xpt','.sas7bdat','.sav','.parquet','.feather','.zip','.gz','.pkl','.pickle','.joblib','.pt','.pth','.ckpt','.onnx','.pem','.key','.pyc'}
def sha(b): return hashlib.sha256(b).hexdigest()
def fail(msg): raise RuntimeError(msg)
def safe(root,rel):
    p=PurePosixPath(rel)
    if p.is_absolute() or not p.parts or '..' in p.parts or '\\' in rel: fail('Unsafe path: '+rel)
    q=root
    for part in p.parts:
        q=q/part
        if q.is_symlink(): fail('Symlink refused: '+rel)
    return q

def rules(s): return {l.strip() for l in s.splitlines() if l.strip() and not l.lstrip().startswith('#')}
def curated():
    m=json.loads(safe(ROOT,MANIFEST).read_text(encoding='utf-8'))['files_sha256']; data={}
    for rel,want in m.items():
        pp=PurePosixPath(rel)
        if pp.suffix.lower() in SUFFIXES: fail('Forbidden file type: '+rel)
        if FORBIDDEN.intersection(pp.parts):
            if pp.suffix.lower() not in {'.csv','.json'} or RECOVERED_REFERENCE_PINS.get(rel)!=want:
                fail('Forbidden allowlist entry: '+rel)
        p=safe(ROOT,rel)
        if not p.is_file(): fail('Missing: '+rel)
        b=p.read_bytes()
        if rel=='.gitignore':
            template=safe(ROOT,'docs/GITIGNORE_TEMPLATE.txt').read_bytes()
            if not rules(template.decode())<=rules(b.decode()): fail('Required Git ignore rules missing')
            b=template
        if sha(b)!=want: fail('Hash mismatch: '+rel)
        if p.suffix=='.py': ast.parse(b,filename=rel)
        data[rel]=b
    data[MANIFEST]=safe(ROOT,MANIFEST).read_bytes()
    print(f'PASS_RELEASE_FILES | {len(m)} pinned files + manifest; allowlisted only')
    return data

def git_check(data):
    if not shutil.which('git'): print('Git not available; tracked-file check not performed'); return
    res=subprocess.run(['git','rev-parse','--show-toplevel'],cwd=ROOT,capture_output=True,text=True)
    if res.returncode: print('No Git repository; tracked-file check not applicable'); return
    if Path(res.stdout.strip()).resolve()!=ROOT: print('Parent Git repository detected; do not push the working tree'); return
    res=subprocess.run(['git','ls-files','-z'],cwd=ROOT,capture_output=True,check=True)
    extras=sorted(set(res.stdout.decode('utf-8','surrogateescape').split('\0'))-{''}-set(data))
    if extras:
        print(f'WARNING: {len(extras)} tracked file(s) outside release allowlist. Do not push working tree.')
        for x in extras: print('TRACKED_OUTSIDE_ALLOWLIST:',repr(x))
    else: print('PASS_GIT_TRACKED_SCOPE | no tracked paths outside allowlist (history not checked)')

def stage_exact(data):
    if subprocess.check_output(['git','rev-parse','--show-toplevel'],cwd=ROOT,text=True).strip()!=str(ROOT): fail('Not the intended Git root')
    indexed={p for p in subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0') if p}
    if indexed-set(data): fail('Unlisted files already in Git index; inspect manually before staging')
    for rel,b in data.items():
        if sha(safe(ROOT,rel).read_bytes())!=sha(b): fail('Working file differs from exact release bytes: '+rel)
    subprocess.run(['git','--literal-pathspecs','add','-f','--',*sorted(data)],cwd=ROOT,check=True)
    indexed={p for p in subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode('utf-8').split('\0') if p}
    if indexed!=set(data): fail('Git index path set differs')
    for rel,b in data.items():
        if sha(subprocess.check_output(['git','show',':'+rel],cwd=ROOT))!=sha(b): fail('Git index hash mismatch: '+rel)
    print(f'PASS_GIT_INDEX | {len(data)} exact files; no commit or push')

def raw_check():
    base=ROOT/'research'/'02_Raw_Data_READ_ONLY'; count=0; bad=[]
    with (ROOT/'data/RAW_FILE_MANIFEST.tsv').open(encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f,delimiter='\t'):
            rel=r['relative_path_under_02_Raw_Data_READ_ONLY']; p=safe(base,rel)
            if p.is_file() and p.stat().st_size==int(r['bytes']) and sha(p.read_bytes())==r['sha256']: count+=1
            else: bad.append(rel)
    print(f'Raw source-archive matches: {count}/43')
    for rel in bad: print('MISSING_OR_DIFFERENT:',rel)
    return int(bool(bad) or count!=43)

def main():
    p=argparse.ArgumentParser(description=__doc__); sub=p.add_subparsers(dest='cmd',required=True); sub.add_parser('check'); sub.add_parser('raw-check'); sub.add_parser('stage'); e=sub.add_parser('export'); e.add_argument('--output',required=True,type=Path); a=p.parse_args()
    if a.cmd=='raw-check': return raw_check()
    data=curated(); git_check(data)
    if a.cmd=='stage': stage_exact(data)
    if a.cmd=='export':
        out=a.output.expanduser().resolve()
        if out.exists() or out==ROOT or ROOT in out.parents or out in ROOT.parents: fail('Output must be a new directory outside the working repository')
        if not out.parent.is_dir(): fail('Output parent must exist')
        with tempfile.TemporaryDirectory(prefix='.hba1c_export_',dir=out.parent) as t:
            d=Path(t)/'candidate';d.mkdir()
            for rel,b in data.items():
                q=safe(d,rel);q.parent.mkdir(parents=True,exist_ok=True);q.write_bytes(b)
                if sha(q.read_bytes())!=sha(b): fail('Export verification failed: '+rel)
            if out.exists(): fail('Output appeared during export; refusing overwrite')
            d.rename(out)
        print('PASS_CLEAN_EXPORT:',out)
    print('Private reviewer candidate only; rights, license, citation and manuscript review remain. No publication performed.')
    return 0
if __name__=='__main__':
    try: raise SystemExit(main())
    except (RuntimeError,OSError,ValueError) as ex: print('STOP:',ex,file=sys.stderr); raise SystemExit(1)
