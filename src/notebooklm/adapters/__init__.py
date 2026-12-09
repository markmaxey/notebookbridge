"""Adapters layer for NotebookLM infrastructure implementations."""

from notebooklm.adapters.dynamic_scraper import DynamicWebScraper
from notebooklm.adapters.json_state import JsonStateRepository
from notebooklm.adapters.playwright_gateway import PlaywrightNotebookLMGateway

__all__ = ["DynamicWebScraper", "JsonStateRepository", "PlaywrightNotebookLMGateway"]
