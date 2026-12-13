"""Status collection, matching and grub parsing tests."""

import json
import os

import pytest

from common import profiles as P
from common import status as S

SAMPLE_GRUB = """
menuentry 'Arch Linux' --class arch --id gnu-linux {
\tlinux /boot/vmlinuz-linux-cachyos-bc250 root=UUID=abc rw quiet mitigations=off
\tinitrd /boot/initramfs-linux-cachyos-bc250.img
}
submenu 'Advanced options for GNU/Linux' {
menuentry 'Arch Linux, with Linux linux-cachyos-bc250' --class arch --id gnu-linux-advanced {
\tlinux /boot/vmlinuz-linux-cachyos-bc250 root=UUID=abc rw ttm.pages_limit=3145728
\tinitrd /boot/initramfs-linux-cachyos-bc250.img
}
menuentry 'Arch Linux, with Linux linux-cachyos-bc250 (recovery mode)' --class arch {
\tlinux /boot/vmlinuz-linux-cachyos-bc250 root=UUID=abc rw single
}
}
"""


def make_live(**overrides):
    live = S.LiveState()
    live.kernel_cmdline = {"root": "UUID=abc", "quiet": ""}
    live.uma_mb = 8192
    live.vram_bytes = 8192 * 1024 * 1024
    live.gtt_bytes = 4012453888
    live.ttm_pages_limit = 979603
    live.ttm_page_pool_size = 0
    live.swappiness = 150
    live.compaction_proactiveness = 0
    live.watermark_scale_factor = 10
    live.zram_active = True
    live.zram_bytes = 8024752128
    live.mem_total_bytes = 8024911872
    live.boot_id = "boot-id-1"
    for key, value in overrides.items():
        setattr(live, key, value)
    return live


def test_parse_grub_entries_finds_titles_and_params():
    entries = S.parse_grub_entries(SAMPLE_GRUB)
    assert len(entries) == 3
    assert entries[0]["title"] == "Arch Linux"
    assert entries[1]["title"] == "Arch Linux, with Linux linux-cachyos-bc250"
    params = S.entry_params(entries[1])
    assert params["ttm.pages_limit"] == "3145728"
    assert params["root"] == "UUID=abc"


def test_select_validation_entries_skips_recovery_and_submenu():
    entries = S.parse_grub_entries(SAMPLE_GRUB)
    targets = S.select_validation_entries(entries, "saved")
    titles = [entry["title"] for entry in targets]
    assert "Arch Linux" in titles
    assert "Arch Linux, with Linux linux-cachyos-bc250" in titles
    assert all("recovery mode" not in title for title in titles)


def test_select_validation_entries_numeric_default():
    entries = S.parse_grub_entries(SAMPLE_GRUB)
    targets = S.select_validation_entries(entries, "0")
    assert len(targets) == 1
    assert targets[0]["title"] == "Arch Linux"


def test_parse_grub_default():
    assert S.parse_grub_default('GRUB_DEFAULT="saved"\nGRUB_TIMEOUT=5') == "saved"
    assert S.parse_grub_default("GRUB_DEFAULT=0\n") == "0"
    assert S.parse_grub_default("GRUB_TIMEOUT=5\n") is None


def test_kernel_params_match_requires_exact_set():
    profile = P.Profile(
        id="x",
        label="",
        description="",
        uma_mb=8192,
        kernel_params={"ttm.pages_limit": 3145728},
    )
    cmdline = {"ttm.pages_limit": "3145728"}
    assert S.kernel_params_match(profile.kernel_params, cmdline) is True
    assert S.kernel_params_match(profile.kernel_params, {}) is False
    assert S.kernel_params_match(profile.kernel_params, {"ttm.pages_limit": "1"}) is False
    assert (
        S.kernel_params_match(
            profile.kernel_params, {"ttm.pages_limit": "3145728", "amdgpu.sched_policy": "2"}
        )
        is False
    )
    assert S.kernel_params_match({}, {}) is True
    assert S.kernel_params_match({}, {"amdgpu.sched_policy": "2"}) is False


def test_profile_matches_components():
    profile = P.Profile(
        id="gaming",
        label="",
        description="",
        uma_mb=8192,
        kernel_params={},
        zram={"mode": "ram"},
        swappiness=150,
        compaction_proactiveness=0,
        watermark_scale_factor=10,
    )
    live = make_live()
    components = S.match_profile(profile, live)
    assert all(components.values())
    assert S.profile_is_active(profile, live) is True

    live.swappiness = 10
    assert S.profile_is_active(profile, live) is False
    assert S.profile_matches_partially(profile, live) is True


