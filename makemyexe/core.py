"""Build engine shared by the GUI and the CLI.

run_build() takes a BuildRequest and reports through an emit(kind, **data) callback:
    emit("stage", n=1..5, state="running"|"done"|"failed"|"skipped")
    emit("line", text=...)            one output line of a running tool
    emit("result", ok=bool, exe=path|None, scan="clean"|"threat"|"error"|"skipped", detail=str)
Stages: 1 Python env, 2 bootloader build (only when missing), 3 install bootloader, 4 PyInstaller,
5 Setup installer (optional), 6 Defender scan of the exe and the installer.
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from . import installer
from .support import APP, data_dir, scripts_dir, t

log = logging.getLogger(APP)
Emit = Callable[..., None]

STAGES = ("stage.python", "stage.bootloader", "stage.install", "stage.pyinstaller", "stage.setup", "stage.scan")
NO_WINDOW = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW: no console flashes from the GUI


class BuildError(Exception):
    """A step failed; the message is shown to the user."""


class Stopped(Exception):
    """The user pressed Stop."""


@dataclass
class BuildRequest:
    """Everything one build needs. Empty fields are resolved automatically."""
    script: Path
    python: Optional[Path] = None
    name: str = ""
    icon: Optional[Path] = None
    output_dir: Optional[Path] = None
    pyinstaller_version: str = ""
    windowed: bool = True
    onefile: bool = True
    scan: bool = True
    extra_args: list = field(default_factory=list)
    base_python: str = ""
    default_version: str = "6.22.3"
    make_setup: bool = False
    app_version: str = "1.0.0"
    publisher: str = ""
    add_to_path: bool = False
    iscc: str = ""


class Runner:
    """Runs child processes, streams their output and can stop the running one (whole process tree)."""

    def __init__(self, emit: Emit):
        self.emit = emit
        self._proc: Optional[subprocess.Popen] = None
        self._stopped = threading.Event()

    def stop(self) -> None:
        self._stopped.set()
        p = self._proc
        if p and p.poll() is None:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=NO_WINDOW)

    def run(self, args: list, cwd: Optional[Path] = None, env: Optional[dict] = None) -> tuple[int, list]:
        """Runs args, emits each output line, returns (exit code, lines)."""
        if self._stopped.is_set():
            raise Stopped()
        log.info("RUN %s", subprocess.list2cmdline([str(a) for a in args]))
        e = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        e.pop("PYTHONHOME", None)
        e.pop("PYTHONPATH", None)
        e.pop("_MEIPASS2", None)
        e.pop("_PYI_APPLICATION_HOME_DIR", None)
        e.pop("_PYI_ARCHIVE_FILE", None)
        e.pop("_PYI_PARENT_PROCESS_LEVEL", None)
        if env:
            e.update(env)
        self._proc = subprocess.Popen(
            [str(a) for a in args], cwd=str(cwd) if cwd else None, env=e,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
        lines = []
        assert self._proc.stdout is not None
        for raw in self._proc.stdout:
            text = _decode(raw).rstrip("\r\n")
            lines.append(text)
            log.info("| %s", text)
            self.emit("line", text=text)
        code = self._proc.wait()
        self._proc = None
        if self._stopped.is_set():
            raise Stopped()
        return code, lines

    def powershell(self, script: str, *args) -> tuple[int, list]:
        return self.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(scripts_dir() / script), *args])


def _decode(raw: bytes) -> str:
    """Child output is UTF-8 (Python) or the OEM code page (PowerShell, MSVC)."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("oem" if os.name == "nt" else "latin-1", errors="replace")


# ---------------------------------------------------------------- resolving inputs
def find_project_python(script: Path) -> Optional[Path]:
    """Looks for .venv / venv / env next to the script and up to three parent folders."""
    folder = script.resolve().parent
    for _ in range(4):
        for name in (".venv", "venv", "env"):
            cand = folder / name / "Scripts" / "python.exe"
            if cand.is_file():
                return cand
        if folder.parent == folder:
            break
        folder = folder.parent
    return None


def find_base_python(setting: str) -> Optional[list]:
    """Command that runs a base Python for creating venvs: the setting, else the py launcher, else python on PATH."""
    if setting:
        return [setting] if Path(setting).is_file() else None
    if shutil.which("py"):
        return ["py", "-3"]
    exe = shutil.which("python")
    if exe and "WindowsApps" not in exe:  # the Store alias opens the Store instead of running Python
        return [exe]
    return None


