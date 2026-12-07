from __future__ import annotations

from urllib.parse import urlparse

from backend.services.application_providers.base import ApplicationProvider


class LeverApplicationProvider(ApplicationProvider):
    key = "lever"
    label = "Lever"
    submission_message = (
        "Lever's official submission API requires an employer administrator's API key. "
        "Continue on the employer website."
    )

    @property
    def application_url(self) -> str:
        parsed = urlparse(self.job_url)
        if parsed.scheme != "https" or parsed.hostname not in {"jobs.lever.co", "jobs.eu.lever.co"}:
            return ""
        path = parsed.path.rstrip("/")
        if not path:
            return self.job_url
        if not path.endswith("/apply"):
            path = f"{path}/apply"
        return f"{parsed.scheme}://{parsed.netloc}{path}"
