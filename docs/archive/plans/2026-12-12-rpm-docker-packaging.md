# RPM, Docker, and Quick Start Package Installation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create production Dockerfile, native RPM packaging spec, automated package builder script, and updated Quick Start installation instructions for APT, YUM, Pip Wheel, and Docker/Podman.

**Architecture:** Multi-stage Docker container utilizing `uv`, RPM Specfile for RHEL/Fedora Linux packaging, bash package build script generating `.rpm` and `.deb` distribution artifacts, GitHub Action release pipeline enhancements, and comprehensive Quick Start installation documentation.

**Tech Stack:** Docker/Podman, `uv`, RPM (`rpmbuild`), Debian (`dpkg-deb`), GitHub Actions, Markdown.

**Spec:** [docs/superpowers/specs/2026-12-12-rpm-docker-packaging-design.md](../specs/2026-12-12-rpm-docker-packaging-design.md)

## Global Constraints
- Python 3.11+ requirement.
- Exclusive `uv` toolchain usage.
- Strict BDD step definitions and pytest quality gates (`uv run pytest`, `uv run ty check`, `uv run ruff check .`).
- All file hyperlinks document-relative GitHub Markdown links.

## Review Focus
- Dockerfile non-root execution and entrypoint resolution.
- RPM spec syntax validity (`rpmbuild -ba` or spec validation).
- Pip wheel installation instructions testing (`pip install dist/*.whl`).
- Quick start instructions clarity for apt, yum/dnf, pip wheel, docker/podman.

---

### Task 1: Create Dockerfile & Container Sanity Suite

**Files:**
- Create: `Dockerfile`
- Create: `tests/test_dockerfile.py`

**Interfaces:**
- Consumes: `pyproject.toml`, `src/notebookbridge/`
- Produces: Production multi-stage `Dockerfile` supporting `docker run` / `podman run`

- [ ] **Step 1: Write failing test verifying Dockerfile structure**

```python
from pathlib import Path


def test_dockerfile_exists_and_contains_uv_stage():
    df = Path("Dockerfile")
    assert df.exists(), "Dockerfile must exist"
    content = df.read_text()
    assert "astral-sh/setup-uv" in content or "uv" in content
    assert "ENTRYPOINT" in content
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_dockerfile.py -v`
Expected: FAIL with "Dockerfile must exist"

- [ ] **Step 3: Create production `Dockerfile`**

```dockerfile
FROM ghcr.io/astral-sh/uv:python3.11-bookworm-slim AS builder
WORKDIR /app
COPY pyproject.toml uv.lock ./
COPY src/ ./src/
RUN uv sync --frozen --no-dev

FROM python:3.11-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src
ENV PATH="/app/.venv/bin:$PATH"
ENTRYPOINT ["notebookbridge"]
CMD ["--help"]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_dockerfile.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add Dockerfile tests/test_dockerfile.py
git commit -m "feat(container): add production multi-stage Dockerfile"
```

---

### Task 2: Create RPM Specfile & Build Packages Script

**Files:**
- Create: `packaging/notebookbridge-rpm.spec`
- Create: `scripts/build_packages.sh`
- Create: `tests/test_package_build.py`

**Interfaces:**
- Consumes: PyInstaller binary / Python wheel
- Produces: `.rpm` and `.deb` package generation automator

- [ ] **Step 1: Write failing test verifying RPM spec and build_packages.sh**

```python
from pathlib import Path


def test_rpm_spec_and_build_script_exist():
    spec = Path("packaging/notebookbridge-rpm.spec")
    script = Path("scripts/build_packages.sh")
    assert spec.exists()
    assert script.exists()
    assert "Name: notebookbridge" in spec.read_text()
    assert "dpkg-deb" in script.read_text() or "rpmbuild" in script.read_text()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_package_build.py -v`
Expected: FAIL

- [ ] **Step 3: Create `packaging/notebookbridge-rpm.spec` and `scripts/build_packages.sh`**

Implement RPM Specfile and executable bash build script for `.rpm` and `.deb` packaging.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_package_build.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add packaging/notebookbridge-rpm.spec scripts/build_packages.sh tests/test_package_build.py
git commit -m "feat(packaging): add RPM specfile and package build automator script"
```

---

### Task 3: Enhance Quick Start Documentation

**Files:**
- Modify: `README.md`
- Modify: `docs/ACCEPTANCE_TESTING.md`
- Create: `tests/test_quickstart_docs.py`

**Interfaces:**
- Consumes: Installation commands for apt, yum, pip wheel, docker/podman
- Produces: Comprehensive Quick Start documentation in README.md & ACCEPTANCE_TESTING.md

- [ ] **Step 1: Write failing test verifying Quick Start guide updates**

```python
from pathlib import Path


def test_readme_contains_quickstart_installation_matrix():
    readme = Path("README.md").read_text()
    assert "apt" in readme.lower()
    assert "yum" in readme.lower() or "dnf" in readme.lower()
    assert "pip install" in readme.lower()
    assert "docker" in readme.lower() or "podman" in readme.lower()
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_quickstart_docs.py -v`
Expected: FAIL

- [ ] **Step 3: Update `README.md` and `docs/ACCEPTANCE_TESTING.md`**

Add detailed, copy-pasteable installation sections for:
1. **APT (Debian / Ubuntu)**
2. **YUM / DNF (RHEL / Fedora / Rocky Linux)**
3. **Pip / Wheel (`pip install notebookbridge-2.9.0-py3-none-any.whl`)**
4. **Docker / Podman (`docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest`)**

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_quickstart_docs.py -v`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add README.md docs/ACCEPTANCE_TESTING.md tests/test_quickstart_docs.py
git commit -m "docs: enhance quick start guide with apt, yum, pip wheel, and docker installation matrix"
```
