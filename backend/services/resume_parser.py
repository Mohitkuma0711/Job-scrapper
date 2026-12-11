import re

import fitz


class ResumeParserError(Exception):
    pass


def _clean_text(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _result(text: str, page_count: int) -> dict:
    text = _clean_text(text)
    if not text:
        raise ResumeParserError("The uploaded resume did not contain readable text.")
    sections = []
    for line in text.splitlines():
        candidate = line.strip()
        if 3 <= len(candidate) <= 40 and candidate.isupper():
            sections.append(candidate.title())
    return {"text": text, "pageCount": page_count, "preview": text[:1200], "sections": sections[:8]}


def parse_resume_bytes(file_bytes: bytes, file_type: str = "pdf") -> dict:
    if file_type == "docx":
        try:
            from io import BytesIO
            from docx import Document
            document = Document(BytesIO(file_bytes))
            text = "\n".join(paragraph.text for paragraph in document.paragraphs)
            return _result(text, 1)
        except Exception as exc:  # pragma: no cover - invalid Office file
            raise ResumeParserError("The uploaded file could not be parsed as a DOCX resume.") from exc
    try:
        with fitz.open(stream=file_bytes, filetype="pdf") as document:
            page_text = [page.get_text("text") for page in document]
            text = "\n".join(page_text)
            page_count = document.page_count
    except Exception as exc:  # pragma: no cover - depends on invalid file input
        raise ResumeParserError("The uploaded file could not be parsed as a PDF.") from exc

    return _result(text, page_count)