def test_ttm_matching_only_checks_configured_values():
    profile = P.Profile(
        id="p",
        label="",
        description="",
        uma_mb=8192,
        kernel_params={"ttm.pages_limit": 3145728},
    )
    live = make_live(ttm_pages_limit=3145728)
    assert S.ttm_matches(profile, live) is True
    live.ttm_pages_limit = 979603
    assert S.ttm_matches(profile, live) is False


def test_zram_matching_tolerance():
    live = make_live()
    assert S.zram_matches({"mode": "ram"}, live) is True
    live.zram_bytes = 8024752128 + 8 * 1024 * 1024
    assert S.zram_matches({"mode": "ram"}, live) is True
    live.zram_bytes = 8024752128 - 64 * 1024 * 1024
    assert S.zram_matches({"mode": "ram"}, live) is False
    live.zram_active = False
    assert S.zram_matches({"mode": "ram"}, live) is False


def test_missing_zram_reports_inactive(monkeypatch):
    monkeypatch.setattr(S, "read_zram_size", lambda: (False, None))
    live = S.collect_live()
    assert live.zram_active is False
    assert live.zram_bytes is None


def test_pending_reboot_requires_same_boot_id(tmp_path, monkeypatch):
    paths = S.Paths.default()
    paths.state_file = str(tmp_path / "state.json")
    paths.builtin_profiles_dir = str(tmp_path / "builtin")
    paths.custom_profiles_dir = str(tmp_path / "custom")
    os.makedirs(paths.builtin_profiles_dir, exist_ok=True)
    os.makedirs(paths.custom_profiles_dir, exist_ok=True)
    with open(os.path.join(paths.builtin_profiles_dir, "gaming.toml"), "w", encoding="utf-8") as handle:
        handle.write(
            'id = "gaming"\nlabel = "Gaming"\ndescription = ""\numa_mb = 8192\n'
            'swappiness = 150\ncompaction_proactiveness = 0\nwatermark_scale_factor = 10\n'
            "[kernel_params]\n\n[zram]\nmode = \"ram\"\n"
        )

    live = make_live()
    state = {
        "profile": "gaming",
        "pending_profile": "gaming",
        "pending_reboot": True,
        "applied_boot_id": "boot-id-1",
    }
    with open(paths.state_file, "w", encoding="utf-8") as handle:
        json.dump(state, handle)

    monkeypatch.setattr(S, "collect_live", lambda _paths=None: live)
    status = S.gather_status(paths)
    assert status["reboot_required"] is False

    state["pending_profile"] = "ps5"
    with open(paths.state_file, "w", encoding="utf-8") as handle:
        json.dump(state, handle)
    status = S.gather_status(paths)
    assert status["reboot_required"] is True

    state["applied_boot_id"] = "another-boot"
    with open(paths.state_file, "w", encoding="utf-8") as handle:
        json.dump(state, handle)
    status = S.gather_status(paths)
    assert status["reboot_required"] is False


def test_conflict_scanners(tmp_path):
    paths = S.Paths.default()
    paths.grub_default = str(tmp_path / "grub")
    paths.grub_dropin_dir = str(tmp_path / "grub.d")
    paths.sysctl_dir = str(tmp_path / "sysctl.d")
    paths.sysctl_main = str(tmp_path / "sysctl.conf")
    paths.zram_dropin_dir = str(tmp_path / "zram.d")
    paths.zram_run_dropin_dir = str(tmp_path / "zram.run.d")
    paths.udev_rules_dir = str(tmp_path / "udev.d")
    for directory in (
        paths.grub_dropin_dir,
        paths.sysctl_dir,
        paths.zram_dropin_dir,
        paths.zram_run_dropin_dir,
        paths.udev_rules_dir,
    ):
        os.makedirs(directory, exist_ok=True)

    assert S.grub_conflicts(paths) == []
    assert S.sysctl_conflicts(paths) == []
    assert S.zram_generator_conflicts(paths) == []
    assert S.udev_conflicts(paths) == []

    with open(os.path.join(paths.grub_dropin_dir, "50-other.cfg"), "w", encoding="utf-8") as handle:
        handle.write('GRUB_CMDLINE_LINUX_DEFAULT="ttm.pages_limit=1234"\n')
    with open(os.path.join(paths.sysctl_dir, "99-other.conf"), "w", encoding="utf-8") as handle:
        handle.write("vm.swappiness = 42\n")
    with open(os.path.join(paths.zram_dropin_dir, "10-other.conf"), "w", encoding="utf-8") as handle:
        handle.write("[zram0]\nzram-size = 512\n")
    with open(os.path.join(paths.udev_rules_dir, "10-other.rules"), "w", encoding="utf-8") as handle:
        handle.write('ACTION=="change", KERNEL=="zram0", SYSCTL{vm.swappiness}="99"\n')

    assert S.grub_conflicts(paths)
    assert S.sysctl_conflicts(paths)
    assert S.zram_generator_conflicts(paths)
    assert S.udev_conflicts(paths)


