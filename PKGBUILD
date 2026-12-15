# Maintainer: zoonosis <zoonosis@users.noreply.github.com>
pkgname=couch250
pkgver=0.3.0
pkgrel=1
pkgdesc="Memory profile switcher and couch launcher for the AMD BC-250 (UMA, TTM, zram, swappiness)"
arch=('x86_64')
license=('MIT')
depends=('python' 'python-pyqt6' 'python-evdev' 'python-cryptography' 'polkit' 'grub' 'zram-generator')
makedepends=()
optdepends=('kytyps5-native-git: PS5 emulation in the gaming session'
            'gamescope: fullscreen gaming session')
options=('!strip')
install=couch250.install
replaces=('bc250-memory')
conflicts=('bc250-memory')
source=()
build=()

package() {
    install -Dm755 "$startdir"/couch250/bin/couch250 "${pkgdir}/usr/bin/couch250"
    install -Dm755 "$startdir"/couch250/cli/couch250-ctl "${pkgdir}/usr/bin/couch250-ctl"
    install -Dm755 "$startdir"/couch250/helper/couch250-helper \
        "${pkgdir}/usr/lib/couch250/couch250-helper"

    install -d "${pkgdir}/usr/lib/couch250/app/ui"
    install -d "${pkgdir}/usr/lib/couch250/common"

    install -Dm644 "$startdir"/couch250/app/__init__.py "${pkgdir}/usr/lib/couch250/app/__init__.py"
    install -Dm644 "$startdir"/couch250/app/__main__.py "${pkgdir}/usr/lib/couch250/app/__main__.py"
    install -Dm644 "$startdir"/couch250/app/main.py "${pkgdir}/usr/lib/couch250/app/main.py"
    install -Dm644 "$startdir"/couch250/app/controller.py "${pkgdir}/usr/lib/couch250/app/controller.py"
    install -Dm644 "$startdir"/couch250/app/launchers.py "${pkgdir}/usr/lib/couch250/app/launchers.py"
    install -Dm644 "$startdir"/couch250/app/kyty_games.py "${pkgdir}/usr/lib/couch250/app/kyty_games.py"
    install -Dm644 "$startdir"/couch250/app/cheats.py "${pkgdir}/usr/lib/couch250/app/cheats.py"
    install -Dm644 "$startdir"/couch250/app/zarfs.py "${pkgdir}/usr/lib/couch250/app/zarfs.py"
    install -Dm644 "$startdir"/couch250/app/helper_client.py "${pkgdir}/usr/lib/couch250/app/helper_client.py"
    install -Dm644 "$startdir"/couch250/app/settings.py "${pkgdir}/usr/lib/couch250/app/settings.py"
    install -Dm644 "$startdir"/couch250/app/input.py "${pkgdir}/usr/lib/couch250/app/input.py"
    install -Dm644 "$startdir"/couch250/app/libpath.py "${pkgdir}/usr/lib/couch250/app/libpath.py"
    install -Dm644 "$startdir"/couch250/app/singleinstance.py "${pkgdir}/usr/lib/couch250/app/singleinstance.py"
    install -Dm644 "$startdir"/couch250/app/ui/__init__.py "${pkgdir}/usr/lib/couch250/app/ui/__init__.py"
    install -Dm644 "$startdir"/couch250/app/ui/main_window.py "${pkgdir}/usr/lib/couch250/app/ui/main_window.py"
    install -Dm644 "$startdir"/couch250/app/ui/launch_page.py "${pkgdir}/usr/lib/couch250/app/ui/launch_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/game_picker.py "${pkgdir}/usr/lib/couch250/app/ui/game_picker.py"
    install -Dm644 "$startdir"/couch250/app/ui/kyty_settings.py "${pkgdir}/usr/lib/couch250/app/ui/kyty_settings.py"
    install -Dm644 "$startdir"/couch250/app/ui/profiles_page.py "${pkgdir}/usr/lib/couch250/app/ui/profiles_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/status_page.py "${pkgdir}/usr/lib/couch250/app/ui/status_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/health_page.py "${pkgdir}/usr/lib/couch250/app/ui/health_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/settings_page.py "${pkgdir}/usr/lib/couch250/app/ui/settings_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/help_page.py "${pkgdir}/usr/lib/couch250/app/ui/help_page.py"
    install -Dm644 "$startdir"/couch250/app/ui/editor.py "${pkgdir}/usr/lib/couch250/app/ui/editor.py"
    install -Dm644 "$startdir"/couch250/app/ui/widgets.py "${pkgdir}/usr/lib/couch250/app/ui/widgets.py"
    install -Dm644 "$startdir"/couch250/app/ui/components.py "${pkgdir}/usr/lib/couch250/app/ui/components.py"
    install -Dm644 "$startdir"/couch250/app/ui/theme.py "${pkgdir}/usr/lib/couch250/app/ui/theme.py"

    install -Dm644 "$startdir"/couch250/common/__init__.py "${pkgdir}/usr/lib/couch250/common/__init__.py"
    install -Dm644 "$startdir"/couch250/common/profiles.py "${pkgdir}/usr/lib/couch250/common/profiles.py"
    install -Dm644 "$startdir"/couch250/common/status.py "${pkgdir}/usr/lib/couch250/common/status.py"
    install -Dm644 "$startdir"/couch250/common/toml_write.py "${pkgdir}/usr/lib/couch250/common/toml_write.py"

    install -d "${pkgdir}/usr/share/couch250/profiles"
    install -Dm644 "$startdir"/couch250/profiles/gaming.toml "${pkgdir}/usr/share/couch250/profiles/gaming.toml"
    install -Dm644 "$startdir"/couch250/profiles/lichii.toml "${pkgdir}/usr/share/couch250/profiles/lichii.toml"
    install -Dm644 "$startdir"/couch250/profiles/ps5.toml "${pkgdir}/usr/share/couch250/profiles/ps5.toml"

    install -Dm644 "$startdir"/couch250/couch250.desktop \
        "${pkgdir}/usr/share/applications/couch250.desktop"
    for size in 16 22 24 32 48 64 128 256 512; do
        install -Dm644 "$startdir/couch250/assets/couch250-${size}.png" \
            "${pkgdir}/usr/share/icons/hicolor/${size}x${size}/apps/couch250.png"
    done
    install -Dm644 "$startdir"/couch250/polkit/49-couch250.rules \
        "${pkgdir}/usr/share/polkit-1/rules.d/49-couch250.rules"
    install -Dm644 "$startdir"/couch250/sysusers/couch250.conf \
        "${pkgdir}/usr/lib/sysusers.d/couch250.conf"
    install -Dm644 "$startdir"/couch250/tmpfiles/couch250.conf \
        "${pkgdir}/usr/lib/tmpfiles.d/couch250.conf"

    install -Dm644 "$startdir"/couch250/systemd/kyty-game@.service \
        "${pkgdir}/usr/lib/systemd/system/kyty-game@.service"
    install -Dm755 "$startdir"/couch250/scripts/kyty-couch.sh \
        "${pkgdir}/usr/lib/couch250/kyty-couch.sh"
    install -Dm755 "$startdir"/couch250/scripts/kyty-session-return.sh \
        "${pkgdir}/usr/lib/couch250/kyty-session-return.sh"
    install -Dm755 "$startdir"/couch250/scripts/kyty-return-check.sh \
        "${pkgdir}/usr/lib/couch250/kyty-return-check.sh"
    install -Dm644 "$startdir"/couch250/autostart/kyty-return.desktop \
        "${pkgdir}/etc/xdg/autostart/kyty-return.desktop"

    install -Dm644 "$startdir"/LICENSE "${pkgdir}/usr/share/licenses/${pkgname}/LICENSE"
    install -Dm644 "$startdir"/README.md "${pkgdir}/usr/share/doc/${pkgname}/README.md"

    python3 -m compileall -q -s "${pkgdir}" -p "/" \
        "${pkgdir}/usr/lib/couch250/app" \
        "${pkgdir}/usr/lib/couch250/common" >/dev/null
}
