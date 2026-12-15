"""Cheat file download, conversion and per-cheat switch tests."""

import base64
import hashlib
import json
import os

import pytest
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from app import cheats

TITLE = "PPSA00000"
PATH = "cheats/json/PPSA00000_01_000_000_Sample_1.json"
HEN = {fmt: (index, base) for fmt, index, base in cheats.HEN_SOURCES}

SAMPLE = {
    "id": TITLE,
    "version": "01.000.000",
    "name": "Sample",
    "credits": ["Someone"],
    "mods": [
        {
            "name": "God Mode",
            "enabled": False,
            "memory": [{"offset": "6F8A100", "on": "90", "off": "00"}],
        },
        {"name": "Infinite Ammo", "enabled": True, "memory": []},
    ],
}

TRAINER = """<?xml version="1.0" encoding="utf-8"?>
<Trainer Game="Sample" Moder="Someone" Cusa="%s" Version="01.000.000" Process="eboot.bin">
  <Cheat Text="God Mode">
    <Cheatline>
      <Section>0</Section>
      <Offset>6F8A100</Offset>
      <ValueOn>41-81-79</ValueOn>
      <ValueOff>00-00-00</ValueOff>
    </Cheatline>
    <Cheatline>
      <Section>1</Section>
      <Offset>E483F6</Offset>
      <ValueOn>E9-05</ValueOn>
      <Absolute></Absolute>
    </Cheatline>
  </Cheat>
</Trainer>
""" % TITLE

TRAINER_JSON = {
    "name": "Sample",
    "id": TITLE,
    "version": "01.000.000",
    "process": "eboot.bin",
    "credits": ["Someone"],
    "mods": [
        {
            "name": "God Mode",
            "memory": [
                {"offset": "6F8A100", "on": "418179", "off": "000000"},
                {"offset": "E483F6", "on": "E905", "section": "1", "absolute": True},
            ],
            "enabled": False,
        }
    ],
}


