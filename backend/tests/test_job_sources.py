from __future__ import annotations

import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from backend.services.sources.adzuna import AdzunaSource
from backend.services.sources.arbeitnow import ArbeitnowSource
from backend.services.sources.ashby import AshbySource
from backend.services.sources.base import Job, JobSource
from backend.services.sources.cache import SourceCache
from backend.services.sources.companies import load_company_slugs
from backend.services.sources.greenhouse import GreenhouseSource
from backend.services.sources.hackernews import HackerNewsHiringSource
from backend.services.sources.himalayas import HimalayasSource
from backend.services.sources.jooble import JoobleSource
from backend.services.sources.lever import LeverSource
from backend.services.sources.manager import (
    JobSourceManager,
    dedupe_jobs,
    external_search_links,
    filter_jobs_for_search,
    load_source_config,
    select_jobs_for_matching,
)
from backend.services.sources.remoteok import RemoteOKSource
from backend.services.sources.remotive import RemotiveSource
from backend.services.sources.serpapi import SerpApiSource
from backend.services.sources.usajobs import USAJobsSource
from backend.services.sources.weworkremotely import WeWorkRemotelySource
from backend.services.sources import manager as manager_module


class FakeResponse:
    def __init__(self, payload=None, content: bytes = b""):
        self.payload = payload
        self.content = content

    def json(self):
        return self.payload


def source_config(**values):
    return {"max_results": 10, **values}


class HealthyTestSource(JobSource):
    calls = 0

    def fetch(self, query: str, location: str, filters: dict) -> list[Job]:
        type(self).calls += 1
        job = self.make_job(
            title="Python Engineer",
            company="Acme",
            location=location,
            link="https://example.com/healthy",
        )
        return [job] if job else []


class FailingTestSource(JobSource):
    def fetch(self, query: str, location: str, filters: dict) -> list[Job]:
        raise RuntimeError("expected test failure")


