"""Helper and CLI behaviour tests."""

import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
HELPER = os.path.join(REPO_ROOT, "couch250", "helper", "couch250-helper")
CTL = os.path.join(REPO_ROOT, "couch250", "cli", "couch250-ctl")


def run_helper(args, stdin=None):
    return subprocess.run(
        [sys.executable, HELPER] + args,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def run_ctl(args, stdin=None):
    return subprocess.run(
        [sys.executable, CTL] + args,
        input=stdin,
        capture_output=True,
        text=True,
        check=False,
    )


def test_helper_selftest_passes():
    result = run_helper(["selftest"])
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all checks passed" in result.stdout


def test_helper_status_json_is_valid():
    import json

    result = run_helper(["status", "--json"])
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert "checks" in payload
    assert "profile" in payload


def test_helper_list_profiles_json():
    import json

    result = run_helper(["list-profiles", "--json"])
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert isinstance(payload, list)


def test_helper_unknown_command_is_usage_error():
    result = run_helper(["bogus"])
    assert result.returncode == 2


def test_helper_privileged_commands_need_root():
    if os.geteuid() == 0:
        pytest.skip("running as root")
    result = run_helper(["apply", "gaming"])
    assert result.returncode == 1
    assert "root" in (result.stdout + result.stderr).lower()


def test_helper_session_start_needs_root():
    if os.geteuid() == 0:
        pytest.skip("running as root")
    result = run_helper(["session", "start", "PPSA26344", "/tmp"])
    assert result.returncode == 1
    assert "root" in (result.stdout + result.stderr).lower()


def test_cli_session_requires_arguments():
    assert run_ctl(["session"]).returncode == 2
    assert run_ctl(["session", "start", "PPSA26344"]).returncode == 2
    assert run_ctl(["session", "bogus"]).returncode == 2


def test_helper_install_profile_validates_stdin():
    if os.geteuid() == 0:
        pytest.skip("root would write to the real profile directory")
    result = run_helper(["install-profile"], stdin="not a profile")
    assert result.returncode == 1


def test_cli_without_arguments_is_usage_error():
    result = run_ctl([])
    assert result.returncode == 2
    assert "usage" in result.stderr.lower()


def test_cli_unknown_command_is_usage_error():
    result = run_ctl(["nonsense"])
    assert result.returncode == 2


def test_cli_rejects_unknown_flags():
    result = run_ctl(["status", "--bogus"])
    assert result.returncode == 2
    result = run_ctl(["apply", "gaming", "--bogus"])
    assert result.returncode == 2


def test_cli_apply_requires_profile_id():
    result = run_ctl(["apply"])
    assert result.returncode == 2


def test_cli_delete_profile_requires_exactly_one_id():
    result = run_ctl(["delete-profile"])
    assert result.returncode == 2
    result = run_ctl(["delete-profile", "a", "b"])
    assert result.returncode == 2


def test_cli_status_runs_the_helper():
    result = run_ctl(["status", "--json"])
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().startswith("{")


def load_helper_module():
    import importlib.util
    from importlib.machinery import SourceFileLoader

    loader = SourceFileLoader("couch250_helper", HELPER)
    spec = importlib.util.spec_from_loader("couch250_helper", loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_fstab_swap_block_is_added_idempotently_and_removed(tmp_path):
    from common import status as S

    helper = load_helper_module()
    fstab = tmp_path / "fstab"
    fstab.write_text("UUID=abc / btrfs defaults 0 0\n")
    paths = S.Paths(fstab=str(fstab))

    helper.update_fstab_swap(paths, True)
    first = fstab.read_text()
    assert helper.FSTAB_BEGIN in first
    assert helper.FSTAB_END in first
    assert "/swap/swapfile none swap defaults 0 0" in first
    assert S.fstab_swapfile_present(paths) is True

    helper.update_fstab_swap(paths, True)
    assert fstab.read_text() == first

    helper.update_fstab_swap(paths, False)
    second = fstab.read_text()
    assert helper.FSTAB_BEGIN not in second
    assert "/swap/swapfile" not in second
    assert "UUID=abc / btrfs defaults 0 0" in second
    assert S.fstab_swapfile_present(paths) is False


def test_fstab_swap_block_replaces_unmarked_entries(tmp_path):
    from common import status as S

    helper = load_helper_module()
    fstab = tmp_path / "fstab"
    fstab.write_text(
        "# keep me\n"
        "/swap/swapfile none swap defaults 0 0\n"
        "UUID=abc / btrfs defaults 0 0\n"
        "/swap/swapfile none swap defaults 0 0\n"
    )
    paths = S.Paths(fstab=str(fstab))

    helper.update_fstab_swap(paths, True)
    text = fstab.read_text()
    assert text.count("/swap/swapfile none swap") == 1
    assert text.count(helper.FSTAB_BEGIN) == 1
    assert "# keep me" in text
    assert "UUID=abc / btrfs defaults 0 0" in text


def test_command_session_start_writes_target_and_starts_unit(tmp_path, monkeypatch):
    import pwd

    helper = load_helper_module()
    game_dir = tmp_path / "PPSA26344-app0"
    game_dir.mkdir()
    (game_dir / "eboot.bin").write_bytes(b"x")
    target = tmp_path / "target"

    calls = []
    monkeypatch.setenv("PKEXEC_UID", str(os.getuid()))
    monkeypatch.setattr(helper, "KYTY_TARGET", str(target))
    monkeypatch.setattr(helper, "require_root", lambda: None)
    monkeypatch.setattr(
        helper,
        "run",
        lambda cmd, **kwargs: (
            calls.append(list(cmd)) or subprocess.CompletedProcess(cmd, 0, "", "")
        ),
    )

    assert helper.command_session(["start", "PPSA26344", str(game_dir)]) == 0
    user = pwd.getpwuid(os.getuid()).pw_name
    assert calls == [
        ["/usr/bin/systemctl", "--no-block", "start", "kyty-game@%s.service" % user]
    ]
    assert target.read_text(encoding="utf-8") == "PPSA26344\n%s\n" % game_dir


def test_command_session_start_accepts_zar(tmp_path, monkeypatch):
    import pwd

    helper = load_helper_module()
    zar = tmp_path / "PPSA07631 SAROS (01.005.002).zar"
    zar.write_bytes(b"x")
    target = tmp_path / "target"

    calls = []
    monkeypatch.setenv("PKEXEC_UID", str(os.getuid()))
    monkeypatch.setattr(helper, "KYTY_TARGET", str(target))
    monkeypatch.setattr(helper, "require_root", lambda: None)
    monkeypatch.setattr(
        helper,
        "run",
        lambda cmd, **kwargs: (
            calls.append(list(cmd)) or subprocess.CompletedProcess(cmd, 0, "", "")
        ),
    )

    assert helper.command_session(["start", "PPSA07631", str(zar)]) == 0
    user = pwd.getpwuid(os.getuid()).pw_name
    assert calls == [
        ["/usr/bin/systemctl", "--no-block", "start", "kyty-game@%s.service" % user]
    ]
    assert target.read_text(encoding="utf-8") == "PPSA07631\n%s\n" % zar


def test_command_session_start_rejects_non_zar_file(tmp_path, monkeypatch):
    helper = load_helper_module()
    bogus = tmp_path / "game.txt"
    bogus.write_text("x", encoding="utf-8")
    monkeypatch.setenv("PKEXEC_UID", str(os.getuid()))
    monkeypatch.setattr(helper, "require_root", lambda: None)
    with pytest.raises(helper.HelperError):
        helper.command_session(["start", "PPSA07631", str(bogus)])


def test_command_session_status_does_not_need_root(monkeypatch):
    import pwd

    helper = load_helper_module()
    monkeypatch.delenv("PKEXEC_UID", raising=False)
    monkeypatch.delenv("SUDO_UID", raising=False)
    monkeypatch.setattr(
        helper, "require_root", lambda: pytest.fail("require_root must not be called")
    )
    seen = []

    def fake_run(cmd, **kwargs):
        seen.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 3, "inactive\n", "")

    monkeypatch.setattr(helper, "run", fake_run)
    assert helper.command_session(["status"]) == 3
    user = pwd.getpwuid(os.getuid()).pw_name
    assert seen == [
        ["/usr/bin/systemctl", "is-active", "kyty-game@%s.service" % user]
    ]
