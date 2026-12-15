"""Setup installer generation (Inno Setup script) and the setup stage wiring."""
import json
from pathlib import Path

import pytest

from makemyexe import cli, core, installer
from makemyexe.support import t


def _spec(tmp_path, **kw):
    exe = tmp_path / "app.exe"
    exe.write_bytes(b"MZ")
    base = dict(source=exe, name="My App", version="1.2.3", output_dir=tmp_path / "out")
    base.update(kw)
    return installer.SetupSpec(**base)


def test_iss_per_user_with_upgrade_id(tmp_path):
    s = installer.iss_text(_spec(tmp_path))
    assert "PrivilegesRequired=lowest" in s
    assert "AppVersion=1.2.3" in s and "VersionInfoVersion=1.2.3.0" in s
    assert "OutputBaseFilename=MyApp-Setup-1.2.3" in s
    assert f"AppId={{{{{installer.app_id('My App')}}}" in s
    assert 'Name: "arabic"' in s
    assert "[Registry]" not in s and "[Code]" not in s


def test_app_id_stable_per_name():
    assert installer.app_id("Tool") == installer.app_id("tool")
    assert installer.app_id("Tool") != installer.app_id("Other")


def test_add_to_path_adds_and_cleans_up(tmp_path):
    s = installer.iss_text(_spec(tmp_path, add_to_path=True))
    assert "ChangesEnvironment=yes" in s
    assert "NeedsAddPath" in s and "usPostUninstall" in s


def test_folder_source_recurses(tmp_path):
    d = tmp_path / "My App"
    d.mkdir()
    (d / "My App.exe").write_bytes(b"MZ")
    s = installer.iss_text(installer.SetupSpec(source=d, name="My App", version="1.0.0", output_dir=tmp_path))
    assert "recursesubdirs" in s


@pytest.mark.parametrize("field,value,code", [
    ("name", "تطبيق", "name"), ("name", 'a"b', "name"), ("version", "1.2", "version"),
    ("version", "1.2.3.4", "version"), ("publisher", 'x"y', "publisher"),
])
def test_validate_rejects(tmp_path, field, value, code):
    with pytest.raises(installer.SetupError) as e:
        installer.iss_text(_spec(tmp_path, **{field: value}))
    assert str(e.value) == code
    assert t(f"err.setup_{code}") != f"err.setup_{code}"  # every error has a string


def test_missing_source(tmp_path):
    spec = _spec(tmp_path)
    spec.source = tmp_path / "nope.exe"
    with pytest.raises(installer.SetupError):
        installer.validate(spec)


def test_write_iss_has_bom(tmp_path):
    p = installer.write_iss(_spec(tmp_path), tmp_path / "iss")
    assert p.read_bytes().startswith(b"\xef\xbb\xbf")  # Inno reads BOM files as Unicode


def test_stages_include_setup():
    assert core.STAGES.index("stage.setup") == 4 and len(core.STAGES) == 6
    for k in core.STAGES:
        assert t(k) != k


def test_cli_setup_parses():
    a = cli.parser().parse_args(["setup", "x.exe", "--app-version", "1.0.0", "--add-to-path"])
    assert a.cmd == "setup" and a.add_to_path is True and a.app_version == "1.0.0"
    b = cli.parser().parse_args(["build", "x.py", "--setup", "--app-version", "2.0.0"])
    assert b.setup is True


def test_iscc_is_machine_key_not_bundled():
    from makemyexe.support import MACHINE_KEYS
    assert "iscc_path" in MACHINE_KEYS
    d = json.loads((Path(__file__).parents[1] / "makemyexe" / "defaults.json").read_text(encoding="utf-8-sig"))
    assert {"make_setup", "add_to_path", "publisher", "iscc_path"} <= d.keys()
