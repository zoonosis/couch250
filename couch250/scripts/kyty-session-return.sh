#!/bin/sh
# ExecStopPost of kyty-game@.service: go back to the desktop.
set -u
user="${1:?username required}"
state=$(/usr/bin/systemctl is-system-running 2>/dev/null || true)
[ "$state" = "stopping" ] && exit 0
dir="/run/kyty-game/$user"
/usr/bin/install -d -o "$user" -m 0700 "$dir"
: > "$dir/return"
# Only start the display manager; do NOT wait for it here and do NOT switch the
# VT by hand. This unit is ordered After=display-manager.service, so while this
# stop job runs the pending start job of the display manager cannot complete:
# any is-active wait loop just burns the stop timeout on every session exit.
# The display manager (plasmalogin) activates its own VT when it comes up
# (VT_ACTIVATE/VT_WAITACTIVE), which is what actually brings the desktop back.
/usr/bin/systemctl --no-block start display-manager.service || true
