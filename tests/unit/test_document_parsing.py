"""Section parsing and chunk metadata tests."""

from datetime import UTC, datetime

from earthlens.ingestion.chunking import SectionChunker
from earthlens.ingestion.parsers import HtmlDocumentParser
from earthlens.schemas.documents import DownloadedDocument, SourceSpec


def _source() -> SourceSpec:
    return SourceSpec(
        id="usgs_test",
        title="Test Landsat Guide",
        owner="USGS",
        url="https://example.com/landsat",
        kind="html",
        enabled=True,
        license_status="verified_public_domain",
        license_name="Public Domain",
        license_url="https://example.com/license",
        attribution="U.S. Geological Survey",
        intended_use="authoritative_document_rag",
    )


def test_html_parser_preserves_headings_lists_and_tables() -> None:
    html = b"""
    <html><body><nav>Ignore me</nav><main>
      <h1>Landsat Guide</h1><p>Introductory text.</p>
      <h2>Scaling</h2><p>Multiply the DN and add the offset.</p>
      <ul><li>Use valid pixels</li></ul>
      <table><tr><th>Band</th><th>Scale</th></tr><tr><td>SR</td><td>0.1</td></tr></table>
    </main></body></html>
    """

    sections = HtmlDocumentParser().parse(html, default_title="Fallback")

    assert [section.heading for section in sections] == ["Landsat Guide", "Scaling"]
    assert sections[0].text == "Introductory text."
    assert "- Use valid pixels" in sections[1].text
    assert "Band | Scale" in sections[1].text
    assert "Ignore me" not in " ".join(section.text for section in sections)


def test_chunk_ids_are_stable_and_metadata_is_preserved() -> None:
    content = b"<main><h1>Scaling</h1><p>Reflectance scaling guidance.</p></main>"
    downloaded = DownloadedDocument(
        source=_source(),
        content=content,
        sha256="a" * 64,
        retrieved_at=datetime(2026, 8, 10, tzinfo=UTC),
    )
    sections = HtmlDocumentParser().parse(content, default_title="Fallback")
    chunker = SectionChunker(target_tokens=20, overlap_tokens=4)

    first = chunker.chunk(downloaded, sections)
    second = chunker.chunk(downloaded, sections)

    assert first == second
    assert len(first) == 1
    assert first[0].source_id == "usgs_test"
    assert first[0].section_heading == "Scaling"
    assert first[0].metadata["attribution"] == "U.S. Geological Survey"
    assert first[0].token_count <= 20
