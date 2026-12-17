from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from backend.database import get_database
from backend.models.user import JobPreferences
from backend.providers.aggregator import ProviderAggregator

_provider_aggregator: Optional[ProviderAggregator] = None


def get_provider_aggregator() -> ProviderAggregator:
    """Return the process-wide ProviderAggregator so provider health stats persist across requests."""
    global _provider_aggregator
    if _provider_aggregator is None:
        _provider_aggregator = ProviderAggregator()
    return _provider_aggregator
from backend.services.ai_tailor import generate_ui_copy, tailor_resume_for_job
from backend.services.gemini_matcher import category_for_score, evaluate_or_reuse, is_fallback_evaluation
from backend.services.scraper import (
    is_ziprecruiter_supported,
    scrape_glassdoor_public,
    scrape_indeed_public,
    scrape_internshala,
    scrape_linkedin_public,
    scrape_careerflow_public,
    scrape_ziprecruiter_public,
)
from backend.services.security import build_public_user, get_current_user, sync_usage_if_needed
from backend.services.sources.manager import (
    JobSourceManager,
    dedupe_jobs,
    external_search_links,
    filter_jobs_for_search,
    load_source_config,
    select_jobs_for_matching,
)

router = APIRouter(prefix="/api/jobs", tags=["jobs"])

_LEGACY_SCRAPERS = {
    "linkedin": scrape_linkedin_public,
    "indeed": scrape_indeed_public,
    "internshala": scrape_internshala,
    "glassdoor": scrape_glassdoor_public,
    "ziprecruiter": scrape_ziprecruiter_public,
    "careerflow": scrape_careerflow_public,
}


class JobDiscoveryRequest(BaseModel):
    preferences: Optional[JobPreferences] = None
    max_results: int = Field(alias="maxResults", default=12, ge=1, le=20)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class UiCopyRequest(BaseModel):
    context: str = Field(default="dashboard")
    metrics: dict = Field(default_factory=dict)


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat()
    return str(value)


def _posted_label(value) -> Optional[str]:
    text = str(value or "").strip()
    if not text:
        return None
    if len(text) >= 10 and text[4] == "-" and text[7] == "-":
        return text[:10]
    return text


def _meets_min_score(document: dict, min_score: int) -> bool:
    """Gemini scores are held to the threshold; fallback scores are not.

    The keyword fallback used while Gemini is unavailable rarely reaches 55, so
    applying the threshold to it would empty the page. Those listings stay
    visible, marked as needing review, until Gemini rescores them.
    """
    if int(document.get("matchScore", 0)) >= min_score:
        return True
    return is_fallback_evaluation(document.get("matchEvaluation"))


def _serialize_job(document: dict) -> dict:
    application_status = document.get("applicationStatus")
    if application_status == "Applied":
        application_status = "STATUS_UNKNOWN"
    elif application_status == "Pending":
        application_status = "NEEDS_REVIEW"
    elif application_status == "Failed":
        application_status = "FAILED"
    return {
        "id": str(document["_id"]),
        "source": document.get("source"),
        "title": document.get("title"),
        "company": document.get("company"),
        "location": document.get("location"),
        "link": document.get("link"),
        "applicationUrl": document.get("applicationUrl") or document.get("link"),
        "description": document.get("description"),
        "posted": _posted_label(document.get("posted")),
        "salary": document.get("salary"),
        "remoteMode": document.get("remoteMode", ""),
        "experience": document.get("experience", ""),
        "skills": document.get("skills") or [],
        "matchScore": document.get("matchScore", 0),
        "matchCategory": category_for_score(int(document.get("matchScore", 0))),
        "matchAnalysis": document.get("matchEvaluation") or {},
        "scoredByAi": not is_fallback_evaluation(document.get("matchEvaluation")),
        "tailoredBullets": document.get("tailoredBullets", []),
        "coverLetter": document.get("coverLetter", ""),
        "jobType": document.get("jobType"),
        "applicationStatus": application_status,
        "createdAt": _iso(document.get("createdAt")),
    }


