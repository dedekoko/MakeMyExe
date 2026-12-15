"""Tests for scripts/bootloader_hashes.py: the proof that a wheel's bootloaders were built here."""
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location(
    "bootloader_hashes", Path(__file__).resolve().parents[1] / "scripts" / "bootloader_hashes.py"
)
bh = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bh)


def make_wheel(path: Path, contents: dict) -> Path:
    """Create a fake wheel holding the given {bootloader-name: bytes}."""
    with zipfile.ZipFile(path, "w") as z:
        for name, data in contents.items():
            z.writestr(bh.BOOT_DIR + name, data)
    return path


def all_four(prefix: bytes) -> dict:
    return {n: prefix + n.encode() for n in bh.NAMES}


def test_compare_passes_when_every_bootloader_differs(tmp_path):
    built = make_wheel(tmp_path / "built.whl", all_four(b"built-"))
    official = make_wheel(tmp_path / "official.whl", all_four(b"official-"))
    out = tmp_path / "m.json"
    assert bh.compare(built, official, out) == 0
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data["all_differ"] is True
    assert all(r["differs"] for r in data["bootloaders"].values())


def test_compare_fails_when_one_bootloader_is_the_official_one(tmp_path):
    files = all_four(b"built-")
    files["runw.exe"] = b"official-runw.exe"
    built = make_wheel(tmp_path / "built.whl", files)
    official = make_wheel(tmp_path / "official.whl", all_four(b"official-"))
    assert bh.compare(built, official, tmp_path / "m.json") == 1


def test_compare_fails_when_a_bootloader_is_missing(tmp_path):
    files = all_four(b"built-")
    del files["run_d.exe"]
    built = make_wheel(tmp_path / "built.whl", files)
    official = make_wheel(tmp_path / "official.whl", all_four(b"official-"))
    assert bh.compare(built, official, tmp_path / "m.json") == 1


@pytest.mark.parametrize("tamper", [False, True])
def test_installed_matches_only_the_built_hashes(tmp_path, tamper):
    built = make_wheel(tmp_path / "built.whl", all_four(b"built-"))
    official = make_wheel(tmp_path / "official.whl", all_four(b"official-"))
    manifest = tmp_path / "m.json"
    bh.compare(built, official, manifest)
    boot = tmp_path / "boot"
    boot.mkdir()
    for name, data in all_four(b"built-").items():
        (boot / name).write_bytes(data)
    if tamper:
        (boot / "runw.exe").write_bytes(b"official-runw.exe")
    assert bh.installed(boot, manifest) == (1 if tamper else 0)
