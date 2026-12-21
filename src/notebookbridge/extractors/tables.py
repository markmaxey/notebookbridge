"""Extractor and converter for HTML tables into GFM Markdown format."""

import re

from bs4 import BeautifulSoup, Tag


class MarkdownTableConverter:
    """Converter for turning tabular data and HTML tables into GFM Markdown format."""

    @staticmethod
    def matrix_to_markdown(headers: list[str], rows: list[list[str]]) -> str:
        """Convert headers and rows of strings into a GFM Markdown table string.

        Args:
            headers: Column header strings.
            rows: Matrix of row cell strings.

        Returns:
            GFM Markdown formatted table string.
        """
        if not headers and not rows:
            return ""

        max_cols = len(headers)
        for row in rows:
            max_cols = max(max_cols, len(row))

        if max_cols == 0:
            return ""

        effective_headers = list(headers)
        if not effective_headers:
            effective_headers = [f"Header {i + 1}" for i in range(max_cols)]
        elif len(effective_headers) < max_cols:
            effective_headers.extend(
                [f"Header {i + 1}" for i in range(len(effective_headers), max_cols)]
            )

        def clean_cell(text: str) -> str:
            cleaned = re.sub(r"[\r\n]+", " ", str(text)).strip()
            return cleaned.replace("|", "\\|")

        header_cells = [clean_cell(h) for h in effective_headers]
        header_line = f"| {' | '.join(header_cells)} |"
        separator_line = f"| {' | '.join(['---'] * len(effective_headers))} |"

        formatted_rows: list[str] = []
        for row in rows:
            padded_row = list(row) + [""] * (len(effective_headers) - len(row))
            row_cells = [clean_cell(c) for c in padded_row[: len(effective_headers)]]
            formatted_rows.append(f"| {' | '.join(row_cells)} |")

        lines = [header_line, separator_line, *formatted_rows]
        return "\n".join(lines)

    @staticmethod
    def _direct_rows(table: Tag) -> list[Tag]:
        """Return <tr> tags belonging directly to the given table (excluding nested tables)."""
        return [
            tr
            for tr in table.find_all("tr")
            if isinstance(tr, Tag) and tr.find_parent("table") is table
        ]

    @staticmethod
    def _direct_cells(tr: Tag) -> list[Tag]:
        """Return <th>/<td> tags belonging directly to the given row (excluding nested tables)."""
        return [
            cell
            for cell in tr.find_all(["th", "td"])
            if isinstance(cell, Tag) and cell.find_parent("tr") is tr
        ]

    @classmethod
    def _extract_headers(cls, table: Tag) -> tuple[list[str], set[Tag]]:
        """Extract header text list and processed <tr> nodes from a table.

        Args:
            table: BeautifulSoup Tag representing <table> element.

        Returns:
            Tuple of (headers list, set of processed tr Tags).
        """
        headers: list[str] = []
        processed_trs: set[Tag] = set()

        thead = table.find("thead")
        header_trs = (
            [
                tr
                for tr in thead.find_all("tr")
                if isinstance(tr, Tag) and tr.find_parent("table") is table
            ]
            if isinstance(thead, Tag) and thead.find_parent("table") is table
            else []
        )

        if header_trs:
            for tr in header_trs:
                processed_trs.add(tr)
                th_cells = cls._direct_cells(tr)
                if th_cells and not headers:
                    headers = [cell.get_text(strip=True) for cell in th_cells]
        else:
            direct_rows = cls._direct_rows(table)
            first_tr = direct_rows[0] if direct_rows else None
            if isinstance(first_tr, Tag):
                cells = cls._direct_cells(first_tr)
                if any(cell.name == "th" for cell in cells):
                    processed_trs.add(first_tr)
                    headers = [cell.get_text(strip=True) for cell in cells]

        return headers, processed_trs

    @classmethod
    def _parse_single_table(cls, table: Tag) -> str | None:
        """Extract headers and rows from a BeautifulSoup Tag table element.

        Args:
            table: BeautifulSoup Tag representing a <table> element.

        Returns:
            GFM Markdown table string or None if table has no content.
        """
        headers, processed_trs = cls._extract_headers(table)
        rows: list[list[str]] = []

        for tr in cls._direct_rows(table):
            if tr in processed_trs:
                continue
            cells = cls._direct_cells(tr)
            if not cells:
                continue
            row_data = [c.get_text(strip=True) for c in cells]
            if not headers and not rows:
                headers = row_data
            else:
                rows.append(row_data)

        if headers or rows:
            md_table = cls.matrix_to_markdown(headers, rows)
            return md_table or None

        return None

    @classmethod
    def extract_html_tables(cls, html_content: str) -> list[str]:
        """Parse <table> elements in HTML content into GFM Markdown tables.

        Args:
            html_content: HTML document or snippet string.

        Returns:
            List of GFM Markdown formatted table strings.
        """
        if not html_content or not html_content.strip():
            return []

        soup = BeautifulSoup(html_content, "html.parser")
        tables = soup.find_all("table")

        results: list[str] = []
        for table in tables:
            if isinstance(table, Tag):
                md_table = cls._parse_single_table(table)
                if md_table:
                    results.append(md_table)

        return results


class TableExtractor(MarkdownTableConverter):
    """Extractor for converting HTML tables to GFM Markdown format."""
