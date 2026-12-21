"""AST Code Security Analysis & Remediation Engine (Feature 22.2)."""

import ast
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REQUIRED_ARG_COUNT = 2
WORLD_WRITABLE_MODE = 0o777
_NOSEC_RE = re.compile(r"#\s*nosec\b(.*)$", re.IGNORECASE)
_NOSEC_RULE_RE = re.compile(r"\b([BS]\d{3})\b", re.IGNORECASE)


@dataclass
class ASTSecurityFinding:
    """Represents a security flaw or anti-pattern identified by AST analysis."""

    rule_id: str  # e.g., "S108", "S307", "S602"
    severity: str  # "high", "medium", "low"
    message: str
    line_number: int
    column: int = 0
    remediable: bool = True
    filename: str = ""


@dataclass
class ASTSecurityReport:
    """Contains findings and remediation summary from AST security analysis."""

    findings: list[ASTSecurityFinding] = field(default_factory=list)
    repaired_count: int = 0

    @property
    def has_high_severity(self) -> bool:
        """Check if any high severity findings remain."""
        return any(f.severity.lower() == "high" for f in self.findings)

    @property
    def high_severity_count(self) -> int:
        """Count remaining high severity findings."""
        return sum(1 for f in self.findings if f.severity.lower() == "high")

    @property
    def total_count(self) -> int:
        """Total number of findings."""
        return len(self.findings)


