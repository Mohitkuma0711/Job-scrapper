from __future__ import annotations

import asyncio
import hashlib
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, ConfigDict, Field

from backend.database import DuplicateRecordError, get_database
from backend.models.application import ApplicationDraftUpdate
from backend.models.user import ApplicationStatus
from backend.services.application_preparation import (
    job_description_version,
    missing_information,
    prepare_application,
    profile_version,
    resume_version,
)
from backend.services.application_providers import get_application_provider
from backend.services.resume_parser import ResumeParserError, parse_resume_bytes
from backend.services.gemini_matcher import evaluate_or_reuse
from backend.services.resume_matching import parse_resume_profile
from backend.services.security import build_public_user, get_current_user, sync_usage_if_needed
from backend.storage import (
    ResumeStorageError,
    create_resume_signed_url,
    delete_resume_file,
    upload_resume_file,
)

router = APIRouter(prefix="/api", tags=["apply"])
logger = logging.getLogger(__name__)
_background_tasks: set[asyncio.Task] = set()


def _on_background_task_done(task: asyncio.Task) -> None:
    _background_tasks.discard(task)
    if task.cancelled():
        return
    exc = task.exception()
    if exc is not None:
        logger.error("Background task failed: %s", exc, exc_info=(type(exc), exc, exc.__traceback__))


def _track_background_task(coro) -> asyncio.Task:
    task = asyncio.create_task(coro)
    _background_tasks.add(task)
    task.add_done_callback(_on_background_task_done)
    return task


async def cancel_background_tasks() -> None:
    pending = [task for task in list(_background_tasks) if not task.done()]
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)
MAX_RESUME_SIZE = 10 * 1024 * 1024
MAX_RESUME_TEXT_SIZE = 750 * 1024


class AutoApplyRequest(BaseModel):
    job_id: str = Field(alias="jobId", min_length=1, max_length=128)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


async def _refresh_saved_job_evaluations(user_id: str, resume: dict) -> None:
    """Refresh in the background after a new resume version is stored."""
    try:
        db = get_database()
        jobs = await db.jobs.find({"userId": user_id}).to_list(length=200)
        semaphore = asyncio.Semaphore(3)

        async def refresh(job: dict) -> None:
            async with semaphore:
                evaluation = await evaluate_or_reuse(job, resume)
                await db.jobs.update_one(
                    {"_id": job["_id"], "userId": user_id},
                    {"$set": {
                        "matchScore": evaluation["match_score"],
                        "matchCategory": evaluation["match_category"],
                        "matchEvaluation": evaluation,
                        "updatedAt": datetime.now(timezone.utc),
                    }},
                )

        await asyncio.gather(*(refresh(job) for job in jobs))
    except Exception:
        logger.exception("Background job-match refresh failed.")


def _iso(value) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat()
    return str(value)


def _serialize_application(document: dict) -> dict:
    screenshot = document.get("submissionScreenshot") or {}
    stored_status = document.get("status")
    status_value = stored_status
    message = document.get("message")
    if stored_status == "Applied":
        status_value = ApplicationStatus.STATUS_UNKNOWN.value
        message = "A previous submission result could not be independently verified. Check the employer's application portal."
    elif stored_status == "Pending":
        status_value = ApplicationStatus.NEEDS_REVIEW.value
    elif stored_status == "Failed":
        status_value = ApplicationStatus.FAILED.value
    return {
        "id": str(document["_id"]),
        "jobId": document.get("jobId"),
        "jobTitle": document.get("jobTitle"),
        "company": document.get("company"),
        "jobLocation": document.get("jobLocation"),
        "source": document.get("source"),
        "jobLink": document.get("jobLink"),
        "matchScore": document.get("matchScore", 0),
        "status": status_value,
        "message": message,
        "coverLetter": document.get("coverLetter", ""),
        "experienceSummary": document.get("experienceSummary", ""),
        "atsProvider": document.get("atsProvider", "external"),
        "atsLabel": document.get("atsLabel", "Employer website"),
        "applicationUrl": document.get("applicationUrl") or document.get("jobLink"),
        "submissionMethod": document.get("submissionMethod", "manual"),
        "submissionSupported": bool(document.get("submissionSupported", False)),
        "submissionMessage": document.get("submissionMessage", ""),
        "questions": document.get("questions", []),
        "answers": document.get("answers", {}),
        "confirmedSensitiveFields": document.get("confirmedSensitiveFields", []),
        "missingInformation": document.get("missingInformation", []),
        "statusHistory": document.get("statusHistory", []),
        "notificationStatus": document.get("notificationStatus"),
        "notificationEmail": document.get("notificationEmail"),
        "notificationAttempts": document.get("notificationAttempts", 0),
        "notificationRetrySafe": bool(document.get("notificationRetrySafe", False)),
        "emailMessageId": document.get("emailMessageId"),
        "emailSentAt": _iso(document.get("emailSentAt")),
        "emailError": document.get("emailError"),
        "profile": document.get("profile", {}),
        "resume": document.get("resume"),
        "submissionScreenshot": {
            "contentType": screenshot.get("contentType"),
            "imageB64": screenshot.get("imageB64"),
            "capturedAt": _iso(screenshot.get("capturedAt")),
        }
        if screenshot.get("imageB64")
        else None,
        "appliedAt": _iso(document.get("appliedAt")) if status_value == "SUBMITTED" else None,
        "createdAt": _iso(document.get("createdAt")),
        "updatedAt": _iso(document.get("updatedAt")),
    }


