"""Adapters layer for NotebookLM infrastructure implementations."""

from notebooklm.adapters.atomic_json_state import AtomicJsonStateRepository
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
from notebooklm.adapters.sqlite_vector_store import SQLiteVecStore, SQLiteVectorStore
from notebooklm.adapters.vector_store import InMemoryVectorStore, calculate_cosine_similarity
from notebooklm.adapters.web_clipper import ClipperPayload, WebClipperEndpoint

__all__ = [
    "AtomicJsonStateRepository",
    "ClipperPayload",
    "DynamicWebScraper",
    "EmailMessageSummary",
    "IMAPAdapterError",
    "IMAPAuthenticationError",
    "IMAPConnectionError",
    "IMAPEmailAdapter",
    "IMAPProvider",
    "ImagePreprocessingOptions",
    "InMemoryVectorStore",
    "JsonStateRepository",
    "OCREngineAdapter",
    "OCREngineUnavailableError",
    "OCRError",
    "OCRExtractionError",
    "PlaywrightNotebookLMGateway",
    "SQLiteVecStore",
    "SQLiteVectorStore",
    "VerificationCodeNotFoundError",
    "WebClipperEndpoint",
    "calculate_cosine_similarity",
    "sanitize_ocr_text",
]
