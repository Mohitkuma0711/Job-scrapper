import re

import fitz


class ResumeParserError(Exception):
    pass


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def parse_resume_bytes(file_bytes: bytes) -> dict:
    try:
        with fitz.open(stream=file_bytes, filetype="pdf") as document:
            page_text = [page.get_text("text") for page in document]
            text = _clean_text("\n".join(page_text))
            page_count = document.page_count
    except Exception as exc:  # pragma: no cover - depends on invalid file input
        raise ResumeParserError("The uploaded file could not be parsed as a PDF.") from exc

    if not text:
        raise ResumeParserError("The uploaded PDF did not contain readable text.")

    preview = text[:1200]
    sections = []
    for line in text.splitlines():
        candidate = line.strip()
        if 3 <= len(candidate) <= 40 and candidate.isupper():
            sections.append(candidate.title())

    return {
        "text": text,
        "pageCount": page_count,
        "preview": preview,
        "sections": sections[:8],
    }

