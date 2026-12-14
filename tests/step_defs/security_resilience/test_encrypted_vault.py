"""BDD step definitions for Encrypted Team Bundle Exporter & RBAC Vault."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.presets.encrypted_vault import EncryptedVault
from notebookbridge.presets.library import BUILTIN_PRESETS

scenarios("../../features/security_resilience/encrypted_vault.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("an EncryptedVault instance", target_fixture="context")
def given_encrypted_vault() -> dict[str, Any]:
    return {"vault": EncryptedVault()}


@given(parsers.parse('a preset configuration for "{preset_name}"'))
def given_preset_config(context: dict[str, Any], preset_name: str) -> None:
    context["preset_name"] = preset_name
    context["config"] = dict(BUILTIN_PRESETS[preset_name])


@given(parsers.parse('a team payload bundle with preset "{preset_name}" and metadata'))
def given_team_payload_bundle(context: dict[str, Any], preset_name: str) -> None:
    preset_config = dict(BUILTIN_PRESETS[preset_name])
    context["team_payload"] = {
        "preset": preset_config,
        "team_name": "Research Ops",
        "export_id": "exp-998822",
    }


@when(
    parsers.parse(
        'encrypting the preset configuration with passphrase "{passphrase}" and owner "{owner}"'
    )
)
def when_encrypting_preset_config(context: dict[str, Any], passphrase: str, owner: str) -> None:
    vault: EncryptedVault = context["vault"]
    config: dict[str, Any] = context["config"]
    envelope = vault.encrypt_bundle(
        payload=config,
        passphrase=passphrase,
        owner=owner,
    )
    context["envelope"] = envelope


@when(
    parsers.parse(
        'encrypting the preset configuration with passphrase "{passphrase}", '
        'owner "{owner}", roles "{roles}", and read_only {read_only:w}'
    )
)
def when_encrypting_preset_config_rbac(
    context: dict[str, Any], passphrase: str, owner: str, roles: str, read_only: str
) -> None:
    vault: EncryptedVault = context["vault"]
    config: dict[str, Any] = context["config"]
    role_list = [r.strip() for r in roles.split(",") if r.strip()]
    is_read_only = read_only.lower() in ("true", "1", "yes")

    envelope = vault.encrypt_bundle(
        payload=config,
        passphrase=passphrase,
        owner=owner,
        roles=role_list,
        read_only=is_read_only,
    )
    context["envelope"] = envelope
    context["passphrase"] = passphrase


@when(
    parsers.parse(
        'decrypting the encrypted envelope with passphrase "{passphrase}" as user "{user}"'
    )
)
def when_decrypting_envelope(context: dict[str, Any], passphrase: str, user: str) -> None:
    vault: EncryptedVault = context["vault"]
    envelope: dict[str, Any] = context["envelope"]
    decrypted = vault.decrypt_bundle(
        envelope=envelope,
        passphrase=passphrase,
        user=user,
    )
    context["decrypted"] = decrypted


@when(
    parsers.parse(
        'exporting the vault payload to file "{filename}" with passphrase "{passphrase}", '
        'owner "{owner}", and roles "{roles}"'
    )
)
def when_exporting_vault_file(
    context: dict[str, Any],
    filename: str,
    passphrase: str,
    owner: str,
    roles: str,
    tmp_path: Path,
) -> None:
    vault: EncryptedVault = context["vault"]
    team_payload: dict[str, Any] = context["team_payload"]
    role_list = [r.strip() for r in roles.split(",") if r.strip()]
    file_path = tmp_path / filename

    exported_path = vault.export_vault_file(
        file_path=file_path,
        payload=team_payload,
        passphrase=passphrase,
        owner=owner,
        roles=role_list,
    )
    context["file_path"] = exported_path


@when(
    parsers.parse(
        'importing the vault payload from file "{filename}" with passphrase "{passphrase}" '
        'as user "{user}" with role "{role}"'
    )
)
def when_importing_vault_file(
    context: dict[str, Any],
    filename: str,  # noqa: ARG001
    passphrase: str,
    user: str,
    role: str,
) -> None:
    vault: EncryptedVault = context["vault"]
    file_path: Path = context["file_path"]
    imported = vault.import_vault_file(
        file_path=file_path,
        passphrase=passphrase,
        user=user,
        user_roles=[role],
    )
    context["imported"] = imported


@then(
    parsers.parse(
        'the resulting encrypted envelope should contain "{k1}", "{k2}", "{k3}", and "{k4}"'
    )
)
def then_envelope_contains_keys(
    context: dict[str, Any], k1: str, k2: str, k3: str, k4: str
) -> None:
    envelope: dict[str, Any] = context["envelope"]
    for key in [k1, k2, k3, k4]:
        assert key in envelope


@then(parsers.parse('the decrypted configuration should match preset "{preset_name}"'))
def then_decrypted_matches_preset(context: dict[str, Any], preset_name: str) -> None:
    decrypted: dict[str, Any] = context["decrypted"]
    expected: dict[str, Any] = BUILTIN_PRESETS[preset_name]
    assert decrypted["name"] == preset_name
    assert decrypted["target_provider"] == expected["target_provider"]
    assert decrypted["max_bundle_bytes"] == expected["max_bundle_bytes"]


@then(
    parsers.parse(
        'decrypting the encrypted envelope with passphrase "{wrong_passphrase}" '
        'as user "{user}" should raise ValueError'
    )
)
def then_decrypting_wrong_passphrase_raises(
    context: dict[str, Any], wrong_passphrase: str, user: str
) -> None:
    vault: EncryptedVault = context["vault"]
    envelope: dict[str, Any] = context["envelope"]
    with pytest.raises(ValueError, match="Failed to decrypt"):
        vault.decrypt_bundle(
            envelope=envelope,
            passphrase=wrong_passphrase,
            user=user,
        )


@then(
    parsers.parse(
        'decrypting as user "{user}" with role "{role}" and action "{action}" should succeed'
    )
)
def then_decrypting_user_role_succeeds(
    context: dict[str, Any], user: str, role: str, action: str
) -> None:
    vault: EncryptedVault = context["vault"]
    envelope: dict[str, Any] = context["envelope"]
    passphrase: str = context["passphrase"]
    decrypted = vault.decrypt_bundle(
        envelope=envelope,
        passphrase=passphrase,
        user=user,
        user_roles=[role],
        required_action=action,
    )
    assert decrypted is not None
    assert decrypted["name"] == context["config"]["name"]


@then(
    parsers.parse(
        'decrypting as user "{user}" with role "{role}" and action "{action}" '
        "should raise PermissionError"
    )
)
def then_decrypting_user_role_raises_permission_error(
    context: dict[str, Any], user: str, role: str, action: str
) -> None:
    vault: EncryptedVault = context["vault"]
    envelope: dict[str, Any] = context["envelope"]
    passphrase: str = context["passphrase"]
    with pytest.raises(PermissionError, match="Access denied"):
        vault.decrypt_bundle(
            envelope=envelope,
            passphrase=passphrase,
            user=user,
            user_roles=[role],
            required_action=action,
        )


@then("the imported payload should match the exported team payload bundle")
def then_imported_matches_exported(context: dict[str, Any]) -> None:
    imported: dict[str, Any] = context["imported"]
    team_payload: dict[str, Any] = context["team_payload"]
    assert imported == team_payload