def configure(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    return tmp_path


def sample_bytes():
    return json.dumps(SAMPLE).encode("utf-8")


def catalog_entry(**overrides):
    entry = {
        "id": TITLE,
        "version": "01.000.000",
        "title": "Sample cheats",
        "path": PATH,
        "sha256": hashlib.sha256(sample_bytes()).hexdigest(),
    }
    entry.update(overrides)
    return entry


def encrypt_mc4(text):
    raw = text.encode("utf-8")
    pad = 16 - len(raw) % 16
    raw += bytes([pad]) * pad
    encryptor = Cipher(
        algorithms.AES(cheats.MC4_KEY), modes.CBC(cheats.MC4_IV)
    ).encryptor()
    return base64.b64encode(encryptor.update(raw) + encryptor.finalize())


def fake_fetch(catalog, files):
    mapping = {cheats.CATALOG_URL: json.dumps(catalog).encode("utf-8")}
    for fmt, (index, _base) in HEN.items():
        mapping.setdefault(index, b"")
    mapping.update(files)

    def fetch(url):
        if url in mapping:
            return mapping[url]
        raise OSError("unexpected URL %s" % url)

    return fetch


def install(tmp_path, monkeypatch, entry=None, payload=None):
    entry = entry if entry is not None else catalog_entry()
    payload = payload if payload is not None else sample_bytes()
    catalog = {"version": 1, "cheats": {TITLE: [entry], "PPSA11111": []}}
    url = cheats.CATALOG_URL + PATH
    monkeypatch.setattr(cheats, "_fetch", fake_fetch(catalog, {url: payload}))
    return entry


def test_paths_follow_xdg_config_home(tmp_path, monkeypatch):
    config = configure(tmp_path, monkeypatch)
    assert cheats.cheat_path(TITLE) == str(
        config / "KytyPS5-Native" / "patches" / (TITLE + ".json")
    )


def test_available_lists_only_the_title(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    install(tmp_path, monkeypatch)
    entries = cheats.available(TITLE)
    assert [entry["path"] for entry in entries] == [PATH]
    assert cheats.available("PPSA11111") == []


def test_download_saves_the_cheat_file(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    entry = install(tmp_path, monkeypatch)
    data = cheats.download(TITLE, entry)
    assert data["mods"][1]["name"] == "Infinite Ammo"
    with open(cheats.cheat_path(TITLE), encoding="utf-8") as handle:
        assert json.load(handle) == SAMPLE
    assert cheats.load(TITLE) == SAMPLE


def test_download_rejects_a_checksum_mismatch(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    entry = install(tmp_path, monkeypatch, catalog_entry(sha256="0" * 64))
    with pytest.raises(cheats.CheatError):
        cheats.download(TITLE, entry)
    assert not os.path.exists(cheats.cheat_path(TITLE))


def test_download_rejects_another_title(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    other = dict(SAMPLE, id="PPSA99999")
    payload = json.dumps(other).encode("utf-8")
    entry = catalog_entry(sha256=hashlib.sha256(payload).hexdigest())
    install(tmp_path, monkeypatch, entry, payload)
    with pytest.raises(cheats.CheatError):
        cheats.download(TITLE, entry)
    assert not os.path.exists(cheats.cheat_path(TITLE))


def test_download_rejects_a_file_without_mods(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    payload = json.dumps({"id": TITLE, "version": "01.000.000"}).encode("utf-8")
    entry = catalog_entry(sha256=hashlib.sha256(payload).hexdigest())
    install(tmp_path, monkeypatch, entry, payload)
    with pytest.raises(cheats.CheatError):
        cheats.download(TITLE, entry)


def test_set_enabled_keeps_everything_else(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    entry = install(tmp_path, monkeypatch)
    cheats.download(TITLE, entry)
    cheats.set_enabled(TITLE, {0: True, 1: False})
    with open(cheats.cheat_path(TITLE), encoding="utf-8") as handle:
        data = json.load(handle)
    assert data["mods"][0]["enabled"] is True
    assert data["mods"][1]["enabled"] is False
    assert data["mods"][0]["memory"] == SAMPLE["mods"][0]["memory"]
    assert data["credits"] == ["Someone"]
    assert data["version"] == "01.000.000"


def test_set_enabled_without_a_file_raises(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    with pytest.raises(cheats.CheatError):
        cheats.set_enabled(TITLE, {0: True})


def test_load_returns_none_for_a_broken_file(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    path = cheats.cheat_path(TITLE)
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("{not json")
    assert cheats.load(TITLE) is None


def test_no_temporary_files_are_left_behind(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    entry = install(tmp_path, monkeypatch)
    cheats.download(TITLE, entry)
    cheats.set_enabled(TITLE, {0: True})
    assert os.listdir(cheats.patches_dir()) == [TITLE + ".json"]


def test_pick_chooses_the_game_version():
    entries = [
        {"version": "01.000.000", "path": "a"},
        {"version": "01.005.002", "path": "b"},
    ]
    assert cheats.pick(entries, "01.005.002") == 1
    assert cheats.pick(entries, "02.000.000") == 0
    assert cheats.pick(entries, "") == 0
    assert cheats.pick([], "01.005.002") == 0


def test_available_merges_the_hen_collection(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    entry = catalog_entry()
    catalog = {"version": 1, "cheats": {TITLE: [entry]}}
    index, _base = HEN["json"]
    hen_index = "\n".join(
        [
            "%s_02.000.000_bbbbbbbb.json=Sample" % TITLE,
            "PPSA11111_01.00_cccccccc.json=Other game",
        ]
    )
    monkeypatch.setattr(
        cheats,
        "_fetch",
        fake_fetch(catalog, {index: hen_index.encode("utf-8")}),
    )
    entries = cheats.available(TITLE)
    assert [item["version"] for item in entries] == ["01.000.000", "02.000.000"]
    assert entries[1]["path"] == HEN["json"][1] + TITLE + "_02.000.000_bbbbbbbb.json"
    assert entries[1]["format"] == "json"


def test_available_survives_one_source_failing(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    install(tmp_path, monkeypatch)
    assert [entry["path"] for entry in cheats.available(TITLE)] == [PATH]


def test_available_raises_when_no_source_answers(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)

    def fetch(url):
        raise OSError("offline")

    monkeypatch.setattr(cheats, "_fetch", fetch)
    with pytest.raises(cheats.CheatError):
        cheats.available(TITLE)


def test_download_converts_an_shn_trainer(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    name = TITLE + "_01.000.000_abcd1234.shn"
    index, base = HEN["shn"]
    catalog = {"version": 1, "cheats": {}}
    monkeypatch.setattr(
        cheats,
        "_fetch",
        fake_fetch(
            catalog,
            {index: ("%s=Sample" % name).encode("utf-8"), base + name: TRAINER.encode("utf-8")},
        ),
    )
    entry = next(item for item in cheats.available(TITLE) if item["format"] == "shn")
    assert cheats.download(TITLE, entry) == TRAINER_JSON


def test_download_decrypts_an_mc4_file(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    name = TITLE + "_01.000.000_abcd1234.mc4"
    index, base = HEN["mc4"]
    catalog = {"version": 1, "cheats": {}}
    monkeypatch.setattr(
        cheats,
        "_fetch",
        fake_fetch(
            catalog,
            {
                index: ("%s=Sample" % name).encode("utf-8"),
                base + name: encrypt_mc4(TRAINER),
            },
        ),
    )
    entry = next(item for item in cheats.available(TITLE) if item["format"] == "mc4")
    assert cheats.download(TITLE, entry) == TRAINER_JSON
    assert cheats.load(TITLE) == TRAINER_JSON


def test_download_rejects_broken_mc4(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    name = TITLE + "_01.000.000_abcd1234.mc4"
    index, base = HEN["mc4"]
    catalog = {"version": 1, "cheats": {}}
    monkeypatch.setattr(
        cheats,
        "_fetch",
        fake_fetch(
            catalog,
            {
                index: ("%s=Sample" % name).encode("utf-8"),
                base + name: base64.b64encode(b"short"),
            },
        ),
    )
    entry = next(item for item in cheats.available(TITLE) if item["format"] == "mc4")
    with pytest.raises(cheats.CheatError):
        cheats.download(TITLE, entry)


def test_import_file_saves_a_cheat_json(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    source = tmp_path / "local.json"
    source.write_text(json.dumps(SAMPLE), encoding="utf-8")
    cheats.import_file(TITLE, str(source))
    assert cheats.load(TITLE) == SAMPLE


def test_import_file_rejects_another_title(tmp_path, monkeypatch):
    configure(tmp_path, monkeypatch)
    source = tmp_path / "local.json"
    source.write_text(json.dumps(dict(SAMPLE, id="PPSA99999")), encoding="utf-8")
    with pytest.raises(cheats.CheatError):
        cheats.import_file(TITLE, str(source))
    assert not os.path.exists(cheats.cheat_path(TITLE))


def test_local_cheats_dir_follows_xdg_data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    assert cheats.local_cheats_dir() == str(
        tmp_path / "share" / "KytyPS5-Native" / "package" / "_Patches"
    )
