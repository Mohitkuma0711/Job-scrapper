from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NormalizedJob(BaseModel):
    """Provider-independent job shape returned by every job provider."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    job_id: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=500)
    company: str = Field(min_length=1, max_length=300)
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=20000)
    experience: str = Field(default="", max_length=300)
    employment_type: str = Field(default="", max_length=80)
    salary: Optional[str] = Field(default=None, max_length=200)
    posted_date: Optional[str] = Field(default=None, max_length=60)
    application_url: str = Field(default="", max_length=1000)
    source: str = Field(min_length=1, max_length=80)

    job_url: Optional[str] = Field(default=None, max_length=1000)
    remote_mode: Optional[str] = Field(default=None, max_length=40)
    skills: list[str] = Field(default_factory=list, max_length=60)

    @field_validator("title", "company", "job_id", "source", mode="before")
    @classmethod
    def _require_text(cls, value: Any) -> Any:
        if value is None:
            raise ValueError("must not be empty")
        text = str(value).strip()
        if not text:
            raise ValueError("must not be empty")
        return text

    @field_validator("skills", mode="before")
    @classmethod
    def _clean_skills(cls, value: Any) -> list[str]:
        if not isinstance(value, (list, tuple)):
            return []
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()
            if text and text.lower() not in {skill.lower() for skill in cleaned}:
                cleaned.append(text[:80])
        return cleaned[:60]

    @field_validator("posted_date", mode="before")
    @classmethod
    def _empty_to_none(cls, value: Any) -> Any:
        if value is None:
            return None
        text = str(value).strip()
        return text or None

    @field_validator("application_url", mode="before")
    @classmethod
    def _clean_url(cls, value: Any) -> Any:
        if value is None:
            return ""
        return str(value).strip()

    @property
    def apply_link(self) -> str:
        """Best destination for a user-facing apply action."""
        return self.application_url or self.job_url or ""

    @property
    def listing_link(self) -> str:
        """Best destination for opening the original listing."""
        return self.job_url or self.application_url or ""

    def to_pipeline_record(self) -> dict[str, Any]:
        """Shape consumed by the existing discovery/persistence pipeline."""
        return {
            "jobId": self.job_id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "link": self.listing_link,
            "applicationUrl": self.apply_link,
            "description": self.description,
            "posted": self.posted_date or "",
            "salary": self.salary or "",
            "jobType": self.employment_type,
            "remoteMode": self.remote_mode or "",
            "experience": self.experience,
            "skills": list(self.skills),
            "source": self.source,
        }


class JobMatchResult(BaseModel):
    """Structured Gemini resume/job match response (validated before storage)."""

    model_config = ConfigDict(extra="ignore", str_strip_whitespace=True)

    match_score: int = Field(ge=0, le=100)
    eligibility: str = Field(default="Needs review", max_length=80)
    matching_skills: list[str] = Field(default_factory=list, max_length=40)
    missing_skills: list[str] = Field(default_factory=list, max_length=40)
    experience_match: str = Field(default="", max_length=400)
    education_match: str = Field(default="", max_length=400)
    reasoning: str = Field(default="", max_length=1200)
    recommendation: str = Field(default="", max_length=600)

    @field_validator("matching_skills", "missing_skills", mode="before")
    @classmethod
    def _clean_list(cls, value: Any) -> list[str]:
        if not isinstance(value, (list, tuple)):
            return []
        cleaned: list[str] = []
        for item in value:
            text = str(item).strip()
            if text and text.lower() not in {skill.lower() for skill in cleaned}:
                cleaned.append(text[:80])
        return cleaned[:40]

    @field_validator("match_score", mode="before")
    @classmethod
    def _clamp_score(cls, value: Any) -> int:
        try:
            score = int(round(float(value)))
        except (TypeError, ValueError):
            raise ValueError("match_score must be a number between 0 and 100")
        return max(0, min(score, 100))


class ProviderHealth(BaseModel):
    """Runtime health of a single job data provider."""

    model_config = ConfigDict(extra="ignore")

    name: str
    label: str
    enabled: bool = True
    available: bool = False
    last_success_at: Optional[str] = None
    last_error_at: Optional[str] = None
    last_error: Optional[str] = None
    consecutive_failures: int = 0
    success_count: int = 0
    failure_count: int = 0
    average_latency_ms: Optional[int] = None
    jobs_last_run: int = 0


class ResumeAnalysis(BaseModel):
    """Extracted resume facts returned by POST /api/resume/analyze."""

    model_config = ConfigDict(extra="ignore")

    profile: dict[str, Any] = Field(default_factory=dict)
    skills: list[str] = Field(default_factory=list)
    programming_languages: list[str] = Field(default_factory=list)
    frameworks: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    degree: Optional[str] = None
    experience: list[dict[str, str]] = Field(default_factory=list)
    projects: list[dict[str, str]] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)
    preferred_job_roles: list[str] = Field(default_factory=list)
    preferred_locations: list[str] = Field(default_factory=list)
    source: str = "stored"
