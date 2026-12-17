from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

from backend.services import gemini_matcher

PROFILE = {
    "technical_skills": ["python", "fastapi"],
    "programming_languages": ["python"],
    "frameworks_and_libraries": ["fastapi"],
    "databases": ["postgresql"],
    "tools_and_technologies": ["docker"],
    "education": ["B.Tech Computer Science"],
    "graduation_year": 2022,
    "work_experience": [{"title": "Engineer", "company": "Acme", "description": "Built APIs"}],
    "internships": [],
    "projects": [],
    "certifications": [],
    "achievements": [],
    "preferred_job_roles": ["Python Developer"],
    "preferred_locations": ["Remote"],
    "degree": "B.Tech",
    "relevant_experience_level": "Mid",
}

JOB = {
    "title": "Python Engineer",
    "company": "Acme",
    "description": "Python and AWS required. 3 years experience.",
    "location": "Remote",
    "jobType": "Full Time",
}

GEMINI_PAYLOAD = {
    "match_score": 88,
    "eligibility": "Eligible",
    "matching_skills": ["Python", "FastAPI"],
    "missing_skills": ["AWS"],
    "experience_match": "Resume shows 3 years; the listing asks for 3 years.",
    "education_match": "",
    "reasoning": "The resume states Python and FastAPI, which the listing requires.",
    "recommendation": "Apply",
}


class ScoreBandTests(unittest.TestCase):
    def test_published_score_bands(self):
        cases = {
            100: "Excellent Match",
            90: "Excellent Match",
            89: "Strong Match",
            80: "Strong Match",
            79: "Good Match",
            70: "Good Match",
            69: "Moderate Match",
            60: "Moderate Match",
            59: "Low Match",
            0: "Low Match",
        }
        for score, expected in cases.items():
            with self.subTest(score=score):
                self.assertEqual(gemini_matcher.category_for_score(score), expected)


class EvaluateJobTests(unittest.TestCase):
    def test_gemini_result_keeps_the_published_schema_and_legacy_fields(self):
        with patch.object(gemini_matcher, "_gemini_json", return_value=dict(GEMINI_PAYLOAD)):
            result = asyncio.run(gemini_matcher.evaluate_job(PROFILE, JOB))

        self.assertEqual(result["match_score"], 88)
        self.assertEqual(result["match_category"], "Strong Match")
        self.assertEqual(result["eligibility"], "Eligible")
        self.assertEqual(result["eligibility_status"], "Eligible")
        self.assertEqual(result["matching_skills"], ["Python", "FastAPI"])
        self.assertEqual(result["missing_skills"], ["AWS"])
        self.assertEqual(result["skills_match"], {"matched": ["Python", "FastAPI"], "missing": ["AWS"], "percentage": 67})
        self.assertEqual(result["missing_requirements"], ["AWS"])
        self.assertEqual(result["experience_match"], GEMINI_PAYLOAD["experience_match"])
        self.assertEqual(result["education_match"], "")
        self.assertEqual(result["recommendation"], "Apply")
        self.assertIn("AWS", " ".join(result["concerns"]))

    def test_score_outside_the_published_range_is_clamped(self):
        payload = {**GEMINI_PAYLOAD, "match_score": 150}
        with patch.object(gemini_matcher, "_gemini_json", return_value=payload):
            result = asyncio.run(gemini_matcher.evaluate_job(PROFILE, JOB))
        self.assertEqual(result["match_score"], 100)
        self.assertEqual(result["match_category"], "Excellent Match")

    def test_unreadable_gemini_response_uses_the_fallback(self):
        with patch.object(gemini_matcher, "_gemini_json", return_value={"unexpected": True}):
            result = asyncio.run(gemini_matcher.evaluate_job(PROFILE, JOB))
        self.assertIn("review the listing requirements", " ".join(result["concerns"]))

    def test_unavailable_gemini_never_invents_experience_or_education_fit(self):
        with patch.object(gemini_matcher, "_gemini_json", return_value=None):
            result = asyncio.run(gemini_matcher.evaluate_job(PROFILE, JOB))

        self.assertEqual(result["experience_match"], "")
        self.assertEqual(result["education_match"], "")
        self.assertEqual(result["eligibility"], "Needs review")
        self.assertEqual(result["recommendation"], "Review")
        self.assertTrue(0 <= result["match_score"] <= 100)
        self.assertIn("python", [skill.casefold() for skill in result["matching_skills"]])
        self.assertIn("aws", [skill.casefold() for skill in result["missing_skills"]])


class EvaluateOrReuseTests(unittest.TestCase):
    def test_evaluation_is_reused_until_the_resume_or_job_changes(self):
        resume = {
            "text": "Python developer with FastAPI.",
            "originalFileSha256": "resume-version-1",
            "profile": PROFILE,
        }

        with patch.object(gemini_matcher, "evaluate_job", return_value=dict(GEMINI_PAYLOAD)) as scored:
            first = asyncio.run(gemini_matcher.evaluate_or_reuse(JOB, resume))
            stored = {**JOB, "matchEvaluation": first}
            second = asyncio.run(gemini_matcher.evaluate_or_reuse(stored, resume))
            changed_resume = {**resume, "text": "Python developer with FastAPI and Django.", "originalFileSha256": "resume-version-2"}
            asyncio.run(gemini_matcher.evaluate_or_reuse(stored, changed_resume))

        self.assertEqual(scored.call_count, 2)
        self.assertEqual(first["engineVersion"], gemini_matcher.MATCH_ENGINE_VERSION)
        self.assertEqual(second, first)
        self.assertEqual(first["resumeVersion"], "resume-version-1")
        self.assertEqual(len(first["jobFingerprint"]), 64)

    def test_fallback_scores_are_not_reused_so_gemini_retries(self):
        resume = {"text": "Python developer.", "originalFileSha256": "resume-version-1", "profile": PROFILE}

        with patch.object(gemini_matcher, "_gemini_json", return_value=None):
            first = asyncio.run(gemini_matcher.evaluate_or_reuse(JOB, resume))
        self.assertTrue(gemini_matcher.is_fallback_evaluation(first))

        with patch.object(gemini_matcher, "_gemini_json", return_value=dict(GEMINI_PAYLOAD)):
            second = asyncio.run(gemini_matcher.evaluate_or_reuse({**JOB, "matchEvaluation": first}, resume))
        self.assertFalse(gemini_matcher.is_fallback_evaluation(second))
        self.assertEqual(second["match_score"], 88)


if __name__ == "__main__":
    unittest.main()