def test_custom_profile_loading_skips_symlinks(tmp_path):
    paths = S.Paths.default()
    paths.custom_profiles_dir = str(tmp_path / "custom")
    os.makedirs(paths.custom_profiles_dir, exist_ok=True)
    body = (
        'id = "custom-9"\nlabel = "Nine"\ndescription = ""\numa_mb = 512\n'
        'swappiness = 10\ncompaction_proactiveness = 100\nwatermark_scale_factor = 1000\n'
        "[kernel_params]\n\n[zram]\nmode = \"ram\"\n"
    )
    with open(os.path.join(paths.custom_profiles_dir, "custom-9.toml"), "w", encoding="utf-8") as handle:
        handle.write(body)
    os.symlink(
        os.path.join(paths.custom_profiles_dir, "custom-9.toml"),
        os.path.join(paths.custom_profiles_dir, "custom-8.toml"),
    )
    profiles = S.load_custom_profiles(paths)
    assert "custom-9" in profiles
    assert "custom-8" not in profiles


def test_running_app_scan_ignores_self():
    hits = S.scan_running_apps()
    assert all(hit["pid"] != os.getpid() for hit in hits)


def test_fresh_install_infers_the_matching_profile(tmp_path, monkeypatch):
    paths = S.Paths.default()
    paths.state_file = str(tmp_path / "state.json")
    paths.builtin_profiles_dir = str(tmp_path / "builtin")
    paths.custom_profiles_dir = str(tmp_path / "custom")
    os.makedirs(paths.builtin_profiles_dir, exist_ok=True)
    os.makedirs(paths.custom_profiles_dir, exist_ok=True)
    with open(os.path.join(paths.builtin_profiles_dir, "gaming.toml"), "w", encoding="utf-8") as handle:
        handle.write(
            'id = "gaming"\nlabel = "Gaming"\ndescription = ""\numa_mb = 8192\n'
            'swappiness = 150\ncompaction_proactiveness = 0\nwatermark_scale_factor = 10\n'
            "[kernel_params]\n\n[zram]\nmode = \"ram\"\n"
        )
    with open(os.path.join(paths.builtin_profiles_dir, "ps5.toml"), "w", encoding="utf-8") as handle:
        handle.write(
            'id = "ps5"\nlabel = "PS5"\ndescription = ""\numa_mb = 512\n'
            'swappiness = 10\ncompaction_proactiveness = 100\nwatermark_scale_factor = 1000\n'
            "[kernel_params]\n\n[zram]\nmode = \"ram\"\n"
        )

    monkeypatch.setattr(S, "collect_live", lambda _paths=None: make_live())
    status = S.gather_status(paths)
    assert status["profile"] == "gaming"
    assert status["active"] is True
    assert status["unknown_profile"] is None


def test_grub_entries_accept_tab_separated_linux_lines():
    text = (
        "menuentry 'CachyOS Linux' --class cachyos $menuentry_id_option 'gnulinux-simple-x' {\n"
        "\tlinux\t/vmlinuz-linux-cachyos-bc250 root=UUID=x rw quiet ttm.pages_limit=3145728\n"
        "\tinitrd\t/intel-ucode.img /initramfs-linux-cachyos-bc250.img\n"
        "}\n"
    )
    entries = S.parse_grub_entries(text)
    local = [entry for entry in entries if S.is_local_entry(entry)]
    assert [entry["title"] for entry in local] == ["CachyOS Linux"]
    assert S.entry_params(local[0])["ttm.pages_limit"] == "3145728"
    assert local[0]["depth"] == 1


def test_zram_none_matching():
    live = make_live()
    live.zram_active = False
    live.zram_bytes = None
    assert S.zram_matches({"mode": "none"}, live) is True
    live.zram_active = True
    live.zram_bytes = 8024752128
    assert S.zram_matches({"mode": "none"}, live) is False


