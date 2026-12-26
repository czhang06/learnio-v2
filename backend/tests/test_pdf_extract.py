from app.ingest import pdf_extract


class _Page:
    """Stands in for a PyMuPDF page: one text line per (x, y, text)."""

    def __init__(self, rows):
        self.rows = rows

    def get_text(self, kind):
        assert kind == "dict"
        return {
            "blocks": [
                {"lines": [{"bbox": (x, y, x + 200, y + 10), "spans": [{"text": text, "size": 10}]}]}
                for x, y, text in self.rows
            ]
        }


def test_ligatures_are_spelled_out():
    rows = pdf_extract._page_rows(_Page([(72, 72, "A buffer over\ufb02ow in the \ufb01le o\ufb03ce")]))
    assert [text for _, text, _ in rows] == ["A buffer overflow in the file office"]


def test_other_symbols_are_left_as_printed():
    rows = pdf_extract._page_rows(_Page([(72, 72, "n\u00b2 \u2264 2\u207f, x\u2081")]))
    assert [text for _, text, _ in rows] == ["n\u00b2 \u2264 2\u207f, x\u2081"]
