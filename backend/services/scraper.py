from __future__ import annotations

import time
from urllib.parse import urlencode

import requests
from bs4 import BeautifulSoup

USER_AGENTS = [
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
]


class SourceUnavailableError(RuntimeError):
    pass


def _headers(user_agent: str, referer: str = "") -> dict:
    return {
        "User-Agent": user_agent,
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": referer or "https://www.google.com/",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }


def _text(node) -> str:
    if node is None:
        return ""
    return " ".join(node.get_text(" ", strip=True).split())


def _dedupe_jobs(jobs: list[dict]) -> list[dict]:
    unique: dict[str, dict] = {}
    for job in jobs:
        if job.get("link") and job["link"] not in unique:
            unique[job["link"]] = job
    return list(unique.values())


def _normalize_link(href: str, base_url: str) -> str:
    if not href:
        return ""
    if href.startswith("http://") or href.startswith("https://"):
        return href
    if href.startswith("/"):
        return f"{base_url}{href}"
    return f"{base_url}/{href}"


def _is_india_location(location: str) -> bool:
    if not location:
        return False
    normalized = location.lower()
    india_tokens = ["india", "delhi", "ncr", "gurgaon", "gurugram", "noida", "bangalore", "bengaluru"]
    return any(token in normalized for token in india_tokens)


def is_ziprecruiter_supported(preferences: dict) -> bool:
    return not _is_india_location(preferences.get("location", ""))


def _fetch_page(url: str, source_name: str, referer: str = "") -> requests.Response:
    last_error: Exception | None = None

    for index, user_agent in enumerate(USER_AGENTS):
        try:
            response = requests.get(url, headers=_headers(user_agent, referer=referer), timeout=25)
            if response.status_code == 403:
                raise SourceUnavailableError(
                    f"{source_name} is blocking automated requests right now (HTTP 403)."
                )
            if response.status_code in {429, 500, 502, 503, 504} and index < len(USER_AGENTS) - 1:
                time.sleep(0.6)
                continue

            response.raise_for_status()
            return response
        except SourceUnavailableError:
            raise
        except requests.RequestException as exc:
            last_error = exc
            time.sleep(0.4)

    if last_error:
        raise SourceUnavailableError(f"{source_name} is temporarily unavailable.") from last_error
    raise SourceUnavailableError(f"{source_name} is temporarily unavailable.")


def scrape_internshala(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    job_role = preferences.get("jobRole", "").strip().lower().replace(" ", "-")
    location = preferences.get("location", "").strip().lower().replace(" ", "-")

    path_parts = ["internships"]
    if location:
        path_parts.append(f"in-{location}")
    if job_role:
        path_parts.append(f"keywords-{job_role}")

    url = f"https://internshala.com/{'/'.join(path_parts)}/"
    response = _fetch_page(url, "Internshala", referer="https://internshala.com/")

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("div.individual_internship, div.internship_meta")
    jobs: list[dict] = []

    for card in cards[: max_results * 2]:
        title_node = card.select_one("h3.job-internship-name") or card.select_one("a.job-title-href")
        company_node = card.select_one("p.company-name") or card.select_one("h4.company-name")
        link_node = card.select_one("a.job-title-href")
        location_nodes = card.select("a.location_link, div.row-1-item.locations a")
        detail_bits = [
            _text(card.select_one("div.other_detail_item"))
            for _ in range(1)
            if card.select_one("div.other_detail_item")
        ]

        title = _text(title_node)
        company = _text(company_node)
        link = ""
        if link_node and link_node.has_attr("href"):
            href = link_node["href"]
            link = href if href.startswith("http") else f"https://internshala.com{href}"

        description = _text(card)
        if not title or not company or not link:
            continue

        jobs.append(
            {
                "source": "Internshala",
                "title": title,
                "company": company,
                "location": ", ".join(filter(None, [_text(node) for node in location_nodes])) or preferences.get("location", ""),
                "link": link,
                "description": " ".join(filter(None, [description, *detail_bits])),
                "jobType": "internship",
            }
        )

    return _dedupe_jobs(jobs)[:max_results]


def _fetch_linkedin_description(link: str) -> str:
    time.sleep(0.15)
    response = _fetch_page(link, "LinkedIn", referer="https://www.linkedin.com/")
    soup = BeautifulSoup(response.text, "html.parser")
    description_node = (
        soup.select_one("div.show-more-less-html__markup")
        or soup.select_one("div.description__text")
        or soup.select_one("section.description")
    )
    return _text(description_node)


def scrape_linkedin_public(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    query = {
        "keywords": preferences.get("jobRole", ""),
        "location": preferences.get("location", ""),
        "start": 0,
    }
    url = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?" + urlencode(query)
    response = _fetch_page(url, "LinkedIn", referer="https://www.linkedin.com/")

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("li")
    jobs: list[dict] = []

    for card in cards[: max_results * 2]:
        title = _text(card.select_one("h3.base-search-card__title"))
        company = _text(card.select_one("h4.base-search-card__subtitle"))
        location = _text(card.select_one("span.job-search-card__location"))
        link_node = card.select_one("a.base-card__full-link")

        if not title or not company or not link_node or not link_node.has_attr("href"):
            continue

        link = link_node["href"].split("?")[0]
        try:
            description = _fetch_linkedin_description(link)
        except (requests.RequestException, SourceUnavailableError):
            description = _text(card)

        jobs.append(
            {
                "source": "LinkedIn",
                "title": title,
                "company": company,
                "location": location or preferences.get("location", ""),
                "link": link,
                "description": description or _text(card),
                "jobType": preferences.get("jobType", "full-time"),
            }
        )

    return _dedupe_jobs(jobs)[:max_results]


def scrape_indeed_public(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    base_url = "https://in.indeed.com" if _is_india_location(preferences.get("location", "")) else "https://www.indeed.com"
    query = {
        "q": preferences.get("jobRole", ""),
        "l": preferences.get("location", ""),
    }
    url = f"{base_url}/jobs?" + urlencode(query)
    response = _fetch_page(url, "Indeed", referer=base_url)

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("div.job_seen_beacon, div.result")
    jobs: list[dict] = []

    for card in cards[: max_results * 3]:
        title_node = card.select_one("h2.jobTitle a span") or card.select_one("h2.jobTitle")
        link_node = card.select_one("h2.jobTitle a") or card.select_one("a.jcs-JobTitle")
        company_node = card.select_one("span.companyName")
        location_node = card.select_one("div.companyLocation")
        snippet_node = card.select_one("div.job-snippet")

        title = _text(title_node)
        company = _text(company_node)
        link = _normalize_link(link_node.get("href", "") if link_node else "", base_url)
        if not title or not company or not link:
            continue

        jobs.append(
            {
                "source": "Indeed",
                "title": title,
                "company": company,
                "location": _text(location_node) or preferences.get("location", ""),
                "link": link.split("?")[0],
                "description": _text(snippet_node) or _text(card),
                "jobType": preferences.get("jobType", "full-time"),
            }
        )

    return _dedupe_jobs(jobs)[:max_results]


def scrape_ziprecruiter_public(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    if not is_ziprecruiter_supported(preferences):
        return []

    query = {
        "search": preferences.get("jobRole", ""),
        "location": preferences.get("location", ""),
    }
    url = "https://www.ziprecruiter.com/jobs-search?" + urlencode(query)
    response = _fetch_page(url, "ZipRecruiter", referer="https://www.ziprecruiter.com/")

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("article, div.job_result")
    jobs: list[dict] = []

    for card in cards[: max_results * 3]:
        title_node = card.select_one("a[data-testid='job-title']") or card.select_one("h2 a")
        company_node = card.select_one("a[data-testid='job-card-company']") or card.select_one("div.hiring_company_text")
        location_node = card.select_one("a[data-testid='job-card-location']") or card.select_one("div.location")

        title = _text(title_node)
        company = _text(company_node)
        link = _normalize_link(title_node.get("href", "") if title_node else "", "https://www.ziprecruiter.com")
        if not title or not company or not link:
            continue

        jobs.append(
            {
                "source": "ZipRecruiter",
                "title": title,
                "company": company,
                "location": _text(location_node) or preferences.get("location", ""),
                "link": link.split("?")[0],
                "description": _text(card),
                "jobType": preferences.get("jobType", "full-time"),
            }
        )

    return _dedupe_jobs(jobs)[:max_results]


def scrape_glassdoor_public(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    base_url = "https://www.glassdoor.co.in" if _is_india_location(preferences.get("location", "")) else "https://www.glassdoor.com"
    query = {
        "sc.keyword": preferences.get("jobRole", ""),
    }
    url = f"{base_url}/Job/jobs.htm?" + urlencode(query)
    response = _fetch_page(url, "Glassdoor", referer=base_url)

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("li.JobsList_jobListItem__wjTHv, article, li.react-job-listing")
    jobs: list[dict] = []

    for card in cards[: max_results * 3]:
        title_node = card.select_one("a.JobCard_jobTitle__GLyJ1") or card.select_one("a[href*='Job']")
        company_node = card.select_one("span.EmployerProfile_compactEmployerName__9MGcV") or card.select_one("span[class*='Employer']")
        location_node = card.select_one("div.JobCard_location__Ds1fM") or card.select_one("div[class*='location']")

        title = _text(title_node)
        company = _text(company_node)
        link = _normalize_link(title_node.get("href", "") if title_node else "", base_url)
        if not title or not company or not link:
            continue

        jobs.append(
            {
                "source": "Glassdoor",
                "title": title,
                "company": company,
                "location": _text(location_node) or preferences.get("location", ""),
                "link": link.split("?")[0],
                "description": _text(card),
                "jobType": preferences.get("jobType", "full-time"),
            }
        )

    return _dedupe_jobs(jobs)[:max_results]


def scrape_careerflow_public(preferences: dict, max_results: int = 6) -> list[dict]:
    if max_results <= 0:
        return []

    query = {
        "q": preferences.get("jobRole", ""),
        "location": preferences.get("location", ""),
    }
    url = "https://www.careerflow.ai/jobs?" + urlencode(query)
    response = _fetch_page(url, "Careerflow", referer="https://www.careerflow.ai/")

    soup = BeautifulSoup(response.text, "html.parser")
    cards = soup.select("article, div[class*='job'], div[class*='Job']")
    jobs: list[dict] = []

    for card in cards[: max_results * 3]:
        title_node = card.select_one("a[href*='job']") or card.select_one("h2") or card.select_one("h3")
        company_node = card.select_one("div[class*='company']") or card.select_one("span[class*='company']")
        location_node = card.select_one("div[class*='location']") or card.select_one("span[class*='location']")

        title = _text(title_node)
        company = _text(company_node)
        link = _normalize_link(title_node.get("href", "") if title_node and title_node.has_attr("href") else "", "https://www.careerflow.ai")
        if not title or not link:
            continue

        jobs.append(
            {
                "source": "Careerflow",
                "title": title,
                "company": company or "Careerflow Listing",
                "location": _text(location_node) or preferences.get("location", ""),
                "link": link.split("?")[0],
                "description": _text(card),
                "jobType": preferences.get("jobType", "full-time"),
            }
        )

    return _dedupe_jobs(jobs)[:max_results]
