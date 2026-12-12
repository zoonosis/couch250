"""Profile schema, validation and (de)serialisation.

Stdlib only. Shared verbatim by the privileged helper and the unprivileged GUI.
"""

from __future__ import annotations

import os
import re
import tomllib
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional, Tuple

ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")

BUILTIN_IDS: Tuple[str, ...] = ("gaming", "lichii", "ps5")

UMA_CHOICES: Tuple[int, ...] = (256, 512, 1024, 3072, 4096, 6144, 8192, 10240, 12288)

KERNEL_PARAM_RANGES: Dict[str, Tuple[int, int]] = {
    "ttm.pages_limit": (1, 4194304),
    "ttm.page_pool_size": (1, 4194304),
    "amdgpu.sched_policy": (0, 2),
    "amdgpu.vm_update_mode": (0, 3),
    "amdgpu.cwsr_enable": (0, 1),
    "amdgpu.bc250_gfx_eop_events": (0, 2),
    "amdgpu.bc250_cc_write_mode": (0, 3),
}

MANAGED_PARAM_KEYS: Tuple[str, ...] = tuple(KERNEL_PARAM_RANGES)

SYSCTL_RANGES: Dict[str, Tuple[int, int]] = {
    "swappiness": (0, 200),
    "compaction_proactiveness": (0, 100),
    "watermark_scale_factor": (0, 3000),
}

SYSCTL_KEYS: Tuple[str, ...] = tuple(SYSCTL_RANGES)

PROFILE_TOP_LEVEL_KEYS = frozenset(
    {
        "id",
        "label",
        "description",
        "uma_mb",
        "kernel_params",
        "zram",
        "zswap",
        "swappiness",
        "compaction_proactiveness",
        "watermark_scale_factor",
        "disk_swap",
    }
)

ZRAM_MODES = ("ram", "none", "percent", "fixed")

ZSWAP_COMPRESSORS = ("lz4", "lzo", "lz4hc", "deflate", "zstd", "842")

DISK_SWAP_PATH = "/swap/swapfile"

DISK_SWAP_SIZE_MIN_MB = 64

DISK_SWAP_SIZE_MAX_MB = 262144

DEFAULT_DISK_SWAP_SIZE_MB = 16384


class ProfileError(ValueError):
    """Raised when a profile fails validation.

    ``problems`` holds one human readable message per rejected field.
    """

    def __init__(self, message: str, problems: Optional[List[str]] = None) -> None:
        super().__init__(message)
        self.problems: List[str] = list(problems or [])


@dataclass(frozen=True)
class Profile:
    """A validated memory profile."""

    id: str
    label: str
    description: str
    uma_mb: int
    kernel_params: Dict[str, int] = field(default_factory=dict)
    zram: Dict[str, Any] = field(default_factory=lambda: {"mode": "ram"})
    zswap: Dict[str, Any] = field(default_factory=dict)
    swappiness: int = 150
    compaction_proactiveness: int = 0
    watermark_scale_factor: int = 10
    disk_swap: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_builtin(self) -> bool:
        return self.id in BUILTIN_IDS

    def summary(self) -> str:
        params = ", ".join(f"{k}={v}" for k, v in sorted(self.kernel_params.items()))
        zram = zram_description(self.zram)
        zswap = ""
        if self.zswap and self.zswap.get("enabled"):
            zswap = ", zswap %s %s%%" % (
                self.zswap.get("compressor", "zstd"),
                self.zswap.get("max_pool_percent", 20),
            )
        disk_swap = ""
        if self.disk_swap and self.disk_swap.get("enabled"):
            disk_swap = ", disk swap %d MB" % self.disk_swap.get(
                "size_mb", DEFAULT_DISK_SWAP_SIZE_MB
            )
        return (
            f"UMA {self.uma_mb} MB, zram {zram}{zswap}{disk_swap}, "
            f"swappiness {self.swappiness}, "
            f"compaction {self.compaction_proactiveness}, "
            f"watermark {self.watermark_scale_factor}"
            + (f", kernel params: {params}" if params else "")
        )


def zram_description(zram: Dict[str, Any]) -> str:
    mode = zram.get("mode")
    if mode == "none":
        return "off"
    if mode == "percent":
        cap = zram.get("cap_mb", 0)
        cap_txt = f" (cap {cap} MB)" if cap else ""
        return f"{zram.get('percent')}% of RAM{cap_txt}"
    if mode == "fixed":
        return f"{zram.get('mb')} MB fixed"
    return "size = RAM"


def _is_int(value: Any) -> bool:
    return type(value) is int


def validate_id(value: Any, *, allow_builtin: bool = True) -> str:
    if not isinstance(value, str):
        raise ProfileError("id must be a string")
    if not value:
        raise ProfileError("id must not be empty")
    if not ID_RE.match(value):
        raise ProfileError(
            "id must match ^[a-z0-9][a-z0-9_-]{0,31}$ (lowercase letters, digits, '_', '-')"
        )
    if value in (".", "..") or "/" in value or "\\" in value:
        raise ProfileError("id must not contain path separators")
    if not allow_builtin and value in BUILTIN_IDS:
        raise ProfileError(f"'{value}' is a reserved built-in profile id")
    return value


