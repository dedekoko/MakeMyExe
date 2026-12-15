"""Compute and compare SHA-256 hashes of the Windows bootloaders of PyInstaller.

Usage:
    bootloader_hashes.py compare <built.whl> <official.whl> <out.json>
        Hashes every bootloader in both wheels, writes a manifest, and exits 1 if any built
        bootloader is missing or identical to the official one (proof it was not built here).
    bootloader_hashes.py installed <bootloader-dir> <manifest.json>
        Hashes the bootloaders of an installed PyInstaller and exits 1 unless they match the
        built hashes in the manifest (proof the built wheel is the one installed).

Run with `python -I` so nothing from the current directory is imported.
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path

BOOT_DIR = "PyInstaller/bootloader/Windows-64bit-intel/"
NAMES = ("run.exe", "run_d.exe", "runw.exe", "runw_d.exe")


def wheel_hashes(whl: Path) -> dict:
    """Return {name: sha256} for the bootloaders inside a wheel."""
    out = {}
    with zipfile.ZipFile(whl) as z:
        for name in NAMES:
            try:
                out[name] = hashlib.sha256(z.read(BOOT_DIR + name)).hexdigest()
            except KeyError:
                out[name] = None
    return out


def dir_hashes(folder: Path) -> dict:
    """Return {name: sha256} for the bootloaders in an installed PyInstaller folder."""
    out = {}
    for name in NAMES:
        p = folder / name
        out[name] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None
    return out


def compare(built: Path, official: Path, out_json: Path) -> int:
    b, o = wheel_hashes(built), wheel_hashes(official)
    ok = True
    rows = {}
    for name in NAMES:
        differs = b[name] is not None and b[name] != o[name]
        ok &= differs
        rows[name] = {"built": b[name], "official": o[name], "differs": differs}
        print(f"{name:12} built={str(b[name])[:16]}  official={str(o[name])[:16]}  {'DIFFERENT' if differs else 'SAME/MISSING'}")
    out_json.write_text(json.dumps({"wheel": built.name, "bootloaders": rows, "all_differ": ok}, indent=2), encoding="utf-8")
    return 0 if ok else 1


def installed(folder: Path, manifest: Path) -> int:
    rows = json.loads(manifest.read_text(encoding="utf-8"))["bootloaders"]
    have = dir_hashes(folder)
    ok = True
    for name in NAMES:
        match = have[name] is not None and have[name] == rows[name]["built"]
        ok &= match
        print(f"{name:12} installed={str(have[name])[:16]}  {'BUILT-HERE' if match else 'NOT THE BUILT ONE'}")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "compare":
        sys.exit(compare(Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])))
    if len(sys.argv) == 4 and sys.argv[1] == "installed":
        sys.exit(installed(Path(sys.argv[2]), Path(sys.argv[3])))
    print(__doc__)
    sys.exit(2)
