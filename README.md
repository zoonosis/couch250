# Couch 250

Memory profile switcher and couch launcher for the AMD BC-250 (CachyOS,
`linux-cachyos-bc250`).

One application switches the whole memory layout of the board between ready made
profiles: the UMA carve-out, the TTM GTT window, the compressed memory device
(zram or zswap), an optional disk swapfile and the memory related sysctls. Every
switch is backed up first and can be undone.

The Launch page starts and stops the usual couch launchers (Faugus, Steam Big
Picture, Heroic, the Epic Games Launcher AppImage, Lichii and Kyty) and provides
Exit and Shutdown cards. It does not touch the CU count, the SMU governor, the
ACPI override, the boot loader outside the managed kernel parameters, or
anything else on the system.

The interface is built for a controller (DualSense) but works with a mouse and
keyboard as well.

---

## 1. Requirements

| Requirement | Notes |
|---|---|
| `bc250memcfg` | External tool that writes the UMA size into the CMOS. Not shipped: build it manually (see below). |
| `python` (3.11+) | `tomllib` is used, so 3.11 or newer is needed. |
| `python-pyqt6` | Graphical interface. |
| `python-evdev` | Optional: enables the DualSense controller input. |
| `polkit` | Authorises the privileged helper (via `pkexec`). |
| `grub` | `grub-mkconfig` and `grub-script-check` are used to rebuild and verify the boot entries. |
| `zram-generator` | Applies the zram size drop-in. |

Optional, only for specific features:

| Package | Enables |
|---|---|
| `kytyps5-native-git` | The Kyty (PS5) card and gaming session. |
| `gamescope` | The fullscreen Kyty session. |
| `EpicGamesLauncher*.AppImage` | The Epic Games Launcher card. The official AppImage is auto-detected in `~/Applications`, `~/Desktop` or `~/Downloads` (newest wins); Settings can point at a specific file. |
| `steam`, `heroic`, `faugus-launcher`, `lichii-bc250` | Their Launch cards (each card is `NOT INSTALLED` without the program on `PATH`). |

### Building `bc250memcfg` manually

`bc250memcfg` is not part of any repository, so it has to be built from source
once:

```sh
git clone https://github.com/fanoush/bc250_memcfg.git
cd bc250_memcfg
make
sudo install -Dm755 bc250memcfg /usr/local/bin/bc250memcfg
```

The allocator looks for it in this order: `/usr/bin/bc250memcfg`,
`/usr/local/bin/bc250memcfg`, then `bc250memcfg` from `PATH`. The resolved path
is shown on the Status page. If the tool is missing, every profile switch is
refused before anything is written.

---

## 2. Installation

### From the package repository

Add to `/etc/pacman.conf`:

```ini
[couch250]
SigLevel = Optional TrustAll
Server = https://zoonosis.github.io/couch250/x86_64
```

Then install and update with:

```sh
sudo pacman -Syu couch250   # first install
sudo pacman -Syu           # updates from now on
```

### From source

```sh
git clone https://github.com/zoonosis/couch250.git couch250
cd couch250
makepkg -si
```

### Group membership (required for passwordless polkit actions)

```sh
sudo usermod -aG couch250 "$USER"
```

Log out and back in afterwards - the new group only takes effect with a new
session. Without the group membership the helper still works, but polkit asks
for the password every time.

Verify:

```sh
id -nG | tr ' ' '\n' | grep couch250
couch250-ctl selftest
```

---

## 3. Usage

### Graphical interface

```sh
couch250 [--show] [--page=<name>] [--profile=<id>] [--version]
```

`--page` opens a page directly (`launch`, `profiles`, `status`, `health`,
`settings`, `help`); `--profile` applies a profile once the app has loaded its
profile list. A second start of the app (same socket name) raises the running
window instead of opening a new copy, forwarding the requested page.

Pages:

* **Launch** - start or close Faugus, Steam Big Picture, Heroic, the Epic
  Games Launcher, Lichii and Kyty, or use the Exit/Shutdown cards. Missing
  launchers are shown as `NOT INSTALLED`. Cards can be hidden or reordered in
  Settings. The Epic card runs the official `EpicGamesLauncher*.AppImage`,
  auto-detected in `~/Applications`, `~/Desktop` and `~/Downloads` (newest
  wins); Settings can point it at a specific file. The Share+Options controller
  chord opens this page once the chord has been adopted (see below).
* **Profiles** - pick a profile, create or edit custom ones. The badge shows
  `ACTIVE` or `Pending restart`.
* **Status** - the live values in plain language, with a raw details view.
* **Health** - every detected problem and the matching repair action
  (re-apply, delete, restore the last backup, restart, reinstall).
* **Settings** - appearance (follow the desktop, dark, light), fullscreen,
  hint bar, auto refresh, Launch page card visibility and order, the Epic
  AppImage location, importing and exporting custom profiles, restoring the
  recommended settings (the gaming profile), and the PS5 games folder.
* **Help** - mode summaries and the controller map.

### Command line

The CLI runs the unprivileged reads itself and sends the privileged actions
through `pkexec`:

