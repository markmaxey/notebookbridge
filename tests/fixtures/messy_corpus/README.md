# Messy Corpus Test Fixtures

Small, deterministic, synthetic fixtures used to reproduce real-world ingestion edge cases without large binaries or flaky external dependencies.

| File | Purpose |
| :--- | :--- |
| [sample_no_mime.pdf](sample_no_mime.pdf) | Minimal valid PDF lacking MIME frontmatter (`original_content_type` auto-fix should detect `application/pdf`). |
| [dup_alpha.md](dup_alpha.md) | Markdown note sharing a duplicate paragraph with [dup_beta.md](dup_beta.md) and non-MIME `original_content_type: pdf`. |
| [dup_beta.md](dup_beta.md) | Companion Markdown note for cross-document deduplication verification. |
| `unicode cafe note.md` | Filename with spaces and Unicode content, missing `original_content_type`. |
