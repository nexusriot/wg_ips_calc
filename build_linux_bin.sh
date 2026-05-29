#!/usr/bin/env bash
# Build a PyInstaller single-file binary for the current host architecture.
# Called directly for amd64, or from inside a Docker container for cross-builds.
set -e

echo "==> running tests"
python3 -m unittest test_wg_ips_core.py

echo "==> building linux binary"
pyinstaller \
    --windowed \
    --add-data="resources/icon.ico:resources/." \
    --onefile \
    --icon=resources/icon.ico \
    wg_ips_gui.py

echo "==> binary: dist/wg_ips_gui"