```sh
couch250-ctl status [--json]
couch250-ctl list-profiles [--json]
couch250-ctl selftest
couch250-ctl apply <id> [--reboot] [--force] [--reapply]
couch250-ctl restore [--reboot]
couch250-ctl install-profile [--replace] [<file>|-]
couch250-ctl delete-profile <id>
couch250-ctl reboot
couch250-ctl poweroff
couch250-ctl session start <title id> <folder>
couch250-ctl session stop
couch250-ctl session status
couch250-ctl adopt-chord
couch250-ctl release-chord
```

`adopt-chord` points the DualSense Share+Options chord at
`couch250 --show --page=launch` (it patches
`~/.local/bin/dualsense-chord-daemon` and restarts
`dualsense-chord.service`, after backing the original up under
`~/.config/couch250/chord-backup/`). `release-chord` restores the original
daemon from the newest clean backup. The old fuzzel/rofi menu launcher is left
on disk as a rollback path but is no longer referenced by the active chord.

`install-profile` reads the profile from standard input when no file is given
(or when the file is `-`), so the GUI never needs a temporary file.

`--force` skips the "a game or emulator is running" check. It does not skip
the configuration conflict check.

`session start` runs Kyty inside a fullscreen gamescope session on TTY 7
(`kyty-game@<user>.service`), hiding the desktop; leaving the session brings the
display manager back and reopens the Launch page. The GUI starts the same
session from the Kyty card after picking a game.

---

## 4. Profiles

Three profiles ship built in:

| Setting | `gaming` | `lichii` | `ps5` |
|---|---|---|---|
| Label | Gaming / desktop | Switch 2 / Lichii | PS5 / Kyty |
| UMA | 8192 MB | 512 MB | 512 MB |
| `ttm.pages_limit` | - | 3145728 | 3670016 |
| `ttm.page_pool_size` | - | 3145728 | 3670016 |
| `amdgpu.sched_policy` | - | - | 2 |
| `amdgpu.vm_update_mode` | - | - | 0 |
| `amdgpu.cwsr_enable` | - | - | 0 |
| `amdgpu.bc250_gfx_eop_events` | - | - | 2 |
| `amdgpu.bc250_cc_write_mode` | - | - | 3 |
| zram | size = RAM | 75 % of RAM, max 16 GiB | off (`systemd.zram=0`) |
| zswap | - | - | zstd, 25 % pool, shrinker off |
| disk swap | - | - | 16 GiB (`/swap/swapfile`) |
| `vm.swappiness` | 150 | 10 | 100 |
| `vm.compaction_proactiveness` | 0 | 100 | 100 |
| `vm.watermark_scale_factor` | 10 | 1000 | 10 |

"UMA", the TTM window and the other managed kernel parameters are written as a
GRUB drop-in (`/etc/default/grub.d/90-couch250.cfg`) and need a reboot;
zram, zswap, the disk swapfile and the sysctls are applied live. The UMA
carve-out itself is stored in the CMOS by `bc250memcfg`.

The built-in ids `gaming`, `lichii` and `ps5` are reserved: they cannot be
overwritten or deleted.

### Custom profiles

Custom profiles are stored in `/etc/couch250/profiles.d/<id>.toml` and use
the same schema:

```toml
id = "custom-1"
label = "Custom"
description = ""
uma_mb = 8192
swappiness = 150
compaction_proactiveness = 0
watermark_scale_factor = 10

[kernel_params]
"ttm.pages_limit" = 2097152
"ttm.page_pool_size" = 2097152

[zram]
mode = "percent"
percent = 75
cap_mb = 16384

[zswap]
enabled = 1
compressor = "zstd"
max_pool_percent = 25
shrinker_enabled = 0

[disk_swap]
enabled = true
size_mb = 16384
```

The GUI editor exposes the id, name and description as text fields and every
other value as a list or a stepper, so a profile can be created with a
controller.

Notes:

* The kernel parameter keys must be quoted, otherwise TOML reads them as nested
  tables.
* Only the seven managed parameters are accepted: `ttm.pages_limit`,
  `ttm.page_pool_size`, `amdgpu.sched_policy`, `amdgpu.vm_update_mode`,
  `amdgpu.cwsr_enable`, `amdgpu.bc250_gfx_eop_events`,
  `amdgpu.bc250_cc_write_mode`. Anything else is rejected.
* zram modes are `ram` (size of RAM), `none`, `percent` (with optional
  `cap_mb`) and `fixed` (`mb`, 64..65536).
* `[zswap]` is optional. `enabled` is required when the table is present
  (0 or 1); `compressor` must be one of the kernel's built-in compressors
  (`zstd` is the default), `max_pool_percent` is 1..100 and `shrinker_enabled`
  is 0 or 1.
* `disk_swap` is optional. When `enabled = true` the helper creates
  `/swap/swapfile` (default 16384 MB, allowed 64..262144), formats it for the
  filesystem, runs `swapon`, and adds a marked entry to `/etc/fstab`. Profiles
  without a `[disk_swap]` table (including `gaming` and `lichii`) disable it:
  the helper swaps the file off and removes the marked `fstab` entry. The
  existing `fstab` is backed up before every switch.
