"""BDD step definitions for Epic 3.5 Cloud Sync & Multi-Account Gateway."""

import tempfile
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.adapters.cloud_sync import AccountProfile, CloudSyncGateway

scenarios("../features/25_cloud_sync.feature")


@given(
    parsers.parse('an account profile "{account_id}" with cloud sync disabled'),
    target_fixture="context",
)
def create_disabled_profile(account_id: str) -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    archive_dir = temp_dir / "archives"
    archive_dir.mkdir(parents=True, exist_ok=True)

    profile = AccountProfile(
        account_id=account_id,
        display_name="Work Account",
        archive_dir=archive_dir,
        cloud_target_dir=None,
        sync_enabled=False,
    )
    gateway = CloudSyncGateway()
    gateway.register_profile(profile)
    return {"gateway": gateway, "profile": profile, "temp_dir": temp_dir, "result": None}


@when(parsers.parse('I attempt to trigger cloud sync for "{account_id}"'))
def trigger_sync_disabled(context: dict, account_id: str) -> None:
    context["result"] = context["gateway"].sync_archive_to_cloud(account_id)


@then(parsers.parse('the sync result status should be "{expected_status}"'))
def verify_sync_status(context: dict, expected_status: str) -> None:
    assert context["result"].status == expected_status


@then("zero files should be copied")
def verify_zero_files(context: dict) -> None:
    assert len(context["result"].synced_files) == 0
    assert context["result"].total_bytes == 0


@given(
    parsers.parse(
        'an account profile "{account_id}" with cloud sync enabled and target folder set'
    ),
    target_fixture="context",
)
def create_enabled_profile(account_id: str) -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    archive_dir = temp_dir / "archives"
    cloud_dir = temp_dir / "cloud_drive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    cloud_dir.mkdir(parents=True, exist_ok=True)

    profile = AccountProfile(
        account_id=account_id,
        display_name="Personal Account",
        archive_dir=archive_dir,
        cloud_target_dir=cloud_dir,
        sync_enabled=True,
    )
    gateway = CloudSyncGateway()
    gateway.register_profile(profile)
    return {"gateway": gateway, "profile": profile, "temp_dir": temp_dir, "result": None}


@given(parsers.parse('local archive files exist for "{account_id}"'))
def create_archive_files(context: dict) -> None:
    archive_dir = context["profile"].archive_dir
    (archive_dir / "notes.md").write_text("# Notes\nArchive content", encoding="utf-8")


@when(parsers.parse('I trigger cloud sync for "{account_id}"'))
def trigger_sync_enabled(context: dict, account_id: str) -> None:
    context["result"] = context["gateway"].sync_archive_to_cloud(account_id)


@then("the files should exist in the cloud target directory")
def verify_cloud_files(context: dict) -> None:
    cloud_dir = context["profile"].cloud_target_dir
    assert cloud_dir is not None
    synced_file = cloud_dir / "notes.md"
    assert synced_file.exists()
    assert "Archive content" in synced_file.read_text(encoding="utf-8")


@given(
    parsers.parse('a symlink pointing outside the archive directory exists for "{account_id}"'),
)
def create_external_symlink(context: dict, account_id: str) -> None:  # noqa: ARG001
    temp_dir = context["temp_dir"]
    archive_dir = context["profile"].archive_dir

    secret_file = temp_dir / "secret.txt"
    secret_file.write_text("SENSITIVE_DATA", encoding="utf-8")

    symlink_path = archive_dir / "symlink_secret.txt"
    symlink_path.symlink_to(secret_file)


@then("the symlinked external file should not be copied to the cloud target directory")
def verify_symlink_not_copied(context: dict) -> None:
    cloud_dir = context["profile"].cloud_target_dir
    assert cloud_dir is not None
    copied_symlink = cloud_dir / "symlink_secret.txt"
    assert not copied_symlink.exists()


@then(parsers.parse('switching active profile to "{account_id}" should update active_profile'))
def switch_active_profile(context: dict, account_id: str) -> None:
    gateway = context["gateway"]
    switched = gateway.switch_active_profile(account_id)
    assert switched.account_id == account_id
    assert gateway.active_profile is not None
    assert gateway.active_profile.account_id == account_id
