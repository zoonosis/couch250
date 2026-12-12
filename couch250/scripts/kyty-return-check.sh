#!/bin/sh
# Autostart helper: reopen couch250 on the Launch page after a gaming session.
set -u
flag="/run/kyty-game/$(id -un)/return"
[ -e "$flag" ] || exit 0
rm -f "$flag"
exec /usr/bin/couch250 --show --page=launch
