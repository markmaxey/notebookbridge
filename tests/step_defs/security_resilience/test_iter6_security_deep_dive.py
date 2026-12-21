"""BDD step definitions for Iteration 6 Security Deep-Dive Regression Suite."""

from __future__ import annotations

import asyncio
import http.server
import json
import logging
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.recursive_url_crawler import (
    RecursiveUrlCrawler,
    canonicalize_url,
)
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.ci_security_gate import CISecurityGate
from notebookbridge.services.cve_audit_service import CVEAuditService
from notebookbridge.services.event_hub import PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
)

FEATURE = "../../features/security_resilience/iter6_security_deep_dive.feature"

_FAKE_BEARER = "eyJhbGciOiJIUzI1NiJ9.fake_payload.fake_sig"  # pragma: allowlist secret
_FAKE_URL_PASS = "s3cr3t_url_pass_99"  # noqa: S105 # pragma: allowlist secret
_FAKE_ACCESS_TOKEN = "tok_live_abc123def456"  # noqa: S105 # pragma: allowlist secret
_FAKE_CLIENT_SECRET = "cs_live_xyz987uvw654"  # noqa: S105 # pragma: allowlist secret
_FAKE_API_KEY = "ak_test_112233445566"  # pragma: allowlist secret
_FAKE_QUERY_SECRET = "qs_secret_99887766"  # noqa: S105 # pragma: allowlist secret


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


class _QuietHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802
        body = b"<html><title>Local OK</title><body><p>Hello Local</p></body></html>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        _ = (format, args)


class _DenyPathPolicy(EthicalCrawlingPolicy):
    def __init__(self, denied_substring: str) -> None:
        super().__init__(respect_robotstxt=False)
        self._denied_substring = denied_substring

    def can_fetch(self, url: str, user_agent: str | None = None) -> bool:
        _ = user_agent
        return self._denied_substring not in url


@scenario(
    FEATURE,
    "html_cleaner strips svg, math, iframe, object, embed, and template payloads in fallback mode",
)
def test_html_cleaner_strips_unsafe_tags() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "discover_rss_feeds rejects unsafe URL schemes and control characters",
)
def test_discover_rss_feeds_rejects_unsafe_schemes() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "BoilerplateFilter default noise tags strip svg, math, iframe, object, embed, and template",
)
def test_boilerplate_filter_strips_unsafe_tags() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "RecursiveUrlCrawler blocks SSRF targets by default and permits local server with allow_local",
)
def test_crawler_ssrf_and_allow_local() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "RecursiveUrlCrawler blocks redirect chains to loopback, private IP, metadata, "
    "and unsafe schemes",
)
def test_crawler_blocks_unsafe_redirects() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "canonicalize_url strips credentials and rejects control characters while crawl "
    "enforces robots policy",
)
def test_canonicalize_and_robots_enforcement() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "SubprocessGuard forbids shell=True and handles null bytes and metacharacters safely",
)
def test_subprocess_guard_hardening() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "ASTSecurityService detects aliased imports, __import__, os.popen, getoutput, "
    "and world-writable chmod",
)
def test_ast_security_aliased_bypasses() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "CVEAuditService blocks package argument injection and survives malformed pip-audit JSON",
)
def test_cve_audit_arg_injection_and_malformed_json() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "CISecurityGate scrubs Bearer headers, URL credentials, compound secrets, and survives "
    "malformed Bandit JSON",
)
def test_ci_security_gate_secret_scrub_and_bandit_json() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "HardenedEventHub scrubs secrets from warning logs when pruning failing subscribers",
)
def test_hardened_event_hub_scrubs_secrets() -> None:
    """Scenario wrapper."""


# --- Scenario 1 & 3: HTML / Boilerplate unsafe tags ---


_UNSAFE_MARKERS = (
    "EVIL_SCRIPT",
    "EVIL_STYLE",
    "EVIL_NOSCRIPT",
    "EVIL_SVG",
    "EVIL_MATH",
    "EVIL_IFRAME",
    "EVIL_OBJECT",
    "EVIL_EMBED",
    "EVIL_TEMPLATE",
)


