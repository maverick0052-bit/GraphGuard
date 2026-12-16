from graphguard.retrieval.chunks import chunk_spans


def test_unicode_mixed_newline_coordinates_and_overlap():
    spans = chunk_spans("α\r\nβ\nγ\rδ".encode(), max_lines=3, overlap=1)
    assert [(span.start_line, span.end_line, span.source_text) for span in spans] == [
        (1, 3, "α\nβ\nγ"),
        (3, 4, "γ\nδ"),
    ]