def installed_pyinstaller(python: Path) -> str:
    """PyInstaller version installed in that environment, or ''."""
    r = subprocess.run(
        [str(python), "-I", "-c", "import importlib.metadata as m; print(m.version('pyinstaller'))"],
        capture_output=True, text=True, creationflags=NO_WINDOW,
    )
    out = r.stdout.strip()
    return out if r.returncode == 0 and re.fullmatch(r"\d+(\.\d+)*", out) else ""


def default_name(script: Path) -> str:
    return script.stem


def output_path(req: BuildRequest) -> Path:
    """Where the result lands: <output>\\<name>.exe (onefile) or <output>\\<name>\\ (onedir)."""
    out = req.output_dir or (req.script.resolve().parent / "dist")
    name = req.name or default_name(req.script)
    return out / f"{name}.exe" if req.onefile else out / name


def pyinstaller_args(req: BuildRequest, workpath: Path) -> list:
    """Command-line arguments for `python -m PyInstaller`."""
    out = req.output_dir or (req.script.resolve().parent / "dist")
    args = ["-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(out), "--workpath", str(workpath)]
    if req.script.suffix.lower() == ".spec":
        return args + list(req.extra_args) + [str(req.script)]
    args += ["--specpath", str(workpath), "--name", req.name or default_name(req.script)]
    if req.onefile:
        args.append("--onefile")
    if req.windowed:
        args.append("--windowed")
    if req.icon:
        args += ["--icon", str(req.icon)]
    return args + list(req.extra_args) + [str(req.script)]


# ---------------------------------------------------------------- the build
def run_build(req: BuildRequest, emit: Emit, runner: Optional[Runner] = None) -> dict:
    """Runs the six stages. Returns the result dict that is also emitted as 'result'."""
    runner = runner or Runner(emit)
    stage = 0
    result = {"ok": False, "exe": None, "setup": None, "scan": "skipped", "detail": ""}
    try:
        script = req.script.resolve()
        if not script.is_file():
            raise BuildError(t("err.script_missing", path=script))
        req.script = script

        # 1. Python environment
        stage = 1
        emit("stage", n=1, state="running")
        python = req.python or find_project_python(script)
        if python is None:
            python = _private_venv(req, runner)
        if not Path(python).is_file():
            raise BuildError(t("err.python_missing", path=python))
        version = req.pyinstaller_version or installed_pyinstaller(Path(python)) or req.default_version
        emit("line", text=f"Python: {python}")
        emit("line", text=f"PyInstaller: {version}")
        emit("stage", n=1, state="done")

        # 2. Bootloader (built once per PyInstaller version)
        stage = 2
        manifest = data_dir() / "dist" / version / "bootloader-hashes.json"
        if manifest.is_file():
            emit("line", text=f"Bootloader {version} already built: {manifest.parent}")
            emit("stage", n=2, state="skipped")
        else:
            emit("stage", n=2, state="running")
            code, _ = runner.powershell("build-bootloader.ps1", "-PyInstallerVersion", version,
                                        "-Python", str(python), "-OutRoot", str(data_dir()), "-NoWindow")
            if code != 0:
                raise BuildError(t("err.bootloader_failed"))
            emit("stage", n=2, state="done")

        # 3. Install it into the environment (verifies the installed hashes)
        stage = 3
        emit("stage", n=3, state="running")
        code, _ = runner.powershell("install-into.ps1", "-Python", str(python), "-PyInstallerVersion", version,
                                    "-OutRoot", str(data_dir()))
        if code != 0:
            raise BuildError(t("err.install_failed"))
        emit("stage", n=3, state="done")

        # 4. PyInstaller
        stage = 4
        emit("stage", n=4, state="running")
        workpath = data_dir() / "build" / (req.name or default_name(script))
        code, _ = runner.run([str(python), *pyinstaller_args(req, workpath)], cwd=script.parent)
        if code != 0:
            raise BuildError(t("err.pyinstaller_failed"))
        exe = output_path(req)
        if req.script.suffix.lower() == ".spec":
            exe = _newest_exe(req.output_dir or (script.parent / "dist")) or exe
        if not exe.exists():
            raise BuildError(t("err.no_output", path=exe))
        result["exe"] = str(exe)
        emit("stage", n=4, state="done")

        # 5. Setup installer
        stage = 5
        if req.make_setup:
            emit("stage", n=5, state="running")
            spec = installer.SetupSpec(
                source=exe, name=req.name or default_name(script), version=req.app_version,
                output_dir=exe.parent, publisher=req.publisher,
                icon=req.icon, add_to_path=req.add_to_path)
            result["setup"] = str(make_setup(spec, runner, req.iscc))
            emit("stage", n=5, state="done")
        else:
            emit("stage", n=5, state="skipped")

        # 6. Defender scan
        stage = 6
        if req.scan:
            emit("stage", n=6, state="running")
            targets = [exe] + ([Path(result["setup"])] if result["setup"] else [])
            result["scan"], result["detail"] = scan_paths(targets, runner)
            emit("stage", n=6, state="done" if result["scan"] == "clean" else "failed")
        else:
            emit("stage", n=6, state="skipped")
        result["ok"] = True
    except Stopped:
        if stage:
            emit("stage", n=stage, state="failed")
        result["detail"] = "stopped"
    except BuildError as e:
        if stage:
            emit("stage", n=stage, state="failed")
        result["detail"] = str(e)
        log.error("build failed: %s", e)
    emit("result", **result)
    log.info("RESULT %s", json.dumps(result, ensure_ascii=False))
    return result


def make_setup(spec: "installer.SetupSpec", runner: Runner, iscc_setting: str = "") -> Path:
    """Writes the .iss next to the build data and compiles it; returns the Setup exe path."""
    iscc = installer.find_iscc(iscc_setting)
    if not iscc:
        raise BuildError(t("err.no_iscc"))
    try:
        iss = installer.write_iss(spec, data_dir() / "setup" / spec.name.replace(" ", ""))
    except installer.SetupError as e:
        raise BuildError(t(f"err.setup_{e}")) from e
    code, _ = runner.run([str(iscc), "/Qp", str(iss)])
    out = installer.setup_path(spec)
    if code != 0 or not out.is_file():
        raise BuildError(t("err.setup_failed"))
    return out


def scan_paths(paths: list, runner: Runner) -> tuple[str, str]:
    """Scans each path with Defender. Returns (worst of clean/error/threat, threat details)."""
    worst, details = "clean", []
    rank = {"clean": 0, "error": 1, "threat": 2}
    for p in paths:
        code, lines = runner.powershell("defender-scan.ps1", "-Path", str(p))
        status = {0: "clean", 2: "threat"}.get(code, "error")
        last = next((x for x in reversed(lines) if x.startswith("DEFENDER:")), "")
        if "::" in last:
            details.append(f"{Path(p).name}: {last.split('::', 1)[1].strip()}")
        if rank[status] > rank[worst]:
            worst = status
    return worst, "; ".join(details)


def run_setup_only(spec: "installer.SetupSpec", emit: Emit, scan: bool = True, iscc_setting: str = "",
                   runner: Optional[Runner] = None) -> dict:
    """Makes a Setup for an existing build (the CLI `setup` command and MakeMyExe's own release)."""
    runner = runner or Runner(emit)
    result = {"ok": False, "exe": str(spec.source), "setup": None, "scan": "skipped", "detail": ""}
    try:
        emit("stage", n=5, state="running")
        result["setup"] = str(make_setup(spec, runner, iscc_setting))
        emit("stage", n=5, state="done")
        if scan:
            emit("stage", n=6, state="running")
            result["scan"], result["detail"] = scan_paths([Path(result["setup"])], runner)
            emit("stage", n=6, state="done" if result["scan"] == "clean" else "failed")
        result["ok"] = True
    except (BuildError, Stopped) as e:
        result["detail"] = str(e) or "stopped"
    emit("result", **result)
    return result


def _private_venv(req: BuildRequest, runner: Runner) -> Path:
    """No project venv: a private one under %LOCALAPPDATA%\\MakeMyExe\\venvs, with requirements.txt if present."""
    base = find_base_python(req.base_python)
    if not base:
        raise BuildError(t("err.no_base_python"))
    key = hashlib.sha1(str(req.script.parent).lower().encode()).hexdigest()[:8]
    venv = data_dir() / "venvs" / f"{req.script.parent.name}-{key}"
    py = venv / "Scripts" / "python.exe"
    if not py.is_file():
        code, _ = runner.run([*base, "-m", "venv", str(venv)])
        if code != 0:
            raise BuildError(t("err.venv_failed"))
    reqs = req.script.parent / "requirements.txt"
    if reqs.is_file():
        code, _ = runner.run([str(py), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(reqs)])
        if code != 0:
            raise BuildError(t("err.requirements_failed"))
    return py


def _newest_exe(folder: Path) -> Optional[Path]:
    exes = sorted(folder.rglob("*.exe"), key=lambda p: p.stat().st_mtime, reverse=True) if folder.is_dir() else []
    return exes[0] if exes else None
