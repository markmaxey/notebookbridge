#!/usr/bin/env bash
set -euo pipefail

# Build packages script for NotebookBridge
# Output directory: dist/

echo "=== Evaluating CI Security Vulnerability Gate ==="
uv run python -c "import os; from notebookbridge.services.ci_security_gate import CISecurityGate; gate = CISecurityGate(); report = gate.run_project_security_scan(offline_cve_warn_only=(not bool(os.getenv('CI')))); print(report.metrics); (print(report.remediation_log) if (not report.passed or '[WARNING]' in report.remediation_log) else None); exit(report.exit_code)"

echo "=== Building Python Wheel and Source Distribution with uv ==="
uv build

OUTPUT_DIR="dist"
PACKAGE_NAME="notebookbridge"
VERSION="$(uv run python -c 'import notebookbridge; print(notebookbridge.__version__)')"

echo "=== Generating SPDX 2.3 JSON SBOM ==="
uv run python -c "from notebookbridge.packaging.sbom import SPDXSBOMGenerator; SPDXSBOMGenerator().export_sbom_json('dist/sbom.spdx.json')"

echo "=== Checking native packaging toolchain availability ==="

# Check RPM build capability
if command -v rpmbuild &>/dev/null; then
    echo "rpmbuild found. Building RPM package..."
    RPM_TOPDIR="$(mktemp -d)"
    mkdir -p "${RPM_TOPDIR}"/{BUILD,RPMS,SOURCES,SPECS,SRPMS}
    cp packaging/notebookbridge-rpm.spec "${RPM_TOPDIR}/SPECS/"
    cp "${OUTPUT_DIR}/${PACKAGE_NAME}-${VERSION}.tar.gz" "${RPM_TOPDIR}/SOURCES/" 2>/dev/null || true
    rpmbuild -ba --define "_topdir ${RPM_TOPDIR}" packaging/notebookbridge-rpm.spec || echo "rpmbuild skipped due to environment constraints."
    rm -rf "${RPM_TOPDIR}"
else
    echo "rpmbuild not installed; skipping rpm builds."
fi

# Check DEB build capability
if command -v dpkg-deb &>/dev/null; then
    echo "dpkg-deb found. Preparing Debian package structure..."
    DEB_DIR="$(mktemp -d)"
    mkdir -p "${DEB_DIR}/DEBIAN" "${DEB_DIR}/usr/bin"
    cat <<EOF > "${DEB_DIR}/DEBIAN/control"
Package: ${PACKAGE_NAME}
Version: ${VERSION}-1
Architecture: all
Maintainer: Mark Maxey <markmaxey@verizon.net>
Description: Universal Knowledge Ingestion Software Factory CLI & Library
 NotebookBridge provides zero-PII ingestion, media extraction, multimodal audio
 studio synthesis, and multi-backend integration.
EOF
    cat <<'EOF' > "${DEB_DIR}/usr/bin/notebookbridge"
#!/usr/bin/env bash
exec python3 -m notebookbridge.cli "$@"
EOF
    chmod +x "${DEB_DIR}/usr/bin/notebookbridge"
    dpkg-deb --build "${DEB_DIR}" "${OUTPUT_DIR}/${PACKAGE_NAME}_${VERSION}-1_all.deb" || echo "dpkg-deb skipped."
    rm -rf "${DEB_DIR}"
else
    echo "dpkg-deb not installed; skipping deb builds."
fi

echo "=== Package Build Automation Complete ==="
ls -l "${OUTPUT_DIR}"
