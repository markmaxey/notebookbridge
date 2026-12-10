"""Adapters layer for NotebookLM infrastructure implementations."""

from notebooklm.adapters.atomic_json_state import AtomicJsonStateRepository
from notebooklm.adapters.dynamic_scraper import DynamicWebScraper
from notebooklm.adapters.gmail_scraper import (
    GmailAttachmentScraper,
    GmailAuthenticationError,
    GmailConnectionError,
    GmailScraperError,
)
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
from notebooklm.adapters.target_provider import NotebookLMTargetProvider
from notebooklm.adapters.web_clipper import ClipperPayload, WebClipperEndpoint

__all__ = [
    "AtomicJsonStateRepository",
    "ClipperPayload",
    "DynamicWebScraper",
    "EmailMessageSummary",
    "GmailAttachmentScraper",
    "GmailAuthenticationError",
    "GmailConnectionError",
    "GmailScraperError",
    "IMAPAdapterError",
    "IMAPAuthenticationError",
    "IMAPConnectionError",
    "IMAPEmailAdapter",
    "IMAPProvider",
    "ImagePreprocessingOptions",
    "JsonStateRepository",
    "NotebookLMTargetProvider",
    "OCREngineAdapter",
    "OCREngineUnavailableError",
    "OCRError",
    "OCRExtractionError",
    "PlaywrightNotebookLMGateway",
    "VerificationCodeNotFoundError",
    "WebClipperEndpoint",
    "sanitize_ocr_text",
]
