"""HTML and PDF parsers that preserve semantic and page boundaries."""

import re
from io import BytesIO
from typing import Protocol

from bs4 import BeautifulSoup, Tag
from pypdf import PdfReader

from earthlens.schemas.documents import ParsedSection

WHITESPACE = re.compile(r"\s+")


def clean_text(value: str) -> str:
    """Normalize layout whitespace while retaining readable content."""
    return WHITESPACE.sub(" ", value).strip()


class DocumentParser(Protocol):
    """Convert source bytes into ordered semantic sections."""

    def parse(self, content: bytes, *, default_title: str) -> list[ParsedSection]: ...


class HtmlDocumentParser:
    """Extract heading-grouped prose, lists, and readable tables from HTML."""

    content_tags = ("h1", "h2", "h3", "h4", "p", "li", "table")

    def parse(self, content: bytes, *, default_title: str) -> list[ParsedSection]:
        soup = BeautifulSoup(content, "html.parser")
        for unwanted in soup.find_all(["script", "style", "nav", "footer", "aside", "form"]):
            unwanted.decompose()

        root = (
            soup.select_one(".field-text-with-media")
            or soup.find("article")
            or soup.find("main")
            or soup.body
            or soup
        )
        sections: list[ParsedSection] = []
        heading = default_title
        blocks: list[str] = []

        def flush() -> None:
            text = clean_text("\n".join(blocks))
            if text:
                sections.append(ParsedSection(heading=heading, text=text))
            blocks.clear()

        for element in root.find_all(self.content_tags):
            if not isinstance(element, Tag):
                continue
            if element.name in {"h1", "h2", "h3", "h4"}:
                next_heading = clean_text(element.get_text(" ", strip=True))
                if next_heading:
                    flush()
                    heading = next_heading
                continue
            if element.name == "p" and element.find_parent("li") is not None:
                continue
            if element.name == "li" and element.find_parent("li") is not None:
                continue
            if element.name == "table":
                table_text = self._table_text(element)
                if table_text:
                    blocks.append(table_text)
                continue
            text = clean_text(element.get_text(" ", strip=True))
            if text:
                prefix = "- " if element.name == "li" else ""
                blocks.append(prefix + text)
        flush()

        if not sections:
            fallback = clean_text(root.get_text(" ", strip=True))
            if fallback:
                sections.append(ParsedSection(heading=default_title, text=fallback))
        return sections

    @staticmethod
    def _table_text(table: Tag) -> str:
        rows: list[str] = []
        for row in table.find_all("tr"):
            cells = [
                clean_text(cell.get_text(" ", strip=True)) for cell in row.find_all(["th", "td"])
            ]
            if any(cells):
                rows.append(" | ".join(cells))
        return "\n".join(rows)


class PdfDocumentParser:
    """Extract each PDF page as a separately attributable section."""

    def parse(self, content: bytes, *, default_title: str) -> list[ParsedSection]:
        reader = PdfReader(BytesIO(content))
        sections: list[ParsedSection] = []
        for page_number, page in enumerate(reader.pages, start=1):
            text = clean_text(page.extract_text() or "")
            if text:
                sections.append(
                    ParsedSection(
                        heading=f"{default_title} — page {page_number}",
                        text=text,
                        page_number=page_number,
                    )
                )
        return sections


def parser_for(kind: str) -> DocumentParser:
    """Resolve a parser only for explicitly supported source kinds."""
    if kind == "html":
        return HtmlDocumentParser()
    if kind == "pdf":
        return PdfDocumentParser()
    raise ValueError(f"unsupported document kind: {kind}")
