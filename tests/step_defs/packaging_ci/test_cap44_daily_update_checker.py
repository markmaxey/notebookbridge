"""BDD step definitions for Cap 44.2 daily GitHub Releases update checker."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.services.update_checker import (
    DailyUpdateChecker,
    HttpResponse,
    UpdateVerificationError,
)

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/packaging_ci/cap44_daily_update_checker.feature"


@dataclass
class FakeClock:
    now: float

    def __call__(self) -> float:
        return self.now


class FakeHttpClient:
    def __init__(self, responses: list[HttpResponse | Exception]) -> None:
        self._responses = list(responses)
        self.calls: list[str] = []

    def get(self, url: str) -> HttpResponse:
        self.calls.append(url)
        if not self._responses:
            msg = f"Unexpected HTTP call to {url}"
            raise AssertionError(msg)
        nxt = self._responses.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Detect newer semver release once per day using injected clock and HTTP client",
)
def test_detect_newer_semver_once_per_day() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Ignore equal or downgrade releases and handle offline or 403 rate-limited responses",
)
def test_ignore_equal_downgrade_offline_403() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Reject downloaded installer when SHA-256 checksum mismatches or file is truncated",
)
def test_reject_mismatched_or_truncated_installer() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Construct Windows msiexec /passive upgrade command only after SHA-256 verification",
)
def test_construct_windows_msiexec_command() -> None:
    pass


@given(
    'an update checker with an injected clock and HTTP client returning latest tag "v4.1.0" '
    'for current version "4.0.0"'
)
def given_checker_with_newer_release(tmp_path: Path, ctx: dict[str, Any]) -> None:
    clock = FakeClock(now=1_700_000_000.0)
    payload = json.dumps(
        {
            "tag_name": "v4.1.0",
            "assets": [
                {
                    "name": "notebookbridge-windows-x86_64.msi",
                    "browser_download_url": "https://example.invalid/nb-4.1.0.msi",
                }
            ],
        }
    ).encode("utf-8")
    http = FakeHttpClient(
        [
            HttpResponse(status_code=200, body=payload),
            HttpResponse(status_code=200, body=payload),
        ]
    )
    state_path = tmp_path / "update_state.json"
    ctx["clock"] = clock
    ctx["http"] = http
    ctx["state_path"] = state_path
    ctx["checker"] = DailyUpdateChecker(
        current_version="4.0.0",
        state_path=state_path,
        http_client=http,
        clock=clock,
    )


@when("checking for updates twice within the same 24-hour window")
def when_check_twice_same_day(ctx: dict[str, Any]) -> None:
    checker: DailyUpdateChecker = ctx["checker"]
    ctx["first"] = checker.check_for_updates()
    ctx["clock"].now += 3600.0
    ctx["second"] = checker.check_for_updates()


@then('the first check queries the GitHub Releases API and reports update "4.1.0" as available')
def then_first_check_reports_update(ctx: dict[str, Any]) -> None:
    assert ctx["first"].status == "update_available"
    assert ctx["first"].available_version == "4.1.0"
    assert len(ctx["http"].calls) == 1


@then(
    "the second check within 24 hours reuses the cached check result "
    "without calling the HTTP client"
)
def then_second_check_uses_cache(ctx: dict[str, Any]) -> None:
    assert ctx["second"].status == "update_available"
    assert ctx["second"].available_version == "4.1.0"
    assert len(ctx["http"].calls) == 1


@then("advancing the injected clock past 24 hours triggers a fresh GitHub Releases API request")
def then_advancing_clock_refetches(ctx: dict[str, Any]) -> None:
    ctx["clock"].now += 86_401.0
    third = ctx["checker"].check_for_updates()
    assert third.status == "update_available"
    assert len(ctx["http"].calls) == 2


@given('an update checker configured for current version "4.0.0"')
def given_checker_for_error_cases(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ctx["tmp_path"] = tmp_path


@when(
    'the GitHub Releases API returns equal version "v4.0.0", older version "v3.12.1", '
    "HTTP 403 rate limit, corrupt JSON, or a network offline error"
)
def when_api_returns_non_upgrade_cases(ctx: dict[str, Any]) -> None:
    cases: list[tuple[str, HttpResponse | Exception]] = [
        ("equal", HttpResponse(status_code=200, body=json.dumps({"tag_name": "v4.0.0"}).encode())),
        (
            "downgrade",
            HttpResponse(status_code=200, body=json.dumps({"tag_name": "v3.12.1"}).encode()),
        ),
        ("rate_limit", HttpResponse(status_code=403, body=b"rate limit exceeded")),
        ("corrupt_json", HttpResponse(status_code=200, body=b"{broken json")),
        ("offline", ConnectionError("network unreachable")),
    ]
    results = []
    for name, response in cases:
        state_path = ctx["tmp_path"] / f"{name}_state.json"
        checker = DailyUpdateChecker(
            current_version="4.0.0",
            state_path=state_path,
            http_client=FakeHttpClient([response]),
            clock=FakeClock(now=1_700_000_000.0),
        )
        results.append((name, state_path, checker.check_for_updates()))
    ctx["results"] = results


@then("no upgrade offer is surfaced to the user")
def then_no_upgrade_offer(ctx: dict[str, Any]) -> None:
    for _name, _path, res in ctx["results"]:
        assert res.status != "update_available"
        assert res.available_version is None


@then(
    "the checker returns a non-fatal status without crashing or corrupting "
    'persisted "update_state.json"'
)
def then_non_fatal_and_valid_state(ctx: dict[str, Any]) -> None:
    for _name, state_path, res in ctx["results"]:
        assert res.status in {"up_to_date", "rate_limited", "error"}
        if state_path.exists():
            parsed = json.loads(state_path.read_text(encoding="utf-8"))
            assert isinstance(parsed, dict)


@given("an available release asset with expected SHA-256 digest in the release checksum manifest")
def given_release_asset_with_checksum(tmp_path: Path, ctx: dict[str, Any]) -> None:
    good_bytes = b"valid-msi-payload-bytes"
    ctx["good_bytes"] = good_bytes
    ctx["expected_sha256"] = hashlib.sha256(good_bytes).hexdigest()
    ctx["tmp_path"] = tmp_path


@when('the downloaded ".msi" bytes have a mismatched SHA-256 digest or are truncated mid-transfer')
def when_download_corrupt_or_truncated(ctx: dict[str, Any]) -> None:
    tampered = b"tampered-msi-payload!!"
    truncated = ctx["good_bytes"][:5]
    errors: list[Exception] = []
    paths: list[Path] = []
    for idx, payload in enumerate((tampered, truncated)):
        dest = ctx["tmp_path"] / f"bad_{idx}.msi"
        paths.append(dest)
        checker = DailyUpdateChecker(
            current_version="4.0.0",
            state_path=ctx["tmp_path"] / f"state_{idx}.json",
            http_client=FakeHttpClient([HttpResponse(status_code=200, body=payload)]),
            clock=FakeClock(now=1_700_000_000.0),
        )
        with pytest.raises(UpdateVerificationError) as exc_info:
            checker.download_and_verify(
                "https://example.invalid/nb.msi",
                ctx["expected_sha256"],
                dest,
            )
        errors.append(exc_info.value)
    ctx["errors"] = errors
    ctx["bad_paths"] = paths


@then("the update checker rejects the artifact and deletes the unverified partial file")
def then_reject_and_delete(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == 2
    for path in ctx["bad_paths"]:
        assert not path.exists()


@then("no installer process is launched")
def then_no_installer_launched(ctx: dict[str, Any]) -> None:
    # Verification failure raises before any launch command can be constructed.
    assert all(isinstance(err, UpdateVerificationError) for err in ctx["errors"])


@given('a downloaded ".msi" installer whose computed SHA-256 matches the expected release digest')
def given_verified_msi(tmp_path: Path, ctx: dict[str, Any]) -> None:
    payload = b"verified-msi-installer-content"
    expected = hashlib.sha256(payload).hexdigest()
    dest = tmp_path / "notebookbridge-4.1.0.msi"
    checker = DailyUpdateChecker(
        current_version="4.0.0",
        state_path=tmp_path / "update_state.json",
        http_client=FakeHttpClient([HttpResponse(status_code=200, body=payload)]),
        clock=FakeClock(now=1_700_000_000.0),
    )
    verified = checker.download_and_verify(
        "https://example.invalid/nb-4.1.0.msi",
        expected,
        dest,
    )
    ctx["checker"] = checker
    ctx["verified_path"] = verified
    ctx["unverified_path"] = tmp_path / "unverified.msi"
    ctx["unverified_path"].write_bytes(b"rogue")


@when("requesting the Windows in-place upgrade launch command")
def when_request_upgrade_command(ctx: dict[str, Any]) -> None:
    ctx["cmd"] = ctx["checker"].build_windows_upgrade_command(ctx["verified_path"])


@then('the checker returns the command tokens for "msiexec /i <verified-path> /passive"')
def then_msiexec_command_returned(ctx: dict[str, Any]) -> None:
    assert ctx["cmd"] == ["msiexec", "/i", str(ctx["verified_path"]), "/passive"]


@then(
    "attempting to construct the launch command for an unverified artifact "
    "raises a verification error"
)
def then_unverified_raises(ctx: dict[str, Any]) -> None:
    with pytest.raises(UpdateVerificationError):
        ctx["checker"].build_windows_upgrade_command(ctx["unverified_path"])
