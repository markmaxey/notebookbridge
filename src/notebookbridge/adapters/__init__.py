"""Adapters layer for NotebookLM infrastructure implementations."""

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.cloud_storage import (
    CloudStorageFactory,
    CloudStorageScraper,
    DropboxScraper,
    GoogleDriveScraper,
    OneDriveScraper,
)
from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.gmail_scraper import (
    GmailAttachmentScraper,
    GmailAuthenticationError,
    GmailConnectionError,
    GmailScraperError,
)
from notebookbridge.adapters.imap_adapter import (
    EmailMessageSummary,
    IMAPAdapterError,
    IMAPAuthenticationError,
    IMAPConnectionError,
    IMAPEmailAdapter,
    IMAPProvider,
    VerificationCodeNotFoundError,
)
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.ocr_engine import (
    ImagePreprocessingOptions,
    OCREngineAdapter,
    OCREngineUnavailableError,
    OCRError,
    OCRExtractionError,
    sanitize_ocr_text,
)
from notebookbridge.adapters.os_scheduler import (
    OSSchedulerAdapter,
    ScheduleFrequency,
    ScheduleStatus,
)
from notebookbridge.adapters.playwright_gateway import (
    PlaywrightGateway,
    PlaywrightNotebookLMGateway,
)
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.adapters.web_clipper import ClipperPayload, WebClipperEndpoint
from notebookbridge.adapters.webhook_relay import (
    RetryPolicy,
    WebhookDispatchResult,
    WebhookEndpoint,
    WebhookEvent,
    WebhookRelayHub,
    compute_signature,
    verify_signature,
)

__all__ = [
    "AnythingLLMProvider",
    "AtomicJsonStateRepository",
    "ClipperPayload",
    "CloudStorageFactory",
    "CloudStorageScraper",
    "DropboxScraper",
    "DynamicWebScraper",
    "EmailMessageSummary",
    "GmailAttachmentScraper",
    "GmailAuthenticationError",
    "GmailConnectionError",
    "GmailScraperError",
    "GoogleDriveScraper",
    "IMAPAdapterError",
    "IMAPAuthenticationError",
    "IMAPConnectionError",
    "IMAPEmailAdapter",
    "IMAPProvider",
    "ImagePreprocessingOptions",
    "JsonStateRepository",
    "LocalRAGProvider",
    "NotebookLMTargetProvider",
    "OCREngineAdapter",
    "OCREngineUnavailableError",
    "OCRError",
    "OCRExtractionError",
    "OSSchedulerAdapter",
    "OneDriveScraper",
    "PlaywrightGateway",
    "PlaywrightNotebookLMGateway",
    "RetryPolicy",
    "ScheduleFrequency",
    "ScheduleStatus",
    "VerificationCodeNotFoundError",
    "WebClipperEndpoint",
    "WebhookDispatchResult",
    "WebhookEndpoint",
    "WebhookEvent",
    "WebhookRelayHub",
    "compute_signature",
    "sanitize_ocr_text",
    "verify_signature",
]
