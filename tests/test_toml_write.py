"""TOML writer tests."""

import tomllib

from common import profiles as P
from common import toml_write as W


def test_round_trip_preserves_values():
    data = {
        "id": "custom-2",
        "label": "Custom 2",
        "description": "A description",
        "uma_mb": 512,
        "kernel_params": {"ttm.pages_limit": 2097152, "ttm.page_pool_size": 2097152},
        "zram": {"mode": "percent", "percent": 75, "cap_mb": 16384},
        "swappiness": 10,
        "compaction_proactiveness": 100,
        "watermark_scale_factor": 1000,
    }
    text = W.dump_profile(data)
    parsed = tomllib.loads(text)
    assert parsed["id"] == "custom-2"
    assert parsed["kernel_params"]["ttm.pages_limit"] == 2097152
    assert parsed["zram"]["mode"] == "percent"
    profile = P.validate_profile(parsed)
    assert profile.uma_mb == 512
    assert profile.swappiness == 10


def test_special_characters_are_escaped():
    data = {
        "id": "custom-3",
        "label": 'quote " backslash \\ tab\t newline\n bell\x07',
        "description": "ctrl\x01",
        "uma_mb": 8192,
        "kernel_params": {},
        "zram": {"mode": "ram"},
        "swappiness": 150,
        "compaction_proactiveness": 0,
        "watermark_scale_factor": 10,
    }
    text = W.dump_profile(data)
    parsed = tomllib.loads(text)
    assert parsed["label"] == data["label"]
    assert parsed["description"] == "ctrl\x01"
    assert "\x07" not in text
    assert "\x01" not in text


def test_kernel_params_are_quoted_keys():
    text = W.dump_profile(
        {
            "id": "custom-4",
            "label": "",
            "description": "",
            "uma_mb": 8192,
            "kernel_params": {"ttm.pages_limit": 1024},
            "zram": {"mode": "ram"},
            "swappiness": 150,
            "compaction_proactiveness": 0,
            "watermark_scale_factor": 10,
        }
    )
    parsed = tomllib.loads(text)
    assert parsed["kernel_params"] == {"ttm.pages_limit": 1024}
    assert '"ttm.pages_limit"' in text


def test_grub_dropin_only_contains_integers():
    text = W.dump_grub_dropin({"ttm.pages_limit": 3145728, "amdgpu.sched_policy": 2})
    assert text.startswith('GRUB_CMDLINE_LINUX_DEFAULT="$GRUB_CMDLINE_LINUX_DEFAULT ')
    assert "ttm.pages_limit=3145728" in text
    assert "amdgpu.sched_policy=2" in text
    body = text.split('"$GRUB_CMDLINE_LINUX_DEFAULT', 1)[1].rstrip('"\n')
    for character in ("`", ";", "'", "$(", "&&"):
        assert character not in body
    for token in body.split():
        key, _, value = token.partition("=")
        assert key
        assert value.isdigit()


def test_empty_grub_dropin():
    assert W.dump_grub_dropin({}) == ""


def test_grub_dropin_zram_none_and_zswap():
    text = W.dump_grub_dropin(
        {"ttm.pages_limit": 3670016},
        zram={"mode": "none"},
        zswap={
            "enabled": 1,
            "compressor": "zstd",
            "max_pool_percent": 25,
            "shrinker_enabled": 1,
        },
    )
    assert "systemd.zram=0" in text
    assert "ttm.pages_limit=3670016" in text
    assert "zswap.enabled=1" in text
    assert "zswap.compressor=zstd" in text
    assert "zswap.max_pool_percent=25" in text
    assert "zswap.shrinker_enabled=1" in text


def test_grub_dropin_no_zswap_tokens_when_disabled():
    text = W.dump_grub_dropin(
        {"ttm.pages_limit": 1},
        zram={"mode": "ram"},
        zswap={"enabled": 0, "compressor": "zstd"},
    )
    assert "systemd.zram" not in text
    assert "zswap" not in text


def test_zram_dropin_variants():
    assert W.dump_zram_dropin({"mode": "ram"}) == ""
    assert W.dump_zram_dropin({"mode": "none"}) == ""
    percent = W.dump_zram_dropin({"mode": "percent", "percent": 75, "cap_mb": 16384})
    assert percent.startswith("[zram0]")
    assert "zram-size" in percent
    fixed = W.dump_zram_dropin({"mode": "fixed", "mb": 4096})
    assert "zram-size = 4096" in fixed


def test_dump_profile_emits_zswap_table():
    text = W.dump_profile(
        {
            "id": "ps5",
            "label": "PS5",
            "description": "",
            "uma_mb": 512,
            "kernel_params": {},
            "zram": {"mode": "none"},
            "zswap": {
                "enabled": 1,
                "compressor": "zstd",
                "max_pool_percent": 25,
                "shrinker_enabled": 1,
            },
            "swappiness": 100,
            "compaction_proactiveness": 100,
            "watermark_scale_factor": 1000,
        }
    )
    parsed = tomllib.loads(text)
    assert parsed["zram"] == {"mode": "none"}
    assert parsed["zswap"]["enabled"] == 1
    assert parsed["zswap"]["compressor"] == "zstd"
    assert parsed["zswap"]["max_pool_percent"] == 25
    assert parsed["zswap"]["shrinker_enabled"] == 1


def test_sysctl_and_udev_generators():
    text = W.dump_sysctl_dropin(
        {"swappiness": 10, "compaction_proactiveness": 100, "watermark_scale_factor": 1000}
    )
    assert "vm.swappiness = 10" in text
    assert "vm.compaction_proactiveness = 100" in text
    assert "vm.watermark_scale_factor = 1000" in text
    rule = W.dump_udev_rule(10)
    assert 'KERNEL=="zram0"' in rule
    assert 'ATTR{initstate}=="1"' in rule
    assert 'SYSCTL{vm.swappiness}="10"' in rule


def test_dump_profile_emits_disk_swap_table():
    text = W.dump_profile(
        {
            "id": "ps5",
            "label": "PS5",
            "description": "",
            "uma_mb": 512,
            "kernel_params": {},
            "zram": {"mode": "none"},
            "swappiness": 100,
            "compaction_proactiveness": 100,
            "watermark_scale_factor": 10,
            "disk_swap": {"enabled": True, "size_mb": 16384},
        }
    )
    parsed = tomllib.loads(text)
    assert parsed["disk_swap"] == {"enabled": True, "size_mb": 16384}
    assert "[disk_swap]" in text
