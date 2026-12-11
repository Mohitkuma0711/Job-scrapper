from __future__ import annotations

import asyncio
import unittest
from typing import Any
from unittest.mock import patch

from backend.models.job import NormalizedJob
from backend.providers.aggregator import PROVIDER_TYPES, ProviderAggregator
from backend.providers.base import JobProvider, ProviderUnavailable
from backend.providers.employalert import EmployAlertProvider
from backend.providers.himalayas import HimalayasProvider
from backend.providers.jobiba import JobibaProvider
from backend.providers.yubhub import YubHubProvider
from backend.services.sources.cache import SourceCache


def _job(title: str, company: str, link: str, source: str) -> NormalizedJob:
    return NormalizedJob(
        job_id=link,
        title=title,
        company=company,
        location="Remote",
        description="Build APIs.",
        application_url=link,
        job_url=link,
        source=source,
    )


class ProviderNormalizationTests(unittest.TestCase):
    def test_himalayas_normalizes_public_api_listing(self):
        payload = {
            "jobs": [
                {
                    "guid": "https://himalayas.app/jobs/1",
                    "title": "Python Engineer",
                    "companyName": "Acme",
                    "description": "<p>Build APIs</p>",
                    "applicationLink": "https://himalayas.app/jobs/1/apply",
                    "employmentType": "FULL_TIME",
                    "minSalary": 1000000,
                    "maxSalary": 1500000,
                    "currency": "INR",
                    "salaryPeriod": "year",
                    "pubDate": 1733000000,
                    "seniority": ["Mid Level"],
                    "categories": ["Python"],
                    "locationRestrictions": ["India"],
                }
            ],
            "nextCursor": None,
        }
        provider = HimalayasProvider({"max_results": 5}, {})
        with patch.object(HimalayasProvider, "_get_json", return_value=payload):
            jobs = asyncio.run(provider.fetch("python", "India", {"max_results": 5}))

        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.company, "Acme")
        self.assertEqual(job.location, "India")
        self.assertEqual(job.employment_type, "Full Time")
        self.assertEqual(job.salary, "₹1,000,000–₹1,500,000/year")
        self.assertEqual(job.skills, ["Python"])
        self.assertEqual(job.posted_date[:10], "2024-11-30")

    def test_jobiba_uses_rss_company_and_listing_detail(self):
        search = {
            "jobs": [
                {
                    "id": 7,
                    "slug": "python-engineer-acme",
                    "title": "Python Engineer",
                    "url": "https://jobiba.com/job/python-engineer-acme",
                    "applyUrl": "https://jobiba.com/job/python-engineer-acme/apply",
                    "location": "Remote",
                    "jobType": "FULL_TIME",
                    "remoteType": "REMOTE",
                    "experienceLevel": "MID_LEVEL",
                    "salaryMin": 90000,
                    "salaryMax": 120000,
                    "salaryCurrency": "USD",
                    "createdAt": "2025-12-01T00:00:00+00:00",
                }
            ]
        }
        rss = """<rss version="2.0"><channel><item>
<title>Python Engineer at Acme Corp — Remote</title>
<link>https://jobiba.com/job/python-engineer-acme</link>
<author>Acme Corp</author>
<description>&lt;p&gt;Ship features&lt;/p&gt;</description>
<pubDate>Mon, 01 Dec 2025 00:00:00 GMT</pubDate>
</item></channel></rss>"""
        detail = {
            "id": 7,
            "description": "<p>Full description</p>",
            "skills": ["Python", "FastAPI"],
            "postedAt": "2025-12-01T00:00:00+00:00",
        }

        async def fake_json(url: str, *, params: Any = None, headers: Any = None) -> Any:
            return search if url.rstrip("/").endswith("/api/v1/jobs") else detail

        provider = JobibaProvider({"max_results": 5, "rss_tokens": 1, "detail_limit": 5}, {})
        with (
            patch.object(JobibaProvider, "_get_json", side_effect=fake_json),
            patch.object(JobibaProvider, "_get_text", return_value=rss),
        ):
            jobs = asyncio.run(provider.fetch("python", "Remote", {"max_results": 5}))

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company, "Acme Corp")
        self.assertEqual(jobs[0].description, "Full description")
        self.assertEqual(jobs[0].skills, ["Python", "FastAPI"])
        self.assertEqual(jobs[0].remote_mode, "Remote")
        self.assertEqual(jobs[0].employment_type, "Full Time")

    def test_jobiba_drops_listings_without_a_published_employer(self):
        search = {
            "jobs": [
                {
                    "id": 9,
                    "slug": "mystery-role",
                    "title": "Mystery Role",
                    "url": "https://jobiba.com/job/mystery-role",
                    "applyUrl": "https://jobiba.com/job/mystery-role/apply",
                }
            ]
        }
        provider = JobibaProvider({"max_results": 5, "rss_tokens": 1}, {})
        with (
            patch.object(JobibaProvider, "_get_json", return_value=search),
            patch.object(JobibaProvider, "_get_text", return_value="<rss><channel></channel></rss>"),
        ):
            jobs = asyncio.run(provider.fetch("mystery", "", {"max_results": 5}))
        self.assertEqual(jobs, [])

    def test_yubhub_reads_description_from_job_stats(self):
        search = {
            "data": {
                "jobs": [
                    {
                        "id": "abc123",
                        "title": "Python Developer",
                        "company": "Ajax Systems",
                        "location": "Kyiv, UA",
                        "salary_range": "$80,000 - $110,000",
                        "work_arrangement": "onsite",
                        "experience_level": "senior",
                        "source_url": "https://ajax.example/careers/abc123",
                        "enriched_at": 1733000000000,
                    }
                ]
            }
        }
        detail = {
            "data": {
                "id": "abc123",
                "description": "<p>Own the service.</p>",
                "skills": {"required": ["Python", "AWS"], "preferred": ["Docker", "python"]},
                "posted_at": 1733000000000,
                "salary_min": 80000,
                "salary_max": 110000,
                "salary_currency": "USD",
                "salary_period": "year",
                "job_type": "Full-time",
            }
        }

        async def fake_json(url: str, *, params: Any = None, headers: Any = None) -> Any:
            return detail if "/stats/job/" in url else search

        provider = YubHubProvider({"max_results": 5}, {})
        with patch.object(YubHubProvider, "_get_json", side_effect=fake_json):
            jobs = asyncio.run(provider.fetch("python", "Ukraine", {"max_results": 5}))

        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job.description, "Own the service.")
        self.assertEqual(job.skills, ["Python", "AWS", "Docker"])
        self.assertEqual(job.salary, "$80,000–$110,000/year")
        self.assertEqual(job.remote_mode, "On-site")
        self.assertEqual(job.application_url, "https://ajax.example/careers/abc123")

    def test_yubhub_retries_without_city_when_the_place_is_not_indexed(self):
        calls: list[dict[str, Any]] = []
        search = {
            "data": {
                "jobs": [
                    {
                        "id": "xyz789",
                        "title": "Python Developer",
                        "company": "Acme",
                        "location": "Pune, Maharashtra, India",
                        "source_url": "https://acme.example/careers/xyz789",
                    }
                ]
            }
        }

        async def fake_json(url: str, *, params: Any = None, headers: Any = None) -> Any:
            if "/stats/job/" in url:
                return {"data": {"id": "xyz789", "description": "Build services."}}
            calls.append(dict(params or {}))
            if "city" in (params or {}):
                return {"data": {"jobs": []}}
            return search

        provider = YubHubProvider({"max_results": 5, "detail_limit": 1}, {})
        with patch.object(YubHubProvider, "_get_json", side_effect=fake_json):
            jobs = asyncio.run(provider.fetch("python", "Karnataka", {"max_results": 5}))

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["city"], "Karnataka")
        self.assertNotIn("city", calls[1])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].description, "Build services.")

    def test_employalert_retries_without_city_when_place_is_not_a_city(self):
        calls: list[dict[str, Any]] = []
        listing = {
            "id": "warehouse-manager-1",
            "title": "Warehouse Manager",
            "hiring": {"name": "EmployAlert", "employer": "confidential", "type": "agency"},
            "location": {"city": "Delhi", "state": "Delhi", "country": "India", "remote": False},
            "work_mode": "onsite",
            "job_type": "full-time",
            "salary": {"min": 40000, "max": 70000, "currency": "INR", "period": "month"},
            "experience": {"min_years": 2, "max_years": 5, "label": "2-5 yrs"},
            "summary": "Run the floor.",
            "posted_date": "2025-12-01",
            "url": "https://employalert.com/jobs/warehouse-manager-1",
            "apply_url": "https://employalert.com/jobs/warehouse-manager-1/apply",
        }

        async def fake_json(url: str, *, params: Any = None, headers: Any = None) -> Any:
            if not url.rstrip("/").endswith("/jobs"):
                return {"id": listing["id"], "description": "Run the floor."}
            calls.append(dict(params or {}))
            if "city" in (params or {}):
                return {"results": []}
            return {"results": [listing]}

        provider = EmployAlertProvider({"max_results": 5}, {})
        with patch.object(EmployAlertProvider, "_get_json", side_effect=fake_json):
            jobs = asyncio.run(provider.fetch("manager", "Karnataka", {"max_results": 5}))

        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0]["city"], "Karnataka")
        self.assertNotIn("city", calls[1])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company, "EmployAlert")
        self.assertEqual(jobs[0].location, "Delhi, Delhi, India")
        self.assertEqual(jobs[0].salary, "₹40,000–₹70,000/month")
        self.assertEqual(jobs[0].description, "Run the floor.")

    def test_employalert_skips_the_city_filter_for_country_level_searches(self):
        calls: list[dict[str, Any]] = []
        listing = {
            "id": "developer-1",
            "title": "Software Engineer",
            "hiring": {"name": "Acme"},
            "location": {"city": "Mumbai", "state": "Maharashtra", "country": "India"},
            "work_mode": "hybrid",
            "job_type": "full-time",
            "url": "https://employalert.com/jobs/developer-1",
            "apply_url": "https://employalert.com/jobs/developer-1/apply",
        }

        async def fake_json(url: str, *, params: Any = None, headers: Any = None) -> Any:
            if not url.rstrip("/").endswith("/jobs"):
                return {"id": listing["id"]}
            calls.append(dict(params or {}))
            return {"results": [listing]}

        provider = EmployAlertProvider({"max_results": 5}, {})
        with patch.object(EmployAlertProvider, "_get_json", side_effect=fake_json):
            jobs = asyncio.run(provider.fetch("engineer", "India", {"max_results": 5}))

        self.assertEqual(len(calls), 1)
        self.assertNotIn("city", calls[0])
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0].company, "Acme")


