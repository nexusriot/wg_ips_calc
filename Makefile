VERSION := $(shell python3 -c "import wg_ips_core; print(wg_ips_core.VERSION)")

.PHONY: all test clean \
        deb deb-amd64 deb-arm64 deb-armhf debs \
        bin bin-amd64 bin-arm64 bin-armhf \
        setup-cross help

all: test debs ## Run tests then build all .deb packages


test: ## Run Python unit tests
	python3 -m unittest test_wg_ips_core.py

#  The .deb ships Python source files and depends on system python3-pyqt5.
#  All three packages can be built on any host regardless of architecture.

deb: ## Build .deb for the host architecture
	bash build_deb.sh

deb-amd64: test ## Build .deb for amd64 (x86-64)
	bash build_deb_amd64.sh

deb-arm64: test ## Build .deb for arm64 — uConsole (CM4/A06) + Pi Zero 2W (64-bit OS)
	bash build_deb_arm64.sh

deb-armhf: test ## Build .deb for armhf (ARMv7) — Pi Zero 2W (32-bit Raspberry Pi OS)
	bash build_deb_armhf.sh

debs: deb-amd64 deb-arm64 deb-armhf ## Build .deb packages for all three architectures

#  bin / bin-amd64 : native build (no Docker)
#  bin-arm64       : Docker + QEMU  (linux/arm64)
#  bin-armhf       : Docker + QEMU  (linux/arm/v7)
#
#  Run  make setup-cross  once to register QEMU binfmt handlers.

bin: ## Build PyInstaller binary for the host architecture
	bash build_linux_bin.sh

bin-amd64: test ## Build PyInstaller binary for amd64
	bash build_linux_bin.sh
	@[ -f dist/wg_ips_gui ] && mv dist/wg_ips_gui dist/wg_ips_gui-amd64 && \
	    echo "==> dist/wg_ips_gui-amd64" || true

bin-arm64: ## Build PyInstaller binary for arm64 via Docker + QEMU
	bash build_bin_arm64.sh

bin-armhf: ## Build PyInstaller binary for armhf via Docker + QEMU
	bash build_bin_armhf.sh


setup-cross: ## Register QEMU binfmt handlers for Docker cross-builds (run once, needs Docker)
	docker run --rm --privileged multiarch/qemu-user-static --reset -p yes
	@echo "QEMU binfmt handlers registered – arm64 and armhf Docker builds are ready."

clean: ## Remove build artefacts (build/, dist/, __pycache__, *.spec)
	rm -rf build/ dist/ __pycache__ *.spec
	@echo "cleaned."

help: ## Show this help
	@echo "wg-ips-calc $(VERSION) — available targets:"
	@echo ""
	@grep -E '^[a-zA-Z0-9_-]+:.*##' $(MAKEFILE_LIST) | \
	    awk 'BEGIN {FS = ":.*##"}; {printf "  %-18s %s\n", $$1, $$2}'
	@echo ""
	@echo "Quick start:"
	@echo "  make test           # run unit tests"
	@echo "  make debs           # build all three .deb packages"
	@echo "  make setup-cross    # enable Docker cross-builds (once)"
	@echo "  make bin-arm64      # arm64 PyInstaller binary via Docker"
	@echo "  make bin-armhf      # armhf PyInstaller binary via Docker"