* `uma_mb` must be one of 256, 512, 1024, 3072, 4096, 6144, 8192, 10240,
  12288. `2048` does not boot.
* `ttm.pages_limit = 0` is rejected: the kernel computes a non zero default
  itself. Leave the parameter out to keep the kernel default.

---

## 5. Files

### Managed by the package (pacman owns them)

```
/usr/bin/couch250
/usr/bin/couch250-ctl
/usr/lib/couch250/couch250-helper
/usr/lib/couch250/{app,common}/
/usr/lib/couch250/kyty-couch.sh
/usr/lib/couch250/kyty-session-return.sh
/usr/lib/couch250/kyty-return-check.sh
/usr/lib/systemd/system/kyty-game@.service
/usr/share/couch250/profiles/{gaming,lichii,ps5}.toml
/usr/share/applications/couch250.desktop
/usr/share/icons/hicolor/*/apps/couch250.png
/usr/share/polkit-1/rules.d/49-couch250.rules
/usr/lib/sysusers.d/couch250.conf
/usr/lib/tmpfiles.d/couch250.conf
/etc/xdg/autostart/kyty-return.desktop
```

### Written at runtime (never touched by pacman)

```
/etc/couch250/profiles.d/*.toml
/etc/default/grub.d/90-couch250.cfg
/etc/systemd/zram-generator.conf.d/90-couch250.conf
/etc/sysctl.d/99-zz-couch250.conf
/etc/udev/rules.d/99-couch250-zram.rules
/etc/systemd/system/couch250-sysctl.service   (fallback sysctl re-apply)
/etc/fstab (only the marked couch250 disk swap block)
/swap/swapfile (only when a profile enables disk swap)
/var/lib/couch250/state.json
/var/lib/couch250/backups/<timestamp>/
/run/kyty-game/ (gaming session target + return flag)
~/.config/couch250/settings.json
~/.config/couch250/kyty-games/   (per-game Kyty settings)
~/.config/couch250/kyty-backups/
~/.config/couch250/chord-launcher
~/.config/couch250/chord-backup/
~/.local/bin/dualsense-chord-daemon (patched by adopt-chord)
```

### Polkit rule

Members of the `couch250` group may run the helper without a password when
the session is local and active. Everyone else gets the normal password
prompt.

---

## 6. Recovery

1. **Boots, but the memory layout is wrong or the system thrashes**

   ```sh
   couch250-ctl restore
   couch250-ctl apply gaming --reboot
   ```

2. **Does not boot (kernel parameters)**

   Press `e` in GRUB, remove the managed parameters (`ttm.pages_limit`,
   `ttm.page_pool_size`, `amdgpu.sched_policy`, `amdgpu.vm_update_mode`,
   `amdgpu.cwsr_enable`, `amdgpu.bc250_gfx_eop_events`,
   `amdgpu.bc250_cc_write_mode`, `systemd.zram`, `zswap.*`) from the `linux`
   line. Keep every other flag, including the ACPI override initrd. Boot, then
   clean up:

   ```sh
   sudo rm -f /etc/default/grub.d/90-couch250.cfg \
     /etc/systemd/zram-generator.conf.d/90-couch250.conf \
     /etc/sysctl.d/99-zz-couch250.conf \
     /etc/udev/rules.d/99-couch250-zram.rules \
     /etc/systemd/system/couch250-sysctl.service
   sudo /usr/local/bin/bc250memcfg UMA_SIZE 8192
   sudo /usr/bin/grub-mkconfig -o /boot/grub/grub.cfg
   sudo /usr/bin/grub-script-check /boot/grub/grub.cfg
   sudo /usr/bin/udevadm control --reload-rules
   sudo /usr/bin/sysctl --system
   sudo reboot
   ```

3. **Does not POST (UMA carve-out)**

   Set the UMA size back to 8192 in the modded BIOS menu or clear the CMOS.

4. **A switch was interrupted**

   The helper restores every file it touched before it exits, so the system
   keeps the previous configuration. The Health page shows what is still
   inconsistent; "Re-apply profile" rewrites the drop-ins.

---

## 7. Uninstall

```sh
sudo pacman -Rns couch250
```

The package prints the paths that were deliberately kept. Remove them with:

```sh
sudo rm -rf /etc/couch250 /var/lib/couch250
```

---

## 8. Development

```sh
python3 -m compileall couch250/app couch250/common couch250/helper
python3 tests/run_tests.py          # bundled runner, no extra packages needed
pytest tests/                       # if python-pytest is installed
makepkg -C && makepkg -si
namcap PKGBUILD
pacman -Qkk couch250
```

The helper runs with `python3 -I` and uses the standard library only. The
`common` package is shared by the helper, the CLI and the GUI, so the
validation rules can never drift apart.

The app mark uses the Phosphor "couch" glyph (Phosphor Icons, MIT). After
changing `brand_pixmap()`, regenerate the packaged hicolor set with:

```sh
python3 couch250/scripts/generate-icons.py
```
