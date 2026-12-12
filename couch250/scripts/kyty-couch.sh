#!/bin/sh
# Runs the game inside a fullscreen gamescope session (started by kyty-game@.service).
set -eu
TARGET=/run/kyty-game/target
[ -r "$TARGET" ] || { echo "kyty-couch: $TARGET missing" >&2; exit 1; }
title=$(sed -n '1p' "$TARGET")
game_dir=$(sed -n '2p' "$TARGET")
[ -n "$title" ] || { echo "kyty-couch: bad target" >&2; exit 1; }
case $game_dir in
    *.zar) [ -f "$game_dir" ] || { echo "kyty-couch: bad target" >&2; exit 1; } ;;
    *) [ -d "$game_dir" ] || { echo "kyty-couch: bad target" >&2; exit 1; } ;;
esac
# The DualSense levels are read by kytyps5-run before it reads the per-title env
# file, and the gamescope resolution is ours to apply, so read both here from
# that file (couch250 writes them there).
ENV_FILE="${XDG_CONFIG_HOME:-$HOME/.config}/KytyPS5-Native/env/$title"
render=""
output=""
if [ -r "$ENV_FILE" ]; then
    while IFS= read -r line || [ -n "$line" ]; do
        case $line in
            KYTYPS5_DS_*=*)
                export "${line%%=*}=${line#*=}"
                ;;
            BC250_GAMESCOPE_RENDER=*)
                render=${line#*=}
                ;;
            BC250_GAMESCOPE_OUTPUT=*)
                output=${line#*=}
                ;;
        esac
    done < "$ENV_FILE"
fi
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
# Kyty only sees an upscaler profile through KYTY_UPSCALER_PROFILE; the
# scanner's own store is not read by kytyps5-run. Create the game's profile
# when it is missing (the scanner caches by path + size/mtime) and export it,
# unless a tested profile ships for this title and version: kytyps5-run
# prefers those, with their calibration and render presets.
if command -v kyty-upscaler-scan >/dev/null 2>&1; then
    if profile=$(timeout 300 kyty-upscaler-scan ensure "$game_dir" 2>&1); then
        meta=$(kyty-upscaler-scan status "$game_dir" 2>/dev/null) || meta=""
        title_id=$(printf '%s' "$meta" | sed -n 's/.*"title_id": "\([^"]*\)".*/\1/p')
        version=$(printf '%s' "$meta" | sed -n 's/.*"version": "\([^"]*\)".*/\1/p')
        tested=""
        for dir in /usr/share/kytyps5-native/title-profiles \
            "$HOME/.local/share/KytyPS5-Native/package/title-profiles"; do
            [ -n "$title_id" ] && [ -n "$version" ] && [ -d "$dir" ] || continue
            for file in "$dir/$title_id-$version-"*.json; do
                [ -f "$file" ] && tested=1 && break 2
            done
        done
        if [ -z "$tested" ]; then
            export KYTY_UPSCALER_PROFILE=$profile
        fi
        echo "kyty-couch: upscaler profile $profile${tested:+ (a tested profile ships)}" >&2
    else
        echo "kyty-couch: upscaler scan failed: $profile" >&2
    fi
fi
# Per-game resolution: -w/-h is the size the game renders at, -W/-H what
# gamescope presents. Without them gamescope uses the display's native mode.
set -- -f
if [ -n "$render" ]; then
    set -- "$@" -w "${render%x*}" -h "${render#*x}"
fi
if [ -n "$output" ]; then
    set -- "$@" -W "${output%x*}" -H "${output#*x}"
fi
exec /usr/bin/gamescope "$@" -- /usr/bin/kytyps5-run "$game_dir"
