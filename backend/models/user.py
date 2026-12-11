from __future__ import annotations

from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ApplicationStatus(str, Enum):
    DRAFT = "DRAFT"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    READY = "READY"
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    MANUAL_REQUIRED = "MANUAL_REQUIRED"
    STATUS_UNKNOWN = "STATUS_UNKNOWN"
    PENDING = "Pending"
    APPLIED = "Applied"
    FAILED = "Failed"


class JobPreferences(BaseModel):
    job_role: str = Field(alias="jobRole", min_length=2)
    location: str = Field(min_length=2)
    experience_level: str = Field(alias="experienceLevel", min_length=2)
    job_type: str = Field(alias="jobType", pattern=r"^(internship|full-time)$")

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class ResumeDocument(BaseModel):
    filename: str
    content_type: str = Field(alias="contentType")
    text: str
    page_count: int = Field(alias="pageCount", default=1)
    uploaded_at: datetime = Field(alias="uploadedAt", default_factory=lambda: datetime.now(timezone.utc))
    storage_path: str = Field(alias="storagePath")
    original_file_sha256: str = Field(alias="originalFileSha256")

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class UsageSnapshot(BaseModel):
    daily_count: int = Field(alias="dailyCount", default=0, ge=0)
    last_reset: str = Field(alias="lastReset", default_factory=lambda: date.today().isoformat())

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


class UserPublic(BaseModel):
    id: str
    name: str
    email: EmailStr
    is_paid: bool = Field(alias="isPaid", default=True)
    plan_name: str = Field(alias="planName", default="All Access")
    preferences: Optional[JobPreferences] = None
    has_resume: bool = Field(alias="hasResume", default=False)
    usage: UsageSnapshot = Field(default_factory=UsageSnapshot)
    created_at: Optional[str] = Field(alias="createdAt", default=None)

    model_config = ConfigDict(populate_by_name=True, extra="ignore")


