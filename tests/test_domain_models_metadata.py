from notebookbridge.domain.models import ContextMetadata


def test_context_metadata_extended_fields():
    meta = ContextMetadata(
        source_url="https://example.com/article",
        scraped_at="2026-12-11T12:00:00+00:00",
        creation_date="2026-01-15T08:30:00Z",
        modification_date="2026-01-16T10:00:00Z",
        resource_location="https://example.com/article",
        duration_seconds=120,
        file_format="text/html",
    )
    assert meta.scraped_at == "2026-12-11T12:00:00+00:00"
    assert meta.creation_date == "2026-01-15T08:30:00Z"
    assert meta.modification_date == "2026-01-16T10:00:00Z"
    assert meta.resource_location == "https://example.com/article"
    assert meta.duration_seconds == 120
    assert meta.file_format == "text/html"
