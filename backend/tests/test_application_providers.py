from __future__ import annotations

import unittest
from unittest.mock import patch

from backend.models.application import CandidateProfile
from backend.services.application_preparation import missing_information
from backend.services.application_providers import get_application_provider
from backend.services.application_providers.greenhouse import GreenhouseApplicationProvider


class FakeResponse:
    status_code = 200

    def __init__(self, payload: dict):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


class ApplicationProviderTests(unittest.TestCase):
    def test_provider_detection_and_manual_submission_capabilities(self):
        cases = [
            ("https://boards.greenhouse.io/acme/jobs/123", "greenhouse"),
            ("https://jobs.lever.co/acme/posting-id", "lever"),
            ("https://jobs.eu.lever.co/acme/posting-id", "lever"),
            ("https://jobs.ashbyhq.com/acme/posting-id", "ashby"),
            ("https://employer.example/jobs/123", "external"),
        ]

        for url, expected_provider in cases:
            with self.subTest(url=url):
                provider = get_application_provider(url)
                self.assertEqual(provider.key, expected_provider)
                self.assertFalse(provider.submission_supported)

    def test_greenhouse_reads_public_questions_and_marks_sensitive_fields(self):
        provider = GreenhouseApplicationProvider("https://boards.greenhouse.io/acme/jobs/123")
        response = FakeResponse(
            {
                "questions": [
                    {
                        "required": True,
                        "label": "Candidate information",
                        "fields": [
                            {"name": "email", "type": "input_text"},
                            {"name": "work_authorization", "type": "input_text"},
                            {"name": "hidden_location", "type": "input_hidden"},
                        ],
                    }
                ],
                "data_compliance": [{"type": "gdpr", "requires_consent": True}],
                "demographic_questions": {"questions": [{"label": "Gender"}]},
            }
        )
        with patch(
            "backend.services.application_providers.greenhouse.requests.get",
            return_value=response,
        ) as request:
            questions = provider.fetch_questions()

        request.assert_called_once()
        self.assertEqual(
            request.call_args.args[0],
            "https://boards-api.greenhouse.io/v1/boards/acme/jobs/123",
        )
        self.assertEqual([question["key"] for question in questions], ["email", "work_authorization", "consent_gdpr"])
        self.assertTrue(questions[1]["sensitive"])
        self.assertTrue(questions[2]["sensitive"])
        self.assertNotIn("hidden_location", {question["key"] for question in questions})
        self.assertNotIn("Gender", {question["label"] for question in questions})

    def test_sensitive_required_answers_need_explicit_confirmation(self):
        profile = CandidateProfile(fullName="Candidate", email="candidate@example.com")
        questions = [
            {"key": "authorization", "label": "Work authorization", "required": True, "sensitive": True}
        ]

        self.assertIn(
            "Work authorization",
            missing_information(profile, questions, {"authorization": ""}, set(), True),
        )
        self.assertIn(
            "Confirm your answer: Work authorization",
            missing_information(profile, questions, {"authorization": "Yes"}, set(), True),
        )
        self.assertEqual(
            missing_information(profile, questions, {"authorization": "Yes"}, {"authorization"}, True),
            [],
        )

    def test_lever_application_url_uses_official_apply_path(self):
        provider = get_application_provider("https://jobs.lever.co/acme/posting-id?source=feed")
        self.assertEqual(provider.application_url, "https://jobs.lever.co/acme/posting-id/apply")

    def test_non_https_external_url_is_not_opened(self):
        provider = get_application_provider("http://employer.example/jobs/123")
        self.assertEqual(provider.application_url, "")


if __name__ == "__main__":
    unittest.main()
