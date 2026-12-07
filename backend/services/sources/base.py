from __future__ import annotations

import logging
import os
import random
import threading
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from html import unescape
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

import requests
from dotenv import dotenv_values

logger = logging.getLogger(__name__)
_rate_lock = threading.Lock()
_last_request_by_host: dict[str, float] = {}
_BACKEND_ENV = Path(__file__).resolve().parents[2] / ".env"


@dataclass(slots=True)
class Job:
    title: str
    company: str
    location: str
    posted: str
    description: str
    link: str
    source: str
    salary: str = ""
    job_type: str = ""

    def to_record(self) -> dict[str, Any]:
        record = asdict(self)
        record["jobType"] = record.pop("job_type")
        return record


class JobSource:
    name = "unknown"

    def __init__(self, config: dict[str, Any], global_config: dict[str, Any]):
        self.config = config
        self.global_config = global_config

    def fetch(self, query: str, location: str, filters: dict[str, Any]) -> list[Job]:
        raise NotImplementedError

    def make_job(
        self,
        *,
        title: Any,
        company: Any,
        location: Any,
        link: Any,
        description: Any = "",
        posted: Any = "",
        salary: Any = "",
        job_type: Any = "",
    ) -> Optional[Job]:
        title_text = clean_text(title)
        company_text = clean_text(company)
        link_text = str(link or "").strip()
        if not title_text or not company_text or not link_text.startswith(("http://", "https://")):
            return None

        return Job(
            title=title_text,
            company=company_text,
            location=clean_text(location),
            posted=clean_text(posted),
            description=clean_text(description),
            link=link_text,
            source=self.config.get("label", self.name),
            salary=clean_text(salary),
            job_type=clean_text(job_type),
        )

    def request(
        self,
        url: str,
        *,
        method: str = "GET",
        params: Optional[dict[str, Any]] = None,
        headers: Optional[dict[str, str]] = None,
        json_body: Optional[dict[str, Any]] = None,
    ) -> requests.Response:
        timeout = float(self.config.get("timeout_seconds", self.global_config.get("timeout_seconds", 15)))
        retries = int(self.config.get("retries", self.global_config.get("retries", 2)))
        min_interval = float(
            self.config.get("min_interval_seconds", self.global_config.get("min_interval_seconds", 0.4))
        )
        host = urlparse(url).netloc.lower()
        request_headers = {"User-Agent": "ResumeAutoApplyJobSearch/1.0"}
        request_headers.update(headers or {})

        last_error: Optional[Exception] = None
        for attempt in range(retries + 1):
            _wait_for_host(host, min_interval)
            try:
                response = requests.request(
                    method,
                    url,
                    params=params,
                    headers=request_headers,
                    json=json_body,
                    timeout=timeout,
                )
                response.raise_for_status()
                return response
            except requests.HTTPError as exc:
                status_code = exc.response.status_code if exc.response is not None else None
                if status_code not in {429, 500, 502, 503, 504} or attempt >= retries:
                    last_error = exc
                    break
                last_error = exc
                retry_after = _retry_after_seconds(exc.response)
                delay = retry_after if retry_after is not None else (0.5 * (2**attempt))
                time.sleep(delay + random.uniform(0.05, 0.25))
            except requests.RequestException as exc:
                last_error = exc
                if attempt >= retries:
                    break
                delay = 0.5 * (2**attempt)
                time.sleep(delay + random.uniform(0.05, 0.25))

        logger.warning(
            "%s request failed after retries (%s)",
            self.name,
            type(last_error).__name__ if last_error else "unknown error",
        )
        raise RuntimeError(f"{self.name} is temporarily unavailable.") from last_error


def get_env_value(name: str) -> Optional[str]:
    return os.environ.get(name) or _dotenv_values().get(name)


@lru_cache(maxsize=1)
def _dotenv_values() -> dict[str, Optional[str]]:
    return dotenv_values(_BACKEND_ENV)


def _wait_for_host(host: str, min_interval: float) -> None:
    with _rate_lock:
        now = time.monotonic()
        previous = _last_request_by_host.get(host, 0.0)
        delay = max(0.0, min_interval - (now - previous))
        if delay:
            time.sleep(delay + random.uniform(0, 0.1))
        _last_request_by_host[host] = time.monotonic()


def _retry_after_seconds(response: Optional[requests.Response]) -> Optional[float]:
    if response is None:
        return None
    value = response.headers.get("Retry-After")
    try:
        return min(max(float(value), 0.0), 30.0) if value else None
    except ValueError:
        return None


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = unescape(str(value))
    for tag in ("<br>", "<br/>", "<br />", "</p>", "</li>"):
        text = text.replace(tag, " ")
    if "<" in text and ">" in text:
        from bs4 import BeautifulSoup

        text = BeautifulSoup(text, "html.parser").get_text(" ", strip=True)
    return " ".join(text.split())


def display_name_from_slug(value: str) -> str:
    return " ".join(value.replace("-", " ").replace("_", " ").split()).title()
