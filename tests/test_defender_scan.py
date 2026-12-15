"""Tests for scripts/defender-scan.ps1: exit codes and the final DEFENDER line."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "defender-scan.ps1"
# CI runners: Defender scans there are not representative and may be unavailable.
HAS_DEFENDER = not os.environ.get("CI") and (Path(r"C:\ProgramData\Microsoft\Windows Defender\Platform").is_dir() or Path(
    r"C:\Program Files\Windows Defender\MpCmdRun.exe"
).is_file())


def run_scan(path: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(SCRIPT), "-Path", path],
        capture_output=True, text=True, timeout=600,
    )


def test_missing_path_is_an_error():
    r = run_scan(r"C:\definitely\not\here\x.exe")
    assert r.returncode == 1
    assert "DEFENDER: ERROR" in r.stdout


@pytest.mark.skipif(not HAS_DEFENDER, reason="Microsoft Defender is not installed")
def test_clean_text_file_is_clean(tmp_path):
    f = tmp_path / "clean.txt"
    f.write_text("hello", encoding="utf-8")
    r = run_scan(str(f))
    assert r.returncode == 0, r.stdout + r.stderr
    assert "DEFENDER: CLEAN" in r.stdout
    assert "-DisableRemediation" in r.stdout  # report-only by default: nothing is quarantined
