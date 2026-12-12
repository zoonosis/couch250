"""Live state collection, profile matching and health checks.

Stdlib only. Everything here is read-only: the module never mutates system
state, so the GUI can import it directly.
"""

from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from .profiles import (
    BUILTIN_IDS,
    DEFAULT_DISK_SWAP_SIZE_MB,
    DISK_SWAP_PATH,
    MANAGED_PARAM_KEYS,
    Profile,
    ProfileError,
    parse_profile_toml,
)

MIB = 1024 * 1024

DRM_CARD_GLOB = "/sys/class/drm/card*/device/driver"

TTM_PARAM_DIR = "/sys/module/ttm/parameters"

ZSWAP_PARAM_DIR = "/sys/module/zswap/parameters"

GRUB_DEFAULT_FILE = "/etc/default/grub"
GRUB_DROPIN_DIR = "/etc/default/grub.d"

ZRAM_BASE_CONF = "/etc/systemd/zram-generator.conf"
ZRAM_DROPIN_DIR = "/etc/systemd/zram-generator.conf.d"
ZRAM_RUN_DROPIN_DIR = "/run/systemd/zram-generator.conf.d"

SYSCTL_DIR = "/etc/sysctl.d"
SYSCTL_MAIN = "/etc/sysctl.conf"

UDEV_RULES_DIR = "/etc/udev/rules.d"

GRUB_CFG = "/boot/grub/grub.cfg"

MANAGED_SYSCTL_KEYS = ("vm.swappiness", "vm.compaction_proactiveness", "vm.watermark_scale_factor")

LAUNCHER_PATTERNS = (
    "faugus*",
    "steam",
    "lichii*",
    "kyty*",
    "heroic*",
    "EpicGamesLaunch*",
    "epicgameslaunch*",
)

# System services that live in the same namespace as a launcher but are not a
# running game/app (kyty-lodhw is the always-on Kyty GPU helper).
IGNORED_PROCESS_PATTERNS = ("kyty-lodhw",)

INTERPRETER_PATTERNS = ("python*", "bash", "sh", "env", "java", "electron", "wine*")


@dataclass
class Paths:
    """All filesystem locations the allocator touches."""

    state_dir: str = "/var/lib/couch250"
    backups_dir: str = "/var/lib/couch250/backups"
    state_file: str = "/var/lib/couch250/state.json"
    etc_dir: str = "/etc/couch250"
    custom_profiles_dir: str = "/etc/couch250/profiles.d"
    builtin_profiles_dir: str = "/usr/share/couch250/profiles"
    grub_default: str = GRUB_DEFAULT_FILE
    grub_dropin_dir: str = GRUB_DROPIN_DIR
    grub_dropin: str = "/etc/default/grub.d/90-couch250.cfg"
    grub_cfg: str = GRUB_CFG
    zram_base_conf: str = ZRAM_BASE_CONF
    zram_dropin_dir: str = ZRAM_DROPIN_DIR
    zram_dropin: str = "/etc/systemd/zram-generator.conf.d/90-couch250.conf"
    zram_run_dropin_dir: str = ZRAM_RUN_DROPIN_DIR
    sysctl_dir: str = SYSCTL_DIR
    sysctl_main: str = SYSCTL_MAIN
    sysctl_dropin: str = "/etc/sysctl.d/99-zz-couch250.conf"
    udev_rules_dir: str = UDEV_RULES_DIR
    udev_dropin: str = "/etc/udev/rules.d/99-couch250-zram.rules"
    sysctl_fallback_service: str = "/etc/systemd/system/couch250-sysctl.service"
    fstab: str = "/etc/fstab"
    lock_file: str = "/run/couch250.lock"
    drm_card_glob: str = DRM_CARD_GLOB
    ttm_param_dir: str = TTM_PARAM_DIR
    zswap_param_dir: str = ZSWAP_PARAM_DIR

    @classmethod
    def default(cls) -> "Paths":
        return cls()


@dataclass
class LiveState:
    """Snapshot of the running system."""

    kernel_cmdline: Dict[str, str] = field(default_factory=dict)
    ttm_pages_limit: Optional[int] = None
    ttm_page_pool_size: Optional[int] = None
    swappiness: Optional[int] = None
    compaction_proactiveness: Optional[int] = None
    watermark_scale_factor: Optional[int] = None
    zram_active: bool = False
    zram_bytes: Optional[int] = None
    zswap_enabled: Optional[int] = None
    zswap_compressor: Optional[str] = None
    zswap_max_pool_percent: Optional[int] = None
    zswap_shrinker_enabled: Optional[int] = None
    mem_total_bytes: Optional[int] = None
    vram_bytes: Optional[int] = None
    gtt_bytes: Optional[int] = None
    uma_mb: Optional[int] = None
    bc250memcfg_path: Optional[str] = None
    bc250memcfg_uma_mb: Optional[int] = None
    boot_id: Optional[str] = None
    disk_swap_bytes: Optional[int] = None
    disk_swap_paths: Dict[str, int] = field(default_factory=dict)
    drm_card: Optional[str] = None
    drm_driver: Optional[str] = None
    drm_error: Optional[str] = None


def read_text(path: str) -> Optional[str]:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError:
        return None


def read_int(path: str) -> Optional[int]:
    text = read_text(path)
    if text is None:
        return None
    try:
        return int(text.strip())
    except ValueError:
        return None


