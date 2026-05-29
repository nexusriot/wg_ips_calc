#!/usr/bin/env bash
# Build a PyInstaller single-file binary for armhf (ARMv7 hard-float) via Docker + QEMU.
# Targets: Raspberry Pi Zero 2W running 32-bit Raspberry Pi OS.
#
# Prerequisites on the build host:
#   docker
#   QEMU binfmt support:  make setup-cross   (or run the docker qemu line below once)
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT="${SCRIPT_DIR}/dist/wg_ips_gui-armhf"

echo "==> building armhf binary via Docker"

docker run --rm \
    --platform linux/arm/v7 \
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