@given(
    "hostile HTML containing script, style, noscript, svg, math, iframe, object, "
    "embed, and template tags",
    target_fixture="ctx",
)
def given_hostile_html() -> dict[str, Any]:
    html = (
        "<html><body><main>"
        "<script>EVIL_SCRIPT</script>"
        "<style>.x { content: 'EVIL_STYLE'; }</style>"
        "<noscript>EVIL_NOSCRIPT</noscript>"
        "<svg onload='alert(1)'><desc>EVIL_SVG</desc></svg>"
        "<math><mtext>EVIL_MATH</mtext></math>"
        "<iframe srcdoc='<script>alert(1)</script>'>EVIL_IFRAME</iframe>"
        "<object data='evil.swf'>EVIL_OBJECT</object>"
        "<embed src='evil.swf' title='EVIL_EMBED'>"
        "<template>EVIL_TEMPLATE</template>"
        "<p>Safe Content Line</p>"
        "</main></body></html>"
    )
    return {"html": html}


@when("clean_html_to_markdown processes the payload")
def when_clean_html_runs(ctx: dict[str, Any]) -> None:
    with patch("notebookbridge.extractors.html_cleaner.trafilatura.extract", return_value=None):
        ctx["output"] = clean_html_to_markdown(ctx["html"])


@given(
    "HTML with safe main text alongside svg, math, iframe, object, embed, and template payloads",
    target_fixture="ctx",
)
def given_boilerplate_hostile_html() -> dict[str, Any]:
    return given_hostile_html()


@when("BoilerplateFilter cleans the HTML with default settings")
def when_boilerplate_runs(ctx: dict[str, Any]) -> None:
    ctx["output"] = BoilerplateFilter().clean_html(ctx["html"])


@then("none of the unsafe tag contents appear in the cleaned output")
@then("none of the unsafe tag contents appear in the filtered text")
def then_no_unsafe_markers(ctx: dict[str, Any]) -> None:
    output = ctx["output"]
    for marker in _UNSAFE_MARKERS:
        assert marker not in output, f"Found unsafe marker {marker} in {output!r}"


@then("safe article text is preserved")
def then_safe_text_preserved(ctx: dict[str, Any]) -> None:
    assert "Safe Content Line" in ctx["output"]


# --- Scenario 2: discover_rss_feeds ---


@given(
    "HTML head links containing javascript, data, file, vbscript, control-char, and valid RSS URLs",
    target_fixture="ctx",
)
def given_rss_html() -> dict[str, Any]:
    html = (
        "<html><head>"
        '<link rel="alternate" type="application/rss+xml" href="javascript:alert(1)">'
        '<link rel="alternate" type="application/rss+xml" href="data:text/xml,<rss/>">'
        '<link rel="alternate" type="application/rss+xml" href="file:///etc/passwd">'
        '<link rel="alternate" type="application/rss+xml" href="vbscript:msgbox(1)">'
        '<link rel="alternate" type="application/rss+xml" href="/bad\r\nheader.xml">'
        '<link rel="alternate" type="application/rss+xml" href="/feed.xml">'
        '<link rel="alternate" type="application/atom+xml" href="https://example.com/atom.xml">'
        "</head></html>"
    )
    return {"html": html}


@when("discover_rss_feeds scans the HTML with a base URL")
def when_discover_rss(ctx: dict[str, Any]) -> None:
    ctx["feeds"] = discover_rss_feeds(ctx["html"], base_url="https://example.com/blog/")
    ctx["feeds_no_base"] = discover_rss_feeds(ctx["html"], base_url="")


@then("only valid HTTP and HTTPS feed URLs are returned")
def then_only_valid_feeds(ctx: dict[str, Any]) -> None:
    assert ctx["feeds"] == [
        "https://example.com/feed.xml",
        "https://example.com/atom.xml",
    ]
    assert ctx["feeds_no_base"] == ["/feed.xml", "https://example.com/atom.xml"]


# --- Scenario 4: RecursiveUrlCrawler SSRF & allow_local ---


