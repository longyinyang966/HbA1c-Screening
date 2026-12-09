from pathlib import Path
from datetime import datetime
import subprocess, sys
ROOT = Path(__file__).resolve().parent
TOOLS = {"check":"check_repository.py", "figures":"render_figures.py", "tables":"render_tables.py"}
def main():
    cmd, *args = sys.argv[1:] or ["status"]
    if cmd in {"status", "-h", "--help"}:
        print("Available: check, figures, tables, status. Archived aggregate rendering; original-check; stage41-offline (separate authorized asset ZIP and Playwright required). No standalone model training/validation/statistics.")
        if (ROOT / "prepare_data_early.py").is_file():
            print("Existing LOCAL ONLY prepare-data adapter available (Stage 01–07 technical only; excluded from release).")
        return 0
    if cmd == "prepare-data" and (ROOT / "prepare_data_early.py").is_file():
        from prepare_data_early import main as prepare
        return prepare(ROOT, args)
    if cmd == "original-check":
        from review_checks import original_check
        return original_check()
    if cmd == "stage41-offline":
        from review_checks import offline
        return offline(args)
    if cmd not in TOOLS:
        print("Not implemented in the curated release:", cmd, file=sys.stderr)
        return 2
    if cmd in {"figures", "tables"} and not any(a in {"-h", "--help", "--output-dir"} or a.startswith("--output-dir=") for a in args):
        out = ROOT.parent / "Reproduction_Output" / (cmd.title()+"_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        args += ["--output-dir", str(out)]
        print("Output:", out, flush=True)
    return subprocess.call([sys.executable, str(ROOT/"research"/"tools"/TOOLS[cmd]), *args], cwd=ROOT/"research")
if __name__ == "__main__": raise SystemExit(main())
