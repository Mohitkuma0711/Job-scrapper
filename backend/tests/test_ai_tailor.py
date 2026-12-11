import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.services import ai_tailor


def _fake_openai_response(content: str):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


class AiTailorTests(unittest.TestCase):
    def test_tailor_uses_fallback_without_openai_key(self):
        settings = SimpleNamespace(openai_api_key=None)
        resume = "- Built FastAPI services with Python and React.\n- Improved API latency."
        job = {"title": "Python Engineer", "company": "Acme", "description": "Need Python FastAPI React developer."}

        with patch.object(ai_tailor, "get_settings", return_value=settings):
            result = asyncio.run(ai_tailor.tailor_resume_for_job(resume, job))

        self.assertEqual(len(result["tailoredBullets"]), 2)
        self.assertIn("Python Engineer", result["coverLetter"])
        self.assertIn("Acme", result["coverLetter"])
        self.assertTrue(15 <= result["matchScore"] <= 95)

    def test_tailor_parses_mocked_openai_json_response(self):
        settings = SimpleNamespace(openai_api_key="test-key")
        payload = json.dumps(
            {
                "tailored_bullets": ["Bullet 1", "Bullet 2", "Bullet 3"],
                "cover_letter": "Tailored letter.",
                "match_score": 88,
            }
        )
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_: _fake_openai_response(f"```json\n{payload}\n```"))
            )
        )

        with (
            patch.object(ai_tailor, "get_settings", return_value=settings),
            patch.object(ai_tailor, "OpenAI", return_value=fake_client),
        ):
            result = asyncio.run(ai_tailor.tailor_resume_for_job("Resume text", {"title": "Engineer"}))

        self.assertEqual(result["tailoredBullets"], ["Bullet 1", "Bullet 2", "Bullet 3"])
        self.assertEqual(result["coverLetter"], "Tailored letter.")
        self.assertEqual(result["matchScore"], 88)

    def test_tailor_falls_back_when_openai_returns_invalid_json(self):
        settings = SimpleNamespace(openai_api_key="test-key")
        fake_client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_: _fake_openai_response("not json at all"))
            )
        )

        with (
            patch.object(ai_tailor, "get_settings", return_value=settings),
            patch.object(ai_tailor, "OpenAI", return_value=fake_client),
        ):
            result = asyncio.run(ai_tailor.tailor_resume_for_job("Python resume", {"title": "Dev", "company": "Co"}))

        self.assertIn("Dev", result["coverLetter"])
        self.assertIsInstance(result["matchScore"], int)

    def test_generate_ui_copy_uses_fallback_without_openai_key(self):
        settings = SimpleNamespace(openai_api_key=None)
        with patch.object(ai_tailor, "get_settings", return_value=settings):
            copy = asyncio.run(ai_tailor.generate_ui_copy("dashboard", user_name="Alex"))

        self.assertIsInstance(copy, dict)
        self.assertTrue(any(copy.values()))


if __name__ == "__main__":
    unittest.main()
