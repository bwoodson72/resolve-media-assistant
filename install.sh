#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(realpath "$0")")"
for cmd in python3 ffmpeg ffprobe; do
  if ! command -v "$cmd" >/dev/null; then
    echo "Missing $cmd. Install dependencies: sudo apt install python3 python3-venv ffmpeg"
    exit 1
  fi
done
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests
mkdir -p "$HOME/.local/share/applications"
python3 - "$PWD" <<'PY'
import sys
from pathlib import Path
root = Path(sys.argv[1])
def quote(s):
    return '"' + str(s).replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('`', '\\`').replace('%', '%%') + '"'
desktop = Path.home() / ".local/share/applications/resolve-media-assistant.desktop"
desktop.write_text("[Desktop Entry]\nType=Application\nName=Resolve Media Assistant\nComment=Prepare media for DaVinci Resolve\nExec=" + quote(root / ".venv/bin/python") + " -m resolve_media.main\nPath=" + str(root) + "\nIcon=applications-multimedia\nTerminal=false\nCategories=AudioVideo;Video;\n")
PY
echo "Installed. Open Resolve Media Assistant from your application menu."