def _status_history(document: Optional[dict], next_status: str, now: datetime, event: str) -> list[dict]:
    existing_history = (document or {}).get("statusHistory", [])
    history = (
        list(existing_history)
        if isinstance(existing_history, list) and all(isinstance(item, dict) for item in existing_history)
        else []
    )
    if not history or history[-1].get("status") != next_status or event == "prepared":
        history.append({"status": next_status, "at": _iso(now), "event": event})
    return history[-50:]


@router.post("/resume/upload")
async def upload_resume(
    file: UploadFile = File(...),
    current_user: dict = Depends(get_current_user),
) -> dict:
    filename = Path(file.filename or "").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".pdf", ".docx"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a PDF or DOCX resume.")

    file_bytes = await file.read(MAX_RESUME_SIZE + 1)
    if len(file_bytes) > MAX_RESUME_SIZE:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="Resume files must be 10 MB or smaller.")
    if not file_bytes:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")
    if suffix == ".pdf" and not file_bytes.startswith(b"%PDF-"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is not a valid PDF.")
    if suffix == ".docx" and not file_bytes.startswith(b"PK"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The uploaded file is not a valid DOCX document.")

    try:
        parsed = await asyncio.to_thread(parse_resume_bytes, file_bytes, suffix.removeprefix("."))
    except ResumeParserError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if len(parsed["text"].encode("utf-8")) > MAX_RESUME_TEXT_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The extracted resume text is too large to store safely. Upload a shorter resume.",
        )

    try:
        storage_path = await asyncio.to_thread(
            upload_resume_file,
            str(current_user["_id"]),
            filename,
            file.content_type or "application/pdf",
            file_bytes,
        )
    except ResumeStorageError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    previous_resume = current_user.get("resume") or {}
    resume_document = {
        "filename": filename,
        "contentType": file.content_type or "application/pdf",
        "fileSize": len(file_bytes),
        "text": parsed["text"],
        "pageCount": parsed["pageCount"],
        "uploadedAt": datetime.now(timezone.utc),
        "storagePath": storage_path,
        "originalFileSha256": hashlib.sha256(file_bytes).hexdigest(),
        "version": int(previous_resume.get("version") or 0) + 1,
        "profile": await parse_resume_profile(parsed["text"]),
    }

    db = get_database()
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"resume": resume_document, "updatedAt": datetime.now(timezone.utc)}},
    )
    current_user["resume"] = resume_document
    _track_background_task(_refresh_saved_job_evaluations(str(current_user["_id"]), resume_document))

    return {
        "message": "Resume uploaded and parsed successfully.",
        "resume": {
            "filename": resume_document["filename"],
            "pageCount": resume_document["pageCount"],
            "uploadedAt": _iso(resume_document["uploadedAt"]),
            "version": resume_document["version"],
            "preview": parsed["preview"],
            "sections": parsed["sections"],
            "profile": resume_document["profile"],
        },
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


def _stored_resume(current_user: dict) -> Optional[dict]:
    resume = current_user.get("resume")
    return resume if isinstance(resume, dict) and (resume.get("filename") or resume.get("storagePath")) else None


def _resume_profile_summary(profile, fallback_name: Optional[str] = None) -> dict:
    if not isinstance(profile, dict):
        return {"name": fallback_name, "topSkills": []}
    skills: list[str] = []
    for key in ("technical_skills", "technicalSkills", "skills"):
        value = profile.get(key)
        if isinstance(value, list):
            skills.extend(str(item) for item in value if str(item).strip())
    seen: list[str] = []
    for skill in skills:
        if skill not in seen:
            seen.append(skill)
    name = profile.get("full_name") or profile.get("fullName") or profile.get("name") or fallback_name
    return {"name": name, "topSkills": seen[:8]}


@router.get("/resume")
async def get_resume(current_user: dict = Depends(get_current_user)) -> dict:
    resume = _stored_resume(current_user)
    if resume is None:
        return {"resume": None}
    return {
        "resume": {
            "filename": resume.get("filename"),
            "uploadedAt": _iso(resume.get("uploadedAt")),
            "pageCount": resume.get("pageCount"),
            "fileSize": resume.get("fileSize"),
            "version": resume.get("version"),
            "profileSummary": _resume_profile_summary(resume.get("profile"), current_user.get("name")),
        }
    }


@router.get("/resume/download")
async def download_resume(current_user: dict = Depends(get_current_user)) -> dict:
    resume = _stored_resume(current_user)
    if resume is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Upload a resume first.")
    storage_path = resume.get("storagePath")
    if not storage_path:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="The stored resume file is no longer available. Upload it again.",
        )
    try:
        url = await asyncio.to_thread(create_resume_signed_url, str(storage_path), 300)
    except ResumeStorageError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return {"url": url, "filename": resume.get("filename"), "expiresIn": 300}


