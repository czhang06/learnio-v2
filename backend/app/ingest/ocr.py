"""OCR fallback for PDFs whose text layer can't be read, run in a child process.

Some PDFs embed fonts with no character map, so their text extracts as symbol
soup (the 2011 18.06 exam 3 and final), and scans have no text layer at all.
For those, each page is rendered to an image and read by Tesseract, which
PyMuPDF has built in (see `pdf_extract.extract_layout(data, ocr=...)`). The
result has the same shape as a normal extraction, so segmenting and image
cropping work unchanged.

The OCR runs in a separate Python process, for three reasons:

- PyMuPDF holds the GIL while Tesseract reads a page (about 0.5 CPU-seconds
  at 200 dpi, so several seconds on a 0.1-CPU host). In the API process that
  would stall every request for that long; a child process stalls none.
- The child runs at a lower CPU priority, so requests still come first.
- Its memory (about 45 MB above the baseline, page images included) is given
  back as soon as it exits, and a runaway page can be killed by a timeout.

    python -m app.ingest.ocr TESSDATA DPI LANGUAGE < file.pdf > layout.json
"""

import json
import os
import subprocess
import sys
from pathlib import Path

from .pdf_extract import Layout, Line, Ocr, extract_layout

_BACKEND = Path(__file__).resolve().parents[2]  # the folder holding the `app` package


class OcrFailed(Exception):
    """The OCR child process failed or ran out of time."""


def ocr_layout(data: bytes, ocr: Ocr, timeout: float) -> Layout:
    """`extract_layout(data, ocr)`, computed in a child process."""
    try:
        done = subprocess.run(
            [sys.executable, "-m", "app.ingest.ocr", ocr.tessdata, str(ocr.dpi), ocr.language],
            input=data,
            capture_output=True,
            timeout=timeout,
            cwd=_BACKEND,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise OcrFailed(f"OCR took longer than {timeout:.0f}s") from exc
    if done.returncode != 0:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [f"exit code {done.returncode}"]
        raise OcrFailed(f"OCR failed: {tail[0]}")
    try:
        result = json.loads(done.stdout)
        return Layout(result["text"], [Line(*line) for line in result["lines"]])
    except (ValueError, KeyError, TypeError) as exc:
        raise OcrFailed("OCR returned unreadable output") from exc


def main(argv: list[str]) -> None:
    tessdata, dpi, language = argv
    # The layout goes to the real stdout; anything MuPDF or Tesseract print
    # there from C is sent to stderr instead, so it can't corrupt the JSON.
    out = os.fdopen(os.dup(1), "w")
    os.dup2(2, 1)
    try:
        os.nice(10)  # behind the API's own work on a shared CPU
    except OSError:
        pass
    layout = extract_layout(sys.stdin.buffer.read(), Ocr(tessdata, int(dpi), language))
    lines = [[ln.page, ln.top, ln.bottom, ln.left, ln.right, ln.text] for ln in layout.lines]
    json.dump({"text": layout.text, "lines": lines}, out)
    out.close()


if __name__ == "__main__":
    main(sys.argv[1:])