@given("a local HTTP server serving a valid HTML document", target_fixture="ctx")
def given_local_http_server() -> dict[str, Any]:
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _QuietHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return {"server": server, "url": f"http://127.0.0.1:{port}/index.html"}


@when("RecursiveUrlCrawler fetches hostile SSRF URLs with default settings")
def when_crawler_fetches_ssrf(ctx: dict[str, Any]) -> None:
    ssrf_urls = [
        "http://127.0.0.1:8080/admin",
        "http://localhost/internal",
        "http://sub.localhost/internal",
        "http://[::1]:8080/secret",
        "http://[::ffff:127.0.0.1]:8080/secret",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://10.0.0.1/private",
        "http://192.168.1.1/router",
        "http://0.0.0.0:8000/",
        "file:///etc/passwd",
        "javascript:alert(1)",
    ]
    default_crawler = RecursiveUrlCrawler(policy=EthicalCrawlingPolicy(respect_robotstxt=False))
    results: dict[str, Any] = {}
    for target in ssrf_urls:
        doc, err = default_crawler._default_fetch_with_error(target)  # noqa: SLF001
        results[target] = (doc, err)
    ctx["ssrf_results"] = results

    local_crawler = RecursiveUrlCrawler(
        max_depth=0,
        policy=EthicalCrawlingPolicy(respect_robotstxt=False),
        allow_local=True,
    )
    try:
        ctx["local_outcome"] = local_crawler.crawl_with_report(ctx["url"])
    finally:
        ctx["server"].shutdown()
        ctx["server"].server_close()


@then("every SSRF URL is blocked with a transport error")
def then_ssrf_blocked(ctx: dict[str, Any]) -> None:
    for target, (doc, err) in ctx["ssrf_results"].items():
        assert doc is None, f"Expected SSRF target to be blocked: {target}"
        assert err is not None
        assert err.reason == "transport"


@then("fetching the local HTTP server succeeds when allow_local is enabled")
def then_local_succeeds(ctx: dict[str, Any]) -> None:
    outcome = ctx["local_outcome"]
    assert len(outcome.documents) == 1
    assert "Hello Local" in outcome.documents[0].content


# --- Scenario 5: Redirect SSRF ---


@given(
    "a mocked public URL that redirects to loopback, IPv4-mapped IPv6, metadata, and file targets",
    target_fixture="ctx",
)
def given_redirect_targets() -> dict[str, Any]:
    return {
        "targets": [
            "http://127.0.0.1:9000/secret",
            "http://[::ffff:127.0.0.1]/secret",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.1.2.3/internal",
            "file:///etc/passwd",
        ]
    }


@when("RecursiveUrlCrawler follows the redirects with default settings")
def when_crawler_follows_redirects(ctx: dict[str, Any]) -> None:
    crawler = RecursiveUrlCrawler(policy=EthicalCrawlingPolicy(respect_robotstxt=False))
    outcomes: list[tuple[str, int, Any, Any]] = []
    for location in ctx["targets"]:
        redirect_resp = httpx.Response(302, headers={"Location": location})
        with patch(
            "notebookbridge.extractors.recursive_url_crawler.httpx.get",
            return_value=redirect_resp,
        ) as mock_get:
            doc, err = crawler._default_fetch_with_error("https://example.com/start")  # noqa: SLF001
            outcomes.append((location, mock_get.call_count, doc, err))
    ctx["redirect_outcomes"] = outcomes


@then("every unsafe redirect target is blocked before a second request is issued")
def then_redirects_blocked(ctx: dict[str, Any]) -> None:
    for location, call_count, doc, err in ctx["redirect_outcomes"]:
        assert call_count == 1, f"Redirect to {location} triggered {call_count} requests"
        assert doc is None
        assert err is not None
        assert err.reason == "transport"


# --- Scenario 6: canonicalize_url & robots policy ---


@given(
    "URLs with embedded credentials and control characters and a crawler with a "
    "link-denying policy",
    target_fixture="ctx",
)
def given_canon_and_policy() -> dict[str, Any]:
    return {
        "cred_url": f"https://admin:{_FAKE_URL_PASS}@example.com/docs?b=2&a=1",
        "ctrl_url": "https://example.com/path\r\nX-Injected: 1",
        "null_url": "https://example.com/path\x00.html",
        "policy": _DenyPathPolicy("/blocked"),
    }


