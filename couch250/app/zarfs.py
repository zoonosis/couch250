"""Read game metadata out of a Kyty ZArchive (.zar).

Kyty ships its own read-only ZArchive reader inside kytyps5-native; this
module loads that reader at runtime instead of duplicating the container
format. When kytyps5-native is not installed the archive is still listed from
its file name, only without the title inside it and the eboot.bin check.
"""

from __future__ import annotations

import importlib.machinery
import importlib.util
import json
import os
from dataclasses import dataclass
from typing import Dict, Optional, Tuple

GAMEFS_CANDIDATES = (
    "/usr/lib/kytyps5-native/tools/upscaler-scan/kyty_upscaler_scan/gamefs.py",
)

COVER_CANDIDATES = (
    "sce_sys/icon0.png",
    "sce_sys/pic2.png",
    "sce_sys/save_data.png",
)

_gamefs = None


@dataclass(frozen=True)
class ZarGameInfo:
    """Everything one open of a ZArchive yields about the game inside it."""

    param: Optional[Dict[str, object]]
    has_eboot: bool
    cover: Optional[bytes]


def is_zar(path: str) -> bool:
    """A ZArchive: a zstd .zar, or a KYL4 .lz4.zar (made by kyl4conv)."""
    return path.lower().endswith(".zar") and os.path.isfile(path)


def zar_stem(path: str) -> str:
    """The archive's name without .zar, or without .lz4.zar for a KYL4 archive."""
    name = os.path.basename(path)
    return name[:-8] if name.lower().endswith(".lz4.zar") else name[:-4]


def _gamefs_path() -> str:
    override = os.environ.get("KYTYPS5_GAMEFS")
    if override and os.path.isfile(override):
        return override
    for candidate in GAMEFS_CANDIDATES:
        if os.path.isfile(candidate):
            return candidate
    return ""


def gamefs():
    """Kyty's ZArchive reader module, or None when kytyps5-native is absent."""
    global _gamefs
    if _gamefs is None:
        path = _gamefs_path()
        if not path:
            return None
        loader = importlib.machinery.SourceFileLoader("kyty_gamefs", path)
        spec = importlib.util.spec_from_loader("kyty_gamefs", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
        _gamefs = module
    return _gamefs


def zar_game_info(zar: str) -> Optional[ZarGameInfo]:
    """Read the game root's param.json, eboot.bin presence and cover in one open.

    Returns None when the archive cannot be read (no kytyps5-native, or a
    broken archive). The game root is found the way Kyty finds it: the
    shallowest eboot.bin with sce_sys/param.json beside it.
    """
    module = gamefs()
    if module is None:
        return None
    try:
        archive = module.Zar(zar)
    except (OSError, ValueError):
        return None
    try:
        boots = []
        for path, is_file in archive.paths():
            if is_file and path.rsplit("/", 1)[-1].lower() == "eboot.bin":
                boots.append(path)
        boots.sort(key=lambda path: path.count("/"))
        prefix = ""
        for boot in boots:
            candidate = boot.rsplit("/", 1)[0] + "/" if "/" in boot else ""
            if archive.lookup(candidate + "sce_sys/param.json"):
                prefix = candidate
                break
        param = None
        node = archive.lookup(prefix + "sce_sys/param.json")
        if node is not None and node[1]:
            try:
                loaded = json.loads(archive.read_node(node[0]).decode("utf-8"))
            except (OSError, ValueError, UnicodeDecodeError):
                loaded = None
            if isinstance(loaded, dict):
                param = loaded
        cover = None
        for candidate in COVER_CANDIDATES:
            node = archive.lookup(prefix + candidate)
            if node is None or not node[1]:
                continue
            try:
                cover = archive.read_node(node[0])
            except (OSError, ValueError):
                cover = None
            if cover:
                break
        return ZarGameInfo(
            param,
            archive.lookup(prefix + "eboot.bin") is not None,
            cover,
        )
    except (OSError, ValueError):
        return None
    finally:
        archive.close()


def zar_metadata(zar: str) -> Optional[Tuple[Optional[Dict[str, object]], bool]]:
    """The game root's sce_sys/param.json and whether it has an eboot.bin."""
    info = zar_game_info(zar)
    if info is None:
        return None
    return info.param, info.has_eboot