def _dashboard_stats(jobs: list[dict], applications: list[dict], user_document: dict) -> dict:
    today = datetime.now(timezone.utc).date().isoformat()
    applied_count = len([application for application in applications if application.get("status") == "SUBMITTED"])
    total_applications = len(applications)
    success_rate = round((applied_count / total_applications) * 100) if total_applications else 0
    jobs_found_today = sum(
        1
        for job in jobs
        if str(job.get("createdAt", ""))[:10] == today
    )

    return {
        "totalApplied": applied_count,
        "totalTracked": total_applications,
        "successRate": success_rate,
        "jobsFoundToday": jobs_found_today,
        "unlimitedAccess": True,
    }


@router.post("/preferences")
async def save_preferences(
    preferences: JobPreferences,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    serialized_preferences = preferences.model_dump(by_alias=True)
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"preferences": serialized_preferences, "updatedAt": datetime.now(timezone.utc)}},
    )
    current_user["preferences"] = serialized_preferences
    return {"preferences": serialized_preferences, "user": build_public_user(current_user).model_dump(by_alias=True)}


@router.post("/discover")
async def discover_jobs(
    payload: JobDiscoveryRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()

    if payload.preferences is not None:
        preferences = payload.preferences.model_dump(by_alias=True)
        await db.users.update_one(
            {"_id": current_user["_id"]},
            {"$set": {"preferences": preferences, "updatedAt": datetime.now(timezone.utc)}},
        )
        current_user["preferences"] = preferences
    else:
        preferences = current_user.get("preferences")

    if not preferences:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Save job preferences before discovering jobs.")

    resume_text = (current_user.get("resume") or {}).get("text")
    if not resume_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RESUME_REQUIRED", "message": "Upload a resume to continue"},
        )

    max_results = payload.max_results
    source_manager = JobSourceManager()
    legacy_config = source_manager.config.get("legacy_sources", {})
    legacy_scrapers = [
        (name, scraper)
        for name, scraper in _LEGACY_SCRAPERS.items()
        if legacy_config.get(name, {}).get("enabled", False)
        and (name != "ziprecruiter" or is_ziprecruiter_supported(preferences))
    ]
    legacy_limit = max(2, max_results // max(len(legacy_scrapers), 1))
    search_query = preferences.get("jobRole", "")
    search_location = preferences.get("location", "")
    search_filters = {
        "jobType": preferences.get("jobType", ""),
        "experienceLevel": preferences.get("experienceLevel", ""),
    }
    public_sources_task = source_manager.fetch_all(
        query=search_query,
        location=search_location,
        filters=search_filters,
    )
    provider_sources_task = get_provider_aggregator().fetch_all(
        query=search_query,
        location=search_location,
        filters=search_filters,
    )
    legacy_sources_task = asyncio.gather(
        *[
            source_manager.fetch_legacy_source(
                name,
                scraper,
                preferences,
                min(
                    legacy_limit,
                    int(legacy_config.get(name, {}).get("max_results", legacy_limit)),
                ),
            )
            for name, scraper in legacy_scrapers
        ],
    )
    (public_jobs, source_errors, source_counts), (provider_jobs, provider_errors, provider_counts), legacy_results = (
        await asyncio.gather(
            public_sources_task,
            provider_sources_task,
            legacy_sources_task,
        )
    )
    source_errors = [*source_errors, *provider_errors]
    source_counts.update(provider_counts)
    legacy_jobs = []
    for jobs, source_error, source_count in legacy_results:
        legacy_jobs.extend(jobs)
        source_counts.update(source_count)
        if source_error:
            source_errors.append(source_error)
    scraped_jobs = dedupe_jobs([*public_jobs, *provider_jobs, *legacy_jobs])
    relevant_jobs = filter_jobs_for_search(
        scraped_jobs,
        preferences.get("jobRole", ""),
        preferences.get("location", ""),
    )
    search_links = external_search_links(
        source_manager.config,
        preferences.get("jobRole", ""),
        preferences.get("location", ""),
    )

    if not relevant_jobs:
        no_result_message = "No matching public listings were available right now."
        if scraped_jobs:
            no_result_message = (
                f"No listings matched {preferences.get('jobRole', 'your role')} in "
                f"{preferences.get('location', 'your selected location')}. Try Remote or refine the role."
            )
        return {
            "jobs": [],
            "warnings": source_errors,
            "sourceCounts": source_counts,
            "searchLinks": search_links,
            "message": no_result_message,
        }

    semaphore = asyncio.Semaphore(3)

    async def _enrich_job(job: dict) -> dict:
        async with semaphore:
            existing = await db.jobs.find_one({"userId": str(current_user["_id"]), "link": job["link"]})
            resume = current_user.get("resume") or {}
            evaluation_task = evaluate_or_reuse({**(existing or {}), **job}, resume)
            tailoring_task = tailor_resume_for_job(resume_text, job)
            evaluation, enrichment = await asyncio.gather(evaluation_task, tailoring_task)
            # Match score always comes from the versioned evaluation, never from tailoring copy.
            return {**job, **enrichment, "matchScore": evaluation["match_score"], "matchCategory": evaluation["match_category"], "matchEvaluation": evaluation}

    scoring_jobs = select_jobs_for_matching(relevant_jobs, max_results)
    enriched_jobs = await asyncio.gather(*[_enrich_job(job) for job in scoring_jobs])
    enriched_jobs.sort(key=lambda item: item.get("matchScore", 0), reverse=True)

    persisted_jobs: list[dict] = []
    for job in enriched_jobs:
        created_at = datetime.now(timezone.utc)
        result = await db.jobs.find_one_and_update(
            {"userId": str(current_user["_id"]), "link": job["link"]},
            {
                "$set": {
                    "userId": str(current_user["_id"]),
                    "source": job["source"],
                    "title": job["title"],
                    "company": job["company"],
                    "location": job["location"],
                    "link": job["link"],
                    "description": job["description"],
                    "posted": job.get("posted", ""),
                    "salary": job.get("salary", ""),
                    "remoteMode": job.get("remoteMode", ""),
                    "experience": job.get("experience", ""),
                    "skills": job.get("skills") or [],
                    "matchScore": job["matchScore"],
                    "matchCategory": job["matchCategory"],
                    "matchEvaluation": job["matchEvaluation"],
                    "tailoredBullets": job["tailoredBullets"],
                    "coverLetter": job["coverLetter"],
                    "jobType": job.get("jobType", preferences.get("jobType")),
                    "updatedAt": datetime.now(timezone.utc),
                },
                "$setOnInsert": {"createdAt": created_at},
            },
            upsert=True,
        )
        if result is None:
            result = await db.jobs.find_one({"userId": str(current_user["_id"]), "link": job["link"]})
        persisted_jobs.append(result)

    applications = await db.applications.find({"userId": str(current_user["_id"])}).to_list(length=200)
    await sync_usage_if_needed(current_user)

    return {
        # Low scoring listings remain stored, but are not pushed into the recommended feed.
        "jobs": [_serialize_job(document) for document in persisted_jobs if _meets_min_score(document, 55)],
        "lowerScoringCount": sum(1 for document in persisted_jobs if not _meets_min_score(document, 55)),
        "warnings": source_errors,
        "sourceCounts": source_counts,
        "searchLinks": search_links,
        "stats": _dashboard_stats(persisted_jobs, applications, current_user),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


async def _fetch_all_owner_jobs(db, user_id: str, batch_size: int = 500) -> list[dict]:
    """Fetch every owner-scoped job using offset/limit batches so older rows are never truncated."""
    collected: list[dict] = []
    offset = 0
    while True:
        query = db.jobs.find({"userId": user_id}).sort("createdAt", -1)
        if hasattr(query, "skip"):
            query = query.skip(offset)
        batch = await query.to_list(length=batch_size)
        if not batch:
            break
        collected.extend(batch)
        if len(batch) < batch_size or not hasattr(query, "skip"):
            break
        offset += len(batch)
    return collected


@router.get("")
async def list_jobs(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=20, ge=1, le=50),
    min_score: int = Query(default=55, alias="minScore", ge=0, le=100),
    category: Optional[str] = Query(default=None),
    job_type: Optional[str] = Query(default=None, alias="jobType"),
    location: Optional[str] = Query(default=None),
    experience: Optional[str] = Query(default=None),
    work_mode: Optional[str] = Query(default=None, alias="workMode"),
    company: Optional[str] = Query(default=None),
    posted_after: Optional[str] = Query(default=None, alias="postedAfter"),
    sort: str = Query(default="relevance"),
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)
    jobs = await _fetch_all_owner_jobs(db, str(current_user["_id"]))
    applications = await db.applications.find({"userId": str(current_user["_id"])}).to_list(length=200)
    preferences = current_user.get("preferences") or {}
    visible_jobs = filter_jobs_for_search(
        jobs,
        preferences.get("jobRole", ""),
        preferences.get("location", ""),
    )

    def _matches(job: dict) -> bool:
        if not _meets_min_score(job, min_score):
            return False
        if category and category_for_score(int(job.get("matchScore", 0))).lower() != category.lower():
            return False
        if job_type and job_type.lower() not in str(job.get("jobType", "")).lower():
            return False
        if location and location.lower() not in str(job.get("location", "")).lower():
            return False
        if experience and experience.lower() not in str(job.get("description", "")).lower():
            return False
        if work_mode and not _matches_work_mode(job, work_mode):
            return False
        if company and company.casefold() not in str(job.get("company", "")).casefold():
            return False
        if posted_after and not _posted_on_or_after(job, posted_after):
            return False
        return True

    visible_jobs = [job for job in visible_jobs if _matches(job)]
    eligibility_rank = {"eligible": 2, "needs review": 1, "not eligible": 0}
    if sort == "recent":
        visible_jobs.sort(key=lambda job: str(job.get("posted") or job.get("createdAt") or ""), reverse=True)
    else:
        visible_jobs.sort(key=lambda job: (int(job.get("matchScore", 0)), eligibility_rank.get(str((job.get("matchEvaluation") or {}).get("eligibility_status", "needs review")).lower(), 1), str(job.get("posted") or job.get("createdAt") or "")), reverse=True)
    total = len(visible_jobs)
    start = (page - 1) * limit
    page_jobs = visible_jobs[start : start + limit]
    source_counts: dict[str, int] = {}
    for job in page_jobs:
        source = str(job.get("source") or "Unknown")
        source_counts[source] = source_counts.get(source, 0) + 1
    return {
        "jobs": [_serialize_job(document) for document in page_jobs],
        "pagination": {"page": page, "limit": limit, "total": total, "pages": max(1, (total + limit - 1) // limit)},
        "sourceCounts": source_counts,
        "searchLinks": external_search_links(
            load_source_config(),
            preferences.get("jobRole", ""),
            preferences.get("location", ""),
        ),
        "stats": _dashboard_stats(visible_jobs, applications, current_user),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


def _normalize_work_mode(value) -> str:
    text = str(value or "").casefold().replace("-", " ").replace("_", " ").strip()
    if text in {"on site", "office", "in office"}:
        return "onsite"
    if text in {"fully remote", "work from home", "wfh"}:
        return "remote"
    return text


def _matches_work_mode(job: dict, work_mode: str) -> bool:
    wanted = _normalize_work_mode(work_mode)
    if not wanted:
        return True
    current = _normalize_work_mode(job.get("remoteMode"))
    if not current:
        return wanted == "remote" and "remote" in str(job.get("location", "")).casefold()
    return current == wanted


def _posted_on_or_after(job: dict, posted_after: str) -> bool:
    cutoff = str(posted_after or "").strip()[:10]
    if not cutoff:
        return True
    value = str(job.get("posted") or job.get("createdAt") or "").strip()
    if not value:
        return False
    return value[:10] >= cutoff


def _serialize_live_job(job: dict) -> dict:
    return {
        "id": str(job.get("jobId") or job.get("link") or ""),
        "source": job.get("source"),
        "title": job.get("title"),
        "company": job.get("company"),
        "location": job.get("location"),
        "link": job.get("link"),
        "applicationUrl": job.get("applicationUrl") or job.get("link"),
        "description": job.get("description"),
        "posted": _posted_label(job.get("posted")),
        "salary": job.get("salary"),
        "jobType": job.get("jobType"),
        "remoteMode": job.get("remoteMode", ""),
        "experience": job.get("experience", ""),
        "skills": job.get("skills") or [],
    }


def _eligibility_rank(job: dict) -> int:
    status = str((job.get("matchEvaluation") or {}).get("eligibility_status", "needs review")).casefold()
    return {"eligible": 2, "needs review": 1, "not eligible": 0}.get(status, 1)


@router.get("/search")
async def search_jobs(
    query: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    job_type: Optional[str] = Query(default=None, alias="jobType"),
    experience_level: Optional[str] = Query(default=None, alias="experienceLevel"),
    work_mode: Optional[str] = Query(default=None, alias="workMode"),
    company: Optional[str] = Query(default=None),
    posted_after: Optional[str] = Query(default=None, alias="postedAfter"),
    max_results: int = Query(default=20, alias="maxResults", ge=1, le=50),
    current_user: dict = Depends(get_current_user),
) -> dict:
    await sync_usage_if_needed(current_user)
    preferences = current_user.get("preferences") or {}
    search_query = str(query or preferences.get("jobRole") or "").strip()
    search_location = str(location or preferences.get("location") or "").strip()
    filters = {
        "jobType": str(job_type or preferences.get("jobType") or ""),
        "experienceLevel": str(experience_level or preferences.get("experienceLevel") or ""),
        "max_results": max_results,
    }
    jobs, warnings, source_counts = await get_provider_aggregator().fetch_all(
        query=search_query,
        location=search_location,
        filters=filters,
    )
    jobs = filter_jobs_for_search(jobs, search_query, search_location)
    jobs = [
        job
        for job in jobs
        if _matches_work_mode(job, work_mode or "")
        and (not company or company.casefold() in str(job.get("company", "")).casefold())
        and _posted_on_or_after(job, posted_after or "")
    ]
    return {
        "jobs": [_serialize_live_job(job) for job in jobs[:max_results]],
        "sourceCounts": source_counts,
        "warnings": warnings,
        "searchLinks": external_search_links(
            load_source_config(),
            search_query,
            search_location,
        ),
        "query": search_query,
        "location": search_location,
        "message": None
        if jobs
        else f"No listings matched {search_query or 'your role'} in {search_location or 'your location'} right now.",
    }


@router.get("/recommended")
async def recommended_jobs(
    min_score: int = Query(default=70, alias="minScore", ge=0, le=100),
    limit: int = Query(default=10, ge=1, le=50),
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)
    jobs = await _fetch_all_owner_jobs(db, str(current_user["_id"]))
    applications = await db.applications.find({"userId": str(current_user["_id"])}).to_list(length=200)
    preferences = current_user.get("preferences") or {}
    visible_jobs = filter_jobs_for_search(
        jobs,
        preferences.get("jobRole", ""),
        preferences.get("location", ""),
    )
    visible_jobs = [job for job in visible_jobs if int(job.get("matchScore", 0)) >= min_score]
    visible_jobs.sort(
        key=lambda job: (
            int(job.get("matchScore", 0)),
            _eligibility_rank(job),
            str(job.get("posted") or job.get("createdAt") or ""),
        ),
        reverse=True,
    )
    recommended = visible_jobs[:limit]
    source_counts: dict[str, int] = {}
    for job in recommended:
        source = str(job.get("source") or "Unknown")
        source_counts[source] = source_counts.get(source, 0) + 1
    return {
        "jobs": [_serialize_job(document) for document in recommended],
        "total": len(visible_jobs),
        "sourceCounts": source_counts,
        "stats": _dashboard_stats(visible_jobs, applications, current_user),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


@router.get("/providers/status")
async def providers_status(current_user: dict = Depends(get_current_user)) -> dict:
    await sync_usage_if_needed(current_user)
    return {"providers": get_provider_aggregator().status()}


@router.post("/ui-copy")
async def ui_copy(
    payload: UiCopyRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    await sync_usage_if_needed(current_user)
    copy = await generate_ui_copy(
        context=payload.context,
        user_name=current_user.get("name"),
        metrics=payload.metrics,
    )
    return {"copy": copy}


@router.get("/{job_id:path}")
async def get_job(job_id: str, current_user: dict = Depends(get_current_user)) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)
    document = await db.jobs.find_one({"_id": job_id, "userId": str(current_user["_id"])})
    if not document:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")
    return {
        "job": _serialize_job(document),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }
