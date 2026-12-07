from __future__ import annotations

from typing import Annotated, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field, HttpUrl


class CandidateProfile(BaseModel):
    full_name: str = Field(default="", alias="fullName", max_length=100)
    email: Optional[EmailStr] = None
    phone: Optional[str] = Field(default=None, max_length=40)
    location: Optional[str] = Field(default=None, max_length=160)
    education: Optional[str] = Field(default=None, max_length=4000)
    skills: list[Annotated[str, Field(max_length=100)]] = Field(default_factory=list, max_length=50)
    experience: Optional[str] = Field(default=None, max_length=8000)
    portfolio: Optional[HttpUrl] = None
    github: Optional[HttpUrl] = None
    linkedin: Optional[HttpUrl] = None
    application_preferences: Optional[str] = Field(default=None, alias="applicationPreferences", max_length=4000)

    model_config = ConfigDict(populate_by_name=True, extra="forbid")


class ApplicationDraftUpdate(BaseModel):
    profile: CandidateProfile
    cover_letter: str = Field(alias="coverLetter", max_length=8000)
    answers: dict[str, Annotated[str, Field(max_length=5000)]] = Field(default_factory=dict, max_length=80)
    confirmed_sensitive_fields: list[str] = Field(default_factory=list, alias="confirmedSensitiveFields", max_length=80)
    save_as_draft: bool = Field(default=False, alias="saveAsDraft")

    model_config = ConfigDict(populate_by_name=True, extra="forbid")
