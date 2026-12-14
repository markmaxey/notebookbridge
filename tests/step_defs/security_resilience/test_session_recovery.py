import time
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.services.session_recovery import SessionCheckpoint, SessionRecoveryEngine

scenarios("../../features/security_resilience/session_recovery.feature")


@pytest.fixture
def tmp_checkpoint_dir(tmp_path: Path) -> Path:
    return tmp_path / "checkpoint_test"


@pytest.fixture
def context() -> dict:
    return {}


@given(parsers.parse('a pipeline config with target "{target}"'))
def config_with_target(context: dict, target: str) -> None:
    context["config"] = {"target": target, "sources": ["doc-1", "doc-2"]}


@when(parsers.parse('a new session checkpoint is created for session "{session_id}"'))
def create_checkpoint(context: dict, tmp_checkpoint_dir: Path, session_id: str) -> None:
    engine = SessionRecoveryEngine(file_path=tmp_checkpoint_dir / "session_checkpoint.json")
    context["engine"] = engine
    checkpoint = engine.create_checkpoint(session_id=session_id, config_data=context["config"])
    context["checkpoint"] = checkpoint


@then(parsers.parse('the checkpoint file "{filename}" should exist'))
def checkpoint_file_exists(context: dict, filename: str) -> None:
    _ = filename
    engine: SessionRecoveryEngine = context["engine"]
    assert engine.file_path.exists()


@when(parsers.parse('progress is recorded for completed source "{source_id}"'))
def record_progress(context: dict, source_id: str) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    checkpoint: SessionCheckpoint = context["checkpoint"]
    engine.record_progress(
        session_id=checkpoint.session_id, completed_id=source_id, current_step="parsed"
    )


@then(parsers.parse('the checkpoint completed sources should contain "{source_id}"'))
def completed_sources_contain(context: dict, source_id: str) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    loaded = engine.load_checkpoint()
    assert loaded is not None
    assert source_id in loaded.completed_source_ids


@given(parsers.parse('a session checkpoint created with config hash "{hash_name}"'))
def checkpoint_with_hash(context: dict, tmp_checkpoint_dir: Path, hash_name: str) -> None:
    engine = SessionRecoveryEngine(file_path=tmp_checkpoint_dir / "session_checkpoint.json")
    context["engine"] = engine
    config = {"hash_id": hash_name}
    context["config_a"] = config
    engine.create_checkpoint(session_id="sess-diff-hash", config_data=config)


@when(parsers.parse('loading checkpoint with config hash "{hash_name}"'))
def loading_with_diff_hash(context: dict, hash_name: str) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    config_b = {"hash_id": hash_name}
    context["is_resumable"] = engine.is_resumable(config_data=config_b)


@then("the session should be non-resumable and checkpoint purged")
def non_resumable_and_purged(context: dict) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    assert context["is_resumable"] is False
    assert not engine.file_path.exists()


@given("a session checkpoint created 25 hours ago")
def checkpoint_created_old(context: dict, tmp_checkpoint_dir: Path) -> None:
    engine = SessionRecoveryEngine(file_path=tmp_checkpoint_dir / "session_checkpoint.json")
    context["engine"] = engine
    config = {"target": "default"}
    context["config"] = config
    checkpoint = engine.create_checkpoint(session_id="sess-expired", config_data=config)
    checkpoint.ttl_timestamp = time.time() - 3600.0
    engine.persist(checkpoint)


@when("checking if checkpoint is resumable")
def check_resumable(context: dict) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    context["is_resumable"] = engine.is_resumable(config_data=context["config"])


@then("the checkpoint should be reported as expired and purged")
def expired_and_purged(context: dict) -> None:
    engine: SessionRecoveryEngine = context["engine"]
    assert context["is_resumable"] is False
    assert not engine.file_path.exists()
