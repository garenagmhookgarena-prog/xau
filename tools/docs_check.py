"""Automated doc-sync checker for XAUUSD_AI_Suite.

Verifies that real codebase metrics (unittest count, test file count, key model files)
match what is written in PROJECT_MASTER_GUIDE.md and AGENTS.md.
Exits 0 if in sync, 1 if any doc drift is detected.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_DIR = ROOT / "app"
TESTS_DIR = APP_DIR / "tests"
PYTHON_EXE = ROOT / "venv" / "Scripts" / "python.exe"


def get_real_test_stats() -> tuple[int, int]:
    test_files = sorted(TESTS_DIR.glob("test_*.py"))
    py = str(PYTHON_EXE) if PYTHON_EXE.exists() else sys.executable
    res = subprocess.run(
        [py, "-m", "unittest", "discover", "-s", "tests", "-p", "test_*.py"],
        cwd=str(APP_DIR),
        capture_output=True,
        text=True,
    )
    out = (res.stdout or "") + "\n" + (res.stderr or "")
    m = re.search(r"Ran\s+(\d+)\s+tests?", out)
    if res.returncode != 0 or not m:
        print("FAIL: unittest failed or could not parse test count:\n" + out)
        sys.exit(1)
    return len(test_files), int(m.group(1))


def check_text(doc_name: str, text: str, n_files: int, n_tests: int) -> list[str]:
    errors: list[str] = []
    expected_ratio = f"{n_tests}/{n_tests}"

    # 1) Check any A/B test ratio mentions (both A==B like 54/54 and mismatched like 62/54)
    for m in re.finditer(r"\b(\d+)/(\d+)\b", text):
        a, b = int(m.group(1)), int(m.group(2))
        if 20 <= a < 1000 and 20 <= b < 1000 and (a == b or a == n_tests or b == n_tests):
            if a != n_tests or b != n_tests:
                errors.append(f"{doc_name}: stale/mismatched test ratio '{m.group(0)}' (real: {expected_ratio})")

    # 2) Check "Ran N tests"
    for m in re.finditer(r"Ran\s+(\d+)\s+tests", text):
        val = int(m.group(1))
        if val != n_tests:
            errors.append(f"{doc_name}: stale 'Ran {val} tests' (real: Ran {n_tests} tests)")

    # 3) Check "N ไฟล์/M cases" or "N ไฟล์ (M test cases...)"
    for m in re.finditer(r"(\d+)\s*ไฟล์\s*(?:/|\()\s*`?(\d+)`?\s*(?:test\s+)?cases", text):
        f_val, c_val = int(m.group(1)), int(m.group(2))
        if f_val != n_files or c_val != n_tests:
            errors.append(f"{doc_name}: stale '{m.group(0)}' (real: {n_files} ไฟล์ / {n_tests} test cases)")

    return errors


def check_docs(n_files: int, n_tests: int) -> list[str]:
    errors: list[str] = []
    docs = [ROOT / "PROJECT_MASTER_GUIDE.md", ROOT / "AGENTS.md"]

    for doc in docs:
        if not doc.exists():
            errors.append(f"Missing doc: {doc.name}")
            continue
        text = doc.read_text(encoding="utf-8")
        errors.extend(check_text(doc.name, text, n_files, n_tests))

    # Check key model files exist on disk (warn-only on fresh clone without gitignored model binaries)
    key_models = [
        "zone_ts_nn_csv_m5.pt",
        "zone_ts_nn_csv_m15.pt",
        "zone_ts_nn_csv_m30.pt",
        "hgb_bounce_2atr_m5.joblib",
        "hgb_bounce_2atr_m15.joblib",
        "adaptive_zone_weights.json",
    ]
    model_dirs = [APP_DIR / "models", APP_DIR / "data", APP_DIR, ROOT]
    has_any_model_dir = any((d.exists() and any(d.glob("*.pt"))) for d in model_dirs)
    for mf in key_models:
        if not any((d / mf).exists() for d in model_dirs):
            if has_any_model_dir:
                errors.append(f"Missing key model file: {mf}")
            else:
                print(f"WARN: fresh clone without model binaries — skipping check for {mf}")

    # Check UI mockup files mentioned in PROJECT_STATUS.md
    status_doc = ROOT / "PROJECT_STATUS.md"
    if status_doc.exists():
        mock_dir = ROOT / "docs" / "ui_mockups"
        pngs = list(mock_dir.glob("ui_mockup_*.png")) if mock_dir.exists() else []
        if len(pngs) < 3:
            errors.append(f"docs/ui_mockups: expected 3 UI mockup PNGs, found {len(pngs)}")

    return errors


def main() -> int:
    n_files, n_tests = get_real_test_stats()
    errors = check_docs(n_files, n_tests)
    print(f"Real stats: {n_files} test files, {n_tests}/{n_tests} tests OK")
    if errors:
        print("DOC DRIFT DETECTED:")
        for e in errors:
            print("  -", e)
        return 1
    print("OK: All checked docs are in sync with real codebase.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
