from app.chunking import chunk_page


def test_chunks_never_drop_table_headers():
    page = "# Revenue\n\n| Segment | Revenue |\n| --- | --- |\n| Retail | 62 |\n| Services | 25 |"
    chunks = chunk_page(page, max_chars=80, overlap=10)
    assert any("Segment" in item.text and "Revenue" in item.text for item in chunks)
    assert any(item.content_type == "table" for item in chunks)


def test_heading_is_attached_as_section_metadata():
    chunks = chunk_page("# Risk\n\nThe risk score is low.")
    text_chunks = [item for item in chunks if "risk score" in item.text.lower()]
    assert text_chunks[0].section == "Risk"


def test_chunks_are_bounded_for_regular_text():
    text = " ".join(["document-evidence"] * 300)
    chunks = chunk_page(text, max_chars=300, overlap=20)
    assert len(chunks) > 1
    assert all(len(item.text) <= 320 for item in chunks)


def test_fixed_chunker_overlaps_and_keeps_page_scoped_text():
    from app.chunking import chunk_page_fixed

    text = " ".join(f"token{i}" for i in range(140))
    chunks = chunk_page_fixed(text, max_chars=120, overlap=24)
    assert len(chunks) > 1
    assert all(len(item.text) <= 120 for item in chunks)
    assert chunks[0].text.split()[-1] in chunks[1].text.split()
