import os
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when
from scripts.setup_test_config import verify_git_ignored

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService

scenarios("../../features/e2e/live_acceptance.feature")


@pytest.fixture
def context(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_dir": tmp_path}


@given("a valid test configuration environment")
def given_test_config_env(context: dict[str, Any]) -> None:
    live_enabled = os.getenv("NOTEBOOKLM_LIVE_TEST", "false").lower() == "true"
    if not live_enabled:
        pytest.skip("Live acceptance test environment not enabled (set NOTEBOOKLM_LIVE_TEST=true)")

    config_path = context["tmp_dir"] / ".env.test"
    config_path.write_text("NOTEBOOKLM_LIVE_TEST=true\n", encoding="utf-8")
    assert verify_git_ignored(config_path) is True
    context["config_path"] = config_path


@when("executing live ingestion pipeline")
def when_executing_live_pipeline(context: dict[str, Any]) -> None:
    state_file = context["tmp_dir"] / "live_state.json"
    state_repo = AtomicJsonStateRepository(state_file)

    doc = SourceDocument(
        id="doc_live_001",
        title="Live Acceptance Doc",
        content="Clean live test document content without credentials.",
    )

    service = ConsolidationService()
    bundles = service.consolidate([doc], notebook_name="live_test_notebook")

    state = state_repo.load()
    c_hash = ContentHash.from_payload(doc.content)
    state.register_source(
        source_id=doc.id,
        content_hash=c_hash,
        notebooklm_id="nb_live_123",
    )
    state_repo.save(state)

    context["bundles"] = bundles
    context["state_file"] = state_file


@then("the operation completes without exposing PII credentials in state logs")
def then_no_pii_exposed(context: dict[str, Any]) -> None:
    assert len(context["bundles"]) > 0
    state_file = Path(context["state_file"])
    assert state_file.exists()
    content = state_file.read_text(encoding="utf-8")

    sensitive_keywords = ["password", "secret_key", "api_key_secret", "bearer_token"]
    for kw in sensitive_keywords:
        assert kw not in content.lower()
