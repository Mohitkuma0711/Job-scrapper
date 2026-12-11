import sys
import types
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import fitz

from backend.services.resume_parser import ResumeParserError, parse_resume_bytes


def _make_pdf_bytes(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _fake_docx_module(paragraphs: list[str] | None = None, *, error: Exception | None = None):
    module = types.ModuleType("docx")

    def fake_document(_stream):
        if error is not None:
            raise error
        return SimpleNamespace(paragraphs=[SimpleNamespace(text=line) for line in (paragraphs or [])])

    module.Document = fake_document
    return module


class ResumeParserTests(unittest.TestCase):
    def test_parses_pdf_text_and_sections(self):
        pdf_bytes = _make_pdf_bytes("EXPERIENCE\nBuilt FastAPI backend services.")
        result = parse_resume_bytes(pdf_bytes, file_type="pdf")

        self.assertEqual(result["pageCount"], 1)
        self.assertIn("Built FastAPI backend services.", result["text"])
        self.assertIn("Experience", result["sections"])

    def test_parses_docx_text_and_sections(self):
        fake_docx = _fake_docx_module(["SKILLS", "Python, React, PostgreSQL"])
        with patch.dict(sys.modules, {"docx": fake_docx}):
            result = parse_resume_bytes(b"fake-docx-bytes", file_type="docx")

        self.assertEqual(result["pageCount"], 1)
        self.assertIn("Python, React, PostgreSQL", result["text"])
        self.assertIn("Skills", result["sections"])

    def test_rejects_empty_docx(self):
        fake_docx = _fake_docx_module([])
        with patch.dict(sys.modules, {"docx": fake_docx}):
            with self.assertRaises(ResumeParserError):
                parse_resume_bytes(b"fake-docx-bytes", file_type="docx")

    def test_rejects_invalid_pdf_bytes(self):
        with self.assertRaises(ResumeParserError):
            parse_resume_bytes(b"not a pdf", file_type="pdf")

    def test_rejects_invalid_docx_bytes(self):
        fake_docx = _fake_docx_module(error=ValueError("bad docx"))
        with patch.dict(sys.modules, {"docx": fake_docx}):
            with self.assertRaises(ResumeParserError):
                parse_resume_bytes(b"not a docx", file_type="docx")


if __name__ == "__main__":
    unittest.main()
