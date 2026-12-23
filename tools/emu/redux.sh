#!/usr/bin/env bash
# Run tools/emu/drive.lua in PCSX-Redux with no window and no settings file (drive.py sets the PM_* variables).
#
#   PM_OUT=$PWD/build/drive/x PM_SEQ=cross tools/emu/redux.sh [cue]
#
# PCSX-Redux: $REDUX, default ~/.local/opt/pcsx-redux/PCSX-Redux-HEAD-x86_64.AppImage.
# BIOS: $PSX_BIOS, default DuckStation's SCPH1001.BIN (the flatpak's bios folder).
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
redux="${REDUX:-$HOME/.local/opt/pcsx-redux/PCSX-Redux-HEAD-x86_64.AppImage}"
bios="${PSX_BIOS:-$HOME/.var/app/org.duckstation.DuckStation/config/duckstation/bios/SCPH1001.BIN}"
cue="${1:-$repo/roms/Misa no Mahou Monogatari (Japan) (Disc 1) (Shokai Genteiban).cue}"
mkdir -p "${PM_OUT:?PM_OUT is required}"
cd "$repo"
exec timeout -k 15 "${PM_TIMEOUT:-600}" "$redux" -no-ui -safe -testmode -run -fastboot ${PM_DEBUG:+-debugger -interpreter} ${PM_CARD:+-memcard1 "$PM_CARD"} -bios "$bios" -iso "$cue" \
  -dofile "$here/drive.lua" >"$PM_OUT/stdout.txt" 2>&1
