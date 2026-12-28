"""BDD step definitions for Epic 3.5 Cloud Sync & Multi-Account Gateway."""

import tempfile
from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from tests.fixtures.hostile_fs import build_hostile_fs_corpus

scenarios("../../features/monitoring_diagnostics/cloud_sync.feature")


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
    try:
        symlink_path.symlink_to(secret_file)
    except (OSError, NotImplementedError):
        pytest.skip("Symlink creation not supported without elevation on Windows")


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


@given(
    parsers.parse('multiple account profiles "{acc1}" and "{acc2}" are registered'),
    target_fixture="context",
)
def register_multiple_profiles(acc1: str, acc2: str) -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    archive_dir1 = temp_dir / "archives1"
    archive_dir2 = temp_dir / "archives2"
    archive_dir1.mkdir(parents=True, exist_ok=True)
    archive_dir2.mkdir(parents=True, exist_ok=True)

    profile1 = AccountProfile(
        account_id=acc1,
        display_name="Profile 1",
        archive_dir=archive_dir1,
    )
    profile2 = AccountProfile(
        account_id=acc2,
        display_name="Profile 2",
        archive_dir=archive_dir2,
    )
    gateway = CloudSyncGateway()
    gateway.register_profile(profile1)
    gateway.register_profile(profile2)
    return {
        "gateway": gateway,
        "profiles": [profile1, profile2],
        "temp_dir": temp_dir,
        "listed_profiles": [],
        "switched_profile": None,
    }


@when("I list all registered profiles")
def list_registered_profiles(context: dict) -> None:
    context["listed_profiles"] = context["gateway"].list_profiles()


@then("all registered profiles should be returned in the list")
def verify_listed_profiles(context: dict) -> None:
    listed_ids = [p.account_id for p in context["listed_profiles"]]
    expected_ids = [p.account_id for p in context["profiles"]]
    assert sorted(listed_ids) == sorted(expected_ids)


@when(parsers.parse('I switch active profile to "{account_id}"'))
def switch_to_profile(context: dict, account_id: str) -> None:
    context["switched_profile"] = context["gateway"].switch_active_profile(account_id)


@then(parsers.parse('active_profile should return "{account_id}"'))
def verify_active_profile(context: dict, account_id: str) -> None:
    active = context["gateway"].active_profile
    assert active is not None
    assert active.account_id == account_id
    assert context["switched_profile"].account_id == account_id


@given(
    parsers.parse('a hostile filesystem corpus exists in the archive directory for "{account_id}"')
)
def create_hostile_archive_corpus(context: dict, account_id: str) -> None:
    profile = context["gateway"].get_profile(account_id)
    corpus = build_hostile_fs_corpus(
        profile.archive_dir,
        include_long_path=False,
        outside_dir=context["temp_dir"] / "outside_secret",
    )
    context["corpus"] = corpus


@then(
    "__MACOSX, AppleDouble files, and symlinks should not be copied to the cloud target directory"
)
def verify_hostile_junk_not_copied(context: dict) -> None:
    cloud_dir = context["profile"].cloud_target_dir
    assert cloud_dir is not None
    assert not (cloud_dir / "__MACOSX").exists()
    copied_rel = {p.relative_to(cloud_dir).as_posix() for p in cloud_dir.rglob("*") if p.is_file()}
    assert all("__MACOSX" not in rel for rel in copied_rel)
    assert all(not Path(rel).name.startswith("._") for rel in copied_rel)
    corpus = context["corpus"]
    if corpus.symlink_path is not None:
        assert corpus.symlink_path.name not in copied_rel
    if corpus.broken_symlink_path is not None:
        assert corpus.broken_symlink_path.name not in copied_rel


@then("valid control documents should exist in the cloud target directory")
def verify_valid_control_docs_copied(context: dict) -> None:
    cloud_dir = context["profile"].cloud_target_dir
    assert cloud_dir is not None
    corpus = context["corpus"]
    for valid_file in corpus.valid_files:
        rel = valid_file.relative_to(corpus.root)
        assert (cloud_dir / rel).is_file(), f"Missing valid control file in cloud target: {rel}"