def validate_uma_mb(value: Any) -> int:
    if not _is_int(value):
        raise ProfileError("uma_mb must be an integer")
    if value not in UMA_CHOICES:
        raise ProfileError(
            "uma_mb must be one of " + ", ".join(str(v) for v in UMA_CHOICES)
        )
    return value


def validate_kernel_params(value: Any) -> Dict[str, int]:
    if not isinstance(value, dict):
        raise ProfileError("kernel_params must be a table")
    result: Dict[str, int] = {}
    for key, raw in value.items():
        if key not in KERNEL_PARAM_RANGES:
            raise ProfileError(
                f"kernel_params.{key} is not allowed (allowed: "
                + ", ".join(MANAGED_PARAM_KEYS)
                + ")"
            )
        if not _is_int(raw):
            raise ProfileError(f"kernel_params.{key} must be an integer")
        low, high = KERNEL_PARAM_RANGES[key]
        if not low <= raw <= high:
            raise ProfileError(f"kernel_params.{key} must be between {low} and {high}")
        result[key] = raw
    return dict(sorted(result.items()))


def validate_zram(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ProfileError("zram must be a table")
    mode = value.get("mode")
    if mode not in ZRAM_MODES:
        raise ProfileError("zram.mode must be one of " + ", ".join(ZRAM_MODES))
    if mode in ("ram", "none"):
        extra = set(value) - {"mode"}
        if extra:
            raise ProfileError(
                "zram mode '%s' does not accept %s" % (mode, ", ".join(sorted(extra)))
            )
        return {"mode": mode}
    if mode == "percent":
        percent = value.get("percent")
        cap = value.get("cap_mb", 0)
        if not _is_int(percent) or not 1 <= percent <= 100:
            raise ProfileError("zram.percent must be an integer between 1 and 100")
        if not _is_int(cap) or not 0 <= cap <= 65536:
            raise ProfileError("zram.cap_mb must be an integer between 0 and 65536")
        return {"mode": "percent", "percent": percent, "cap_mb": cap}
    mb = value.get("mb")
    if not _is_int(mb) or not 64 <= mb <= 65536:
        raise ProfileError("zram.mb must be an integer between 64 and 65536")
    return {"mode": "fixed", "mb": mb}


def validate_zswap(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ProfileError("zswap must be a table")
    if not value:
        return {}
    allowed = {"enabled", "compressor", "max_pool_percent", "shrinker_enabled"}
    extra = set(value) - allowed
    if extra:
        raise ProfileError("zswap does not accept " + ", ".join(sorted(extra)))
    if "enabled" not in value:
        raise ProfileError("zswap.enabled is required")
    enabled = value.get("enabled")
    if not _is_int(enabled) or enabled not in (0, 1):
        raise ProfileError("zswap.enabled must be 0 or 1")
    compressor = value.get("compressor", "zstd")
    if not isinstance(compressor, str) or compressor not in ZSWAP_COMPRESSORS:
        raise ProfileError(
            "zswap.compressor must be one of " + ", ".join(ZSWAP_COMPRESSORS)
        )
    max_pool_percent = value.get("max_pool_percent", 20)
    if not _is_int(max_pool_percent) or not 1 <= max_pool_percent <= 100:
        raise ProfileError("zswap.max_pool_percent must be an integer between 1 and 100")
    shrinker_enabled = value.get("shrinker_enabled", 1)
    if not _is_int(shrinker_enabled) or shrinker_enabled not in (0, 1):
        raise ProfileError("zswap.shrinker_enabled must be 0 or 1")
    return {
        "enabled": enabled,
        "compressor": compressor,
        "max_pool_percent": max_pool_percent,
        "shrinker_enabled": shrinker_enabled,
    }


def validate_disk_swap(value: Any) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise ProfileError("disk_swap must be a table")
    if not value:
        return {}
    allowed = {"enabled", "size_mb"}
    extra = set(value) - allowed
    if extra:
        raise ProfileError("disk_swap does not accept " + ", ".join(sorted(extra)))
    if "enabled" not in value:
        raise ProfileError("disk_swap.enabled is required")
    enabled = value.get("enabled")
    if type(enabled) is not bool:
        raise ProfileError("disk_swap.enabled must be true or false")
    size_mb = value.get("size_mb", DEFAULT_DISK_SWAP_SIZE_MB)
    if not _is_int(size_mb):
        raise ProfileError("disk_swap.size_mb must be an integer")
    if not DISK_SWAP_SIZE_MIN_MB <= size_mb <= DISK_SWAP_SIZE_MAX_MB:
        raise ProfileError(
            "disk_swap.size_mb must be between %d and %d"
            % (DISK_SWAP_SIZE_MIN_MB, DISK_SWAP_SIZE_MAX_MB)
        )
    return {"enabled": enabled, "size_mb": size_mb}


def validate_sysctls(data: Dict[str, Any]) -> Dict[str, int]:
    result: Dict[str, int] = {}
    for key in SYSCTL_KEYS:
        raw = data.get(key)
        if raw is None:
            raise ProfileError(f"{key} is required")
        if not _is_int(raw):
            raise ProfileError(f"{key} must be an integer")
        low, high = SYSCTL_RANGES[key]
        if not low <= raw <= high:
            raise ProfileError(f"{key} must be between {low} and {high}")
        result[key] = raw
    return result


def validate_profile(data: Any, *, expect_id: Optional[str] = None) -> Profile:
    """Validate a raw profile mapping and return a :class:`Profile`."""

    problems: List[str] = []

    if not isinstance(data, dict):
        raise ProfileError("profile must be a table")

    unknown = sorted(set(data) - PROFILE_TOP_LEVEL_KEYS)
    if unknown:
        problems.append("unknown field(s): " + ", ".join(unknown))

    profile_id: Optional[str] = None
    try:
        profile_id = validate_id(data.get("id"), allow_builtin=True)
    except ProfileError as exc:
        problems.append(str(exc))

    if expect_id is not None:
        if profile_id is not None and profile_id != expect_id:
            problems.append(f"id '{profile_id}' does not match expected '{expect_id}'")

    label = data.get("label", "")
    if not isinstance(label, str):
        problems.append("label must be a string")
        label = ""
    elif len(label) > 64:
        problems.append("label must be at most 64 characters")

    description = data.get("description", "")
    if not isinstance(description, str):
        problems.append("description must be a string")
        description = ""
    elif len(description) > 256:
        problems.append("description must be at most 256 characters")

    try:
        uma_mb = validate_uma_mb(data.get("uma_mb"))
    except ProfileError as exc:
        problems.append(str(exc))
        uma_mb = 8192

    try:
        kernel_params = validate_kernel_params(data.get("kernel_params", {}))
    except ProfileError as exc:
        problems.append(str(exc))
        kernel_params = {}

    try:
        zram = validate_zram(data.get("zram", {"mode": "ram"}))
    except ProfileError as exc:
        problems.append(str(exc))
        zram = {"mode": "ram"}

    zswap: Dict[str, Any] = {}
    if "zswap" in data:
        try:
            zswap = validate_zswap(data.get("zswap"))
        except ProfileError as exc:
            problems.append(str(exc))
            zswap = {}

    disk_swap: Dict[str, Any] = {}
    if "disk_swap" in data:
        try:
            disk_swap = validate_disk_swap(data.get("disk_swap"))
        except ProfileError as exc:
            problems.append(str(exc))
            disk_swap = {}

    sysctls: Dict[str, int] = {}
    for key in SYSCTL_KEYS:
        raw = data.get(key)
        if raw is None:
            problems.append(f"{key} is required")
            continue
        if not _is_int(raw):
            problems.append(f"{key} must be an integer")
            continue
        low, high = SYSCTL_RANGES[key]
        if not low <= raw <= high:
            problems.append(f"{key} must be between {low} and {high}")
            continue
        sysctls[key] = raw

    if problems:
        raise ProfileError("; ".join(problems), problems)

    assert profile_id is not None
    return Profile(
        id=profile_id,
        label=label,
        description=description,
        uma_mb=uma_mb,
        kernel_params=kernel_params,
        zram=zram,
        zswap=zswap,
        swappiness=sysctls["swappiness"],
        compaction_proactiveness=sysctls["compaction_proactiveness"],
        watermark_scale_factor=sysctls["watermark_scale_factor"],
        disk_swap=disk_swap,
    )


def parse_profile_toml(text: str, *, expect_id: Optional[str] = None) -> Profile:
    """Parse and validate a profile from TOML text."""

    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ProfileError(f"invalid TOML: {exc}") from exc
    return validate_profile(data, expect_id=expect_id)


def profile_to_dict(profile: Profile) -> Dict[str, Any]:
    return {
        "id": profile.id,
        "label": profile.label,
        "description": profile.description,
        "uma_mb": profile.uma_mb,
        "kernel_params": dict(profile.kernel_params),
        "zram": dict(profile.zram),
        "zswap": dict(profile.zswap),
        "swappiness": profile.swappiness,
        "compaction_proactiveness": profile.compaction_proactiveness,
        "watermark_scale_factor": profile.watermark_scale_factor,
        "disk_swap": dict(profile.disk_swap),
    }


def profile_to_toml(profile: Profile) -> str:
    from . import toml_write

    return toml_write.dump_profile(profile_to_dict(profile))


def load_profile_file(path: str) -> Profile:
    try:
        with open(path, "rb") as handle:
            raw = handle.read()
    except OSError as exc:
        raise ProfileError(f"cannot read profile {path}: {exc}") from exc
    try:
        data = tomllib.loads(raw.decode("utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as exc:
        raise ProfileError(f"invalid TOML in {path}: {exc}") from exc
    return validate_profile(data, expect_id=os.path.basename(path)[: -len(".toml")])
