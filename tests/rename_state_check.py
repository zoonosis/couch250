#!/usr/bin/env python3
"""Rename state checks for the bc250-memory -> Couch 250 (couch250) migration.

This is the executable version of the rename test plan. It has two modes:

    python3 tests/rename_state_check.py baseline   # run BEFORE the rename
    python3 tests/rename_state_check.py verify     # run AFTER the rename

``baseline`` asserts that the old application is in the expected pre-rename
state and writes ``tests/rename_baseline.json``. ``verify`` re-checks every
recorded item after the package rename, install, migration and
``couch250-ctl apply ps5 --reapply`` and fails when a stale bc250-memory
identifier is left behind.

Test cases
----------
Baseline (B*), run before:
  B1  package bc250-memory is installed; its version is recorded
  B2  group bc250-memory exists; its member list is recorded
  B3  old binaries, lib/share trees and desktop/polkit/sysusers/tmpfiles files exist
  B4  runtime state exists: GRUB/sysctl/zram/udev drop-ins, state.json, fstab swap block
  B5  the active profile and the managed kernel parameter set are recorded
  B6  source tree occurrences of the old identifiers are counted
  B7  the snapshot is written to tests/rename_baseline.json

Verify (V*), run after:
  V1  couch250 is installed and bc250-memory is gone
  V2  every old package-owned path/file (incl. icons) is gone or re-owned
  V3  every new package-owned path exists; binaries are executable and the
      polkit/sysusers/tmpfiles contents reference couch250
  V4  group couch250 contains every baseline member; warns about re-login
      and the leftover old group
  V5  /var/lib/couch250/state.json exists, same profile, migrated backup dir,
      no old path strings; /var/lib/bc250-memory and /etc/bc250-memory are gone
  V6  old runtime drop-ins are gone; new ones exist with the same content
  V7  /etc/fstab has the couch250 swap markers and no bc250-memory markers
  V8  /proc/cmdline and /boot/grub/grub.cfg still have the same managed
      parameter values
  V9  no stale /run lock or fallback sysctl unit is left behind
  V10 the desktop entry says Couch 250, points at couch250, and the autostart
      entry and kyty unit use the couch250 paths
  V11 `couch250 --version` reports the new application name
  V12 the source tree has no stale identifiers (intentional migration code must
      carry the marker "rename-migration"), the renamed files/assets exist and
      the key code constants use the new names
  V13 ~/.config/bc250-memory was migrated to ~/.config/couch250 (warns if the
      app has not been started yet)
  V14 README is retitled but still describes the AMD BC-250 hardware
  V15 the external bc250memcfg tool is byte-identical and the old rollback
      package was kept

The script only reads the system. It never modifies packages, groups, drop-ins
or configuration; the only file it writes is tests/rename_baseline.json.
"""

from __future__ import annotations

import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
BASELINE_PATH = os.path.join(HERE, "rename_baseline.json")

OLD = "bc250-memory"
NEW = "couch250"
OLD_DISPLAY = "BC-250 Memory"
NEW_DISPLAY = "Couch 250"

OLD_PACKAGE_PATHS = [
    "/usr/bin/bc250-memory",
    "/usr/bin/bc250-memory-ctl",
    "/usr/lib/bc250-memory",
    "/usr/share/bc250-memory",
    "/usr/share/applications/bc250-memory.desktop",
    "/usr/share/polkit-1/rules.d/49-bc250-memory.rules",
    "/usr/lib/sysusers.d/bc250-memory.conf",
    "/usr/lib/tmpfiles.d/bc250-memory.conf",
]

NEW_PACKAGE_PATHS = [
    "/usr/bin/couch250",
    "/usr/bin/couch250-ctl",
    "/usr/lib/couch250",
    "/usr/lib/couch250/couch250-helper",
    "/usr/share/couch250",
    "/usr/share/applications/couch250.desktop",
    "/usr/share/polkit-1/rules.d/49-couch250.rules",
    "/usr/lib/sysusers.d/couch250.conf",
    "/usr/lib/tmpfiles.d/couch250.conf",
]

ICON_DIR = "/usr/share/icons/hicolor"

