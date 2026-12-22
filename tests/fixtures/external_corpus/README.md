# External Golden Corpus (`tests/fixtures/external_corpus/`)

Manifest and documentation for permissively licensed real-world sample files fetched on demand **outside git** (`zero_large_binaries: true`).

## Table of Contents

- [Files](#files)
- [Cache & Size Limits](#cache--size-limits)
- [Upstream Sources & Licenses](#upstream-sources--licenses)
- [Coverage Summary (83 Entries)](#coverage-summary-83-entries)
- [Checksums (`sha256` & `size_bytes`)](#checksums-sha256--size_bytes)
- [Usage](#usage)

## Files

- [manifest.json](manifest.json) — Schema v1 manifest pinning 83 upstream corpus entries across PDF, Office OOXML, legacy Office/ODT, HTML, text/Markdown, JSON, RSS/XML, and audio/video formats
- [fetch_external_corpus.py](../../../scripts/fetch_external_corpus.py) — On-demand downloader, size-cap enforcer, and checksum updater (`--update-hashes`)

## Cache & Size Limits

- **Environment override:** `NOTEBOOKBRIDGE_EXTERNAL_CORPUS_DIR`
- **Default cache directory:** `.cache/external_corpus/` (gitignored; never commit downloaded binaries)
- **Per-file cap:** `10485760` bytes (10 MiB)
- **Total cache cap:** `157286400` bytes (150 MiB)

## Upstream Sources & Licenses

All URLs in [manifest.json](manifest.json) are pinned to real upstream commit SHAs:

| Source Key | Repository | Pinned Ref | License | Entries |
| --- | --- | --- | --- | --- |
| `py_pdf_sample_files` | `py-pdf/sample-files` | `ef81aaf7595f8662f063375a9cd5cb6671ffb295` | `CC-BY-SA-4.0` | 17 |
| `apache_tika` | `apache/tika` | `cdf6caa8dafe7e951cb46012785b2cb8d30833f1` | `Apache-2.0` | 63 |
| `podcast_namespace` | `Podcastindex-org/podcast-namespace` | `d4036dcb1047ad654682e1142734e3acf2c13f37` | `CC0-1.0` | 3 |

## Coverage Summary (83 Entries)

- **By category:** `nominal` (17), `edge` (40), `exceptional` (26)
- **By format:** `.pdf` (29), `.html` (12), `.docx` (8), `.xlsx` (5), `.pptx` (4), `.txt` (4), `.m4a` (3), `.rtf` (3), `.doc` (2), `.json` (2), `.md` (2), `.mp3` (2), `.odt` (2), `.noext` (1), `.ppt` (1), `.wav` (1), `.xls` (1), `.xml` (1)

## Checksums (`sha256` & `size_bytes`)

Entries intentionally ship with `"sha256": null` and `"size_bytes": null` so no checksums are invented. Populate verified checksums and byte sizes from upstream downloads with:

```bash
uv run python scripts/fetch_external_corpus.py --update-hashes
```

## Usage

Fetch the corpus into `.cache/external_corpus/` (or `$NOTEBOOKBRIDGE_EXTERNAL_CORPUS_DIR`):

```bash
uv run python scripts/fetch_external_corpus.py
```

See [tests/fixtures/README.md](../README.md) for the broader shared fixture layout.
