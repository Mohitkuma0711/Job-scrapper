from __future__ import annotations

import asyncio
import unittest
from datetime import date
from unittest.mock import AsyncMock, patch

from fastapi import HTTPException

import backend.routes.jobs as jobs_routes
import backend.routes.resume as resume_routes
import backend.services.security as security
from backend.testing.in_memory_database import InMemoryDatabase

PIPELINE_JOB = {
    "jobId": "jobiba-1",
    "title": "Python Engineer",
    "company": "Acme",
    "location": "Remote",
    "link": "https://jobiba.com/job/python-engineer",
    "applicationUrl": "https://jobiba.com/job/python-engineer/apply",
    "description": "Python and FastAPI.",
    "posted": "2026-12-01T00:00:00+00:00",
    "salary": "$90,000–$120,000",
    "jobType": "Full Time",
    "remoteMode": "Remote",
    "experience": "Mid level",
    "skills": ["Python", "FastAPI"],
    "source": "Jobiba",
}


def _user(**overrides) -> dict:
    user = {
        "_id": "user-1",
        "email": "candidate@example.com",
        "name": "Candidate",
        "preferences": {"jobRole": "Python Developer", "location": "Remote", "jobType": "full-time", "experienceLevel": "mid"},
        "resume": {
            "filename": "candidate.pdf",
            "text": "Python experience.",
            "originalFileSha256": "resume-version-1",
            "profile": {"technical_skills": ["python"], "programming_languages": ["python"], "preferred_locations": ["Remote"]},
        },
        "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
    }
    user.update(overrides)
    return user


class SearchJobsRouteTests(unittest.TestCase):
    def test_search_returns_live_provider_jobs_with_source_counts(self):
        user = _user()
        aggregator = patch.object(jobs_routes, "get_provider_aggregator")
        with aggregator as aggregator_class, patch.object(security, "get_database", return_value=InMemoryDatabase()):
            aggregator_class.return_value.fetch_all = AsyncMock(
                return_value=([dict(PIPELINE_JOB)], [], {"Jobiba": 1})
            )
            result = asyncio.run(
                jobs_routes.search_jobs(
                    query="Python Developer",
                    location="Remote",
                    job_type=None,
                    experience_level=None,
                    work_mode=None,
                    company=None,
                    posted_after=None,
                    max_results=20,
                    current_user=user,
                )
            )

        aggregator_class.return_value.fetch_all.assert_awaited_once()
        self.assertEqual(len(result["jobs"]), 1)
        self.assertEqual(result["sourceCounts"], {"Jobiba": 1})
        self.assertEqual(result["jobs"][0]["applicationUrl"], PIPELINE_JOB["applicationUrl"])
        self.assertEqual(result["jobs"][0]["skills"], ["Python", "FastAPI"])
        self.assertEqual(result["jobs"][0]["remoteMode"], "Remote")
        self.assertIsNone(result["message"])

    def test_search_filters_by_company_and_work_mode(self):
        user = _user()
        other = {**PIPELINE_JOB, "jobId": "jobiba-2", "company": "Globex", "remoteMode": "Hybrid", "link": "https://jobiba.com/job/other"}
        with (
            patch.object(jobs_routes, "get_provider_aggregator") as aggregator_class,
            patch.object(security, "get_database", return_value=InMemoryDatabase()),
        ):
            aggregator_class.return_value.fetch_all = AsyncMock(return_value=([dict(PIPELINE_JOB), other], [], {"Jobiba": 2}))
            by_company = asyncio.run(
                jobs_routes.search_jobs(
                    query="Python Developer",
                    location="Remote",
                    job_type=None,
                    experience_level=None,
                    work_mode=None,
                    company="globex",
                    posted_after=None,
                    max_results=20,
                    current_user=user,
                )
            )
            by_mode = asyncio.run(
                jobs_routes.search_jobs(
                    query="Python Developer",
                    location="Remote",
                    job_type=None,
                    experience_level=None,
                    work_mode="hybrid",
                    company=None,
                    posted_after=None,
                    max_results=20,
                    current_user=user,
                )
            )

        self.assertEqual([job["company"] for job in by_company["jobs"]], ["Globex"])
        self.assertEqual([job["company"] for job in by_mode["jobs"]], ["Globex"])

    def test_search_reports_an_empty_result_message(self):
        user = _user()
        with (
            patch.object(jobs_routes, "get_provider_aggregator") as aggregator_class,
            patch.object(security, "get_database", return_value=InMemoryDatabase()),
        ):
            aggregator_class.return_value.fetch_all = AsyncMock(return_value=([], [], {"Jobiba": 0}))
            result = asyncio.run(
                jobs_routes.search_jobs(
                    query="Python Developer",
                    location="Remote",
                    job_type=None,
                    experience_level=None,
                    work_mode=None,
                    company=None,
                    posted_after=None,
                    max_results=20,
                    current_user=user,
                )
            )

        self.assertEqual(result["jobs"], [])
        self.assertIn("Python Developer", result["message"])