@when("canonicalize_url normalizes the URLs and crawl traverses a seed with a disallowed link")
def when_canon_and_crawl(ctx: dict[str, Any]) -> None:
    ctx["canon_cred"] = canonicalize_url(ctx["cred_url"])
    ctx["canon_ctrl"] = canonicalize_url(ctx["ctrl_url"])
    ctx["canon_null"] = canonicalize_url(ctx["null_url"])

    fetched: list[str] = []

    def fake_fetcher(url: str) -> str:
        fetched.append(url)
        return (
            '<a href="https://example.com/blocked/secret">Secret</a>'
            '<a href="https://example.com/allowed">Allowed</a>'
        )

    crawler = RecursiveUrlCrawler(
        max_depth=1,
        fetcher=fake_fetcher,
        policy=ctx["policy"],
    )
    crawler.crawl("https://example.com/root")
    ctx["fetched"] = fetched


@then("credentials are stripped and control-character URLs are rejected")
def then_creds_stripped(ctx: dict[str, Any]) -> None:
    assert _FAKE_URL_PASS not in ctx["canon_cred"]
    assert ctx["canon_cred"] == "https://example.com/docs?a=1&b=2"
    assert ctx["canon_ctrl"] == ""
    assert ctx["canon_null"] == ""


@then("the disallowed discovered link is not fetched")
def then_disallowed_link_skipped(ctx: dict[str, Any]) -> None:
    assert "https://example.com/allowed" in ctx["fetched"]
    assert "https://example.com/blocked/secret" not in ctx["fetched"]


# --- Scenario 7: SubprocessGuard ---


@given("a SubprocessGuard instance", target_fixture="ctx")
def given_subprocess_guard() -> dict[str, Any]:
    return {"guard": SubprocessGuard(default_timeout=5.0)}


@when(
    "invoked with shell=True, null-byte arguments, a non-existent binary, and literal "
    "shell metacharacters"
)
def when_subprocess_guard_invoked(ctx: dict[str, Any]) -> None:
    guard: SubprocessGuard = ctx["guard"]
    with pytest.raises(ValueError, match="shell=True"):
        guard.run([sys.executable, "-c", "print('x')"], shell=True)  # noqa: S604
    ctx["shell_blocked"] = True

    with pytest.raises(SubprocessExecutionError):
        guard.run([sys.executable, "-c", "print('x\x00y')"])
    ctx["null_blocked"] = True

    with pytest.raises(SubprocessExecutionError):
        guard.run(["definitely_nonexistent_binary_iter6_ws4"])
    ctx["missing_blocked"] = True

    payload = "safe; echo INJECTED && whoami"
    res = guard.run(
        [sys.executable, "-c", "import sys; print(sys.argv[1])", payload],
        text=True,
    )
    ctx["literal_output"] = res.stdout.strip()
    ctx["payload"] = payload


@then(
    "shell=True raises ValueError and null-byte and missing binaries raise SubprocessExecutionError"
)
def then_subprocess_errors_raised(ctx: dict[str, Any]) -> None:
    assert ctx["shell_blocked"] is True
    assert ctx["null_blocked"] is True
    assert ctx["missing_blocked"] is True


@then("shell metacharacters in list arguments are passed literally without shell execution")
def then_metacharacters_literal(ctx: dict[str, Any]) -> None:
    assert ctx["literal_output"] == ctx["payload"]


# --- Scenario 8: ASTSecurityService ---


