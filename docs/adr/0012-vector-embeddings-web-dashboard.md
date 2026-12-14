# ADR 12: Removal of Local Vector Embeddings & RAG Engine (FastAPI Web Dashboard Focus)

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision Drivers](#decision-drivers)
- [Status](#status)
- [Consequences](#consequences)

## Context and Problem Statement

The NotebookLM ingestion pipeline processes, parses, cleans, and consolidates heterogeneous documents (PDFs, Office docs, transcripts, web scraping, email archives) for upload to [Google NotebookLM](https://notebooklm.google.com) via [Playwright](https://playwright.dev) browser automation. While local vector storage and RAG synthesis were previously explored, they do not directly support the core mission of scraping sources to populate NotebookLM.

To simplify system architecture, remove dead code, and reduce memory footprint, all local vector DB, vector search, and RAG pipeline components have been pruned. The [FastAPI](https://fastapi.tiangolo.com) Web Dashboard remains focused on real-time pipeline event streaming (`/ws/events`), system metrics (`/api/v1/metrics`), and event emissions.

## Decision Drivers

- **Core Focus**: Dedicated solely to source ingestion, extraction, consolidation, state tracking, and Playwright browser automation for Google NotebookLM.
- **FastAPI Observability**: High-performance REST and WebSocket interface for real-time ingestion status and metric streaming without vector indexing overhead.
- **Domain-Driven Design (DDD)**: Clean DDD core without unnecessary vector domain objects.
- **Quality Standard**: Python 3.11+, 100% executable Gherkin BDD test coverage, `ty check`, `ruff check .`.

## Status

Superseded / Updated to reflect removal of Vector DB & RAG components.

## Consequences

- **Positive**:
  - Zero dead code or unused vector dependencies.
  - Faster test suite execution and reduced memory usage.
  - Clear separation between source ingestion/consolidation and cloud NotebookLM querying.
