#!/usr/bin/env bash
# Build .deb for amd64 (x86-64 desktop / server).
set -e
ARCH=amd64 bash "$(dirname "$0")/build_deb.sh"
