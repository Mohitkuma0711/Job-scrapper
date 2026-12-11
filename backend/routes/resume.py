from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.models.job import ResumeAnalysis
from backend.services.resume_matching import parse_resume_profile
from backend.services.security import get_current_user, sync_usage_if_needed

router = APIRouter(prefix="/api/resume", tags=["resume"])

MAX_ANALYZE_TEXT_SIZE = 750 * 1024
_SKILL_KEYS = (
    "technical_skills",
    "programming_languages",
    "frameworks_and_libraries",
    "databases",
    "tools_and_technologies",
)


class ResumeAnalyzeRequest(BaseModel):
    text: Optional[str] = Field(default=None, max_length=MAX_ANALYZE_TEXT_SIZE)

    model_config = ConfigDict(extra="ignore")


def _as_list(value) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _as_records(value) -> list[dict[str, str]]:
    if not isinstance(value, (list, tuple)):
        return []
    records = []
    for item in value:
        if isinstance(item, dict):
            records.append({str(key): str(val) for key, val in item.items()})
    return records


def build_resume_analysis(profile: dict, source: str) -> ResumeAnalysis:
    skills: list[str] = []
    for key in _SKILL_KEYS:
        for value in _as_list(profile.get(key)):
            if value.casefold() not in {skill.casefold() for skill in skills}:
                skills.append(value)
    degree = str(profile.get("degree") or "").strip() or None
    return ResumeAnalysis(
        profile=profile,
        skills=skills,
        programming_languages=_as_list(profile.get("programming_languages")),
        frameworks=_as_list(profile.get("frameworks_and_libraries")),
        education=_as_list(profile.get("education")),
        degree=degree,
        experience=[*_as_records(profile.get("work_experience")), *_as_records(profile.get("internships"))],
        projects=_as_records(profile.get("projects")),
        certifications=_as_list(profile.get("certifications")),
        preferred_job_roles=_as_list(profile.get("preferred_job_roles")),
        preferred_locations=_as_list(profile.get("preferred_locations")),
        source=source,
    )


@router.post("/analyze")
async def analyze_resume(
    payload: Optional[ResumeAnalyzeRequest] = None,
    current_user: dict = Depends(get_current_user),
) -> ResumeAnalysis:
    await sync_usage_if_needed(current_user)
    resume = current_user.get("resume") or {}
    stored_text = str(resume.get("text") or "")
    provided_text = (payload.text if payload else None) or ""
    text = provided_text or stored_text
    if not text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload a resume before analyzing it.",
        )

    if provided_text.strip():
        profile = await parse_resume_profile(provided_text)
        return build_resume_analysis(profile, "parsed")
    if isinstance(resume.get("profile"), dict) and resume["profile"]:
        return build_resume_analysis(resume["profile"], "stored")
    profile = await parse_resume_profile(stored_text)
    return build_resume_analysis(profile, "parsed")