@given(
    "Python snippets using aliased os, subprocess, tempfile, and builtins imports plus "
    "malformed source",
    target_fixture="ctx",
)
def given_ast_snippets(tmp_path: Path) -> dict[str, Any]:
    root = tmp_path / "repo"
    root.mkdir()
    outside = tmp_path / "outside.py"
    outside.write_text("eval('1+1')\n", encoding="utf-8")
    link = root / "escape.py"
    link.symlink_to(outside)

    return {
        "snippets": {
            "os_alias": "import os as o\no.system('id')\n",
            "os_from": "from os import system as run_cmd\nrun_cmd('id')\n",
            "os_popen": "import os\nos.popen('id')\n",
            "sp_alias": "import subprocess as sp\nsp.run('id', shell=True)\n",
            "sp_getoutput": "from subprocess import getoutput as go\ngo('id')\n",
            "tf_alias": "from tempfile import mktemp as mkt\nmkt()\n",
            "builtins_eval": "import builtins as b\nb.eval('1+1')\n",
            "dyn_import": "__import__('os').system('id')\n",
            "chmod_666": "import os\nos.chmod('a', 0o666)\n",
            "syntax": "def broken(:\n    pass\n",
        },
        "root": root,
    }


@when("ASTSecurityService analyzes each snippet and a directory containing an escaping symlink")
def when_ast_analyzes(ctx: dict[str, Any]) -> None:
    service = ASTSecurityService()
    ctx["reports"] = {name: service.analyze_code(code) for name, code in ctx["snippets"].items()}
    ctx["dir_report"] = service.run_remediation(ctx["root"], auto_fix=False)


@then("every bypass pattern and syntax error is flagged")
def then_ast_flags_all(ctx: dict[str, Any]) -> None:
    for name, report in ctx["reports"].items():
        assert report.high_severity_count >= 1, (
            f"Expected finding for {name}, got {report.findings}"
        )


@then("the escaping symlink is ignored")
def then_escaping_symlink_ignored(ctx: dict[str, Any]) -> None:
    assert ctx["dir_report"].total_count == 0


# --- Scenario 9: CVEAuditService ---


@given("hostile package names and malformed pip-audit JSON payloads", target_fixture="ctx")
def given_cve_hostile_inputs() -> dict[str, Any]:
    return {
        "bad_packages": [
            "",
            "--index-url=https://evil.example/simple",
            "-r",
            "pkg; id",
            "pkg\x00name",
            "pkg with spaces",
        ],
        "malformed_json": [
            {"dependencies": "not-a-list"},
            {"dependencies": ["not-a-dict"]},
            {"dependencies": [{"name": "requests", "vulns": "not-a-list"}]},
            {"dependencies": [{"name": "requests", "vulns": ["not-a-dict"]}]},
            "just-a-string",
            12345,
        ],
    }


@when("CVEAuditService validates upgrades and parses the payloads")
def when_cve_validates(ctx: dict[str, Any]) -> None:
    called: list[str] = []
    service = CVEAuditService(lock_upgrader=lambda pkg: (called.append(pkg), True)[1])
    ctx["upgrade_results"] = [service.upgrade_dependency_lock(p) for p in ctx["bad_packages"]]
    ctx["called"] = called
    ctx["parsed_results"] = [
        CVEAuditService._parse_pip_audit_json(payload)  # noqa: SLF001
        for payload in ctx["malformed_json"]
    ]


@then("flag-like and metacharacter package names are rejected")
def then_bad_packages_rejected(ctx: dict[str, Any]) -> None:
    assert all(res is False for res in ctx["upgrade_results"])
    assert ctx["called"] == []


@then("malformed JSON shapes return empty lists without crashing")
def then_malformed_json_empty(ctx: dict[str, Any]) -> None:
    assert all(res == [] for res in ctx["parsed_results"])


# --- Scenario 10: CISecurityGate ---


@given(
    "diagnostic logs containing Bearer headers, URL credentials, compound keys, and "
    "query-string secrets",
    target_fixture="ctx",
)
def given_ci_gate_logs() -> dict[str, Any]:
    raw_log = (
        f"Authorization: Bearer {_FAKE_BEARER}\n"
        f"Upstream: https://svc:{_FAKE_URL_PASS}@api.example.com/v1\n"
        f"access_token={_FAKE_ACCESS_TOKEN}\n"
        f"client_secret: {_FAKE_CLIENT_SECRET}\n"
        f"x-api-key: {_FAKE_API_KEY}\n"
        f"GET https://example.com/hook?api_key={_FAKE_QUERY_SECRET}&ok=1\n"
        "Email: alice@example.com Path: /home/alice IP: 10.20.30.40\n"
    )
    return {"raw_log": raw_log, "gate": CISecurityGate(pii_scrub_enabled=True)}


