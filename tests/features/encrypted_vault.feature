Feature: Encrypted Team Bundle Exporter & RBAC Vault

  Scenario: Encrypt and decrypt a preset configuration with Fernet key derivation
    Given an EncryptedVault instance
    And a preset configuration for "academic_research"
    When encrypting the preset configuration with passphrase "SecretPass123" and owner "alice@team.com"
    Then the resulting encrypted envelope should contain "ciphertext", "salt", "iterations", and "rbac"
    When decrypting the encrypted envelope with passphrase "SecretPass123" as user "alice@team.com"
    Then the decrypted configuration should match preset "academic_research"

  Scenario: Fail decryption when providing an incorrect passphrase
    Given an EncryptedVault instance
    And a preset configuration for "tech_doc_digest"
    When encrypting the preset configuration with passphrase "CorrectPass" and owner "bob@team.com"
    Then decrypting the encrypted envelope with passphrase "WrongPass" as user "bob@team.com" should raise ValueError

  Scenario: Validate RBAC permissions for allowed role and read-only mode
    Given an EncryptedVault instance
    And a preset configuration for "finance_earnings"
    When encrypting the preset configuration with passphrase "Pass456", owner "owner@team.com", roles "editor,analyst", and read_only true
    Then decrypting as user "charlie@team.com" with role "analyst" and action "read" should succeed
    And decrypting as user "charlie@team.com" with role "analyst" and action "write" should raise PermissionError
    And decrypting as user "david@team.com" with role "guest" and action "read" should raise PermissionError

  Scenario: Export and import encrypted team bundle via vault JSON file
    Given an EncryptedVault instance
    And a team payload bundle with preset "podcast_prep" and metadata
    When exporting the vault payload to file "team_vault.json" with passphrase "VaultPass789", owner "lead@team.com", and roles "podcaster"
    And importing the vault payload from file "team_vault.json" with passphrase "VaultPass789" as user "member@team.com" with role "podcaster"
    Then the imported payload should match the exported team payload bundle
