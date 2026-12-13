"""ZArchive game-info tests: one open yields param, eboot and cover."""

from app import zarfs


class FakeArchive:
    def __init__(self, files, opens):
        opens.append("open")
        self.files = dict(files)
        self.order = list(files)
        self.closed = False

    def paths(self):
        for path in self.order:
            yield path, True

    def lookup(self, path):
        key = path.strip("/").lower()
        for index, candidate in enumerate(self.order):
            if candidate.lower() == key:
                return index, True, candidate
        return None

    def read_node(self, index):
        return self.files[self.order[index]]

    def close(self):
        self.closed = True


class FakeModule:
    def __init__(self, files, opens):
        self.files = files
        self.opens = opens

    def Zar(self, path):
        return FakeArchive(self.files, self.opens)


ROOT = "game-root/"


def _install(monkeypatch, files):
    opens = []
    monkeypatch.setattr(zarfs, "gamefs", lambda: FakeModule(files, opens))
    return opens


def test_zar_game_info_opens_the_archive_once(monkeypatch):
    opens = _install(
        monkeypatch,
        {
            ROOT + "eboot.bin": b"x",
            ROOT + "sce_sys/param.json": b'{"titleId": "PPSA00000"}',
            ROOT + "sce_sys/icon0.png": b"icon-bytes",
        },
    )
    info = zarfs.zar_game_info("/games/PPSA00000.zar")
    assert len(opens) == 1
    assert info is not None
    assert info.param == {"titleId": "PPSA00000"}
    assert info.has_eboot is True
    assert info.cover == b"icon-bytes"


def test_zar_game_info_falls_through_broken_cover_candidates(monkeypatch):
    _install(
        monkeypatch,
        {
            ROOT + "eboot.bin": b"x",
            ROOT + "sce_sys/param.json": b"{}",
            ROOT + "sce_sys/pic2.png": b"pic2-bytes",
        },
    )
    info = zarfs.zar_game_info("/games/PPSA00000.zar")
    assert info is not None
    assert info.cover == b"pic2-bytes"


def test_zar_game_info_without_cover(monkeypatch):
    _install(monkeypatch, {"eboot.bin": b"x"})
    info = zarfs.zar_game_info("/games/PPSA00000.zar")
    assert info is not None
    assert info.cover is None
    assert info.param is None
    assert info.has_eboot is True


def test_zar_game_info_broken_archive_returns_none(monkeypatch):
    class Broken:
        def Zar(self, path):
            raise ValueError("bad archive")

    monkeypatch.setattr(zarfs, "gamefs", lambda: Broken())
    assert zarfs.zar_game_info("/games/broken.zar") is None


def test_zar_game_info_without_kyty_returns_none(monkeypatch):
    monkeypatch.setattr(zarfs, "gamefs", lambda: None)
    assert zarfs.zar_game_info("/games/PPSA00000.zar") is None


def test_zar_metadata_wrapper_keeps_the_old_tuple(monkeypatch):
    _install(monkeypatch, {ROOT + "eboot.bin": b"x", ROOT + "sce_sys/param.json": b"{}"})
    assert zarfs.zar_metadata("/games/PPSA00000.zar") == ({}, True)
