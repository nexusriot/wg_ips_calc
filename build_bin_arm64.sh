#!/usr/bin/env bash
# Build a PyInstaller single-file binary for arm64 / aarch64 via Docker + QEMU.
# Targets: ClockworkPi uConsole (CM4 / A06) and Raspberry Pi Zero 2W (64-bit OS).
#
# Prerequisites on the build host:
#   docker
#   QEMU binfmt support:  make setup-cross   (or run the docker qemu line below once)
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT="${SCRIPT_DIR}/dist/wg_ips_gui-arm64"

echo "==> building arm64 binary via Docker"

docker run --rm \
    --platform linux/arm64 \
    -v "${SCRIPT_DIR}:/src" \
    -w /src \
    debian:bookworm-slim \
    bash -c "
        set -e
        apt-get update -q
        apt-get install -y -q \
            python3 python3-pip python3-pyqt5 \
            python3-venv upx-ucl binutils
        python3 -m venv /tmp/venv
        /tmp/venv/bin/pip install --quiet pyinstaller
        PATH=/tmp/venv/bin:\$PATH \
        PYTHONPATH=/usr/lib/python3/dist-packages \
        bash build_linux_bin.sh
    "

if [ -f "${SCRIPT_DIR}/dist/wg_ips_gui" ]; then
    mv "${SCRIPT_DIR}/dist/wg_ips_gui" "${OUTPUT}"
    echo "==> done: ${OUTPUT}"
fi
