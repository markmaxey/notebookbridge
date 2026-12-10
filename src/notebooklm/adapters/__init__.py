"""Adapters layer for NotebookLM infrastructure implementations."""

from notebooklm.adapters.dynamic_scraper import DynamicWebScraper
from notebooklm.adapters.imap_adapter import (
    EmailMessageSummary,
    IMAPAdapterError,
    IMAPAuthenticationError,
    IMAPConnectionError,
    IMAPEmailAdapter,
    IMAPProvider,
    VerificationCodeNotFoundError,
)
from notebooklm.adapters.json_state import JsonStateRepository
from notebooklm.adapters.ocr_engine import (
    ImagePreprocessingOptions,
    OCREngineAdapter,
    OCREngineUnavailableError,
    OCRError,
    OCRExtractionError,
    sanitize_ocr_text,
)
from notebooklm.adapters.playwright_gateway import PlaywrightNotebookLMGateway

__all__ = [
    "DynamicWebScraper",
    "EmailMessageSummary",
    "IMAPAdapterError",
    "IMAPAuthenticationError",
    "IMAPConnectionError",
    "IMAPEmailAdapter",
    "IMAPProvider",
    "ImagePreprocessingOptions",
    "JsonStateRepository",
    "OCREngineAdapter",
    "OCREngineUnavailableError",
    "OCRError",
    "OCRExtractionError",
    "PlaywrightNotebookLMGateway",
    "VerificationCodeNotFoundError",
    "sanitize_ocr_text",
]
