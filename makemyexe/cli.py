"""Command line: `MakeMyExe.exe build|setup|bootloader|scan|info ...`. Exit codes: 0 ok, 2 Defender threat, 1 failure."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import core, installer
from .support import app_version, config_dir, data_dir, load_settings, setup_logging, t


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="MakeMyExe", description=t("cli.description"))
    p.add_argument("--version", action="version", version=f"MakeMyExe {app_version()}")
    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="build a .py or .spec into an exe with the source-built bootloader, then scan it; "
                                     "arguments after -- go to PyInstaller unchanged")
    b.add_argument("script", type=Path)
    b.add_argument("--python", type=Path, help="python.exe of the project environment (default: auto-detect .venv)")
    b.add_argument("--name", default="")
    b.add_argument("--icon", type=Path)
    b.add_argument("--out", type=Path, help="output folder (default: dist next to the script)")
    b.add_argument("--pyinstaller-version", default="")
    b.add_argument("--windowed", action=argparse.BooleanOptionalAction, default=None)
    b.add_argument("--onefile", action=argparse.BooleanOptionalAction, default=None)
    b.add_argument("--scan", action=argparse.BooleanOptionalAction, default=None)
    b.add_argument("--setup", action=argparse.BooleanOptionalAction, default=None, help="also make a Setup installer")
    b.add_argument("--app-version", default="1.0.0", help="program version X.Y.Z shown by the installer")
    b.add_argument("--publisher", default=None)
    b.add_argument("--add-to-path", action=argparse.BooleanOptionalAction, default=None,
                   help="the installer adds the program folder to the user's PATH")

    su = sub.add_parser("setup", help="make a Setup installer for an already built exe or program folder, then scan it")
    su.add_argument("source", type=Path)
    su.add_argument("--name", default="", help="default: the exe or folder name")
    su.add_argument("--app-version", required=True)
    su.add_argument("--publisher", default=None)
    su.add_argument("--icon", type=Path)
    su.add_argument("--out", type=Path, help="default: the folder of the source")
    su.add_argument("--add-to-path", action=argparse.BooleanOptionalAction, default=None)
    su.add_argument("--scan", action=argparse.BooleanOptionalAction, default=None)

    bl = sub.add_parser("bootloader", help="build the bootloader for a PyInstaller version")
    bl.add_argument("--pyinstaller-version", default="")
    bl.add_argument("--python", type=Path)

    s = sub.add_parser("scan", help="scan a file or folder with Microsoft Defender")
    s.add_argument("path", type=Path)

    sub.add_parser("info", help="print version, folders and the effective settings")
    return p


def _print(kind, **d):
    if kind == "line":
        print(d["text"], flush=True)
    elif kind == "stage":
        print(f"[{d['n']}/{len(core.STAGES)}] {core.STAGES[d['n'] - 1].split('.')[1]}: {d['state']}", flush=True)


def main(argv: list) -> int:
    setup_logging()
    # A pipe or an old console code page cannot hold Arabic help text: replace instead of crashing.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    # Everything after a bare "--" goes to PyInstaller unchanged (split here: argparse would mix it up).
    extra: list = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    args = parser().parse_args(argv)
    st = load_settings()
    runner = core.Runner(_print)

    if args.cmd == "info":
        import json
        print(json.dumps({"version": app_version(), "data_dir": str(data_dir()), "config_dir": str(config_dir()),
                          "settings": st}, indent=2, ensure_ascii=False))
        return 0

    if args.cmd == "scan":
        code, _ = runner.powershell("defender-scan.ps1", "-Path", str(args.path))
        return {0: 0, 2: 2}.get(code, 1)

    if args.cmd == "bootloader":
        version = args.pyinstaller_version or st["pyinstaller_version"]
        py = args.python or core.find_base_python(st["base_python"])
        if not py:
            print(t("err.no_python"), file=sys.stderr)
            return 1
        py_exe = py if isinstance(py, Path) else Path(_resolve(py))
        code, _ = runner.powershell("build-bootloader.ps1", "-PyInstallerVersion", version, "-Python", str(py_exe),
                                    "-OutRoot", str(data_dir()), "-NoWindow")
        return 0 if code == 0 else 1

    if args.cmd == "setup":
        src = args.source.resolve()
        spec = installer.SetupSpec(
            source=src, name=args.name or src.stem, version=args.app_version,
            output_dir=(args.out or src.parent).resolve(), icon=args.icon.resolve() if args.icon else None,
            publisher=st["publisher"] if args.publisher is None else args.publisher,
            add_to_path=st["add_to_path"] if args.add_to_path is None else args.add_to_path)
        res = core.run_setup_only(spec, _print, scan=st["scan_after_build"] if args.scan is None else args.scan,
                                  iscc_setting=st["iscc_path"], runner=runner)
        return _report(res)

    req = core.BuildRequest(
        script=args.script, python=args.python, name=args.name, icon=args.icon, output_dir=args.out,
        pyinstaller_version=args.pyinstaller_version,
        windowed=st["windowed"] if args.windowed is None else args.windowed,
        onefile=st["onefile"] if args.onefile is None else args.onefile,
        scan=st["scan_after_build"] if args.scan is None else args.scan,
        extra_args=extra, base_python=st["base_python"], default_version=st["pyinstaller_version"],
        make_setup=st["make_setup"] if args.setup is None else args.setup, app_version=args.app_version,
        publisher=st["publisher"] if args.publisher is None else args.publisher,
        add_to_path=st["add_to_path"] if args.add_to_path is None else args.add_to_path, iscc=st["iscc_path"],
    )
    if args.out is None and st["output_dir"]:
        req.output_dir = Path(st["output_dir"])
    return _report(core.run_build(req, _print, runner))


def _report(res: dict) -> int:
    """Prints the machine-readable result lines; returns the exit code."""
    if not res["ok"]:
        print(f"FAILED: {res['detail']}", file=sys.stderr)
        return 1
    print(f"EXE: {res['exe']}")
    if res.get("setup"):
        print(f"SETUP: {res['setup']}")
    print(f"SCAN: {res['scan']} {res['detail']}".rstrip())
    return 2 if res["scan"] == "threat" else 0


def _resolve(cmd: list) -> str:
    """Turns a launcher command (py -3) into the python.exe path it runs."""
    import subprocess
    r = subprocess.run([*cmd, "-c", "import sys; print(sys.executable)"], capture_output=True, text=True,
                       creationflags=core.NO_WINDOW)
    return r.stdout.strip()