RUNTIME_GLOBS = [
    "/etc/default/grub.d/*bc250-memory*",
    "/etc/systemd/zram-generator.conf.d/*bc250-memory*",
    "/etc/sysctl.d/*bc250-memory*",
    "/etc/udev/rules.d/*bc250-memory*",
    "/etc/systemd/system/*bc250-memory*",
]
RUNTIME_DIRS = ["/var/lib/bc250-memory", "/etc/bc250-memory"]
RUNTIME_FILES = ["/run/bc250-memory.lock"]

STATE_FILE = "/var/lib/bc250-memory/state.json"
NEW_STATE_FILE = "/var/lib/couch250/state.json"
FSTAB = "/etc/fstab"
SWAPFILE = "/swap/swapfile"

# Source scan: identifiers that must disappear from the tree. The pattern does
# not match bc250memcfg (external tool), amdgpu.bc250_* kernel parameters or
# linux-cachyos-bc250, which all stay.
IDENT_RE = re.compile(r"bc250[-_]memory")
DISPLAY_RE = re.compile(r"BC-250 Memory")
SOURCE_SKIP_DIRS = {"pkg", "backup", "__pycache__", ".git", ".pytest_cache"}
SOURCE_SKIP_SUFFIXES = (".zst",)
# Files that intentionally keep the old name (migration logic / the checks
# themselves). Migration code anywhere in the tree is allowed when it carries
# the marker string "rename-migration".
SOURCE_ALLOW = {"tests/rename_state_check.py", "tests/rename_baseline.json", "PKGBUILD"}
SOURCE_ALLOW_MARKER = "rename-migration"

TOKEN_RE = re.compile(r"[A-Za-z0-9_.\-]+=[^\s\"']*")


class Checker:
    def __init__(self) -> None:
        self.passed = 0
        self.failed = []
        self.warned = []

    def check(self, name: str, ok: bool, detail: str = "") -> None:
        suffix = " [%s]" % detail if detail else ""
        if ok:
            self.passed += 1
            print("PASS  %s%s" % (name, suffix))
        else:
            self.failed.append((name, detail))
            print("FAIL  %s%s" % (name, suffix))

    def warn(self, message: str) -> None:
        self.warned.append(message)
        print("WARN  %s" % message)

    def report(self) -> int:
        print("\n%d passed, %d failed, %d warnings"
              % (self.passed, len(self.failed), len(self.warned)))
        return 0 if not self.failed else 1


