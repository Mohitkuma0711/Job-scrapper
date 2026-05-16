from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from backend.database import get_database
from backend.models.user import JobPreferences
from backend.services.ai_tailor import generate_ui_copy, tailor_resume_for_job
from backend.services.scraper import (
    SourceUnavailableError,
    is_ziprecruiter_supported,
    scrape_careerflow_public,
    scrape_glassdoor_public,
    scrape_indeed_public,
    scrape_internshala,
    scrape_linkedin_public,
    scrape_ziprecruiter_public,
)
from backend.services.security import build_public_user, get_current_user, sync_usage_if_needed

router = APIRouter(prefix="/api/jobs", tags=["jobs"])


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


def _serialize_job(document: dict) -> dict:
    return {
        "id": str(document["_id"]),
        "source": document.get("source"),
        "title": document.get("title"),
        "company": document.get("company"),
        "location": document.get("location"),
        "link": document.get("link"),
        "description": document.get("description"),
        "matchScore": document.get("matchScore", 0),
        "tailoredBullets": document.get("tailoredBullets", []),
        "coverLetter": document.get("coverLetter", ""),
        "jobType": document.get("jobType"),
        "applicationStatus": document.get("applicationStatus"),
        "createdAt": _iso(document.get("createdAt")),
    }


def _dashboard_stats(jobs: list[dict], applications: list[dict], user_document: dict) -> dict:
    today = datetime.utcnow().date().isoformat()
    applied_count = len([application for application in applications if application.get("status") == "Applied"])
    total_applications = len(applications)
    success_rate = round((applied_count / total_applications) * 100) if total_applications else 0
    jobs_found_today = sum(
        1
        for job in jobs
        if str(job.get("createdAt", ""))[:10] == today
    )

    return {
        "totalApplied": total_applications,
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
        {"$set": {"preferences": serialized_preferences, "updatedAt": datetime.utcnow()}},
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
            {"$set": {"preferences": preferences, "updatedAt": datetime.utcnow()}},
        )
        current_user["preferences"] = preferences
    else:
        preferences = current_user.get("preferences")

    if not preferences:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Save job preferences before discovering jobs.")

    resume_text = (current_user.get("resume") or {}).get("text")
    if not resume_text:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a resume before generating match scores.")

    max_results = payload.max_results
    source_scrapers = [
        scrape_linkedin_public,
        scrape_indeed_public,
        scrape_glassdoor_public,
        scrape_careerflow_public,
    ]
    if is_ziprecruiter_supported(preferences):
        source_scrapers.append(scrape_ziprecruiter_public)
    if preferences.get("jobType") == "internship":
        source_scrapers.append(scrape_internshala)

    per_source_limit = max(2, max_results // max(len(source_scrapers), 1))
    scraping_tasks = [
        asyncio.to_thread(scraper, preferences, per_source_limit)
        for scraper in source_scrapers
    ]

    raw_results = await asyncio.gather(*scraping_tasks, return_exceptions=True)
    source_errors: list[str] = []
    scraped_jobs: list[dict] = []
    seen_links: set[str] = set()

    for result in raw_results:
        if isinstance(result, Exception):
            if not isinstance(result, SourceUnavailableError):
                source_errors.append(str(result))
            continue
        for job in result:
            if job["link"] not in seen_links:
                seen_links.add(job["link"])
                scraped_jobs.append(job)

    if not scraped_jobs:
        return {
            "jobs": [],
            "warnings": source_errors,
            "message": "No matching public listings were available right now.",
        }

    semaphore = asyncio.Semaphore(3)

    async def _enrich_job(job: dict) -> dict:
        async with semaphore:
            enrichment = await tailor_resume_for_job(resume_text, job)
            return {**job, **enrichment}

    enriched_jobs = await asyncio.gather(*[_enrich_job(job) for job in scraped_jobs[:max_results]])
    enriched_jobs.sort(key=lambda item: item.get("matchScore", 0), reverse=True)

    persisted_jobs: list[dict] = []
    for job in enriched_jobs:
        created_at = datetime.utcnow()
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
                    "matchScore": job["matchScore"],
                    "tailoredBullets": job["tailoredBullets"],
                    "coverLetter": job["coverLetter"],
                    "jobType": job.get("jobType", preferences.get("jobType")),
                    "updatedAt": datetime.utcnow(),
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
        "jobs": [_serialize_job(document) for document in persisted_jobs],
        "warnings": source_errors,
        "stats": _dashboard_stats(persisted_jobs, applications, current_user),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


@router.get("")
async def list_jobs(
    limit: int = Query(default=20, ge=1, le=100),
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)
    jobs = await db.jobs.find({"userId": str(current_user["_id"])}).sort("createdAt", -1).to_list(length=limit)
    applications = await db.applications.find({"userId": str(current_user["_id"])}).to_list(length=200)
    return {
        "jobs": [_serialize_job(document) for document in jobs],
        "stats": _dashboard_stats(jobs, applications, current_user),
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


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
