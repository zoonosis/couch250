"""Kyty cheat files: download, convert and per-cheat switches.

The cheat JSON is kept where kytyps5-run looks for a title's patch file
($XDG_CONFIG_HOME/KytyPS5-Native/patches/<title id>.json), so the session
launcher attaches it as --game-patch with no launch change.

The KytyPS5 catalogs list cheat files as JSON, SHN (Trainer XML) or MC4
(base64 over AES-256-CBC of the same XML); every format is saved as JSON.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import tempfile
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Dict, List, Optional

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .kyty_games import kyty_config_dir

CATALOG_URL = "https://kytyps5.github.io/KytyPS5-Modules/"
HEN_BASE = (
    "https://raw.githubusercontent.com/TeeKay87/HEN-Cheats-Collection"
    "/master/cheats/"
)
HEN_SOURCES = (
    ("json", HEN_BASE + "json.txt", HEN_BASE + "json/"),
    ("shn", HEN_BASE + "shn.txt", HEN_BASE + "shn/"),
    ("mc4", HEN_BASE + "mc4.txt", HEN_BASE + "mc4/"),
)
# MC4 is base64 of AES-256-CBC; the key and IV are the format's fixed constants.
MC4_KEY = b"304c6528f659c766110239a51cl5dd9c"
MC4_IV = b"u@}kzW2u[u(8DWar"
TIMEOUT = 15


class CheatError(Exception):
    """A cheat file could not be fetched, read or written."""


def patches_dir() -> str:
    return os.path.join(kyty_config_dir(), "patches")


def cheat_path(title_id: str) -> str:
    return os.path.join(patches_dir(), title_id + ".json")


def local_cheats_dir() -> str:
    """Where the Kyty app keeps the cheat files it has opened."""

    data_home = os.environ.get("XDG_DATA_HOME") or os.path.join(
        os.path.expanduser("~"), ".local", "share"
    )
    return os.path.join(data_home, "KytyPS5-Native", "package", "_Patches")


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "couch250"})
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        return response.read()


# ----------------------------------------------------------------------
# Cheat sources
# ----------------------------------------------------------------------


def _modules_entries(title_id: str) -> List[dict]:
    try:
        data = json.loads(_fetch(CATALOG_URL))
    except (OSError, ValueError) as exc:
        raise CheatError("could not load the cheat catalog: %s" % exc) from exc
    if not isinstance(data, dict):
        raise CheatError("invalid cheat catalog")
    cheats = data.get("cheats", {})
    if not isinstance(cheats, dict):
        return []
    entries = cheats.get(title_id, [])
    if not isinstance(entries, list):
        return []
    return [
        entry for entry in entries if isinstance(entry, dict) and entry.get("path")
    ]


def _hen_entries(title_id: str) -> List[dict]:
    """The HEN-Cheats-Collection's JSON, SHN and MC4 files for a title."""

    entries: List[dict] = []
    errors: List[str] = []
    for fmt, index_url, base in HEN_SOURCES:
        try:
            text = _fetch(index_url).decode("utf-8", "replace")
        except OSError as exc:
            errors.append(str(exc))
            continue
        for line in text.splitlines():
            name, _, game = line.partition("=")
            name = name.strip()
            if name[:9] != title_id or name[9:10] != "_":
                continue
            stem, _, extension = name.rpartition(".")
            if extension != fmt:
                continue
            entries.append(
                {
                    "id": title_id,
                    "version": stem[10:].split("_", 1)[0],
                    "format": fmt,
                    "title": "%s [%s %s]"
                    % (
                        game.strip() or title_id,
                        fmt,
                        stem.rsplit("_", 1)[-1][:8],
                    ),
                    "path": base + name,
                }
            )
    if not entries and len(errors) == len(HEN_SOURCES):
        raise CheatError("could not load the cheat list: %s" % errors[0])
    return entries


def available(title_id: str) -> List[dict]:
    """The cheat files the KytyPS5 cheat catalogs list for a title."""

    entries: List[dict] = []
    errors: List[str] = []
    answered = 0
    for source in (_modules_entries, _hen_entries):
        try:
            entries.extend(source(title_id))
            answered += 1
        except CheatError as exc:
            errors.append(str(exc))
    if not answered:
        raise CheatError(errors[0] if errors else "could not load the cheat list")
    seen = set()
    unique: List[dict] = []
    for entry in entries:
        path = entry.get("path")
        if path in seen:
            continue
        seen.add(path)
        unique.append(entry)
    return unique


def pick(entries: List[dict], version: str) -> int:
    """The index of the entry for a game version, else the first."""

    if version:
        for index, entry in enumerate(entries):
            if entry.get("version") == version:
                return index
    return 0


# ----------------------------------------------------------------------
# Formats
# ----------------------------------------------------------------------


def _parse_json(raw: bytes) -> dict:
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise CheatError("invalid cheat file") from exc
    if not isinstance(data, dict):
        raise CheatError("invalid cheat file")
    return data


def _mc4_xml(raw: bytes) -> bytes:
    try:
        blob = base64.b64decode(raw, validate=False)
    except ValueError as exc:
        raise CheatError("invalid mc4 file") from exc
    if not blob or len(blob) % 16:
        raise CheatError("invalid mc4 file")
    decryptor = Cipher(algorithms.AES(MC4_KEY), modes.CBC(MC4_IV)).decryptor()
    data = decryptor.update(blob) + decryptor.finalize()
    pad = data[-1] if data else 0
    if 1 <= pad <= 16 and data.endswith(bytes([pad]) * pad):
        data = data[:-pad]
    return data