class StoredJobRouteTests(unittest.TestCase):
    def setUp(self):
        self.database = InMemoryDatabase()
        self.job_ids = []

    def _insert(self, **overrides) -> str:
        document = {
            "userId": "user-1",
            "title": "Python Engineer",
            "company": "Acme",
            "location": "Remote",
            "link": "https://example.com/jobs/1",
            "description": "Python and FastAPI.",
            "posted": "2026-12-01T00:00:00+00:00",
            "source": "Jobiba",
            "remoteMode": "Remote",
            "matchScore": 85,
        }
        document.update(overrides)
        job_id = asyncio.run(self.database.jobs.insert_one(document)).inserted_id
        self.job_ids.append(job_id)
        return job_id

    def _call_list(self, user: dict, **overrides) -> dict:
        arguments = {
            "page": 1,
            "limit": 20,
            "min_score": 55,
            "category": None,
            "job_type": None,
            "location": None,
            "experience": None,
            "work_mode": None,
            "company": None,
            "posted_after": None,
            "sort": "relevance",
            "current_user": user,
        }
        arguments.update(overrides)
        with (
            patch.object(jobs_routes, "get_database", return_value=self.database),
            patch.object(security, "get_database", return_value=self.database),
        ):
            return asyncio.run(jobs_routes.list_jobs(**arguments))

    def test_list_filters_by_company_work_mode_and_posted_date(self):
        self._insert()
        self._insert(
            title="Python Platform Engineer",
            company="Globex",
            link="https://example.com/jobs/2",
            posted="2026-12-08T00:00:00+00:00",
            remoteMode="Hybrid",
            matchScore=70,
        )
        user = _user()

        self.assertEqual([job["company"] for job in self._call_list(user, company="acme")["jobs"]], ["Acme"])
        self.assertEqual([job["company"] for job in self._call_list(user, work_mode="hybrid")["jobs"]], ["Globex"])
        self.assertEqual([job["company"] for job in self._call_list(user, posted_after="2026-12-05")["jobs"]], ["Globex"])
        self.assertEqual(self._call_list(user, company="missing")["pagination"]["total"], 0)

    def test_list_recomputes_the_match_category_from_the_published_bands(self):
        self._insert(matchScore=92)
        result = self._call_list(_user())
        self.assertEqual(result["jobs"][0]["matchCategory"], "Excellent Match")

    def test_list_keeps_fallback_scored_jobs_below_the_threshold_visible(self):
        fallback = {"scoredBy": "fallback", "concerns": ["Gemini evaluation is unavailable; review the listing requirements."]}
        self._insert(link="https://example.com/jobs/1", matchScore=32, matchEvaluation=fallback)
        self._insert(title="Python Developer", link="https://example.com/jobs/2", matchScore=32, matchEvaluation={"eligibility_status": "Eligible"})
        # Rows stored before the scoredBy marker are recognised by the fallback concern.
        self._insert(title="Python Engineer II", link="https://example.com/jobs/3", matchScore=40, matchEvaluation={"concerns": fallback["concerns"]})

        result = self._call_list(_user())

        self.assertEqual(sorted(job["link"] for job in result["jobs"]), ["https://example.com/jobs/1", "https://example.com/jobs/3"])
        self.assertTrue(all(job["scoredByAi"] is False for job in result["jobs"]))

    def test_recommended_returns_the_highest_scoring_jobs(self):
        self._insert(link="https://example.com/jobs/1", matchScore=92)
        self._insert(title="Data Engineer", company="Globex", link="https://example.com/jobs/2", matchScore=61)
        user = _user()
        with (
            patch.object(jobs_routes, "get_database", return_value=self.database),
            patch.object(security, "get_database", return_value=self.database),
        ):
            result = asyncio.run(jobs_routes.recommended_jobs(min_score=70, limit=10, current_user=user))

        self.assertEqual([job["matchScore"] for job in result["jobs"]], [92])
        self.assertEqual(result["sourceCounts"], {"Jobiba": 1})

    def test_get_job_returns_only_the_callers_own_listing(self):
        job_id = self._insert()
        user = _user()
        with (
            patch.object(jobs_routes, "get_database", return_value=self.database),
            patch.object(security, "get_database", return_value=self.database),
        ):
            found = asyncio.run(jobs_routes.get_job(job_id, current_user=user))
            with self.assertRaises(HTTPException) as missing:
                asyncio.run(jobs_routes.get_job("unknown-id", current_user=_user(_id="user-2")))

        self.assertEqual(found["job"]["id"], job_id)
        self.assertEqual(missing.exception.status_code, 404)

    def test_providers_status_reports_aggregator_health(self):
        user = _user()
        with (
            patch.object(jobs_routes, "get_provider_aggregator") as aggregator_class,
            patch.object(security, "get_database", return_value=InMemoryDatabase()),
        ):
            aggregator_class.return_value.status.return_value = [{"name": "jobiba", "label": "Jobiba", "available": True}]
            result = asyncio.run(jobs_routes.providers_status(current_user=user))

        self.assertEqual(result["providers"][0]["name"], "jobiba")

    def test_providers_status_shares_aggregator_instance_across_requests(self):
        jobs_routes._provider_aggregator = None
        first = jobs_routes.get_provider_aggregator()
        second = jobs_routes.get_provider_aggregator()
        self.assertIs(first, second)


    def test_list_and_recommended_do_not_truncate_at_500_jobs(self):
        for index in range(505):
            self._insert(
                title="Python Engineer",
                link=f"https://example.com/jobs/{index}",
                createdAt=f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
                posted=f"2026-12-01T{index // 60:02d}:{index % 60:02d}:00+00:00",
                matchScore=99 if index == 0 else 60,
            )

        with (
            patch.object(jobs_routes, "get_database", return_value=self.database),
            patch.object(security, "get_database", return_value=self.database),
        ):
            listed = asyncio.run(
                jobs_routes.list_jobs(
                    page=1,
                    limit=20,
                    min_score=55,
                    category=None,
                    job_type=None,
                    location=None,
                    experience=None,
                    work_mode=None,
                    company=None,
                    posted_after=None,
                    sort="relevance",
                    current_user=_user(),
                )
            )
            recommended = asyncio.run(
                jobs_routes.recommended_jobs(
                    min_score=70,
                    limit=10,
                    current_user=_user(),
                )
            )

        self.assertEqual(listed["pagination"]["total"], 505)
        self.assertEqual(listed["jobs"][0]["matchScore"], 99)
        self.assertEqual(recommended["total"], 1)
        self.assertEqual(recommended["jobs"][0]["matchScore"], 99)


