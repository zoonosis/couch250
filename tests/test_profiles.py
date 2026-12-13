"""Profile schema validation tests."""

import pytest

from common import profiles as P


def base_profile(**overrides):
    data = {
        "id": "custom-1",
        "label": "Custom",
        "description": "",
        "uma_mb": 8192,
        "kernel_params": {},
        "zram": {"mode": "ram"},
        "swappiness": 150,
        "compaction_proactiveness": 0,
        "watermark_scale_factor": 10,
    }
    data.update(overrides)
    return data


def test_valid_profile_round_trips():
    profile = P.validate_profile(base_profile())
    assert profile.id == "custom-1"
    assert profile.uma_mb == 8192
    assert profile.zram == {"mode": "ram"}


@pytest.mark.parametrize("uma", [0, 2048, 16384, 3000, -512])
def test_invalid_uma_rejected(uma):
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(uma_mb=uma))


def test_uma_choices_accepted():
    for value in P.UMA_CHOICES:
        assert P.validate_profile(base_profile(uma_mb=value)).uma_mb == value


def test_bool_is_not_an_integer():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(uma_mb=True))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(swappiness=True))


def test_unknown_field_rejected():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(unexpected=1))


def test_unknown_kernel_param_rejected():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"ttm.unknown": 1}))


def test_kernel_param_ranges():
    P.validate_profile(base_profile(kernel_params={"ttm.pages_limit": 1}))
    P.validate_profile(base_profile(kernel_params={"ttm.pages_limit": 4194304}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"ttm.pages_limit": 0}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"ttm.pages_limit": 4194305}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"amdgpu.sched_policy": 3}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"amdgpu.cwsr_enable": 2}))


def test_id_rules():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(id="Custom"))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(id="custom/1"))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(id=""))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(id="_leading"))
    P.validate_profile(base_profile(id="custom-1"))
    P.validate_profile(base_profile(id="a"))
    P.validate_profile(base_profile(id="a" * 32))


def test_builtin_ids_are_reserved():
    with pytest.raises(P.ProfileError):
        P.validate_id("gaming", allow_builtin=False)
    with pytest.raises(P.ProfileError):
        P.validate_id("ps5", allow_builtin=False)
    P.validate_id("gaming", allow_builtin=True)


def test_zram_modes():
    P.validate_profile(base_profile(zram={"mode": "ram"}))
    P.validate_profile(base_profile(zram={"mode": "none"}))
    P.validate_profile(base_profile(zram={"mode": "percent", "percent": 75, "cap_mb": 16384}))
    P.validate_profile(base_profile(zram={"mode": "fixed", "mb": 4096}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zram={"mode": "none", "percent": 50}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zram={"mode": "percent", "percent": 0, "cap_mb": 0}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zram={"mode": "percent", "percent": 101, "cap_mb": 0}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zram={"mode": "fixed", "mb": 32}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zram={"mode": "ram", "percent": 50}))


def test_zswap_table():
    profile = P.validate_profile(
        base_profile(
            zram={"mode": "none"},
            zswap={
                "enabled": 1,
                "compressor": "zstd",
                "max_pool_percent": 25,
                "shrinker_enabled": 1,
            },
        )
    )
    assert profile.zram == {"mode": "none"}
    assert profile.zswap["enabled"] == 1
    assert profile.zswap["compressor"] == "zstd"
    assert profile.zswap["max_pool_percent"] == 25

    assert P.validate_profile(base_profile(zswap={})).zswap == {}
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"compressor": "zstd"}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"enabled": 2}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"enabled": 1, "compressor": "bogus"}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"enabled": 1, "max_pool_percent": 0}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"enabled": 1, "shrinker_enabled": 2}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(zswap={"enabled": 1, "nope": 1}))


def test_profile_dict_round_trips_zswap():
    profile = P.validate_profile(
        base_profile(
            zram={"mode": "none"},
            zswap={"enabled": 1, "compressor": "zstd", "max_pool_percent": 25},
        )
    )
    data = P.profile_to_dict(profile)
    assert data["zswap"]["enabled"] == 1
    rebuilt = P.validate_profile(data)
    assert rebuilt.zswap == profile.zswap
    assert rebuilt.zram == {"mode": "none"}


def test_summary_mentions_zswap():
    profile = P.validate_profile(
        base_profile(
            zram={"mode": "none"},
            zswap={"enabled": 1, "compressor": "zstd", "max_pool_percent": 25},
        )
    )
    summary = profile.summary()
    assert "zram off" in summary
    assert "zswap zstd 25%" in summary


def test_sysctl_ranges():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(swappiness=201))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(compaction_proactiveness=101))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(watermark_scale_factor=3001))


def test_label_and_description_length():
    P.validate_profile(base_profile(label="x" * 64, description="y" * 256))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(label="x" * 65))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(description="y" * 257))


def test_expect_id_mismatch():
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(id="custom-1"), expect_id="custom-2")


def test_disk_swap_validation():
    profile = P.validate_profile(base_profile(disk_swap={"enabled": True, "size_mb": 16384}))
    assert profile.disk_swap == {"enabled": True, "size_mb": 16384}
    assert profile.disk_swap["enabled"] is True
    default = P.validate_profile(base_profile(disk_swap={"enabled": True}))
    assert default.disk_swap["size_mb"] == P.DEFAULT_DISK_SWAP_SIZE_MB
    assert P.validate_profile(base_profile()).disk_swap == {}
    for bad in (
        {"enabled": "yes"},
        {"enabled": 1},
        {"enabled": True, "size_mb": 1},
        {"enabled": True, "size_mb": P.DISK_SWAP_SIZE_MAX_MB + 1},
        {"enabled": True, "nope": 1},
    ):
        with pytest.raises(P.ProfileError):
            P.validate_profile(base_profile(disk_swap=bad))


def test_profile_dict_round_trips_disk_swap():
    profile = P.validate_profile(base_profile(disk_swap={"enabled": True, "size_mb": 16384}))
    data = P.profile_to_dict(profile)
    assert data["disk_swap"] == {"enabled": True, "size_mb": 16384}
    rebuilt = P.validate_profile(data)
    assert rebuilt.disk_swap == profile.disk_swap


def test_cc_write_mode_range():
    P.validate_profile(base_profile(kernel_params={"amdgpu.bc250_cc_write_mode": 0}))
    P.validate_profile(base_profile(kernel_params={"amdgpu.bc250_cc_write_mode": 3}))
    with pytest.raises(P.ProfileError):
        P.validate_profile(base_profile(kernel_params={"amdgpu.bc250_cc_write_mode": 4}))


def test_summary_mentions_disk_swap():
    profile = P.validate_profile(base_profile(disk_swap={"enabled": True, "size_mb": 16384}))
    assert "disk swap 16384 MB" in profile.summary()
