"""No-data portability tests. Works on Windows, macOS and Linux (Python >= 3.11)."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
ENTRY = ROOT / 'run_experiment.py'


class PortablePathTests(unittest.TestCase):
    def run_entry(self, *args: str, cwd: Path | None = None):
        return subprocess.run([sys.executable, str(ENTRY), *args],
                              cwd=str(cwd or ROOT.parent),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, encoding='utf-8', errors='replace')

    def test_40_stage_path_contract(self):
        result = self.run_entry('--stage', 'check-paths')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('PORTABLE_PATHS_PASS', result.stdout)

    def test_runs_when_working_directory_is_not_project(self):
        result = self.run_entry('--stage', 'status', cwd=ROOT / '13_Code_and_Environment')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('40', result.stdout)

    def test_unsupported_stage_is_blocked(self):
        result = self.run_entry('--stage', 'stage02')
        self.assertEqual(result.returncode, 2)
        self.assertIn('Stage02', result.stderr)

    def test_relative_source_zip_is_anchored_at_project(self):
        spec = importlib.util.spec_from_file_location('portable_study_runner', ENTRY)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        self.assertEqual(module.resolve_input_path('02_Raw_Data_READ_ONLY/Original_Archive_Input/example.zip'),
                         (ROOT / '02_Raw_Data_READ_ONLY/Original_Archive_Input/example.zip').resolve())


if __name__ == '__main__':
    unittest.main()
