"""CI vulnerability gate and automated security remediation workflow service."""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.cve_audit_service import CVEAuditService

SEVERITY_LEVELS: dict[str, int] = {
    "LOW": 1,
    "MEDIUM": 2,
    "HIGH": 3,
    "CRITICAL": 4,
}

# Time-bounded ignores for upstream advisories with no published fix version yet.
# Entries automatically stop applying once a fix version exists or the expiry passes.
TEMPORARY_IGNORED_CVES: dict[str, tuple[str, str]] = {
    "CVE-2026-137940": (
        "2027-01-31",
        "pillow==13.0.0 has no upstream fix on PyPI (fix_versions=[]) as of 2026-12-22.",
    ),
}


@dataclass(frozen=True)
class CISecurityReport:
    """Immutable report resulting from CI vulnerability evaluation."""

    passed: bool
    exit_code: int
    vulnerabilities: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    remediation_log: str = ""
    metrics: dict[str, Any] = field(default_factory=dict)


class CISecurityGate:
    """Evaluates security findings and enforces build gate thresholds."""

    def __init__(
        self,
        max_allowed_severity: str = "MEDIUM",
        *,
        fail_on_high_cve: bool = True,
        pii_scrub_enabled: bool = True,
    ) -> None:
        self.max_allowed_severity = max_allowed_severity.upper()
        self.fail_on_high_cve = fail_on_high_cve
        self.pii_scrub_enabled = pii_scrub_enabled
        self._max_level = SEVERITY_LEVELS.get(self.max_allowed_severity, 2)

    def sanitize_log(self, text: str) -> str:
        """Sanitize raw log output by scrubbing PII.

        Scrubs PII such as emails, tokens, user home paths, and IP addresses.

        Args:
            text: Raw diagnostic or log text.

        Returns:
            PII-scrubbed log text.
        """
        if not text:
            return ""

        sanitized = text

        # Redact email addresses
        sanitized = re.sub(
            r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b",
            "[REDACTED_EMAIL]",
            sanitized,
        )

        # Redact Bearer tokens (space-separated headers such as Authorization: Bearer <tok>)
        sanitized = re.sub(
            r"(?i)\bbearer\s+[A-Za-z0-9_\-\.~+/=]{4,}",
            "Bearer [REDACTED]",
            sanitized,
        )

        # Redact embedded URL userinfo credentials before host
        sanitized = re.sub(
            r"(https?://)[^/@\s]+:[^/@\s]+@",
            r"\1[REDACTED_CRED]@",
            sanitized,
        )

        # Redact tokens, passwords, secrets, api keys (including compound names & query strings)
        sanitized = re.sub(
            r"(?i)\b([A-Za-z0-9_-]*(?:api[_-]?key|token|secret|password|auth[_-]?header|auth))\b"
            r"(\s*[:=]\s*)(['\"]?)[^'\"\s&;]{4,}\3",
            r"\1\2[REDACTED]",
            sanitized,
        )

        # Redact user home paths (/home/username or /Users/username)
        sanitized = re.sub(
            r"/(?:home|Users)/[A-Za-z0-9_-]+",
            r"/[REDACTED_USER]",
            sanitized,
        )

        # Redact IPv4 addresses
        return re.sub(
            r"\b(?:\d{1,3}\.){3}\d{1,3}\b",
            "[REDACTED_IP]",
            sanitized,
        )

    @staticmethod
    def _is_remediated(value: object) -> bool:
        """Interpret remediation flag safely so strings like 'false' do not pass."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            return value.strip().lower() in {"true", "1", "yes"}
        return bool(value)

    def evaluate_vulnerabilities(
        self,
        vulnerabilities: list[dict[str, Any]] | None = None,
        raw_log: str | None = None,
    ) -> CISecurityReport:
        """Evaluate vulnerability list against severity thresholds and build gate policies.

        Args:
            vulnerabilities: List of vulnerability dicts with cve_id, severity, remediated, package.
            raw_log: Optional raw log output to include and sanitize.

        Returns:
            CISecurityReport containing gate evaluation results and sanitized log.
        """
        vulns = vulnerabilities or []
        unremediated_high_cve_count = 0
        total_unremediated = 0

        log_lines: list[str] = ["=== CI Security Vulnerability Audit Log ==="]

        for vuln in vulns:
            cve_id = vuln.get("cve_id", "CVE-UNKNOWN")
            severity = str(vuln.get("severity", "LOW")).upper()
            remediated = self._is_remediated(vuln.get("remediated", False))
            package = vuln.get("package", "unknown-package")
            details = vuln.get("details", "")

            sev_level = SEVERITY_LEVELS.get(severity, 1)

            if not remediated:
                total_unremediated += 1
                if sev_level >= SEVERITY_LEVELS["HIGH"]:
                    unremediated_high_cve_count += 1
                log_lines.append(
                    f"[VULNERABILITY] {cve_id} ({severity}) in {package}: "
                    f"{details} (Remediated: False)"
                )
            else:
                log_lines.append(
                    f"[RESOLVED] {cve_id} ({severity}) in {package} (Remediated: True)"
                )

        if raw_log:
            log_lines.append("--- Diagnostic Output ---")
            log_lines.append(raw_log)

        raw_remediation_log = "\n".join(log_lines)
        if self.pii_scrub_enabled:
            remediation_log = self.sanitize_log(raw_remediation_log)
        else:
            remediation_log = raw_remediation_log

        exceeds_threshold = total_unremediated > 0 and any(
            SEVERITY_LEVELS.get(str(v.get("severity", "LOW")).upper(), 1) > self._max_level
            for v in vulns
            if not self._is_remediated(v.get("remediated", False))
        )

        failed = bool(
            (self.fail_on_high_cve and unremediated_high_cve_count > 0) or exceeds_threshold
        )

        passed = not failed
        exit_code = 1 if failed else 0

        metrics = {
            "total_vulnerabilities": len(vulns),
            "total_unremediated": total_unremediated,
            "unremediated_high_cve_count": unremediated_high_cve_count,
            "gate_passed": passed,
        }

        return CISecurityReport(
            passed=passed,
            exit_code=exit_code,
            vulnerabilities=tuple(vulns),
            remediation_log=remediation_log,
            metrics=metrics,
        )

    def _collect_cve_vulns(
        self,
        *,
        offline_cve_warn_only: bool,
        raw_log_lines: list[str],
    ) -> list[dict[str, Any]]:
        vulns: list[dict[str, Any]] = []
        raw_cve_findings = CVEAuditService().audit_dependencies(strict=True)
        for vul in raw_cve_findings:
            vul_id = str(vul.get("id") or "CVE-UNKNOWN")
            if vul_id == "AUDIT_EXECUTION_ERROR":
                err_detail = str(vul.get("error") or "pip-audit execution error")
                if offline_cve_warn_only:
                    raw_log_lines.append(
                        f"[WARNING] AUDIT_EXECUTION_ERROR "
                        f"(offline_cve_warn_only=True): {err_detail}"
                    )
                    continue
                vulns.append(
                    {
                        "cve_id": "AUDIT_EXECUTION_ERROR",
                        "package": str(vul.get("name") or "pip-audit"),
                        "severity": "HIGH",
                        "remediated": False,
                        "details": err_detail,
                    }
                )
                continue

            fix_versions = vul.get("fix_versions", [])
            details = f"version={vul.get('version', 'unknown')}, fix_versions={fix_versions}"
            ignore_entry = TEMPORARY_IGNORED_CVES.get(vul_id)
            if ignore_entry is not None and not fix_versions:
                expires_str, reason = ignore_entry
                today_str = datetime.now(UTC).strftime("%Y-%m-%d")
                if today_str <= expires_str:
                    raw_log_lines.append(
                        f"[TEMP-IGNORE] {vul_id} (expires {expires_str}): {reason} ({details})"
                    )
                    continue
            vulns.append(
                {
                    "cve_id": vul_id,
                    "package": str(vul.get("name") or vul.get("package") or "unknown-package"),
                    "severity": str(vul.get("severity") or "HIGH").upper(),
                    "remediated": bool(vul.get("remediated", False)),
                    "details": details,
                }
            )
        return vulns

    @staticmethod
    def _collect_ast_vulns(target_path: Path) -> list[dict[str, Any]]:
        ast_report = ASTSecurityService().run_remediation(target_path, auto_fix=False)
        return [
            {
                "cve_id": finding.rule_id,
                "package": f"{finding.filename}:{finding.line_number}",
                "severity": finding.severity.upper(),
                "remediated": False,
                "details": finding.message,
            }
            for finding in ast_report.findings
        ]

    @staticmethod
    def _collect_bandit_vulns(
        target_path: Path,
        raw_log_lines: list[str],
    ) -> list[dict[str, Any]]:
        cmd = [
            "uv",
            "run",
            "bandit",
            "-c",
            "pyproject.toml",
            "-r",
            str(target_path),
            "-f",
            "json",
            "-q",
        ]
        try:
            res = subprocess.run(  # noqa: S603
                cmd,
                capture_output=True,
                text=True,
                check=False,
            )
            if not res.stdout.strip():
                if res.returncode != 0:
                    detail = res.stderr.strip() or f"bandit exited with code {res.returncode}"
                    return [
                        {
                            "cve_id": "BANDIT_EXECUTION_ERROR",
                            "package": str(target_path),
                            "severity": "HIGH",
                            "remediated": False,
                            "details": detail,
                        }
                    ]
                return []
            data = json.loads(res.stdout)
        except (subprocess.SubprocessError, OSError, json.JSONDecodeError) as exc:
            return [
                {
                    "cve_id": "BANDIT_EXECUTION_ERROR",
                    "package": str(target_path),
                    "severity": "HIGH",
                    "remediated": False,
                    "details": str(exc),
                }
            ]

        if not isinstance(data, dict):
            return [
                {
                    "cve_id": "BANDIT_EXECUTION_ERROR",
                    "package": str(target_path),
                    "severity": "HIGH",
                    "remediated": False,
                    "details": "Malformed Bandit JSON output: expected top-level object",
                }
            ]

        errors = data.get("errors")
        if errors:
            raw_log_lines.append(f"Bandit errors: {errors}")

        results = data.get("results")
        if not isinstance(results, list):
            return []

        return [
            {
                "cve_id": str(item.get("test_id") or "BANDIT-UNKNOWN"),
                "package": f"{item.get('filename', target_path)}:{item.get('line_number', 0)}",
                "severity": str(item.get("issue_severity") or "MEDIUM").upper(),
                "remediated": False,
                "details": str(item.get("issue_text") or ""),
            }
            for item in results
            if isinstance(item, dict)
        ]

    def run_project_security_scan(
        self,
        target_dir: Path | str = "src",
        *,
        run_cve_audit: bool = True,
        run_ast_scan: bool = True,
        run_bandit: bool = True,
        offline_cve_warn_only: bool = False,
    ) -> CISecurityReport:
        """Run real pip-audit, ASTSecurityService, and bandit scans through CISecurityGate."""
        target_path = Path(target_dir)
        normalized_vulns: list[dict[str, Any]] = []
        scan_summary = (
            f"Security scan target={target_path} "
            f"(cve_audit={run_cve_audit}, ast_scan={run_ast_scan}, bandit={run_bandit})"
        )
        raw_log_lines: list[str] = [scan_summary]

        if run_cve_audit:
            normalized_vulns.extend(
                self._collect_cve_vulns(
                    offline_cve_warn_only=offline_cve_warn_only,
                    raw_log_lines=raw_log_lines,
                )
            )
        if run_ast_scan:
            normalized_vulns.extend(self._collect_ast_vulns(target_path))
        if run_bandit:
            normalized_vulns.extend(self._collect_bandit_vulns(target_path, raw_log_lines))

        return self.evaluate_vulnerabilities(
            normalized_vulns,
            raw_log="\n".join(raw_log_lines),
        )

    def export_remediation_log(
        self,
        report: CISecurityReport,
        target_path: str | Path,
    ) -> Path:
        """Export sanitized security remediation log to a file on disk.

        Args:
            report: CISecurityReport containing the remediation log.
            target_path: File path where the log should be saved.

        Returns:
            Path object pointing to the written log file.
        """
        dest = Path(target_path).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        sanitized_content = (
            self.sanitize_log(report.remediation_log)
            if self.pii_scrub_enabled
            else report.remediation_log
        )
        dest.write_text(sanitized_content, encoding="utf-8")
        return dest
