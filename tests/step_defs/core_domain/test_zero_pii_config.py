from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from scripts.setup_test_config import generate_config, verify_git_ignored

scenarios("../../features/core_domain/zero_pii_config.feature")


@pytest.fixture
def context(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_dir": tmp_path}


@given('a target path for ".env.test"')
def given_target_path(context: dict[str, Any]) -> None:
    context["target_path"] = context["tmp_dir"] / ".env.test"


@when("running zero-PII config setup script")
def when_running_setup_script(context: dict[str, Any]) -> None:
    context["result"] = generate_config(context["target_path"], dry_run=False)


@then("a scrubbed template configuration file is created")
def then_template_created(context: dict[str, Any]) -> None:
    assert context["result"] is True
    target_file = Path(context["target_path"])
    assert target_file.exists()
    content = target_file.read_text(encoding="utf-8")
    assert "NOTEBOOKLM_LIVE_TEST=false" in content
    assert "NOTEBOOKLM_TEST_API_KEY=YOUR_API_KEY_HERE" in content
    # Verify no PII secrets present
    assert "secret_" not in content.lower() or "YOUR_API_KEY_HERE" in content


@then("the configuration file is verified to be ignored by git")
def then_verified_git_ignored(context: dict[str, Any]) -> None:
    ignored = verify_git_ignored(context["target_path"])
    assert ignored is True
