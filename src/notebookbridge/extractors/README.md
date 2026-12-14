# Content Extractors (`extractors/`)

Multi-format document parsers, HTML cleaners, boilerplate scrubbers, media transcript extractors, table converters, recursive crawlers, and [Obsidian](https://obsidian.md) vault exporters.

```mermaid
flowchart LR
    Raw["PDF / DOCX / PPTX / XLSX / HTML / Media"] --> Parse["parsers.py & media.py & tables.py"]
    Parse --> Clean["html_cleaner.py & boilerplate_filter.py"]
    Clean --> Export["obsidian.py / SourceDocument"]
```

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Extractors exports |
| [boilerplate_filter.py](boilerplate_filter.py) | Automated web boilerplate and navigation noise scrubber |
| [html_cleaner.py](html_cleaner.py) | HTML-to-Markdown normalization via [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) and RSS feed discovery |
| [media.py](media.py) | YouTube, Vimeo, and podcast media scraper and caption extractor |
| [obsidian.py](obsidian.py) | [Obsidian](https://obsidian.md) / [Logseq](https://logseq.com) Markdown vault exporter with YAML front matter and `[[wikilinks]]` |
| [parsers.py](parsers.py) | Composite document parsers for text, HTML, PDF, DOCX, PPTX, and XLSX |
| [recursive_url_crawler.py](recursive_url_crawler.py) | Loop-safe recursive document URL link crawler |
| [tables.py](tables.py) | HTML table extractor and Markdown table converter |
