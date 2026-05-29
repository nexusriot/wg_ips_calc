#!/usr/bin/env bash
# Build .deb for arm64 / aarch64.
# Targets: ClockworkPi uConsole (CM4 / A06) and Raspberry Pi Zero 2W (64-bit OS).
# The package ships Python source and depends on system python3-pyqt5,
# so no cross-compiler is required – build on any host.
set -e
ARCH=arm64 bash "$(dirname "$0")/build_deb.sh"