def _trainer_root(raw: bytes) -> ET.Element:
    raw = raw.rstrip(b"\x00")
    try:
        return ET.fromstring(raw)
    except ET.ParseError:
        pass
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    text = _unescape_trainer(raw.decode(encoding, "replace").rstrip("\x00"))
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise CheatError("invalid cheat XML") from exc


def _unescape_trainer(text: str) -> str:
    """Trainer tools sometimes save the XML as an escaped string."""

    text = text.lstrip("\x00 \t\r\n")
    if not text.startswith("&lt;"):
        return text
    for old, new in (
        ("\\&quot;", '"'),
        ("&quot;", '"'),
        ("&apos;", "'"),
        ("&lt;", "<"),
        ("&gt;", ">"),
        ("&amp;", "&"),
    ):
        text = text.replace(old, new)
    return text


def _trainer_to_json(raw: bytes) -> dict:
    root = _trainer_root(raw)
    if root.tag != "Trainer":
        raise CheatError("invalid cheat XML")
    mods: List[dict] = []
    for cheat in root:
        if cheat.tag != "Cheat":
            continue
        mod: Dict[str, object] = {"name": cheat.get("Text", "")}
        memory: List[dict] = []
        for line in cheat:
            write: Dict[str, object] = {}
            for field in line:
                value = (field.text or "").strip()
                if field.tag == "Offset":
                    write["offset"] = value
                elif field.tag == "ValueOn":
                    write["on"] = value.replace("-", "")
                elif field.tag == "ValueOff":
                    write["off"] = value.replace("-", "")
                elif field.tag == "Section" and value != "0":
                    write["section"] = value
                elif field.tag == "Absolute":
                    write["absolute"] = True
            if write:
                memory.append(write)
        mod["memory"] = memory
        mods.append(mod)
    return {
        "name": root.get("Game", ""),
        "id": root.get("Cusa", ""),
        "version": root.get("Version", ""),
        "process": root.get("Process", ""),
        "credits": [root.get("Moder")] if root.get("Moder") else [],
        "mods": mods,
    }


def _check(data: object, title_id: str) -> dict:
    if not isinstance(data, dict):
        raise CheatError("invalid cheat file")
    if data.get("id") != title_id:
        raise CheatError(
            "the cheat file is for %s, not %s"
            % (data.get("id") or "another game", title_id)
        )
    mods = data.get("mods")
    if not isinstance(mods, list) or not mods:
        raise CheatError('the cheat file has no "mods" array')
    for mod in mods:
        if not isinstance(mod, dict) or not isinstance(mod.get("name"), str):
            raise CheatError("invalid cheat entry")
    return data


# ----------------------------------------------------------------------
# Saving and using a cheat file
# ----------------------------------------------------------------------


def download(title_id: str, entry: dict) -> dict:
    """Fetch one catalog entry, convert it and save it as the title's cheats."""

    path = str(entry.get("path", ""))
    if not path:
        raise CheatError("invalid catalog entry")
    url = path if "://" in path else urllib.parse.urljoin(CATALOG_URL, path)
    try:
        raw = _fetch(url)
    except OSError as exc:
        raise CheatError("could not download the cheat file: %s" % exc) from exc
    expected = entry.get("sha256")
    if isinstance(expected, str) and expected:
        if hashlib.sha256(raw).hexdigest() != expected:
            raise CheatError("the downloaded cheat file is corrupted (checksum)")
    fmt = str(entry.get("format") or "json")
    if fmt == "json":
        data = _parse_json(raw)
    elif fmt == "shn":
        data = _trainer_to_json(raw)
    elif fmt == "mc4":
        data = _trainer_to_json(_mc4_xml(raw))
    else:
        raise CheatError("unsupported cheat format %r" % fmt)
    if not data.get("id"):
        data["id"] = title_id
    mods = data.get("mods")
    if isinstance(mods, list):
        for mod in mods:
            if isinstance(mod, dict):
                mod.setdefault("enabled", False)
    _check(data, title_id)
    _write(cheat_path(title_id), data)
    return data


def import_file(title_id: str, path: str) -> dict:
    """Read a cheat JSON from disk and save it as the title's cheat file."""

    try:
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as exc:
        raise CheatError("could not read the cheat file: %s" % exc) from exc
    _check(data, title_id)
    _write(cheat_path(title_id), data)
    return data


def load(title_id: str) -> Optional[dict]:
    """The saved cheat file, or None when there is none or it is unreadable."""

    try:
        with open(cheat_path(title_id), encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    try:
        return _check(data, title_id)
    except CheatError:
        return None


def set_enabled(title_id: str, enabled: Dict[int, bool]) -> None:
    """Turn cheats on/off by their index in mods, keeping the rest as it is."""

    data = load(title_id)
    if data is None:
        raise CheatError("no cheat file for %s" % title_id)
    changed = False
    for index, mod in enumerate(data.get("mods", [])):
        if index in enabled and bool(mod.get("enabled")) != bool(enabled[index]):
            mod["enabled"] = bool(enabled[index])
            changed = True
    if changed:
        _write(cheat_path(title_id), data)


def _write(path: str, data: dict) -> None:
    directory = os.path.dirname(path)
    os.makedirs(directory, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=directory or ".", prefix=".cheats-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=4)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, path)
        temp = ""
    finally:
        if temp and os.path.exists(temp):
            os.unlink(temp)
