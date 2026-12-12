"""Minimal, strict TOML writer for profiles.

Produces output that round-trips through :func:`tomllib.loads` and never emits
raw control characters, quotes or backslashes inside strings.
"""

from __future__ import annotations

import tomllib
from typing import Any, Dict, Iterable, List, Mapping

_ESCAPES = {
    "\\": "\\\\",
    '"': '\\"',
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def escape_string(value: str) -> str:
    """Escape *value* for use inside a TOML basic string."""

    out: List[str] = []
    for char in value:
        if char in _ESCAPES:
            out.append(_ESCAPES[char])
        elif ord(char) < 0x20 or ord(char) == 0x7F:
            out.append("\\u%04X" % ord(char))
        else:
            out.append(char)
    return '"' + "".join(out) + '"'


def _fmt_int(value: int) -> str:
    return str(int(value))


def _fmt_value(value: Any) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        return _fmt_int(value)
    if isinstance(value, str):
        return escape_string(value)
    raise TypeError(f"unsupported TOML value type: {type(value).__name__}")


def _fmt_table(name: str, mapping: Mapping[str, Any]) -> str:
    lines = [f"[{name}]"]
    for key, value in mapping.items():
        lines.append(f"{key} = {_fmt_value(value)}")
    return "\n".join(lines)


def dump_profile(data: Mapping[str, Any]) -> str:
    """Serialise a profile mapping to TOML text.

    The result is validated by parsing it back with :func:`tomllib.loads`.
    """

    lines: List[str] = []
    lines.append(f"id = {_fmt_value(data['id'])}")
    lines.append(f"label = {_fmt_value(data.get('label', ''))}")
    lines.append(f"description = {_fmt_value(data.get('description', ''))}")
    lines.append(f"uma_mb = {_fmt_value(data['uma_mb'])}")
    lines.append(f"swappiness = {_fmt_value(data['swappiness'])}")
    lines.append(f"compaction_proactiveness = {_fmt_value(data['compaction_proactiveness'])}")
    lines.append(f"watermark_scale_factor = {_fmt_value(data['watermark_scale_factor'])}")

    kernel_params: Mapping[str, Any] = data.get("kernel_params") or {}
    lines.append("")
    lines.append("[kernel_params]")
    for key in sorted(kernel_params):
        lines.append("%s = %s" % (escape_string(key), _fmt_value(kernel_params[key])))

    zram: Mapping[str, Any] = data.get("zram") or {"mode": "ram"}
    lines.append("")
    lines.append("[zram]")
    for key in ("mode", "percent", "cap_mb", "mb"):
        if key in zram:
            lines.append(f"{key} = {_fmt_value(zram[key])}")

    zswap: Mapping[str, Any] = data.get("zswap") or {}
    if zswap:
        lines.append("")
        lines.append("[zswap]")
        for key in ("enabled", "compressor", "max_pool_percent", "shrinker_enabled"):
            if key in zswap:
                lines.append(f"{key} = {_fmt_value(zswap[key])}")

    disk_swap: Mapping[str, Any] = data.get("disk_swap") or {}
    if disk_swap:
        lines.append("")
        lines.append("[disk_swap]")
        for key in ("enabled", "size_mb"):
            if key in disk_swap:
                lines.append(f"{key} = {_fmt_value(disk_swap[key])}")

    text = "\n".join(lines) + "\n"
    tomllib.loads(text)
    return text


def dump_grub_dropin(
    kernel_params: Mapping[str, int],
    *,
    zram: Mapping[str, Any] | None = None,
    zswap: Mapping[str, Any] | None = None,
) -> str:
    """Generate the GRUB drop-in body for the managed kernel parameters."""

    tokens = [f"{key}={int(value)}" for key, value in sorted(kernel_params.items())]
    zram = zram or {}
    if zram.get("mode") == "none":
        tokens.append("systemd.zram=0")
    zswap = zswap or {}
    if zswap.get("enabled"):
        tokens.append("zswap.enabled=1")
        tokens.append("zswap.compressor=%s" % zswap.get("compressor", "zstd"))
        tokens.append("zswap.max_pool_percent=%d" % int(zswap.get("max_pool_percent", 20)))
        tokens.append("zswap.shrinker_enabled=%d" % int(zswap.get("shrinker_enabled", 1)))
    if not tokens:
        return ""
    pairs = " ".join(tokens)
    return f'GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT {pairs}"\n'


def dump_zram_dropin(zram: Mapping[str, Any]) -> str:
    """Generate the zram-generator drop-in body, or an empty string when disabled."""

    mode = zram.get("mode", "ram")
    if mode in ("ram", "none"):
        return ""
    if mode == "percent":
        percent = int(zram["percent"])
        cap = int(zram.get("cap_mb", 0) or 0)
        if cap:
            size = f"min(ram * {percent} / 100, {cap})"
        else:
            size = f"ram * {percent} / 100"
    else:
        size = str(int(zram["mb"]))
    return f"[zram0]\nzram-size = {size}\n"


def dump_sysctl_dropin(profile: Mapping[str, Any]) -> str:
    """Generate the sysctl drop-in body."""

    lines = [
        f"vm.swappiness = {int(profile['swappiness'])}",
        f"vm.compaction_proactiveness = {int(profile['compaction_proactiveness'])}",
        f"vm.watermark_scale_factor = {int(profile['watermark_scale_factor'])}",
    ]
    return "\n".join(lines) + "\n"


def dump_udev_rule(swappiness: int) -> str:
    """Generate the udev rule that pins ``vm.swappiness`` on zram0."""

    return (
        'ACTION=="change", KERNEL=="zram0", ATTR{initstate}=="1", '
        f'SYSCTL{{vm.swappiness}}="{int(swappiness)}"\n'
    )


def dump_sysctl_fallback_service() -> str:
    """Generate the fallback systemd unit that re-applies the sysctls after zram setup."""

    return (
        "[Unit]\n"
        "Description=Re-apply couch250 sysctls after zram0 setup\n"
        "After=systemd-zram-setup@zram0.service\n"
        "Requires=systemd-zram-setup@zram0.service\n"
        "\n"
        "[Service]\n"
        "Type=oneshot\n"
        "RemainAfterExit=yes\n"
        "ExecStart=/usr/bin/sysctl --system\n"
        "\n"
        "[Install]\n"
        "WantedBy=multi-user.target\n"
    )


def iter_lines(text: str) -> Iterable[str]:
    for line in text.splitlines():
        if line.strip():
            yield line
