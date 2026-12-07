from __future__ import annotations

from urllib.parse import urlparse

from backend.services.application_providers.ashby import AshbyApplicationProvider
from backend.services.application_providers.base import ApplicationProvider
from backend.services.application_providers.external import ExternalApplicationProvider
from backend.services.application_providers.greenhouse import GreenhouseApplicationProvider
from backend.services.application_providers.lever import LeverApplicationProvider


def get_application_provider(job_url: str) -> ApplicationProvider:
    hostname = (urlparse(job_url).hostname or "").lower()
    if hostname in {"boards.greenhouse.io", "job-boards.greenhouse.io"}:
        return GreenhouseApplicationProvider(job_url)
    if hostname in {"jobs.lever.co", "jobs.eu.lever.co"}:
        return LeverApplicationProvider(job_url)
    if hostname == "jobs.ashbyhq.com":
        return AshbyApplicationProvider(job_url)
    return ExternalApplicationProvider(job_url)