def run(cmd, timeout: int = 15):
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return proc.returncode, proc.stdout, proc.stderr
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, "", str(exc)


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def sha256(path):
    try:
        with open(path, "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()
    except OSError:
        return None


def package_version(name):
    rc, out, _ = run(["pacman", "-Q", name])
    if rc != 0 or not out.strip():
        return None
    return out.strip().split()[-1]


def package_files(name):
    rc, out, _ = run(["pacman", "-Ql", name])
    if rc != 0:
        return []
    files = []
    for line in out.splitlines():
        if " " in line:
            files.append(line.split(" ", 1)[1].strip())
    return files


def group_members(name):
    rc, out, _ = run(["getent", "group", name])
    if rc != 0 or not out.strip():
        return None
    parts = out.strip().split(":")
    member_text = parts[3] if len(parts) > 3 else ""
    return [member for member in member_text.split(",") if member]


def icon_paths(name):
    return sorted(glob.glob(os.path.join(ICON_DIR, "*", "apps", name + ".png")))


def file_snapshot(path):
    text = read_text(path)
    return {
        "kind": "file",
        "text": text,
        "size": os.path.getsize(path) if os.path.exists(path) else 0,
    }


def grub_params_from_text(text):
    tokens = set(TOKEN_RE.findall(text or ""))
    return sorted(token for token in tokens if token and not token.endswith("="))


def fstab_snapshot():
    text = read_text(FSTAB) or ""
    return {
        "old_markers": [line for line in text.splitlines() if OLD in line],
        "swap_lines": [line for line in text.splitlines() if line.strip().startswith(SWAPFILE)],
    }


def parse_desktop(path):
    text = read_text(path)
    if text is None:
        return None
    values = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values.setdefault(key.strip(), value.strip())
    return values


def scan_source():
    counts = {}
    for root, dirs, files in os.walk(REPO_ROOT):
        dirs[:] = [name for name in dirs if name not in SOURCE_SKIP_DIRS]
        for name in files:
            if name.endswith(SOURCE_SKIP_SUFFIXES):
                continue
            path = os.path.join(root, name)
            rel = os.path.relpath(path, REPO_ROOT)
            if rel in SOURCE_ALLOW:
                continue
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    text = handle.read()
            except (OSError, UnicodeDecodeError):
                continue
            if SOURCE_ALLOW_MARKER in text:
                continue
            hits = len(IDENT_RE.findall(text)) + len(DISPLAY_RE.findall(text))
            if hits:
                counts[rel] = hits
    return counts


def capture():
    snapshot = {"created": time.strftime("%Y-%m-%dT%H:%M:%S"), "old": OLD, "new": NEW}
    snapshot["package"] = {
        "name": OLD,
        "version": package_version(OLD),
        "files": package_files(OLD),
    }
    snapshot["group"] = {"name": OLD, "members": group_members(OLD)}
    snapshot["package_paths"] = {path: os.path.exists(path) for path in OLD_PACKAGE_PATHS}
    snapshot["icons"] = icon_paths(OLD)

    runtime = {}
    for pattern in RUNTIME_GLOBS:
        for path in sorted(glob.glob(pattern)):
            runtime[path] = file_snapshot(path)
    for path in RUNTIME_DIRS:
        if os.path.isdir(path):
            runtime[path] = {"kind": "dir"}
    for path in RUNTIME_FILES:
        if os.path.exists(path):
            runtime[path] = file_snapshot(path)
    snapshot["runtime"] = runtime

    snapshot["state_file"] = file_snapshot(STATE_FILE) if os.path.exists(STATE_FILE) else None
    snapshot["fstab"] = fstab_snapshot()
    snapshot["cmdline"] = read_text("/proc/cmdline") or ""

    grub_text = ""
    for path, entry in runtime.items():
        if path.endswith(".cfg") and entry.get("text"):
            grub_text = entry["text"]
    snapshot["grub_params"] = grub_params_from_text(grub_text)

    snapshot["desktop_entry"] = parse_desktop(
        "/usr/share/applications/bc250-memory.desktop"
    )
    autostart_path = "/etc/xdg/autostart/kyty-return.desktop"
    snapshot["autostart"] = (
        file_snapshot(autostart_path) if os.path.exists(autostart_path) else None
    )
    archives = sorted(glob.glob(os.path.join(REPO_ROOT, "bc250-memory-*.pkg.tar.zst")))
    snapshot["rollback_package"] = archives[-1] if archives else None
    snapshot["bc250memcfg"] = {
        path: sha256(path)
        for path in ("/usr/bin/bc250memcfg", "/usr/local/bin/bc250memcfg")
        if os.path.exists(path)
    }
    snapshot["source"] = scan_source()
    snapshot["user_config"] = os.path.isdir(
        os.path.join(os.path.expanduser("~"), ".config", OLD)
    )
    return snapshot


def cmd_baseline(force: bool) -> int:
    if os.path.exists(BASELINE_PATH) and not force:
        print("baseline already exists: %s (use --force to overwrite)" % BASELINE_PATH)
        return 2

    checker = Checker()
    snapshot = capture()

    package = snapshot["package"]
    checker.check("B1 bc250-memory package installed",
                  package["version"] is not None, package["version"] or "not installed")
    checker.check("B2 group bc250-memory exists",
                  snapshot["group"]["members"] is not None,
                  ",".join(snapshot["group"]["members"] or []))

    missing = [path for path, present in snapshot["package_paths"].items() if not present]
    checker.check("B3 old package paths exist", not missing, ", ".join(missing))
    checker.check("B3 old hicolor icons exist", bool(snapshot["icons"]),
                  "%d icons" % len(snapshot["icons"]))

    grub_files = [path for path in snapshot["runtime"] if path.endswith(".cfg")]
    checker.check("B4 GRUB drop-in recorded", bool(grub_files), ", ".join(grub_files))
    checker.check("B4 state.json recorded", snapshot["state_file"] is not None, STATE_FILE)
    checker.check("B4 fstab swap markers recorded", bool(snapshot["fstab"]["old_markers"]),
                  " / ".join(snapshot["fstab"]["old_markers"]))
    checker.check("B4 autostart entry recorded", snapshot["autostart"] is not None,
                  "/etc/xdg/autostart/kyty-return.desktop")
    checker.check("B4 external bc250memcfg recorded", bool(snapshot["bc250memcfg"]),
                  ", ".join(snapshot["bc250memcfg"]))
    checker.check("B5 managed kernel params recorded", bool(snapshot["grub_params"]),
                  "%d params" % len(snapshot["grub_params"]))

    total = sum(snapshot["source"].values())
    checker.check("B6 source occurrences recorded", total > 0,
                  "%d occurrences in %d files" % (total, len(snapshot["source"])))

    with open(BASELINE_PATH, "w", encoding="utf-8") as handle:
        json.dump(snapshot, handle, indent=2, sort_keys=True)
        handle.write("\n")
    checker.check("B7 baseline written", os.path.isfile(BASELINE_PATH), BASELINE_PATH)
    return checker.report()


def normalized(text):
    return "\n".join(
        line.rstrip() for line in (text or "").strip().splitlines() if line.strip()
    )


def cmdline_params(text):
    params = {}
    for token in TOKEN_RE.findall(text or ""):
        key, _, value = token.partition("=")
        params[key] = value
    return params


def cmd_verify() -> int:
    if not os.path.isfile(BASELINE_PATH):
        print("no baseline found: %s" % BASELINE_PATH)
        print("run first: python3 tests/rename_state_check.py baseline")
        return 2
    with open(BASELINE_PATH, "r", encoding="utf-8") as handle:
        base = json.load(handle)

    checker = Checker()

    # V1 - package swap
    new_version = package_version(NEW)
    old_version = package_version(OLD)
    checker.check("V1 couch250 installed", new_version is not None, new_version or "not installed")
    checker.check("V1 bc250-memory removed", old_version is None, old_version or "gone")

    # V2/V3 - package-owned paths
    still_there = [p for p in OLD_PACKAGE_PATHS + base["icons"] if os.path.exists(p)]
    checker.check("V2 old package paths gone", not still_there, ", ".join(still_there))
    foreign = []
    for path in base["package"]["files"]:
        if os.path.isdir(path) or not os.path.exists(path):
            continue
        rc, out, _ = run(["pacman", "-Qo", path])
        if rc != 0 or NEW not in out:
            foreign.append("%s (%s)" % (path, out.strip() or "unowned"))
    checker.check("V2 old package files removed or now owned by couch250",
                  not foreign, "; ".join(foreign[:5]))
    missing = [p for p in NEW_PACKAGE_PATHS if not os.path.exists(p)]
    checker.check("V3 new package paths exist", not missing, ", ".join(missing))
    new_icons = icon_paths(NEW)
    checker.check("V3 new hicolor icons match baseline",
                  len(new_icons) == len(base["icons"]),
                  "%d/%d" % (len(new_icons), len(base["icons"])))
    for path in ("/usr/bin/couch250", "/usr/bin/couch250-ctl",
                 "/usr/lib/couch250/couch250-helper"):
        checker.check("V3 %s is executable" % path, os.access(path, os.X_OK))
    polkit = read_text("/usr/share/polkit-1/rules.d/49-couch250.rules") or ""
    checker.check("V3 polkit rule references couch250",
                  "/usr/lib/couch250/couch250-helper" in polkit
                  and 'isInGroup("couch250")' in polkit)
    sysusers = read_text("/usr/lib/sysusers.d/couch250.conf") or ""
    checker.check("V3 sysusers declares couch250", "couch250" in sysusers)
    tmpfiles = read_text("/usr/lib/tmpfiles.d/couch250.conf") or ""
    checker.check("V3 tmpfiles uses /var/lib/couch250", "/var/lib/couch250" in tmpfiles)

    # V4 - group
    members = group_members(NEW) or []
    base_members = base["group"]["members"] or []
    missing_members = [member for member in base_members if member not in members]
    checker.check("V4 couch250 group contains every baseline member",
                  not missing_members, ", ".join(missing_members) or "complete")
    user = os.environ.get("USER") or os.environ.get("LOGNAME") or ""
    if user:
        rc, out, _ = run(["id", "-nG", user])
        account_groups = out.split()
        if NEW not in account_groups:
            checker.warn("V4 account %s is not in group couch250 yet; log out and back in"
                         % user)
        else:
            rc, out, _ = run(["id", "-nG"])
            if NEW not in out.split():
                checker.warn("V4 account %s has group couch250, but this shell started "
                             "before the change; open a new terminal to use it" % user)
            else:
                checker.check("V4 current session is in group couch250", True)
    if group_members(OLD) is not None:
        checker.warn("V4 old group bc250-memory still exists; run groupdel after re-login")

    # V5 - runtime state
    state_text = read_text(NEW_STATE_FILE)
    checker.check("V5 couch250 state.json exists", state_text is not None, NEW_STATE_FILE)
    if state_text and base.get("state_file"):
        old_state = json.loads(base["state_file"]["text"])
        new_state = json.loads(state_text)
        checker.check("V5 active profile preserved",
                      old_state.get("profile") == new_state.get("profile"),
                      "%s -> %s" % (old_state.get("profile"), new_state.get("profile")))
        checker.check("V5 state.json has no old path strings", OLD not in state_text)
        backup_dir = new_state.get("backup_dir") or ""
        checker.check("V5 backup dir migrated",
                      backup_dir.startswith("/var/lib/couch250") and os.path.isdir(backup_dir),
                      backup_dir or "missing")
    checker.check("V5 old state dir gone", not os.path.exists("/var/lib/bc250-memory"))
    checker.check("V5 old etc dir gone", not os.path.exists("/etc/bc250-memory"))

    # V6 - runtime drop-ins
    for old_path, entry in sorted(base["runtime"].items()):
        new_path = old_path.replace(OLD, NEW)
        if entry.get("kind") == "dir":
            checker.check("V6 %s renamed" % old_path,
                          not os.path.exists(old_path) and os.path.isdir(new_path), new_path)
            continue
        if old_path.startswith("/run/"):
            if os.path.exists(old_path):
                checker.warn("V6 stale runtime file %s (remove once no app runs)" % old_path)
            continue
        new_text = read_text(new_path)
        checker.check("V6 %s -> %s" % (old_path, new_path),
                      not os.path.exists(old_path) and new_text is not None)
        if new_text is not None and entry.get("text"):
            if old_path.endswith(".cfg"):
                same = grub_params_from_text(entry["text"]) == grub_params_from_text(new_text)
            else:
                same = normalized(entry["text"]) == normalized(new_text)
            checker.check("V6 content preserved in %s" % new_path, same)

    # V7 - fstab
    fstab_text = read_text(FSTAB) or ""
    checker.check("V7 old fstab markers gone", OLD not in fstab_text)
    if base["fstab"]["old_markers"]:
        checker.check("V7 new fstab markers present",
                      "# BEGIN couch250 disk swap" in fstab_text
                      and "# END couch250 disk swap" in fstab_text)
    for line in base["fstab"]["swap_lines"]:
        checker.check("V7 swap entry preserved", line in fstab_text, line)

    # V8 - kernel cmdline values unchanged
    old_params = cmdline_params(base["cmdline"])
    new_params = cmdline_params(read_text("/proc/cmdline") or "")
    baseline_keys = {token.split("=", 1)[0] for token in base["grub_params"]}
    mismatched = [
        "%s=%s->%s" % (key, old_params.get(key), new_params.get(key))
        for key in sorted(baseline_keys)
        if key in old_params and old_params.get(key) != new_params.get(key)
    ]
    checker.check("V8 managed cmdline params unchanged", not mismatched, ", ".join(mismatched))
    grub_cfg = read_text("/boot/grub/grub.cfg")
    if grub_cfg is None:
        rc, out, _ = run(["sudo", "-n", "cat", "/boot/grub/grub.cfg"])
        grub_cfg = out if rc == 0 else None
    if grub_cfg is None:
        checker.warn("V8 cannot read /boot/grub/grub.cfg (root-only); "
                     "check manually: sudo grep -c amdgpu.bc250 /boot/grub/grub.cfg")
    else:
        missing_params = [token for token in base["grub_params"] if token not in grub_cfg]
        checker.check("V8 grub.cfg contains managed kernel params",
                      not missing_params, ", ".join(missing_params))
    grub_conflicts = []
    grub_default = read_text("/etc/default/grub") or ""
    for token in base["grub_params"]:
        key = token.split("=", 1)[0]
        if key in grub_default:
            grub_conflicts.append("/etc/default/grub:%s" % key)
    for path in glob.glob("/etc/default/grub.d/*.cfg"):
        if path == "/etc/default/grub.d/90-couch250.cfg":
            continue
        text = read_text(path) or ""
        for token in base["grub_params"]:
            key = token.split("=", 1)[0]
            if key in text:
                grub_conflicts.append("%s:%s" % (path, key))
    checker.check("V8 no managed params outside the couch250 GRUB drop-in",
                  not grub_conflicts, ", ".join(grub_conflicts))

    # V9 - leftovers
    if os.path.exists("/run/bc250-memory.lock"):
        checker.warn("V9 stale lock /run/bc250-memory.lock (remove once no app runs)")
    checker.check("V9 old sysctl fallback service gone",
                  not os.path.exists("/etc/systemd/system/bc250-memory-sysctl.service"))
    sysctl_conflicts = []
    for path in glob.glob("/etc/sysctl.d/*.conf") + ["/etc/sysctl.conf"]:
        if path == "/etc/sysctl.d/99-zz-couch250.conf":
            continue
        text = read_text(path) or ""
        for key in ("vm.swappiness", "vm.compaction_proactiveness",
                    "vm.watermark_scale_factor"):
            if key in text:
                sysctl_conflicts.append("%s:%s" % (path, key))
    checker.check("V9 no stray managed sysctl settings",
                  not sysctl_conflicts, ", ".join(sysctl_conflicts))

    # V10 - desktop entries
    entry = parse_desktop("/usr/share/applications/couch250.desktop")
    checker.check("V10 desktop Name", bool(entry) and entry.get("Name") == NEW_DISPLAY,
                  (entry or {}).get("Name", "missing"))
    checker.check("V10 desktop Exec", bool(entry) and entry.get("Exec") == NEW,
                  (entry or {}).get("Exec", "missing"))
    checker.check("V10 desktop Icon", bool(entry) and entry.get("Icon") == NEW,
                  (entry or {}).get("Icon", "missing"))
    autostart = read_text("/etc/xdg/autostart/kyty-return.desktop") or ""
    checker.check("V10 autostart entry renamed",
                  OLD not in autostart and OLD_DISPLAY not in autostart)
    checker.check("V10 autostart Exec uses couch250",
                  "/usr/lib/couch250/kyty-return-check.sh" in autostart)
    unit = read_text("/usr/lib/systemd/system/kyty-game@.service") or ""
    checker.check("V10 kyty unit uses couch250 paths",
                  "/usr/lib/couch250/kyty-couch.sh" in unit
                  and "/usr/lib/couch250/kyty-session-return.sh" in unit)

    # V11 - version banner
    rc, out, err = run(["/usr/bin/couch250", "--version"], timeout=30)
    checker.check("V11 couch250 --version",
                  rc == 0 and out.strip().startswith(NEW),
                  out.strip() or (err.strip()[:200] if err else "no output"))

    # V12 - source tree
    stale = scan_source()
    checker.check("V12 no stale source identifiers", not stale,
                  ", ".join("%s:%d" % item for item in sorted(stale.items())))
    checker.check("V12 couch250 source dir exists",
                  os.path.isdir(os.path.join(REPO_ROOT, NEW)))
    checker.check("V12 bc250-memory source dir gone",
                  not os.path.exists(os.path.join(REPO_ROOT, OLD)))
    pkgbuild = read_text(os.path.join(REPO_ROOT, "PKGBUILD")) or ""
    checker.check("V12 PKGBUILD pkgname", "pkgname=couch250" in pkgbuild)
    checker.check("V12 PKGBUILD replaces", "replaces=('bc250-memory')" in pkgbuild)
    checker.check("V12 PKGBUILD conflicts", "conflicts=('bc250-memory')" in pkgbuild)
    conftest = read_text(os.path.join(REPO_ROOT, "tests", "conftest.py")) or ""
    checker.check("V12 tests use the couch250 package root", NEW in conftest)
    expected_sources = [
        "bin/couch250",
        "cli/couch250-ctl",
        "helper/couch250-helper",
        "couch250.desktop",
        "polkit/49-couch250.rules",
        "sysusers/couch250.conf",
        "tmpfiles/couch250.conf",
    ]
    missing_sources = [
        rel for rel in expected_sources
        if not os.path.exists(os.path.join(REPO_ROOT, NEW, rel))
    ]
    checker.check("V12 renamed source files exist", not missing_sources,
                  ", ".join(missing_sources))
    checker.check("V12 install script renamed",
                  os.path.exists(os.path.join(REPO_ROOT, "couch250.install")))
    assets = glob.glob(os.path.join(REPO_ROOT, NEW, "assets", "couch250-*.png"))
    checker.check("V12 icon assets renamed", len(assets) == len(base["icons"]),
                  "%d/%d" % (len(assets), len(base["icons"])))
    constants = [
        ("app/main.py", 'setApplicationDisplayName("Couch 250")'),
        ("app/main.py", 'setApplicationName("couch250")'),
        ("app/ui/main_window.py", 'setWindowTitle("Couch 250")'),
        ("app/singleinstance.py", 'SOCKET_NAME = "couch250"'),
        ("common/status.py", "/var/lib/couch250"),
        ("common/status.py", "90-couch250.cfg"),
        ("helper/couch250-helper", "# BEGIN couch250 disk swap"),
    ]
    for rel, needle in constants:
        text = read_text(os.path.join(REPO_ROOT, NEW, rel)) or ""
        checker.check("V12 %s contains %r" % (rel, needle), needle in text)

    # V13 - per-user config migration
    home = os.path.expanduser("~")
    old_config = os.path.join(home, ".config", OLD)
    new_config = os.path.join(home, ".config", NEW)
    if not base.get("user_config"):
        checker.check("V13 no user config to migrate", True)
    elif os.path.isdir(new_config) and not os.path.isdir(old_config):
        checker.check("V13 user config migrated", True, new_config)
    elif os.path.isdir(old_config) and not os.path.isdir(new_config):
        checker.warn("V13 user config not migrated yet; start Couch 250 once")
    else:
        checker.warn("V13 unexpected user config state (old=%s new=%s)"
                     % (os.path.isdir(old_config), os.path.isdir(new_config)))

    # V14 - README
    readme = read_text(os.path.join(REPO_ROOT, "README.md")) or ""
    checker.check("V14 README title", readme.lstrip().startswith("# Couch 250"))
    checker.check("V14 README keeps the AMD BC-250 hardware reference", "AMD BC-250" in readme)

    # V15 - external tool and rollback package
    for path, digest in (base.get("bc250memcfg") or {}).items():
        checker.check("V15 external %s unchanged" % path, sha256(path) == digest)
    rollback = base.get("rollback_package")
    if rollback and not os.path.exists(rollback):
        checker.warn("V15 rollback package missing: %s" % rollback)
    else:
        checker.check("V15 rollback package kept", True, rollback or "none recorded")

    return checker.report()


def main(argv) -> int:
    force = "--force" in argv
    args = [arg for arg in argv if arg != "--force"]
    if len(args) != 1 or args[0] not in ("baseline", "verify"):
        print(__doc__)
        return 2
    if args[0] == "baseline":
        return cmd_baseline(force)
    return cmd_verify()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
