"""NotebookBridge Encrypted Team Bundle Exporter & RBAC Vault."""

import base64
import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


class EncryptedVault:
    """Vault for encrypting, decrypting, exporting, and importing team bundles with RBAC."""

    def __init__(self, default_iterations: int = 100_000) -> None:
        self.default_iterations = default_iterations

    def derive_fernet_key(
        self, passphrase: str, salt: bytes, iterations: int | None = None
    ) -> bytes:
        """Derive a 32-byte urlsafe base64-encoded Fernet key using PBKDF2 HMAC SHA-256."""
        iters = iterations or self.default_iterations
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=iters,
        )
        derived = kdf.derive(passphrase.encode("utf-8"))
        return base64.urlsafe_b64encode(derived)

    def extract_rbac_envelope(self, envelope: dict[str, Any]) -> dict[str, Any]:
        """Extract RBAC permissions metadata envelope from container dictionary."""
        if "rbac" in envelope and isinstance(envelope["rbac"], dict):
            return dict(envelope["rbac"])
        return {
            "owner": envelope.get("owner", ""),
            "read_only": envelope.get("read_only", False),
            "roles": list(envelope.get("roles", [])),
        }

    def validate_access(
        self,
        envelope: dict[str, Any],
        user: str,
        user_roles: list[str] | set[str] | None = None,
        required_action: str = "read",
        *,
        raise_on_deny: bool = True,
    ) -> bool:
        """Validate user access permissions against RBAC metadata in envelope."""
        rbac = self.extract_rbac_envelope(envelope)
        owner = rbac.get("owner", "")
        read_only = bool(rbac.get("read_only", False))
        allowed_roles = set(rbac.get("roles", []))

        roles_set = set(user_roles) if user_roles else set()

        is_owner = bool(user and user == owner)
        has_role_match = bool(roles_set & allowed_roles) or ("admin" in roles_set)

        if is_owner:
            authorized = True
        elif required_action in ("write", "update", "delete"):
            authorized = not read_only and has_role_match
        else:  # read action
            authorized = has_role_match

        if not authorized and raise_on_deny:
            msg = (
                f"Access denied: user '{user}' with roles {sorted(roles_set)} "
                f"does not have '{required_action}' permission on vault owned by '{owner}'"
            )
            raise PermissionError(msg)

        return authorized

    def encrypt_bundle(  # noqa: PLR0913
        self,
        payload: dict[str, Any],
        passphrase: str,
        owner: str,
        roles: list[str] | None = None,
        *,
        read_only: bool = False,
        salt: bytes | None = None,
        iterations: int | None = None,
    ) -> dict[str, Any]:
        """Encrypt a preset config or payload bundle with PBKDF2 Fernet and store RBAC."""
        used_salt = salt if salt is not None else os.urandom(16)
        iters = iterations or self.default_iterations
        fernet_key = self.derive_fernet_key(passphrase, used_salt, iters)
        fernet = Fernet(fernet_key)

        serialized_payload = json.dumps(payload).encode("utf-8")
        ciphertext_bytes = fernet.encrypt(serialized_payload)

        rbac_envelope = {
            "owner": owner,
            "read_only": read_only,
            "roles": list(roles) if roles is not None else [],
        }

        return {
            "version": "1.0",
            "ciphertext": ciphertext_bytes.decode("utf-8"),
            "salt": used_salt.hex(),
            "iterations": iters,
            "rbac": rbac_envelope,
        }

    def decrypt_bundle(
        self,
        envelope: dict[str, Any],
        passphrase: str,
        user: str | None = None,
        user_roles: list[str] | set[str] | None = None,
        required_action: str = "read",
    ) -> dict[str, Any]:
        """Decrypt payload bundle after validating RBAC permissions and passphrase."""
        if user is not None:
            self.validate_access(
                envelope=envelope,
                user=user,
                user_roles=user_roles,
                required_action=required_action,
                raise_on_deny=True,
            )

        if "ciphertext" not in envelope or "salt" not in envelope:
            msg = "Invalid vault envelope structure: missing 'ciphertext' or 'salt'"
            raise ValueError(msg)

        salt = bytes.fromhex(envelope["salt"])
        iters = int(envelope.get("iterations", self.default_iterations))

        fernet_key = self.derive_fernet_key(passphrase, salt, iters)
        fernet = Fernet(fernet_key)

        try:
            decrypted_bytes = fernet.decrypt(envelope["ciphertext"].encode("utf-8"))
            payload: dict[str, Any] = json.loads(decrypted_bytes.decode("utf-8"))
        except InvalidToken as err:
            msg = "Failed to decrypt vault bundle: invalid passphrase or corrupted payload"
            raise ValueError(msg) from err
        except json.JSONDecodeError as err:
            msg = "Failed to parse decrypted vault bundle payload as JSON"
            raise ValueError(msg) from err

        return payload

    def export_vault_file(  # noqa: PLR0913
        self,
        file_path: Path | str,
        payload: dict[str, Any],
        passphrase: str,
        owner: str,
        roles: list[str] | None = None,
        *,
        read_only: bool = False,
    ) -> Path:
        """Encrypt and export team bundle payload to a vault JSON file."""
        envelope = self.encrypt_bundle(
            payload=payload,
            passphrase=passphrase,
            owner=owner,
            roles=roles,
            read_only=read_only,
        )
        path = Path(file_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")
        return path

    def import_vault_file(
        self,
        file_path: Path | str,
        passphrase: str,
        user: str | None = None,
        user_roles: list[str] | set[str] | None = None,
        required_action: str = "read",
    ) -> dict[str, Any]:
        """Import vault file, check RBAC, and decrypt team bundle payload."""
        path = Path(file_path)
        if not path.is_file():
            msg = f"Vault file not found: {path}"
            raise FileNotFoundError(msg)

        content = path.read_text(encoding="utf-8")
        try:
            envelope: dict[str, Any] = json.loads(content)
        except json.JSONDecodeError as err:
            msg = f"Invalid vault file format in '{path}': invalid JSON"
            raise ValueError(msg) from err

        return self.decrypt_bundle(
            envelope=envelope,
            passphrase=passphrase,
            user=user,
            user_roles=user_roles,
            required_action=required_action,
        )
