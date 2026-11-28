#!/bin/zsh
# Double-click in Finder to build and launch the native AppKit overlay.
set -euo pipefail
ROOT="${0:A:h}"
cd "$ROOT"
OPEN_BATTLEGROUNDS_PYTHON_RUNTIME=system zsh "$ROOT/native_macos/build_native_overlay.sh"
exec "$ROOT/dist/OpenBattlegroundsOverlay.app/Contents/MacOS/OpenBattlegroundsOverlay" "$@"