class CountingProvider(JobProvider):
    name = "counting"
    label = "Counting"
    calls = 0

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        type(self).calls += 1
        return [_job("Python Engineer", "Acme", "https://example.com/jobs/1", self.label)]


class DuplicateProvider(JobProvider):
    name = "duplicate"
    label = "Duplicate"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        return [_job("Python Engineer", "Acme", "https://example.com/jobs/1", self.label)]


class FailingProvider(JobProvider):
    name = "failing"
    label = "Failing"

    async def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[NormalizedJob]:
        raise ProviderUnavailable("Failing is unavailable.")


class AggregatorTests(unittest.TestCase):
    def setUp(self):
        CountingProvider.calls = 0

    def _config(self) -> dict[str, Any]:
        return {
            "global": {"total_timeout_seconds": 5, "cache_ttl_seconds": 60},
            "aggregator_providers": {
                "counting": {"enabled": True, "label": "Counting", "max_results": 5},
                "duplicate": {"enabled": True, "label": "Duplicate", "max_results": 5},
                "failing": {"enabled": True, "label": "Failing", "max_results": 5},
            },
        }

    def _aggregator(self) -> ProviderAggregator:
        return ProviderAggregator(config=self._config(), cache=SourceCache())

    def test_aggregator_dedupes_across_providers_and_isolates_failures(self):
        aggregator = self._aggregator()
        with patch.dict(
            PROVIDER_TYPES,
            {"counting": CountingProvider, "duplicate": DuplicateProvider, "failing": FailingProvider},
        ):
            jobs, errors, counts = asyncio.run(
                aggregator.fetch_all("python", "India", {"max_results": 5})
            )

        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["source"], "Counting")
        self.assertEqual(counts, {"Counting": 1, "Duplicate": 1, "Failing": 0})
        self.assertEqual(errors, ["Failing is unavailable."])

    def test_aggregator_serves_repeated_searches_from_cache(self):
        aggregator = self._aggregator()
        with patch.dict(PROVIDER_TYPES, {"counting": CountingProvider, "duplicate": DuplicateProvider, "failing": FailingProvider}):
            first = asyncio.run(aggregator.fetch_all("python", "India", {"max_results": 5}))
            second = asyncio.run(aggregator.fetch_all("python", "India", {"max_results": 5}))

        self.assertEqual(len(first[0]), 1)
        self.assertEqual(second[0], first[0])
        self.assertEqual(CountingProvider.calls, 1)

    def test_aggregator_status_reports_each_configured_provider(self):
        aggregator = self._aggregator()
        with patch.dict(
            PROVIDER_TYPES,
            {"counting": CountingProvider, "duplicate": DuplicateProvider, "failing": FailingProvider},
        ):
            asyncio.run(aggregator.fetch_all("python", "India", {"max_results": 5}))
            status = aggregator.status()

        self.assertEqual([record["name"] for record in status], ["counting", "duplicate", "failing"])
        by_name = {record["name"]: record for record in status}
        self.assertTrue(by_name["counting"]["available"])
        self.assertEqual(by_name["counting"]["jobs_last_run"], 1)
        self.assertFalse(by_name["failing"]["available"])
        self.assertEqual(by_name["failing"]["consecutive_failures"], 1)
        self.assertIn("unavailable", by_name["failing"]["last_error"])


if __name__ == "__main__":
    unittest.main()