class JobSourceAdapterTests(unittest.TestCase):
    def test_adzuna_maps_public_api_job(self):
        source = AdzunaSource(source_config(countries=["in"], max_pages=1), {})
        response = FakeResponse(
            {
                "results": [
                    {
                        "title": "Python Engineer",
                        "company": {"display_name": "Acme"},
                        "location": {"display_name": "Noida"},
                        "redirect_url": "https://example.com/adzuna",
                        "description": "Build Python services",
                        "created": "2026-01-01",
                        "salary_min": 100,
                    }
                ]
            }
        )
        with patch.dict(os.environ, {"ADZUNA_APP_ID": "test", "ADZUNA_APP_KEY": "test"}):
            with patch.object(source, "request", return_value=response):
                jobs = source.fetch("Python", "Noida", {})
        self.assertEqual((jobs[0].title, jobs[0].company, jobs[0].source), ("Python Engineer", "Acme", "adzuna"))

    def test_jooble_maps_public_api_job(self):
        source = JoobleSource(source_config(), {})
        response = FakeResponse(
            {"jobs": [{"title": "Python Engineer", "company": "Acme", "location": "Noida", "link": "https://example.com/jooble"}]}
        )
        with patch.dict(os.environ, {"JOOBLE_API_KEY": "test"}):
            with patch.object(source, "request", return_value=response):
                jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_remotive_maps_public_api_job(self):
        source = RemotiveSource(source_config(), {})
        with patch.object(
            source,
            "request",
            return_value=FakeResponse(
                {"jobs": [{"title": "Python Engineer", "company_name": "Acme", "url": "https://example.com/remotive"}]}
            ),
        ):
            jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].location, "Remote")

    def test_remoteok_filters_and_maps_json_feed(self):
        source = RemoteOKSource(source_config(), {})
        with patch.object(
            source,
            "request",
            return_value=FakeResponse(
                [
                    {"position": "API metadata"},
                    {"position": "Python Engineer", "company": "Acme", "url": "https://example.com/remoteok"},
                ]
            ),
        ):
            jobs = source.fetch("Python", "Remote", {})
        self.assertEqual(jobs[0].title, "Python Engineer")

    def test_we_work_remotely_parses_rss(self):
        source = WeWorkRemotelySource(
            source_config(feeds=["https://example.com/feed.xml"]), {}
        )
        xml = b"""<rss><channel><item><title>Acme: Python Engineer</title>
        <description>Build Python services</description><link>https://example.com/wwr</link>
        <pubDate>today</pubDate></item></channel></rss>"""
        with patch.object(source, "request", return_value=FakeResponse(content=xml)):
            jobs = source.fetch("Python", "Remote", {})
        self.assertEqual((jobs[0].title, jobs[0].company), ("Python Engineer", "Acme"))

    def test_himalayas_maps_public_api_job(self):
        source = HimalayasSource(source_config(max_pages=1), {})
        with patch.object(
            source,
            "request",
            return_value=FakeResponse(
                {"jobs": [{"title": "Python Engineer", "companyName": "Acme", "applicationLink": "https://example.com/himalayas"}]}
            ),
        ):
            jobs = source.fetch("Python", "Remote", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_arbeitnow_maps_public_api_job(self):
        source = ArbeitnowSource(source_config(max_pages=1), {})
        with patch.object(
            source,
            "request",
            return_value=FakeResponse(
                {"data": [{"title": "Python Engineer", "company_name": "Acme", "url": "https://example.com/arbeitnow"}]}
            ),
        ):
            jobs = source.fetch("Python", "Berlin", {})
        self.assertEqual(jobs[0].title, "Python Engineer")

    def test_hacker_news_maps_hiring_comment(self):
        source = HackerNewsHiringSource(source_config(), {})
        story = FakeResponse({"hits": [{"title": "Ask HN: Who is hiring? January", "objectID": "1"}]})
        thread = FakeResponse(
            {
                "children": [
                    {
                        "type": "comment",
                        "id": 2,
                        "text": "Acme | Python Engineer | Remote <a href='https://example.com/hn'>Apply</a>",
                        "created_at": "today",
                        "children": [],
                    }
                ]
            }
        )
        with patch.object(source, "request", side_effect=[story, thread]):
            jobs = source.fetch("Python", "Remote", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_greenhouse_maps_public_board(self):
        source = GreenhouseSource(source_config(company_slugs=["acme"]), {})
        response = FakeResponse(
            {"jobs": [{"title": "Python Engineer", "absolute_url": "https://example.com/greenhouse", "location": {"name": "Noida"}}]}
        )
        with patch.object(source, "request", return_value=response):
            jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_lever_maps_public_board(self):
        source = LeverSource(source_config(company_slugs=["acme"]), {})
        response = FakeResponse(
            [{"text": "Python Engineer", "hostedUrl": "https://example.com/lever", "categories": {"location": "Noida"}}]
        )
        with patch.object(source, "request", return_value=response):
            jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_ashby_maps_public_board(self):
        source = AshbySource(source_config(company_slugs=["acme"]), {})
        response = FakeResponse(
            {"jobs": [{"title": "Python Engineer", "jobUrl": "https://example.com/ashby", "location": "Noida"}]}
        )
        with patch.object(source, "request", return_value=response):
            jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_serpapi_maps_google_jobs_result(self):
        source = SerpApiSource(source_config(max_results=1), {})
        response = FakeResponse(
            {
                "jobs_results": [
                    {
                        "title": "Python Engineer",
                        "company_name": "Acme",
                        "share_link": "https://example.com/serpapi",
                        "location": "Noida",
                    }
                ]
            }
        )
        with patch.dict(os.environ, {"SERPAPI_API_KEY": "test"}):
            with patch.object(source, "request", return_value=response):
                jobs = source.fetch("Python", "Noida", {})
        self.assertEqual(jobs[0].company, "Acme")

    def test_usajobs_maps_public_api_result(self):
        source = USAJobsSource(source_config(max_pages=1), {})
        response = FakeResponse(
            {
                "SearchResult": {
                    "SearchResultItems": [
                        {
                            "MatchedObjectDescriptor": {
                                "PositionTitle": "Python Engineer",
                                "OrganizationName": "Acme",
                                "PositionURI": "https://example.com/usajobs",
                                "PositionLocationDisplay": "Washington",
                            }
                        }
                    ]
                }
            }
        )
        with patch.dict(os.environ, {"USAJOBS_API_KEY": "test", "USAJOBS_EMAIL": "test@example.com"}):
            with patch.object(source, "request", return_value=response):
                jobs = source.fetch("Python", "Washington", {})
        self.assertEqual(jobs[0].company, "Acme")


class JobSourceUtilityTests(unittest.TestCase):
    def test_dedupe_uses_normalized_identity_and_url(self):
        jobs = [
            {"title": "Python Engineer", "company": "Acme Inc.", "location": "Noida", "link": "https://example.com/job?utm_source=x"},
            {"title": " python-engineer ", "company": "ACME Inc", "location": "NOIDA", "link": "https://example.com/other"},
            {"title": "Data Engineer", "company": "Other", "location": "Noida", "link": "https://example.com/job"},
        ]
        deduped = dedupe_jobs(jobs)
        self.assertEqual(len(deduped), 1)

    def test_matching_candidates_are_balanced_across_sources(self):
        jobs = [
            {"source": "A", "title": f"A{index}"} for index in range(3)
        ] + [
            {"source": "B", "title": f"B{index}"} for index in range(3)
        ]
        selected = select_jobs_for_matching(jobs, 4)
        self.assertEqual([job["title"] for job in selected], ["A0", "B0", "A1", "B1"])

    def test_search_filter_excludes_unrelated_role_and_location(self):
        jobs = [
            {"title": "Software Engineer", "location": "Delhi, India", "description": "Build APIs"},
            {"title": "Freelance Copywriter", "location": "Worldwide", "description": "Write SEO content"},
            {"title": "Backend Developer", "location": "Remote, USA", "description": "Build services"},
        ]

        filtered = filter_jobs_for_search(jobs, "SDE", "Delhi")

        self.assertEqual([job["title"] for job in filtered], ["Software Engineer"])

    def test_source_cache_obeys_ttl(self):
        cache = SourceCache()
        cache.set("key", [{"title": "Python Engineer"}], 60)
        self.assertEqual(cache.get("key"), [{"title": "Python Engineer"}])
        cache.set("expired", [], 0)
        self.assertIsNone(cache.get("expired"))

    def test_company_file_has_at_least_fifty_distinct_slugs(self):
        slugs = load_company_slugs({"company_slugs_file": "backend/company_slugs.json"})
        self.assertGreaterEqual(len({slug for board in slugs.values() for slug in board}), 50)
        self.assertIn("groww", slugs["greenhouse"])

    def test_source_configuration_loads_with_free_feeds_enabled(self):
        config = load_source_config()
        self.assertTrue(config["sources"]["remotive"]["enabled"])
        self.assertIsNot(config["sources"]["jooble"]["enabled"], True)

    def test_external_search_links_prefill_query_and_location(self):
        config = {
            "external_search": {
                "enabled": True,
                "sites": [{"name": "Example", "template": "https://example.com/?q={query}&l={location}"}],
            }
        }
        links = external_search_links(config, "Python developer", "Noida, India")
        self.assertEqual(len(links), 1)
        self.assertIn("Python+developer", links[0]["url"])
        self.assertIn("Noida%2C+India", links[0]["url"])

    def test_manager_isolates_source_errors_and_caches_successes(self):
        HealthyTestSource.calls = 0
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            company_file = root / "companies.json"
            company_file.write_text(json.dumps({"healthy": [], "broken": []}), encoding="utf-8")
            config_path = root / "sources.yaml"
            config_path.write_text(
                yaml.safe_dump(
                    {
                        "global": {
                            "total_timeout_seconds": 2,
                            "query_templates": ["{query}"],
                            "location_templates": ["{location}"],
                        },
                        "sources": {
                            name: {
                                "enabled": True,
                                "label": label,
                                "company_slugs_file": str(company_file),
                                "max_results": 1,
                                "max_pages": 1,
                            }
                            for name, label in (("healthy", "Healthy"), ("broken", "Broken"))
                        },
                    }
                ),
                encoding="utf-8",
            )
            manager = JobSourceManager(config_path)
            with patch.dict(
                manager_module.SOURCE_TYPES,
                {"healthy": HealthyTestSource, "broken": FailingTestSource},
            ):
                first = asyncio.run(manager.fetch_all("Python", "Noida", {}))
                second = asyncio.run(JobSourceManager(config_path).fetch_all("Python", "Noida", {}))

        self.assertEqual(len(first[0]), 1)
        self.assertEqual(first[2], {"Healthy": 1, "Broken": 0})
        self.assertEqual(len(first[1]), 1)
        self.assertEqual(second[0], first[0])
        self.assertEqual(HealthyTestSource.calls, 1)


if __name__ == "__main__":
    unittest.main()