class _ASTSecurityVisitor(ast.NodeVisitor):
    """AST visitor for detecting security vulnerabilities and anti-patterns."""

    _TRACKED_MODULES = frozenset({"os", "subprocess", "tempfile", "builtins"})
    _SUBPROCESS_FUNCS = frozenset(
        {"run", "Popen", "call", "check_call", "check_output", "getoutput", "getstatusoutput"}
    )
    _SUBPROCESS_SHELL_FUNCS = frozenset({"getoutput", "getstatusoutput"})

    def __init__(self, filename: str = "", source_lines: list[str] | None = None) -> None:
        self.filename = filename
        self.source_lines = source_lines or []
        self.findings: list[ASTSecurityFinding] = []
        self._module_aliases: dict[str, str] = {}
        self._symbol_aliases: dict[str, tuple[str, str]] = {}

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name in self._TRACKED_MODULES:
                bound = alias.asname or alias.name
                self._module_aliases[bound] = alias.name
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        if module in self._TRACKED_MODULES:
            for alias in node.names:
                bound = alias.asname or alias.name
                self._symbol_aliases[bound] = (module, alias.name)
        self.generic_visit(node)

    def _resolve_call(self, func_node: ast.AST) -> tuple[str | None, str]:
        """Resolve an AST call target to (canonical_module, attr_name)."""
        if isinstance(func_node, ast.Name):
            if func_node.id in self._symbol_aliases:
                return self._symbol_aliases[func_node.id]
            return None, func_node.id
        if isinstance(func_node, ast.Attribute) and isinstance(func_node.value, ast.Name):
            mod = self._module_aliases.get(func_node.value.id, func_node.value.id)
            return mod, func_node.attr
        return None, ""

    def _is_suppressed(self, line_number: int, rule_id: str) -> bool:
        if line_number < 1 or line_number > len(self.source_lines):
            return False
        line = self.source_lines[line_number - 1]
        match = _NOSEC_RE.search(line)
        if not match:
            return False
        tokens = _NOSEC_RULE_RE.findall(match.group(1))
        if not tokens:
            return True
        normalized_rule = rule_id.upper()
        equiv_bandit = (
            f"B{normalized_rule[1:]}" if normalized_rule.startswith("S") else normalized_rule
        )
        return any(tok.upper() in {normalized_rule, equiv_bandit} for tok in tokens)

    def _add_finding(self, finding: ASTSecurityFinding) -> None:
        if not self._is_suppressed(finding.line_number, finding.rule_id):
            self.findings.append(finding)

    def visit_Call(self, node: ast.Call) -> None:
        self._check_eval_exec(node)
        self._check_tempfile(node)
        self._check_system(node)
        self._check_subprocess(node)
        self._check_chmod(node)
        self.generic_visit(node)

    def _check_eval_exec(self, node: ast.Call) -> None:
        mod, name = self._resolve_call(node.func)
        if mod not in (None, "builtins"):
            return
        if name == "eval":
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S307",
                    severity="high",
                    message="Use of unsafe eval() call detected",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=True,
                    filename=self.filename,
                )
            )
        elif name == "exec":
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S307",
                    severity="high",
                    message="Use of unsafe exec() call detected",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=False,
                    filename=self.filename,
                )
            )
        elif name == "__import__":
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S307",
                    severity="high",
                    message="Use of dynamic __import__() call detected",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=False,
                    filename=self.filename,
                )
            )

    def _check_tempfile(self, node: ast.Call) -> None:
        mod, name = self._resolve_call(node.func)
        if name == "mktemp" and mod in ("tempfile", None):
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S108",
                    severity="high",
                    message="Insecure tempfile.mktemp() call detected",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=True,
                    filename=self.filename,
                )
            )

    def _check_system(self, node: ast.Call) -> None:
        mod, name = self._resolve_call(node.func)
        if (name == "system" and mod in ("os", None)) or (name == "popen" and mod == "os"):
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S602",
                    severity="high",
                    message=f"Unsafe os.{name} call detected; potential shell injection",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=name == "system",
                    filename=self.filename,
                )
            )

    def _check_subprocess(self, node: ast.Call) -> None:
        mod, name = self._resolve_call(node.func)
        if mod == "subprocess" and name in self._SUBPROCESS_SHELL_FUNCS:
            self._add_finding(
                ASTSecurityFinding(
                    rule_id="S602",
                    severity="high",
                    message=f"Subprocess shell helper subprocess.{name}() detected",
                    line_number=node.lineno,
                    column=node.col_offset,
                    remediable=False,
                    filename=self.filename,
                )
            )
            return
        if self._is_subprocess_call(node.func):
            for kw in node.keywords:
                if kw.arg == "shell" and self._is_truthy_node(kw.value):
                    self._add_finding(
                        ASTSecurityFinding(
                            rule_id="S602",
                            severity="high",
                            message="Subprocess call with shell=True detected",
                            line_number=node.lineno,
                            column=node.col_offset,
                            remediable=True,
                            filename=self.filename,
                        )
                    )

    def _check_chmod(self, node: ast.Call) -> None:
        mod, name = self._resolve_call(node.func)
        if mod != "os" or name != "chmod":
            return
        mode_node: ast.expr | None = None
        if len(node.args) >= REQUIRED_ARG_COUNT:
            mode_node = node.args[1]
        else:
            for kw in node.keywords:
                if kw.arg == "mode":
                    mode_node = kw.value
                    break
        if isinstance(mode_node, ast.Constant):
            mode_val = mode_node.value
            if (
                isinstance(mode_val, int)
                and not isinstance(mode_val, bool)
                and (mode_val == WORLD_WRITABLE_MODE or (mode_val & 0o002) != 0)
            ):
                self._add_finding(
                    ASTSecurityFinding(
                        rule_id="S108",
                        severity="high",
                        message=(
                            f"Insecure world-writable file permissions ({oct(mode_val)}) "
                            "set via os.chmod"
                        ),
                        line_number=node.lineno,
                        column=node.col_offset,
                        remediable=True,
                        filename=self.filename,
                    )
                )

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str):
            val = node.value
            if val.startswith(("/tmp/", "/var/tmp/")):  # nosec B108
                self._add_finding(
                    ASTSecurityFinding(
                        rule_id="S108",
                        severity="medium",
                        message=f"Hardcoded temporary file path detected: {val}",
                        line_number=node.lineno,
                        column=node.col_offset,
                        remediable=True,
                        filename=self.filename,
                    )
                )
        self.generic_visit(node)

    def _is_subprocess_call(self, func_node: ast.AST) -> bool:
        mod, name = self._resolve_call(func_node)
        return mod == "subprocess" and name in self._SUBPROCESS_FUNCS

    def _is_truthy_node(self, node: ast.AST) -> bool:
        if isinstance(node, ast.Constant):
            return bool(node.value)
        return False


