# Golden Fidelity Corpus Fixtures

Deterministic offline fidelity fixtures used to verify NotebookLM-parity extraction and GUI–CLI byte-for-byte parity (`41.2`).

## Contents

- `manifest.json`: Golden fidelity corpus metadata and expected extraction assertions.
- `builders.py`: Deterministic builders for Office/PDF/media fidelity samples.
- `captions_structured.srt`: Structured SRT caption sample with speaker labels and paragraph breaks.
- `captions_structured.vtt`: Structured WebVTT caption sample with speaker labels and paragraph breaks.
- `podcast_rss.xml`: Podcasting 2.0 RSS feed fixture with `<podcast:transcript>` tags.
