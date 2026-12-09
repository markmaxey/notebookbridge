"""Domain services module."""

from notebooklm.services.consolidation import ConsolidationService
from notebooklm.services.validation import PreflightValidator, ValidationResult

__all__ = ["ConsolidationService", "PreflightValidator", "ValidationResult"]