@router.delete("/resume")
async def delete_resume(current_user: dict = Depends(get_current_user)) -> dict:
    db = get_database()
    stored = await db.users.find_one({"_id": current_user["_id"]})
    resume = _stored_resume(stored or current_user)
    if resume is None:
        return {"message": "No resume to delete.", "resume": None}

    storage_path = resume.get("storagePath")
    if storage_path:
        try:
            await asyncio.to_thread(delete_resume_file, str(storage_path))
        except ResumeStorageError as exc:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    user_id = str(current_user["_id"])
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$unset": ["resume"], "$set": {"updatedAt": datetime.now(timezone.utc)}},
    )
    current_user.pop("resume", None)
    await _mark_saved_job_evaluations_stale(user_id)
    return {"message": "Resume deleted.", "resume": None}


async def _mark_saved_job_evaluations_stale(user_id: str) -> None:
    """Match scores were computed against the deleted resume, so drop them until a new upload."""
    db = get_database()
    jobs = await db.jobs.find({"userId": user_id}).to_list(length=1000)
    now = datetime.now(timezone.utc)
    for job in jobs:
        if "matchEvaluation" not in job and "matchScore" not in job:
            continue
        await db.jobs.update_one(
            {"_id": job["_id"], "userId": user_id},
            {"$unset": ["matchEvaluation", "matchScore", "matchCategory"], "$set": {"updatedAt": now}},
        )


@router.get("/applications")
async def list_applications(current_user: dict = Depends(get_current_user)) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)
    applications = await db.applications.find({"userId": str(current_user["_id"])}).sort("appliedAt", -1).to_list(length=200)
    return {
        "applications": [_serialize_application(document) for document in applications],
        "user": build_public_user(current_user).model_dump(by_alias=True),
    }


@router.post("/applications/prepare")
@router.post("/applications/auto-apply", deprecated=True)
async def auto_apply_to_job(
    payload: AutoApplyRequest,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    await sync_usage_if_needed(current_user)

    job = await db.jobs.find_one({"_id": payload.job_id, "userId": str(current_user["_id"])})
    if not job:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Job not found.")

    resume = current_user.get("resume") or {}
    if not resume.get("text"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "RESUME_REQUIRED", "message": "Upload a resume to continue"},
        )

    job_url = str(job.get("link") or "")
    provider = get_application_provider(job_url)
    if not provider.application_url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This job does not have a safe HTTPS application link.",
        )

    existing = await db.applications.find_one(
        {"userId": str(current_user["_id"]), "jobLink": job_url}
    )
    if existing:
        if existing.get("status") in {"SUBMITTED", "SUBMITTING", "STATUS_UNKNOWN", "Applied"}:
            return {"application": _serialize_application(existing), "usage": current_user["usage"]}
        if existing.get("status") == "MANUAL_REQUIRED":
            return {"application": _serialize_application(existing), "usage": current_user["usage"]}
        if existing.get("status") in {"DRAFT", "NEEDS_REVIEW", "READY"}:
            current_resume_version = resume_version(
                str(resume.get("text") or ""),
                str(resume.get("originalFileSha256") or resume.get("originalFileB64") or ""),
            )
            current_job_version = job_description_version(job)
            if (
                (existing.get("resume") or {}).get("version") == current_resume_version
                and existing.get("jobDescriptionVersion") == current_job_version
                and existing.get("profileVersion") == profile_version(current_user)
            ):
                return {"application": _serialize_application(existing), "usage": current_user["usage"]}

    draft = await asyncio.to_thread(prepare_application, job, current_user)
    now = datetime.now(timezone.utc)
    draft.update(
        {
            "userId": str(current_user["_id"]),
            "jobLink": job_url,
            "message": "Review this application before continuing. Nothing has been submitted.",
            "createdAt": existing.get("createdAt") if existing else now,
            "updatedAt": now,
            "statusHistory": _status_history(existing, draft["status"], now, "prepared"),
        }
    )
    if existing:
        await db.applications.update_one(
            {"_id": existing["_id"], "userId": str(current_user["_id"])},
            {"$set": draft},
        )
        application_document = await db.applications.find_one({"_id": existing["_id"]})
    else:
        try:
            insert_result = await db.applications.insert_one(draft)
            application_document = await db.applications.find_one({"_id": insert_result.inserted_id})
        except DuplicateRecordError:
            # The unique (userId, jobLink) constraint makes concurrent preparation idempotent.
            raced_application = await db.applications.find_one(
                {"userId": str(current_user["_id"]), "jobLink": job_url}
            )
            if raced_application is None:
                raise
            application_document = raced_application

    await db.jobs.update_one(
        {"_id": job["_id"], "userId": str(current_user["_id"])},
        {"$set": {"applicationStatus": draft["status"], "updatedAt": now}},
    )

    return {
        "application": _serialize_application(application_document),
        "usage": current_user["usage"],
    }