@when("CISecurityGate sanitizes the log and parses malformed Bandit JSON outputs")
def when_ci_gate_runs(ctx: dict[str, Any]) -> None:
    ctx["sanitized"] = ctx["gate"].sanitize_log(ctx["raw_log"])
    bad_outputs = [
        json.dumps(["not-a-dict"]),
        json.dumps({"results": "not-a-list"}),
        json.dumps({"results": ["not-a-dict"]}),
    ]
    parsed: list[list[dict[str, Any]]] = []
    for stdout in bad_outputs:
        completed = subprocess.CompletedProcess(
            args=["uv", "run", "bandit"],
            returncode=0,
            stdout=stdout,
            stderr="",
        )
        with patch(
            "notebookbridge.services.ci_security_gate.subprocess.run",
            return_value=completed,
        ):
            parsed.append(CISecurityGate._collect_bandit_vulns(Path("src"), []))  # noqa: SLF001
    ctx["bandit_parsed"] = parsed


@then("no secret values remain in the sanitized log")
def then_no_secrets_in_ci_log(ctx: dict[str, Any]) -> None:
    sanitized = ctx["sanitized"]
    for secret in (
        _FAKE_BEARER,
        _FAKE_URL_PASS,
        _FAKE_ACCESS_TOKEN,
        _FAKE_CLIENT_SECRET,
        _FAKE_API_KEY,
        _FAKE_QUERY_SECRET,
        "alice@example.com",
        "/home/alice",
        "10.20.30.40",
    ):
        assert secret not in sanitized, f"Secret leaked in sanitized log: {secret}"


@then("malformed Bandit JSON returns a structured error or empty list without crashing")
def then_bandit_json_safe(ctx: dict[str, Any]) -> None:
    assert ctx["bandit_parsed"][0][0]["cve_id"] == "BANDIT_EXECUTION_ERROR"
    assert ctx["bandit_parsed"][1] == []
    assert ctx["bandit_parsed"][2] == []


# --- Scenario 11: HardenedEventHub ---


@given(
    "a HardenedEventHub with failing sync and async subscribers whose errors contain secrets",
    target_fixture="ctx",
)
def given_hardened_hub() -> dict[str, Any]:
    hub = HardenedEventHub()

    def bad_sync(event: PipelineEvent) -> None:
        _ = event
        msg = f"Failed auth Authorization: Bearer {_FAKE_BEARER} token={_FAKE_ACCESS_TOKEN}"
        raise RuntimeError(msg)

    async def bad_async(event: PipelineEvent) -> None:
        _ = event
        msg = f"URL https://user:{_FAKE_URL_PASS}@example.com failed"
        raise RuntimeError(msg)

    hub.subscribe(bad_sync)
    hub.subscribe(bad_async)
    return {"hub": hub}


@when("publish and publish_sync execute with caplog capturing warnings")
def when_hub_publishes(ctx: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    hub: HardenedEventHub = ctx["hub"]
    event = PipelineEvent(
        event_type="LOG_MESSAGE",
        payload={"msg": "test"},
    )
    with caplog.at_level(logging.WARNING, logger="notebookbridge.services.hardened_event_hub"):
        hub.publish_sync(event)
        asyncio.run(hub.publish(event))
    ctx["log_text"] = caplog.text


@then("the failing subscribers are pruned")
def then_subscribers_pruned(ctx: dict[str, Any]) -> None:
    assert ctx["hub"].subscriber_count == 0


@then("no raw secrets appear in the logged warnings")
def then_no_secrets_in_hub_logs(ctx: dict[str, Any]) -> None:
    log_text = ctx["log_text"]
    assert _FAKE_BEARER not in log_text
    assert _FAKE_ACCESS_TOKEN not in log_text
    assert _FAKE_URL_PASS not in log_text
    assert "[REDACTED]" in log_text
    assert "[REDACTED_CRED]" in log_text
