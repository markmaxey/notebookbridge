# RPM, Docker, and Package Installation Quick Start Design

> **Document Status:** Approved
> **Date:** 2026-12-12
> **Author:** OpenCode Agent

## 1. Executive Summary & Intent

Users running Linux and enterprise environments (RHEL, Rocky Linux, Fedora, Ubuntu, Debian, containerized workloads) require native OS packages (`.rpm`, `.deb`), container images (`Docker` / `Podman`), and Python distribution packages (`.whl` via `pip`). This design establishes automated build procedures, container manifests, and updated Quick Start documentation across all distribution channels.

---

## 2. Goals & Non-Goals

### Goals
1. **Dockerfile**: Create a multi-stage production container image (`Dockerfile`) powered by `uv` and Debian slim, exposing `notebookbridge` / `notebooklm` CLI.
2. **RPM Package Build**: Create a native RPM Specfile (`packaging/notebookbridge-rpm.spec`) and automated script to build `.rpm` packages for RedHat/Fedora/Rocky Linux.
3. **DEB Package Build**: Create native Debian/Ubuntu `.deb` package metadata and build script (`scripts/build_packages.sh`).
4. **Automated CI Integration**: Update `.github/workflows/release.yml` to automatically build and attach `.rpm`, `.deb`, `.whl`, and `.tar.gz` assets to GitHub Releases and publish container images to `ghcr.io/markmaxey/notebookbridge`.
5. **Quick Start Guide Enhancements**: Update [README.md](../../../README.md) and [docs/ACCEPTANCE_TESTING.md](../ACCEPTANCE_TESTING.md) with clear, copy-pasteable quick start instructions for:
   - **APT (Debian / Ubuntu)**
   - **YUM / DNF (RHEL / Fedora / Rocky / CentOS)**
   - **Pip / Wheel (`pip install notebookbridge-2.9.0-py3-none-any.whl`)**
   - **Docker / Podman (`docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest`)**

### Non-Goals
- Hosting a private APT repository server (S3/Debian mirror infra); distribution is handled via GitHub Release asset downloads (`.deb` / `.rpm`).

---

## 3. Detailed Component Architecture

### A. Container Image (`Dockerfile`)
- Multi-stage build leveraging `ghcr.io/astral-sh/uv:python3.11-bookworm-slim`.
- Builder stage: runs `uv sync --frozen --no-dev`.
- Final stage: copies environment, installs necessary runtime dependencies (`libglib2.0-0`, `tesseract-ocr`), sets `ENTRYPOINT ["notebookbridge"]`.

### B. RPM & DEB Package Automator (`packaging/` & `scripts/build_packages.sh`)
- `packaging/notebookbridge-rpm.spec`: RPM specfile defining package `notebookbridge`, version `2.9.0`, summary, files, and install steps.
- `scripts/build_packages.sh`: Portable bash script leveraging PyInstaller / wheel artifacts to output `.rpm` and `.deb` into `dist/`.

### C. GitHub Release Workflow (`.github/workflows/release.yml`)
- Builds RPM, DEB, Wheel, Sdist, Executables.
- Uploads to GitHub Releases via `softprops/action-gh-release@v2`.
- Builds & pushes Docker image to GHCR via `docker/build-push-action@v5`.

### D. Quick Start Installation Matrix ([README.md](../../../README.md))
Comprehensive documentation sections for APT, YUM, Pip Wheel, and Docker/Podman.