class ASTSecurityService:
    """AST Code Security Analysis & Remediation Engine service."""

    def __init__(self, rules_config: dict[str, Any] | None = None) -> None:
        self.rules_config = rules_config or {}

    def analyze_code(self, code: str, filename: str = "<string>") -> ASTSecurityReport:
        """Parse Python code AST and identify security vulnerabilities."""
        if not code.strip():
            return ASTSecurityReport()

        try:
            tree = ast.parse(code, filename=filename)
        except SyntaxError as exc:
            return ASTSecurityReport(
                findings=[
                    ASTSecurityFinding(
                        rule_id="SYNTAX_ERROR",
                        severity="high",
                        message=f"Syntax error during AST parsing: {exc.msg}",
                        line_number=exc.lineno or 1,
                        column=exc.offset or 0,
                        remediable=False,
                        filename=filename,
                    )
                ]
            )

        visitor = _ASTSecurityVisitor(filename=filename, source_lines=code.splitlines())
        visitor.visit(tree)
        return ASTSecurityReport(findings=visitor.findings)

    def _safe_existing_file(self, filepath: str | Path) -> Path | None:
        """Return a regular file Path or None for blank, missing, or invalid paths."""
        if isinstance(filepath, str) and not filepath.strip():
            return None
        path = Path(filepath) if isinstance(filepath, str) else filepath
        try:
            if not path.is_file():
                return None
        except (OSError, ValueError):
            return None
        return path

    @staticmethod
    def _is_within_root(candidate: Path, root_resolved: Path) -> bool:
        """Return True when *candidate* is a non-symlink file inside *root_resolved*."""
        try:
            if candidate.is_symlink():
                return False
            resolved = candidate.resolve(strict=True)
            resolved.relative_to(root_resolved)
        except (OSError, ValueError):
            return False
        return True

    def analyze_file(self, filepath: str | Path) -> ASTSecurityReport:
        """Analyze a Python source file for security vulnerabilities."""
        path = self._safe_existing_file(filepath)
        if path is None:
            return ASTSecurityReport()
        code = path.read_text(encoding="utf-8")
        return self.analyze_code(code, filename=str(path))

    @staticmethod
    def _insert_import_after_header(code: str, import_line: str) -> str:
        """Insert import_line after shebang, encoding, docstring, and __future__ imports."""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return import_line + code
        insert_after_line = 0
        for idx, stmt in enumerate(tree.body):
            is_docstring = (
                idx == 0
                and isinstance(stmt, ast.Expr)
                and isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            )
            is_future_import = isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__"
            if is_docstring or is_future_import:
                insert_after_line = stmt.end_lineno or stmt.lineno
            else:
                break
        if insert_after_line <= 0:
            return import_line + code
        lines = code.splitlines(keepends=True)
        prefix = "".join(lines[:insert_after_line])
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        suffix = "".join(lines[insert_after_line:])
        return prefix + import_line + suffix

    @staticmethod
    def _apply_fix_rule(
        code: str,
        replacements: tuple[tuple[str, str], ...],
        prefix_import: tuple[str, tuple[str, ...]] | None = None,
    ) -> tuple[str, int]:
        updated = code
        for pattern, replacement in replacements:
            updated = re.sub(pattern, replacement, updated)
        if updated == code:
            return code, 0
        if prefix_import is not None:
            import_line, markers = prefix_import
            if not any(m in updated for m in markers):
                updated = ASTSecurityService._insert_import_after_header(updated, import_line)
        return updated, 1

    def auto_fix_code(self, code: str, filename: str = "<string>") -> tuple[str, ASTSecurityReport]:
        """Automatically repair remediable AST security warnings in python code string.

        Returns a tuple of (repaired_code, updated_report).
        """
        initial_report = self.analyze_code(code, filename=filename)
        if not initial_report.findings:
            return code, initial_report

        rules: list[
            tuple[
                bool,
                tuple[tuple[str, str], ...],
                tuple[str, tuple[str, ...]] | None,
            ]
        ] = [
            (
                any(f.rule_id == "S108" and "mktemp" in f.message for f in initial_report.findings),
                (
                    (r"\btempfile\.mktemp\(\)", "tempfile.NamedTemporaryFile().name"),
                    (r"\bmktemp\(\)", "tempfile.NamedTemporaryFile().name"),
                ),
                None,
            ),
            (
                any(
                    f.rule_id == "S108" and "Hardcoded" in f.message
                    for f in initial_report.findings
                ),
                (
                    (
                        r"(['\"])/tmp/([a-zA-Z0-9_\-\.]+)\1",
                        r"str(Path(tempfile.gettempdir()) / '\2')",
                    ),
                    (
                        r"(['\"])/var/tmp/([a-zA-Z0-9_\-\.]+)\1",
                        r"str(Path(tempfile.gettempdir()) / '\2')",
                    ),
                ),
                None,
            ),
            (
                any(f.rule_id == "S108" and "0o777" in f.message for f in initial_report.findings),
                ((r"0o777", "0o700"),),
                None,
            ),
            (
                any(
                    f.rule_id == "S602" and "shell=True" in f.message
                    for f in initial_report.findings
                ),
                ((r"\bshell\s*=\s*True\b", "shell=False"),),
                None,
            ),
            (
                any(f.rule_id == "S307" and "eval" in f.message for f in initial_report.findings),
                ((r"\beval\(", "ast.literal_eval("),),
                ("import ast\n", ("import ast", "from ast import")),
            ),
            (
                any(
                    f.rule_id == "S602" and "os.system" in f.message
                    for f in initial_report.findings
                ),
                ((r"\bos\.system\(([^)]+)\)", r"subprocess.run([\1], shell=False, check=True)"),),
                ("import subprocess\n", ("import subprocess",)),
            ),
        ]

        repaired_code = code
        repaired_count = 0
        for applies, replacements, prefix_import in rules:
            if not applies:
                continue
            repaired_code, delta = self._apply_fix_rule(repaired_code, replacements, prefix_import)
            repaired_count += delta

        new_report = self.analyze_code(repaired_code, filename=filename)
        new_report.repaired_count = repaired_count
        return repaired_code, new_report

    def auto_fix_file(self, filepath: str | Path) -> ASTSecurityReport:
        """Auto-fix remediable security issues in a file and overwrite it."""
        path = self._safe_existing_file(filepath)
        if path is None:
            return ASTSecurityReport()
        code = path.read_text(encoding="utf-8")
        repaired_code, report = self.auto_fix_code(code, filename=str(path))
        path.write_text(repaired_code, encoding="utf-8")
        return report

    def _remediate_directory(self, path: Path, *, auto_fix: bool) -> ASTSecurityReport:
        """Scan or auto-fix Python files strictly inside *path* without following symlinks."""
        all_findings: list[ASTSecurityFinding] = []
        total_repaired = 0
        root_resolved = path.resolve()
        for py_file in path.glob("**/*.py"):
            if not self._is_within_root(py_file, root_resolved):
                continue
            rep = self.auto_fix_file(py_file) if auto_fix else self.analyze_file(py_file)
            all_findings.extend(rep.findings)
            total_repaired += rep.repaired_count
        return ASTSecurityReport(findings=all_findings, repaired_count=total_repaired)

    def run_remediation(
        self, target: str | Path | dict[str, str], *, auto_fix: bool = False
    ) -> ASTSecurityReport:
        """Run AST security analysis or remediation mode across target code/files."""
        if isinstance(target, dict):
            all_findings: list[ASTSecurityFinding] = []
            total_repaired = 0
            for fname, code in target.items():
                if auto_fix:
                    repaired_code, rep = self.auto_fix_code(code, filename=fname)
                    target[fname] = repaired_code
                    all_findings.extend(rep.findings)
                    total_repaired += rep.repaired_count
                else:
                    rep = self.analyze_code(code, filename=fname)
                    all_findings.extend(rep.findings)
            return ASTSecurityReport(findings=all_findings, repaired_count=total_repaired)

        if isinstance(target, str) and not target.strip():
            return ASTSecurityReport()

        path = Path(target) if isinstance(target, str) else target
        try:
            is_file = path.is_file()
            is_dir = False if is_file else path.is_dir()
        except (OSError, ValueError):
            is_file = False
            is_dir = False

        if is_file:
            return self.auto_fix_file(path) if auto_fix else self.analyze_file(path)

        if is_dir:
            return self._remediate_directory(path, auto_fix=auto_fix)

        code_str = str(target)
        if auto_fix:
            _, rep = self.auto_fix_code(code_str)
            return rep
        return self.analyze_code(code_str)
