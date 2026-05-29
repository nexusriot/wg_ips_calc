#!/usr/bin/env bash
# Build a .deb package for the given architecture.
#
# Usage:
#   ./build_deb.sh                  # auto-detects host arch
#   ARCH=arm64 ./build_deb.sh
#   ARCH=armhf ./build_deb.sh
#   ARCH=amd64 ./build_deb.sh
set -e

ARCH=${ARCH:-$(dpkg --print-architecture 2>/dev/null || echo "amd64")}
VERSION=$(python3 -c "import wg_ips_core; print(wg_ips_core.VERSION)")

echo "==> building wg-ips-calc ${VERSION} (${ARCH})"

if ! command -v dpkg-deb &>/dev/null; then
  echo "error: dpkg-deb not found – install devscripts / build-essential"
  exit 1
fi

echo "==> running tests"
python3 -m unittest test_wg_ips_core.py

project="wg-ips-calc_${VERSION}_${ARCH}"
folder="build/${project}"

echo "==> staging ${folder}"
rm -rf "${folder}"
mkdir -p "${folder}"

cp -r DEBIAN/ "${folder}/"
sed -i "s/_version_/${VERSION}/g" "${folder}/DEBIAN/control"
sed -i "s/_arch_/${ARCH}/g"       "${folder}/DEBIAN/control"

bin_dir="${folder}/usr/bin"
lib_dir="${folder}/usr/lib/wg_ips_calc"
res_dir="${lib_dir}/resources"
mkdir -p "${bin_dir}" "${lib_dir}" "${res_dir}"

cp wg-ips-calc     "${bin_dir}/"
cp wg-ips-calc-cli "${bin_dir}/"
chmod +x "${bin_dir}/wg-ips-calc" "${bin_dir}/wg-ips-calc-cli"

cp resources/icon.ico "${res_dir}/"
cp resources/icon.png "${lib_dir}/"
cp resources/wg-ips-calc.desktop "${lib_dir}/"
cp LICENSE  "${lib_dir}/"
cp *.py     "${lib_dir}/"

echo "==> building ${project}.deb"
(cd build/ && dpkg-deb --build -Z gzip --root-owner-group "${project}")
echo "==> done: build/${project}.deb"