def test_zswap_matching():
    live = make_live(zswap_enabled=0)
    assert S.zswap_matches({}, live) is True
    assert S.zswap_matches({"enabled": 0}, live) is True

    zswap = {
        "enabled": 1,
        "compressor": "zstd",
        "max_pool_percent": 25,
        "shrinker_enabled": 1,
    }
    live.zswap_enabled = 1
    live.zswap_compressor = "zstd"
    live.zswap_max_pool_percent = 25
    live.zswap_shrinker_enabled = 1
    assert S.zswap_matches(zswap, live) is True

    live.zswap_max_pool_percent = 20
    assert S.zswap_matches(zswap, live) is False


def test_cmdline_params_match_zram_none_and_zswap():
    profile = P.Profile(
        id="x",
        label="",
        description="",
        uma_mb=512,
        zram={"mode": "none"},
        zswap={
            "enabled": 1,
            "compressor": "zstd",
            "max_pool_percent": 25,
            "shrinker_enabled": 1,
        },
    )
    cmdline = {
        "systemd.zram": "0",
        "zswap.enabled": "1",
        "zswap.compressor": "zstd",
        "zswap.max_pool_percent": "25",
        "zswap.shrinker_enabled": "1",
    }
    assert S.cmdline_params_match(profile, cmdline) is True
    assert S.cmdline_params_match(profile, {}) is False
    assert S.cmdline_params_match(profile, dict(cmdline, **{"zswap.enabled": "0"})) is False
    assert S.cmdline_params_match(profile, dict(cmdline, **{"systemd.zram": "1"})) is False


def test_is_ignored_process():
    assert S.is_ignored_process("kyty-lodhw") is True
    assert S.is_ignored_process("kyty_emulator") is False
    assert S.is_ignored_process("steam") is False


def test_read_active_swaps_excludes_zram(monkeypatch):
    text = (
        "Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority\n"
        "/dev/zram0                              partition\t8024752\t\t0\t\t100\n"
        "/swap/swapfile                          file\t\t16777212\t\t0\t\t-1\n"
        "/dev/nvme0n1p3                          partition\t8388604\t\t0\t\t-2\n"
    )
    original = S.read_text
    monkeypatch.setattr(
        S, "read_text", lambda path: text if path == "/proc/swaps" else original(path)
    )
    swaps = S.read_active_swaps()
    assert "/dev/zram0" not in swaps
    assert swaps["/swap/swapfile"] == 16777212 * 1024
    assert swaps["/dev/nvme0n1p3"] == 8388604 * 1024
    assert S.read_disk_swap_bytes() == (16777212 + 8388604) * 1024


def test_disk_swap_matches():
    profile = P.Profile(
        id="ps5",
        label="",
        description="",
        uma_mb=512,
        disk_swap={"enabled": True, "size_mb": 16384},
    )
    live = make_live(disk_swap_paths={"/swap/swapfile": 16384 * 1024 * 1024})
    assert S.disk_swap_matches(profile, live) is True
    live.disk_swap_paths = {}
    assert S.disk_swap_matches(profile, live) is False

    off = P.Profile(id="gaming", label="", description="", uma_mb=8192, disk_swap={})
    assert S.disk_swap_matches(off, make_live()) is True
    assert (
        S.disk_swap_matches(off, make_live(disk_swap_paths={"/swap/swapfile": 1024})) is False
    )


def test_fstab_swap_helpers(tmp_path):
    fstab = tmp_path / "fstab"
    fstab.write_text(
        "# comment\nUUID=abc / btrfs defaults 0 0\n"
        "/swap/swapfile none swap defaults 0 0\n"
    )
    paths = S.Paths(fstab=str(fstab))
    on = P.Profile(
        id="ps5", label="", description="", uma_mb=512, disk_swap={"enabled": True}
    )
    off = P.Profile(id="gaming", label="", description="", uma_mb=8192, disk_swap={})
    assert S.fstab_swapfile_present(paths) is True
    assert S.fstab_swap_matches(on, paths) is True
    assert S.fstab_swap_matches(off, paths) is False

    fstab.write_text("UUID=abc / btrfs defaults 0 0\n")
    assert S.fstab_swapfile_present(paths) is False
    assert S.fstab_swap_matches(on, paths) is False
    assert S.fstab_swap_matches(off, paths) is True