@router.patch("/applications/{application_id}")
async def update_application_draft(
    application_id: str,
    payload: ApplicationDraftUpdate,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    user_id = str(current_user["_id"])
    application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application draft not found.")
    if application.get("status") in {"SUBMITTED", "SUBMITTING", "Applied"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A submitted application cannot be edited.")

    questions = application.get("questions", [])
    known_keys = {question["key"] for question in questions}
    if not set(payload.answers).issubset(known_keys):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Answers contain an unknown application field.")
    sensitive_keys = {question["key"] for question in questions if question.get("sensitive")}
    if not set(payload.confirmed_sensitive_fields).issubset(sensitive_keys):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Sensitive confirmations contain an unknown field.")

    profile = payload.profile.model_dump(by_alias=True, mode="json")
    current_resume = current_user.get("resume") or {}
    missing = missing_information(
        payload.profile,
        questions,
        payload.answers,
        set(payload.confirmed_sensitive_fields),
        bool(current_resume.get("text")),
        get_application_provider(str(application.get("jobLink") or "")),
    )
    next_status = "DRAFT" if payload.save_as_draft else ("NEEDS_REVIEW" if missing else "READY")
    now = datetime.now(timezone.utc)
    await db.users.update_one(
        {"_id": current_user["_id"]},
        {"$set": {"candidateProfile": profile, "updatedAt": now}},
    )
    current_user["candidateProfile"] = profile

    updates = {
        "profile": profile,
        "coverLetter": payload.cover_letter,
        "answers": payload.answers,
        "confirmedSensitiveFields": payload.confirmed_sensitive_fields,
        "missingInformation": missing,
        "status": next_status,
        "profileVersion": profile_version(current_user),
        "statusHistory": _status_history(application, next_status, now, "saved"),
        "message": "Application information saved. Nothing has been submitted.",
        "updatedAt": now,
    }
    await db.applications.update_one({"_id": application_id, "userId": user_id}, {"$set": updates})
    await db.jobs.update_one(
        {"_id": application.get("jobId"), "userId": user_id},
        {"$set": {"applicationStatus": next_status, "updatedAt": now}},
    )
    updated_application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    return {"application": _serialize_application(updated_application)}


@router.post("/applications/{application_id}/continue")
async def continue_on_employer_website(
    application_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    user_id = str(current_user["_id"])
    application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application draft not found.")
    if application.get("status") in {"SUBMITTED", "SUBMITTING", "Applied"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This application is already recorded as submitted.")

    provider = get_application_provider(str(application.get("jobLink") or ""))
    application_url = provider.application_url
    if not application_url:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="The employer application link is unavailable.")

    now = datetime.now(timezone.utc)
    await db.applications.update_one(
        {"_id": application_id, "userId": user_id},
        {
            "$set": {
                "status": "MANUAL_REQUIRED",
                "applicationUrl": application_url,
                "message": "Continue and submit on the employer website. JobsDeck has not submitted this application.",
                "manualContinuedAt": now,
                "updatedAt": now,
                "statusHistory": _status_history(application, "MANUAL_REQUIRED", now, "manual_handoff"),
            }
        },
    )
    await db.jobs.update_one(
        {"_id": application.get("jobId"), "userId": user_id},
        {"$set": {"applicationStatus": "MANUAL_REQUIRED", "updatedAt": now}},
    )
    updated_application = await db.applications.find_one({"_id": application_id, "userId": user_id})
    return {"application": _serialize_application(updated_application)}


@router.post("/applications/{application_id}/submit")
async def submit_application(
    application_id: str,
    current_user: dict = Depends(get_current_user),
) -> dict:
    db = get_database()
    application = await db.applications.find_one(
        {"_id": application_id, "userId": str(current_user["_id"])}
    )
    if not application:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Application draft not found.")
    if application.get("status") == "SUBMITTED":
        return {"application": _serialize_application(application)}
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail="No authorized direct-submission integration is configured. Continue on the employer website instead.",
    )
