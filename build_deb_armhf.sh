#!/usr/bin/env bash
# Build .deb for armhf (ARMv7 hard-float).
# Targets: Raspberry Pi Zero 2W running 32-bit Raspberry Pi OS.
# The package ships Python source and depends on system python3-pyqt5,
# so no cross-compiler is required – build on any host.
set -e
ARCH=armhf bash "$(dirname "$0")/build_deb.sh"