def _proc_state(pid: int) -> Optional[str]:
    text = read_text(f"/proc/{pid}/stat")
    if not text:
        return None
    after = text[text.rfind(")") + 1 :].strip()
    return after[:1] or None


def read_proc_cmdline() -> Dict[str, str]:
    text = read_text("/proc/cmdline")
    if not text:
        return {}
    params: Dict[str, str] = {}
    for token in text.split():
        if "=" in token:
            key, value = token.split("=", 1)
            params[key] = value
        else:
            params[token] = ""
    return params


def read_boot_id() -> Optional[str]:
    text = read_text("/proc/sys/kernel/random/boot_id")
    return text.strip() if text else None


def read_mem_total_bytes() -> Optional[int]:
    text = read_text("/proc/meminfo")
    if not text:
        return None
    for line in text.splitlines():
        if line.startswith("MemTotal:"):
            parts = line.split()
            try:
                return int(parts[1]) * 1024
            except (IndexError, ValueError):
                return None
    return None


def discover_drm_card(paths: Paths) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Return (card_path, driver_basename, error)."""

    matches: List[Tuple[str, str]] = []
    for driver_link in sorted(glob.glob(paths.drm_card_glob)):
        try:
            real = os.path.realpath(driver_link)
        except OSError:
            continue
        driver = os.path.basename(real)
        if driver != "amdgpu":
            continue
        card = os.path.basename(os.path.dirname(os.path.dirname(driver_link)))
        matches.append((f"/sys/class/drm/{card}", driver))
    if not matches:
        return None, None, "no amdgpu DRM card found"
    if len(matches) > 1:
        names = ", ".join(sorted(name for name, _ in matches))
        return None, None, f"multiple amdgpu DRM cards found: {names}"
    return matches[0][0], matches[0][1], None


def resolve_bc250memcfg() -> Optional[str]:
    for candidate in ("/usr/bin/bc250memcfg", "/usr/local/bin/bc250memcfg"):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    found = shutil.which("bc250memcfg")
    return found


def read_bc250memcfg_uma(path: Optional[str]) -> Optional[int]:
    if not path:
        return None
    try:
        result = subprocess.run(
            [path],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"UMA_SIZE\s*=\s*(\d+)", result.stdout + result.stderr)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def read_zram_size() -> Tuple[bool, Optional[int]]:
    path = "/sys/block/zram0/disksize"
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = handle.read().strip()
    except FileNotFoundError:
        return False, None
    except OSError:
        return False, None
    if not raw:
        return False, None
    try:
        return True, int(raw)
    except ValueError:
        return False, None


def read_active_swaps() -> Dict[str, int]:
    """Return ``{path: bytes}`` for every non-zram swap device in use."""

    text = read_text("/proc/swaps")
    swaps: Dict[str, int] = {}
    if not text:
        return swaps
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 3:
            continue
        name = parts[0]
        if name.startswith("/dev/zram"):
            continue
        try:
            swaps[name] = int(parts[2]) * 1024
        except ValueError:
            continue
    return swaps


def read_disk_swap_bytes() -> Optional[int]:
    swaps = read_active_swaps()
    return sum(swaps.values()) if swaps else None


def _read_bool_int(path: str) -> Optional[int]:
    text = read_text(path)
    if text is None:
        return None
    value = text.strip().lower()
    if value in ("y", "yes", "1", "true", "on"):
        return 1
    if value in ("n", "no", "0", "false", "off"):
        return 0
    return None


def read_zswap_params(paths: Paths) -> Tuple[Optional[int], Optional[str], Optional[int], Optional[int]]:
    base = paths.zswap_param_dir
    enabled = _read_bool_int(os.path.join(base, "enabled"))
    compressor_text = read_text(os.path.join(base, "compressor"))
    compressor = compressor_text.strip() if compressor_text else None
    max_pool = read_int(os.path.join(base, "max_pool_percent"))
    shrinker = _read_bool_int(os.path.join(base, "shrinker_enabled"))
    return enabled, compressor, max_pool, shrinker


def collect_live(paths: Optional[Paths] = None) -> LiveState:
    paths = paths or Paths.default()
    live = LiveState()
    live.kernel_cmdline = read_proc_cmdline()
    live.boot_id = read_boot_id()
    live.mem_total_bytes = read_mem_total_bytes()
    live.ttm_pages_limit = read_int(os.path.join(paths.ttm_param_dir, "pages_limit"))
    live.ttm_page_pool_size = read_int(os.path.join(paths.ttm_param_dir, "page_pool_size"))
    live.swappiness = read_int("/proc/sys/vm/swappiness")
    live.compaction_proactiveness = read_int("/proc/sys/vm/compaction_proactiveness")
    live.watermark_scale_factor = read_int("/proc/sys/vm/watermark_scale_factor")
    live.zram_active, live.zram_bytes = read_zram_size()
    (
        live.zswap_enabled,
        live.zswap_compressor,
        live.zswap_max_pool_percent,
        live.zswap_shrinker_enabled,
    ) = read_zswap_params(paths)
    live.disk_swap_paths = read_active_swaps()
    live.disk_swap_bytes = sum(live.disk_swap_paths.values()) if live.disk_swap_paths else None

    card, driver, error = discover_drm_card(paths)
    live.drm_card = card
    live.drm_driver = driver
    live.drm_error = error
    if card:
        live.vram_bytes = read_int(os.path.join(card, "device/mem_info_vram_total"))
        live.gtt_bytes = read_int(os.path.join(card, "device/mem_info_gtt_total"))

    live.bc250memcfg_path = resolve_bc250memcfg()
    live.bc250memcfg_uma_mb = read_bc250memcfg_uma(live.bc250memcfg_path)
    live.uma_mb = live.bc250memcfg_uma_mb
    if live.uma_mb is None and live.vram_bytes:
        candidate = live.vram_bytes // MIB
        live.uma_mb = candidate if live.vram_bytes % MIB == 0 else None
    return live


def expected_zram_bytes(zram: Dict[str, Any], mem_total_bytes: Optional[int]) -> Optional[int]:
    mode = zram.get("mode", "ram")
    if mode == "none":
        return None
    if mode == "fixed":
        return int(zram["mb"]) * MIB
    if mem_total_bytes is None:
        return None
    if mode == "ram":
        return mem_total_bytes
    percent = int(zram.get("percent", 100))
    size = mem_total_bytes * percent // 100
    cap = int(zram.get("cap_mb", 0) or 0)
    if cap:
        size = min(size, cap * MIB)
    return size


def zram_matches(zram: Dict[str, Any], live: LiveState) -> bool:
    if zram.get("mode") == "none":
        return not live.zram_active
    if not live.zram_active or live.zram_bytes is None:
        return False
    expected = expected_zram_bytes(zram, live.mem_total_bytes)
    if expected is None:
        return False
    tolerance = min(16 * MIB, max(1, expected // 100))
    return abs(expected - live.zram_bytes) <= tolerance


def zswap_matches(zswap: Dict[str, Any], live: LiveState) -> bool:
    if not zswap or not zswap.get("enabled"):
        return live.zswap_enabled in (None, 0)
    if live.zswap_enabled != 1:
        return False
    if live.zswap_compressor != zswap.get("compressor", "zstd"):
        return False
    if live.zswap_max_pool_percent != int(zswap.get("max_pool_percent", 20)):
        return False
    if live.zswap_shrinker_enabled != int(zswap.get("shrinker_enabled", 1)):
        return False
    return True


def disk_swap_matches(profile: Profile, live: LiveState) -> bool:
    wanted = bool((profile.disk_swap or {}).get("enabled"))
    if not wanted:
        return DISK_SWAP_PATH not in live.disk_swap_paths
    size_mb = int((profile.disk_swap or {}).get("size_mb", DEFAULT_DISK_SWAP_SIZE_MB))
    active = live.disk_swap_paths.get(DISK_SWAP_PATH)
    if active is None:
        return False
    expected = size_mb * MIB
    tolerance = max(1 * MIB, expected // 100)
    return abs(active - expected) <= tolerance


def fstab_swapfile_present(paths: Paths, swapfile: str = DISK_SWAP_PATH) -> bool:
    text = read_text(paths.fstab)
    if not text:
        return False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fields = stripped.split()
        if len(fields) >= 3 and fields[0] == swapfile and fields[2] == "swap":
            return True
    return False


def fstab_swap_matches(profile: Profile, paths: Paths) -> bool:
    wanted = bool((profile.disk_swap or {}).get("enabled"))
    return fstab_swapfile_present(paths) == wanted


def kernel_params_match(kernel_params: Dict[str, int], cmdline: Dict[str, str]) -> bool:
    for key in MANAGED_PARAM_KEYS:
        token = cmdline.get(key)
        if key in kernel_params:
            if token is None:
                return False
            if token != str(int(kernel_params[key])):
                return False
        elif token is not None:
            return False
    return True


def expected_cmdline_params(profile: Profile) -> Dict[str, Optional[str]]:
    """Map every managed cmdline token to its required value (``None`` = absent)."""

    expected: Dict[str, Optional[str]] = {}
    for key in MANAGED_PARAM_KEYS:
        value = profile.kernel_params.get(key)
        expected[key] = None if value is None else str(int(value))
    expected["systemd.zram"] = "0" if profile.zram.get("mode") == "none" else None
    zswap = profile.zswap or {}
    if zswap.get("enabled"):
        expected["zswap.enabled"] = "1"
        expected["zswap.compressor"] = str(zswap.get("compressor", "zstd"))
        expected["zswap.max_pool_percent"] = str(int(zswap.get("max_pool_percent", 20)))
        expected["zswap.shrinker_enabled"] = str(int(zswap.get("shrinker_enabled", 1)))
    else:
        expected["zswap.enabled"] = None
        expected["zswap.compressor"] = None
        expected["zswap.max_pool_percent"] = None
        expected["zswap.shrinker_enabled"] = None
    return expected


def cmdline_params_match(profile: Profile, cmdline: Dict[str, str]) -> bool:
    for key, wanted in expected_cmdline_params(profile).items():
        found = cmdline.get(key)
        if wanted is None:
            if found is not None:
                return False
        elif found != wanted:
            return False
    return True


def ttm_matches(profile: Profile, live: LiveState) -> bool:
    if "ttm.pages_limit" in profile.kernel_params:
        if live.ttm_pages_limit != profile.kernel_params["ttm.pages_limit"]:
            return False
    if "ttm.page_pool_size" in profile.kernel_params:
        if live.ttm_page_pool_size != profile.kernel_params["ttm.page_pool_size"]:
            return False
    return True


def uma_matches(profile: Profile, live: LiveState) -> bool:
    if live.uma_mb is not None:
        return live.uma_mb == profile.uma_mb
    if live.vram_bytes is not None:
        return live.vram_bytes == profile.uma_mb * MIB
    return False


def match_profile(profile: Profile, live: LiveState) -> Dict[str, bool]:
    """Component-wise match of *profile* against the live system."""

    return {
        "uma": uma_matches(profile, live),
        "kernel_params": cmdline_params_match(profile, live.kernel_cmdline),
        "ttm": ttm_matches(profile, live),
        "zram": zram_matches(profile.zram, live),
        "zswap": zswap_matches(profile.zswap, live),
        "disk_swap": disk_swap_matches(profile, live),
        "swappiness": live.swappiness == profile.swappiness,
        "compaction_proactiveness": live.compaction_proactiveness == profile.compaction_proactiveness,
        "watermark_scale_factor": live.watermark_scale_factor == profile.watermark_scale_factor,
    }


def profile_is_active(profile: Profile, live: LiveState) -> bool:
    return all(match_profile(profile, live).values())


def profile_matches_partially(profile: Profile, live: LiveState) -> bool:
    components = match_profile(profile, live)
    return any(components.values()) and not all(components.values())


def load_state(paths: Optional[Paths] = None) -> Dict[str, Any]:
    paths = paths or Paths.default()
    text = read_text(paths.state_file)
    if not text:
        return {}
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def load_builtin_profiles(paths: Optional[Paths] = None) -> Dict[str, Profile]:
    paths = paths or Paths.default()
    profiles: Dict[str, Profile] = {}
    for profile_id in BUILTIN_IDS:
        path = os.path.join(paths.builtin_profiles_dir, f"{profile_id}.toml")
        try:
            profiles[profile_id] = parse_profile_toml(_read_profile_text(path))
        except (ProfileError, OSError):
            continue
    return profiles


def _read_profile_text(path: str) -> str:
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def load_custom_profiles(paths: Optional[Paths] = None) -> Dict[str, Profile]:
    paths = paths or Paths.default()
    profiles: Dict[str, Profile] = {}
    try:
        entries = sorted(os.listdir(paths.custom_profiles_dir))
    except OSError:
        return profiles
    for name in entries:
        if not name.endswith(".toml"):
            continue
        path = os.path.join(paths.custom_profiles_dir, name)
        if os.path.islink(path):
            continue
        try:
            profiles[name[: -len(".toml")]] = parse_profile_toml(
                _read_profile_text(path), expect_id=name[: -len(".toml")]
            )
        except (ProfileError, OSError):
            continue
    return profiles


def load_all_profiles(paths: Optional[Paths] = None) -> Dict[str, Profile]:
    profiles = load_builtin_profiles(paths)
    profiles.update(load_custom_profiles(paths))
    return profiles


def parse_grub_default(text: Optional[str]) -> Optional[str]:
    if not text:
        return None
    match = re.search(r"^\s*GRUB_DEFAULT\s*=\s*(.*)$", text, re.MULTILINE)
    if not match:
        return None
    value = match.group(1).strip()
    if "#" in value:
        value = value.split("#", 1)[0].strip()
    value = value.strip("\"'")
    return value or None


def parse_grub_entries(text: str) -> List[Dict[str, Any]]:
    """Extract menuentries from a grub.cfg using brace-depth tracking."""

    entries: List[Dict[str, Any]] = []
    depth = 0
    current: Optional[Dict[str, Any]] = None
    entry_depth = 0
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if current is None:
            if stripped.startswith("menuentry"):
                current = {
                    "title": _grub_title(stripped),
                    "id": _grub_id(stripped),
                    "linux": None,
                    "depth": depth + 1,
                }
                entry_depth = depth
        else:
            if current["linux"] is None:
                first = stripped.split(None, 1)[0] if stripped else ""
                if first in ("linux", "linuxefi", "linux16"):
                    current["linux"] = stripped
        depth += raw_line.count("{") - raw_line.count("}")
        if current is not None and depth <= entry_depth:
            entries.append(current)
            current = None
    return entries


def _grub_title(line: str) -> str:
    match = re.search(r"menuentry\s+'([^']*)'", line)
    if match:
        return match.group(1)
    match = re.search(r'menuentry\s+"([^"]*)"', line)
    if match:
        return match.group(1)
    match = re.search(r"menuentry\s+(\S+)", line)
    if match:
        return match.group(1)
    return ""


def _grub_id(line: str) -> Optional[str]:
    match = re.search(r"--id\s+(\S+)", line)
    return match.group(1) if match else None


def entry_params(entry: Dict[str, Any]) -> Dict[str, str]:
    params: Dict[str, str] = {}
    linux = entry.get("linux") or ""
    for token in linux.split():
        if "=" in token:
            key, value = token.split("=", 1)
            params[key] = value
    return params


def is_local_entry(entry: Dict[str, Any]) -> bool:
    linux = entry.get("linux") or ""
    if "/vmlinuz-" not in linux:
        return False
    title = (entry.get("title") or "").lower()
    for marker in ("recovery mode", "snapshot", "memtest86+", "fwsetup"):
        if marker in title:
            return False
    return True


def select_validation_entries(entries: Sequence[Dict[str, Any]], default: Optional[str]) -> List[Dict[str, Any]]:
    """Pick the grub.cfg entries whose kernel line must carry the managed params."""

    local = [entry for entry in entries if is_local_entry(entry)]
    if not local:
        return []
    if not default:
        return local
    value = default.strip()
    if value == "saved" or ">" in value:
        return local
    if value.isdigit():
        top_level = [entry for entry in local if entry.get("depth", 1) == 1]
        index = int(value)
        if 0 <= index < len(top_level):
            return [top_level[index]]
        return local
    tail = value.split(">")[-1].strip()
    for entry in local:
        if entry.get("title") == tail or entry.get("id") == tail:
            return [entry]
    return local


def managed_params_present_in_text(text: Optional[str]) -> List[str]:
    if not text:
        return []
    found: List[str] = []
    needles = tuple(MANAGED_PARAM_KEYS) + (
        "systemd.zram",
        "zswap.enabled",
        "zswap.compressor",
        "zswap.max_pool_percent",
        "zswap.shrinker_enabled",
    )
    for key in needles:
        pattern = r"(?:^|[\s\"'])" + re.escape(key) + r"(?=[\s=\"'])"
        if re.search(pattern, text, re.MULTILINE):
            found.append(key)
    return found


def grub_dropin_matches(profile: Optional[Profile], paths: Paths) -> Tuple[bool, str]:
    expected = ""
    if profile is not None:
        from .toml_write import dump_grub_dropin

        expected = dump_grub_dropin(profile.kernel_params, zram=profile.zram, zswap=profile.zswap)
    actual = read_text(paths.grub_dropin)
    if expected == "":
        if actual is None:
            return True, "no GRUB drop-in needed"
        return False, f"stale GRUB drop-in present: {paths.grub_dropin}"
    if actual is None:
        return False, f"missing GRUB drop-in: {paths.grub_dropin}"
    if actual.strip() != expected.strip():
        return False, f"GRUB drop-in content differs from the active profile: {paths.grub_dropin}"
    return True, "GRUB drop-in matches the active profile"


def zram_dropin_matches(profile: Optional[Profile], paths: Paths) -> Tuple[bool, str]:
    from .toml_write import dump_zram_dropin

    expected = ""
    if profile is not None:
        expected = dump_zram_dropin(profile.zram)
    actual = read_text(paths.zram_dropin)
    if expected == "":
        if actual is None:
            return True, "no zram drop-in needed"
        return False, f"stale zram drop-in present: {paths.zram_dropin}"
    if actual is None:
        return False, f"missing zram drop-in: {paths.zram_dropin}"
    if actual.strip() != expected.strip():
        return False, f"zram drop-in content differs from the active profile: {paths.zram_dropin}"
    return True, "zram drop-in matches the active profile"


def sysctl_dropin_matches(profile: Optional[Profile], paths: Paths) -> Tuple[bool, str]:
    from .toml_write import dump_sysctl_dropin

    expected = ""
    if profile is not None:
        expected = dump_sysctl_dropin(
            {
                "swappiness": profile.swappiness,
                "compaction_proactiveness": profile.compaction_proactiveness,
                "watermark_scale_factor": profile.watermark_scale_factor,
            }
        )
    actual = read_text(paths.sysctl_dropin)
    if actual is None:
        return False, f"missing sysctl drop-in: {paths.sysctl_dropin}"
    if actual.strip() != expected.strip():
        return False, f"sysctl drop-in content differs from the active profile: {paths.sysctl_dropin}"
    return True, "sysctl drop-in matches the active profile"


def udev_dropin_matches(profile: Optional[Profile], paths: Paths) -> Tuple[bool, str]:
    from .toml_write import dump_udev_rule

    expected = ""
    if profile is not None:
        expected = dump_udev_rule(profile.swappiness)
    actual = read_text(paths.udev_dropin)
    if actual is None:
        return False, f"missing udev rule: {paths.udev_dropin}"
    if actual.strip() != expected.strip():
        return False, f"udev rule content differs from the active profile: {paths.udev_dropin}"
    return True, "udev rule matches the active profile"


def find_conflicting_files(directory: str, needles: Iterable[str], skip: Optional[str] = None) -> List[str]:
    """Return files below *directory* that mention any of *needles*."""

    conflicts: List[str] = []
    try:
        entries = sorted(os.listdir(directory))
    except OSError:
        return conflicts
    for name in entries:
        path = os.path.join(directory, name)
        if skip and os.path.abspath(path) == os.path.abspath(skip):
            continue
        if not os.path.isfile(path):
            continue
        text = read_text(path)
        if not text:
            continue
        if any(needle in text for needle in needles):
            conflicts.append(path)
    return conflicts


def grub_conflicts(paths: Paths) -> List[str]:
    conflicts: List[str] = []
    text = read_text(paths.grub_default)
    for key in managed_params_present_in_text(text):
        conflicts.append(f"{paths.grub_default}: {key}")
    for path in sorted(glob.glob(os.path.join(paths.grub_dropin_dir, "*.cfg"))):
        if os.path.abspath(path) == os.path.abspath(paths.grub_dropin):
            continue
        content = read_text(path)
        for key in managed_params_present_in_text(content):
            conflicts.append(f"{path}: {key}")
    return conflicts


def sysctl_conflicts(paths: Paths) -> List[str]:
    conflicts: List[str] = []
    needles = ["vm.swappiness", "vm.compaction_proactiveness", "vm.watermark_scale_factor"]
    for path in find_conflicting_files(paths.sysctl_dir, needles, skip=paths.sysctl_dropin):
        conflicts.append(path)
    text = read_text(paths.sysctl_main)
    if text:
        for needle in needles:
            if needle in text:
                conflicts.append(f"{paths.sysctl_main}: {needle}")
    return conflicts


def zram_generator_conflicts(paths: Paths) -> List[str]:
    conflicts: List[str] = []
    for directory in (paths.zram_dropin_dir, paths.zram_run_dropin_dir):
        for path in find_conflicting_files(directory, ["zram-size"], skip=paths.zram_dropin):
            conflicts.append(path)
    return conflicts


def udev_conflicts(paths: Paths) -> List[str]:
    conflicts: List[str] = []
    for path in find_conflicting_files(paths.udev_rules_dir, ["SYSCTL{vm.swappiness}"], skip=paths.udev_dropin):
        conflicts.append(path)
    return conflicts


def health_checks(
    profiles: Dict[str, Profile],
    live: LiveState,
    state: Dict[str, Any],
    paths: Paths,
) -> Dict[str, Dict[str, Any]]:
    """Build the health checklist."""

    checks: Dict[str, Dict[str, Any]] = {}

    builtin_profiles = load_builtin_profiles(paths)
    missing_builtins = [pid for pid in BUILTIN_IDS if pid not in builtin_profiles]
    checks["builtin_profiles"] = {
        "status": "ok" if not missing_builtins else "error",
        "detail": (
            "all built-in profiles are present"
            if not missing_builtins
            else "missing or invalid built-in profiles: " + ", ".join(missing_builtins)
        ),
        "action": "reinstall" if missing_builtins else None,
    }

    custom_errors: List[str] = []
    try:
        custom_files = sorted(os.listdir(paths.custom_profiles_dir))
    except OSError:
        custom_files = []
    for name in custom_files:
        if not name.endswith(".toml"):
            continue
        path = os.path.join(paths.custom_profiles_dir, name)
        if os.path.islink(path):
            custom_errors.append(f"{name}: symlink is not allowed")
            continue
        try:
            parse_profile_toml(_read_profile_text(path), expect_id=name[: -len(".toml")])
        except (ProfileError, OSError) as exc:
            custom_errors.append(f"{name}: {exc}")
    checks["custom_profiles"] = {
        "status": "ok" if not custom_errors else "error",
        "detail": (
            "all custom profiles are valid" if not custom_errors else "; ".join(custom_errors)
        ),
        "action": None,
    }

    profile_errors = []
    if missing_builtins:
        profile_errors.append("built-in profile files are missing or invalid")
    if custom_errors:
        profile_errors.append("custom profile files are invalid")
    checks["profile_files"] = {
        "status": "ok" if not profile_errors else "error",
        "detail": "profile files are intact" if not profile_errors else "; ".join(profile_errors),
        "action": "reinstall" if missing_builtins else None,
    }

    active_id = state.get("profile")
    active_profile = profiles.get(active_id) if isinstance(active_id, str) else None

    if active_profile is None:
        checks["kernel_params"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
        checks["grub_dropin"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
        checks["zram_dropin"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
        checks["sysctl_dropin"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
        checks["udev_dropin"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
    else:
        components = match_profile(active_profile, live)
        params_ok = components["kernel_params"] and components["ttm"]
        checks["kernel_params"] = {
            "status": "ok" if params_ok else "warn",
            "detail": (
                "kernel parameters match the active profile"
                if params_ok
                else "kernel parameters do not match the active profile (reboot required)"
            ),
            "action": "reapply" if not params_ok else None,
        }
        for name, func in (
            ("grub_dropin", grub_dropin_matches),
            ("zram_dropin", zram_dropin_matches),
            ("sysctl_dropin", sysctl_dropin_matches),
            ("udev_dropin", udev_dropin_matches),
        ):
            ok, detail = func(active_profile, paths)
            checks[name] = {
                "status": "ok" if ok else "warn",
                "detail": detail,
                "action": "reapply" if not ok else None,
            }

    conflicts = grub_conflicts(paths)
    checks["grub_conflicts"] = {
        "status": "ok" if not conflicts else "error",
        "detail": "no conflicting GRUB parameters" if not conflicts else "; ".join(conflicts),
        "action": None,
    }

    conflicts = sysctl_conflicts(paths)
    checks["sysctl_conflicts"] = {
        "status": "ok" if not conflicts else "warn",
        "detail": "no conflicting sysctl settings" if not conflicts else "; ".join(conflicts),
        "action": None,
    }

    conflicts = zram_generator_conflicts(paths)
    checks["zram_generator_conflicts"] = {
        "status": "ok" if not conflicts else "warn",
        "detail": "no conflicting zram-generator settings" if not conflicts else "; ".join(conflicts),
        "action": None,
    }

    conflicts = udev_conflicts(paths)
    checks["udev_conflicts"] = {
        "status": "ok" if not conflicts else "warn",
        "detail": "no conflicting udev rules" if not conflicts else "; ".join(conflicts),
        "action": None,
    }

    memcfg_path = live.bc250memcfg_path
    if memcfg_path:
        checks["bc250memcfg"] = {
            "status": "ok",
            "detail": f"found at {memcfg_path}",
            "action": None,
        }
    else:
        checks["bc250memcfg"] = {
            "status": "error",
            "detail": "bc250memcfg not found (expected /usr/bin/bc250memcfg or /usr/local/bin/bc250memcfg)",
            "action": None,
        }

    disk_swap_bytes = live.disk_swap_bytes
    if active_profile is None:
        checks["disk_swap"] = {
            "status": "ok",
            "detail": "no active profile recorded",
            "action": None,
        }
    else:
        want_swap = bool((active_profile.disk_swap or {}).get("enabled"))
        swap_ok = disk_swap_matches(active_profile, live)
        fstab_ok = fstab_swap_matches(active_profile, paths)
        if want_swap:
            if swap_ok and fstab_ok:
                checks["disk_swap"] = {
                    "status": "ok",
                    "detail": "swapfile active (%d MiB) and persistent"
                    % (disk_swap_bytes // MIB),
                    "action": None,
                }
            else:
                checks["disk_swap"] = {
                    "status": "warn",
                    "detail": "swapfile is missing, wrong size or not in /etc/fstab (reapply)",
                    "action": "reapply",
                }
        elif DISK_SWAP_PATH in live.disk_swap_paths:
            checks["disk_swap"] = {
                "status": "warn",
                "detail": "disk swapfile is active but the profile disables it (reapply to swap it off)",
                "action": "reapply",
            }
        elif disk_swap_bytes:
            checks["disk_swap"] = {
                "status": "info",
                "detail": "external disk swap active (%d MiB)" % (disk_swap_bytes // MIB),
                "action": None,
            }
        else:
            checks["disk_swap"] = {
                "status": "ok",
                "detail": "no disk swap in use",
                "action": None,
            }

    zram_expected_off = bool(
        active_profile is not None and active_profile.zram.get("mode") == "none"
    )
    if zram_expected_off:
        checks["zram_active"] = {
            "status": "ok" if not live.zram_active else "warn",
            "detail": (
                "zram0 disabled (profile sets zram none)"
                if not live.zram_active
                else "zram0 is active but the profile sets zram none (reboot required)"
            ),
            "action": None if not live.zram_active else "reapply",
        }
    else:
        checks["zram_active"] = {
            "status": "ok" if live.zram_active else "error",
            "detail": (
                f"zram0 active ({live.zram_bytes} bytes)"
                if live.zram_active
                else "zram0 is not active"
            ),
            "action": None,
        }

    if active_profile is not None:
        zswap_wanted = bool(active_profile.zswap and active_profile.zswap.get("enabled"))
        zswap_ok = zswap_matches(active_profile.zswap, live)
        if zswap_wanted:
            detail = "zswap %s %s%% (enabled: %s)" % (
                live.zswap_compressor,
                live.zswap_max_pool_percent,
                live.zswap_enabled,
            )
        else:
            detail = "zswap disabled by profile" if not live.zswap_enabled else (
                "zswap is active but the profile disables it (reboot required)"
            )
        checks["zswap"] = {
            "status": "ok" if zswap_ok else "warn",
            "detail": detail,
            "action": None if zswap_ok else "reapply",
        }

    if live.drm_error:
        checks["drm"] = {
            "status": "error",
            "detail": live.drm_error,
            "action": None,
        }
    else:
        checks["drm"] = {
            "status": "ok",
            "detail": f"amdgpu card {live.drm_card}",
            "action": None,
        }

    return checks


def gather_status(paths: Optional[Paths] = None) -> Dict[str, Any]:
    """Collect the complete status document."""

    paths = paths or Paths.default()
    live = collect_live(paths)
    profiles = load_all_profiles(paths)
    state = load_state(paths)
    checks = health_checks(profiles, live, state, paths)

    active_id = state.get("profile") if isinstance(state.get("profile"), str) else None
    pending_id = state.get("pending_profile") if isinstance(state.get("pending_profile"), str) else None
    active_profile = profiles.get(active_id) if active_id else None
    pending_profile = profiles.get(pending_id) if pending_id else None
    unknown_profile = active_id if active_id and active_profile is None else None

    if active_profile is None and unknown_profile is None:
        for candidate_id in sorted(profiles):
            if profile_is_active(profiles[candidate_id], live):
                active_id = candidate_id
                active_profile = profiles[candidate_id]
                break

    active = bool(active_profile) and profile_is_active(active_profile, live)
    mixed = False
    if active_profile and not active:
        mixed = profile_matches_partially(active_profile, live)

    reboot_required = False
    if (
        state.get("pending_reboot") is True
        and state.get("applied_boot_id") == live.boot_id
        and pending_id
    ):
        reboot_required = pending_profile is None or not profile_is_active(pending_profile, live)

    return {
        "profile": None if unknown_profile else active_id,
        "unknown_profile": unknown_profile,
        "pending_profile": pending_id,
        "active": active,
        "mixed": mixed,
        "reboot_required": reboot_required,
        "uma_mb": live.uma_mb,
        "vram_bytes": live.vram_bytes,
        "gtt_bytes": live.gtt_bytes,
        "ttm_pages_limit": live.ttm_pages_limit,
        "ttm_page_pool_size": live.ttm_page_pool_size,
        "kernel_params": {
            key: live.kernel_cmdline[key]
            for key in MANAGED_PARAM_KEYS
            if key in live.kernel_cmdline
        },
        "zram_bytes": live.zram_bytes,
        "zram_active": live.zram_active,
        "zswap_enabled": live.zswap_enabled,
        "zswap_compressor": live.zswap_compressor,
        "zswap_max_pool_percent": live.zswap_max_pool_percent,
        "zswap_shrinker_enabled": live.zswap_shrinker_enabled,
        "swappiness": live.swappiness,
        "compaction_proactiveness": live.compaction_proactiveness,
        "watermark_scale_factor": live.watermark_scale_factor,
        "bc250memcfg": live.bc250memcfg_path is not None,
        "bc250memcfg_path": live.bc250memcfg_path,
        "boot_id": live.boot_id,
        "mem_total_bytes": live.mem_total_bytes,
        "disk_swap_bytes": live.disk_swap_bytes,
        "disk_swap_paths": dict(live.disk_swap_paths),
        "profiles": sorted(profiles),
        "checks": checks,
    }


def status_text(status: Dict[str, Any]) -> str:
    """Render a human readable status summary."""

    lines: List[str] = []
    lines.append(f"Profile: {status.get('profile') or 'none'}")
    if status.get("pending_profile"):
        lines.append(f"Pending profile: {status['pending_profile']}")
    lines.append(f"Active: {'yes' if status.get('active') else 'no'}")
    if status.get("mixed"):
        lines.append("State: partially applied")
    if status.get("reboot_required"):
        lines.append("Reboot required: yes")
    lines.append("")
    lines.append(f"UMA: {status.get('uma_mb')} MB")
    lines.append(f"VRAM: {status.get('vram_bytes')} bytes")
    lines.append(f"GTT: {status.get('gtt_bytes')} bytes")
    lines.append(f"ttm.pages_limit: {status.get('ttm_pages_limit')}")
    lines.append(f"ttm.page_pool_size: {status.get('ttm_page_pool_size')}")
    lines.append(f"zram: {status.get('zram_bytes')} bytes (active: {status.get('zram_active')})")
    lines.append(f"disk swap: {status.get('disk_swap_bytes')} bytes")
    lines.append(
        "zswap: enabled={} compressor={} max_pool_percent={} shrinker_enabled={}".format(
            status.get("zswap_enabled"),
            status.get("zswap_compressor"),
            status.get("zswap_max_pool_percent"),
            status.get("zswap_shrinker_enabled"),
        )
    )
    lines.append(f"vm.swappiness: {status.get('swappiness')}")
    lines.append(f"vm.compaction_proactiveness: {status.get('compaction_proactiveness')}")
    lines.append(f"vm.watermark_scale_factor: {status.get('watermark_scale_factor')}")
    lines.append(f"bc250memcfg: {status.get('bc250memcfg_path') or 'not found'}")
    return "\n".join(lines)


def is_ignored_process(name: str) -> bool:
    return any(fnmatch.fnmatch(name, pattern) for pattern in IGNORED_PROCESS_PATTERNS)


def scan_running_apps(exclude_pids: Optional[Iterable[int]] = None) -> List[Dict[str, Any]]:
    """Best-effort scan for launchers that must not be interrupted.

    Looks at ``/proc/<pid>/comm``, the executable name and the first two
    ``cmdline`` entries. Interpreter wrappers are matched as well, so a
    ``python3 -m faugus.launcher`` process is detected.
    """

    import fnmatch

    excluded = set(exclude_pids or ())
    excluded.add(os.getpid())
    excluded.update(_ancestor_pids(os.getpid()))

    hits: List[Dict[str, Any]] = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        pid = int(entry)
        if pid in excluded:
            continue
        if _proc_state(pid) in ("Z", "X", "x"):
            continue
        names: List[str] = []
        comm = read_text(f"/proc/{pid}/comm")
        if comm:
            names.append(comm.strip())
        exe = os.path.realpath(f"/proc/{pid}/exe") if os.path.exists(f"/proc/{pid}/exe") else ""
        if exe:
            names.append(os.path.basename(exe))
        cmdline = read_text(f"/proc/{pid}/cmdline") or ""
        argv = [part for part in cmdline.split("\0") if part]
        for token in argv[:2]:
            names.append(os.path.basename(token))
        if not names:
            continue
        if any(is_ignored_process(name) for name in names):
            continue
        is_interpreter = any(
            fnmatch.fnmatch(name, pattern)
            for name in names
            for pattern in INTERPRETER_PATTERNS
        )
        matched: Optional[str] = None
        for name in names:
            for pattern in LAUNCHER_PATTERNS:
                if fnmatch.fnmatch(name, pattern):
                    matched = name
                    break
            if matched:
                break
        if matched is None and is_interpreter:
            for token in argv:
                base = os.path.basename(token)
                for pattern in LAUNCHER_PATTERNS:
                    if fnmatch.fnmatch(base, pattern):
                        matched = base
                        break
                if matched:
                    break
        if matched:
            hits.append({"pid": pid, "name": matched, "cmdline": " ".join(argv)[:200]})
    return hits


def _ancestor_pids(pid: int) -> List[int]:
    chain: List[int] = []
    current = pid
    while True:
        try:
            with open(f"/proc/{current}/stat", "r", encoding="utf-8") as handle:
                data = handle.read()
        except OSError:
            break
        after = data[data.rfind(")") + 1 :].split()
        if len(after) < 2:
            break
        parent = after[1]
        if parent in ("0", "") or int(parent) == current:
            break
        chain.append(int(parent))
        current = int(parent)
    return chain