class JobDetailRoutingTests(unittest.TestCase):
    def test_detail_route_accepts_url_shaped_job_ids(self):
        from fastapi import FastAPI
        from fastapi.testclient import TestClient

        database = InMemoryDatabase()
        url_job_id = "https://himalayas.app/companies/acme/jobs/backend-engineer"
        asyncio.run(
            database.jobs.insert_one(
                {
                    "_id": url_job_id,
                    "userId": "user-1",
                    "title": "Backend Engineer",
                    "company": "Acme",
                    "location": "Remote",
                    "link": url_job_id,
                    "source": "Himalayas",
                    "matchScore": 88,
                }
            )
        )

        app = FastAPI()
        app.include_router(jobs_routes.router)
        app.dependency_overrides[security.get_current_user] = lambda: _user()

        with (
            patch.object(jobs_routes, "get_database", return_value=database),
            patch.object(security, "get_database", return_value=database),
        ):
            client = TestClient(app)
            detail = client.get(f"/api/jobs/{url_job_id}")
            status_route = client.get("/api/jobs/providers/status")

        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["job"]["id"], url_job_id)
        self.assertEqual(status_route.status_code, 200)


class ResumeAnalyzeRouteTests(unittest.TestCase):
    def test_stored_profile_is_returned_without_re_parsing(self):
        database = InMemoryDatabase()
        user = _user()
        with patch.object(resume_routes, "parse_resume_profile") as parse:
            analysis = asyncio.run(
                resume_routes.analyze_resume(payload=None, current_user=user)
            )

        parse.assert_not_called()
        self.assertEqual(analysis.source, "stored")
        self.assertEqual(analysis.skills, ["python"])
        self.assertEqual(analysis.preferred_locations, ["Remote"])

    def test_analyze_requires_a_stored_resume(self):
        user = _user(resume={})
        with self.assertRaises(HTTPException) as error:
            asyncio.run(resume_routes.analyze_resume(payload=None, current_user=user))
        self.assertEqual(error.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
