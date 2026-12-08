from __future__ import annotations

import hashlib
import json
import re
from typing import Optional

from backend.models.application import CandidateProfile
from backend.services.application_providers import get_application_provider
from backend.services.application_providers.base import ApplicationProvider
from backend.services.gemini_service import select_resume_evidence


_SECTION_HEADINGS = {
    "education": {"education", "educational background", "academic background", "academic qualifications"},
    "experience": {
        "experience",
        "work experience",
        "professional experience",
        "employment history",
        "work history",
        "internship",
        "internships",
        "internship experience",
        "internship experiences",
    },
    "skills": {"skills", "technical skills", "core skills", "key skills", "technical competencies"},
}
_OTHER_SECTION_HEADINGS = {
    "summary", "profile", "objective", "projects", "certifications", "certificates", "achievements",
    "awards", "publications", "languages", "interests", "volunteering", "activities", "references",
}


def _heading(line: str) -> str:
    return re.sub(r"[^a-z ]", "", line.casefold()).strip()


def _resume_sections(lines: list[str]) -> dict[str, str]:
    sections: dict[str, list[str]] = {}
    active_section: Optional[str] = None
    all_headings = _OTHER_SECTION_HEADINGS | set().union(*_SECTION_HEADINGS.values())

    for line in lines:
        normalized = _heading(line)
        inline = re.match(r"^\s*([^:]{2,50})\s*:\s*(.+)$", line)
        section_name = next(
            (name for name, headings in _SECTION_HEADINGS.items() if normalized in headings),
            None,
        )
        inline_content = ""
        if not section_name and inline:
            inline_heading = _heading(inline.group(1))
            section_name = next(
                (name for name, headings in _SECTION_HEADINGS.items() if inline_heading in headings),
                None,
            )
            inline_content = inline.group(2).strip()
        if section_name:
            active_section = section_name
            sections.setdefault(section_name, [])
            if inline_content:
                sections[section_name].append(inline_content)
        elif normalized in all_headings:
            active_section = None
        elif active_section and line.strip():
            sections[active_section].append(line.strip())

    return {name: "\n".join(contents).strip() for name, contents in sections.items()}


def _extract_resume_profile(text: str) -> dict:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    sections = _resume_sections(lines)
    extracted: dict = {}

    for line in lines[:12]:
        email = re.search(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", line, re.IGNORECASE)
        if email and "email" not in extracted:
            extracted["email"] = email.group(0)
        phone = re.search(r"(?<!\w)\+?[\d][\d\s().-]{8,}\d(?!\w)", line)
        if phone and "phone" not in extracted:
            digits = re.sub(r"\D", "", phone.group(0))
            if 10 <= len(digits) <= 15:
                extracted["phone"] = " ".join(phone.group(0).split())[:40]
        location = re.search(
            r"(?:^|[|•;]\s*)(?:current location|current city|location|address|city|based in)"
            r"\s*[:\-]\s*([^|•;]{2,160})",
            line,
            re.IGNORECASE,
        )
        if location and "location" not in extracted:
            extracted["location"] = location.group(1).strip()

    for line in lines[:3]:
        candidate = line.split("|", 1)[0].strip()
        if (
            2 <= len(candidate) <= 100
            and len(candidate.split()) <= 5
            and re.fullmatch(r"[A-Za-z][A-Za-z .'-]+", candidate)
            and _heading(candidate) not in {"resume", "curriculum vitae", "cv"}
        ):
            extracted["fullName"] = candidate
            break

    skills_section = sections.get("skills", "")
    if skills_section:
        skills: list[str] = []
        for item in re.split(r"[,;|•\n]+", skills_section):
            skill = re.sub(r"^[\s\-*]+", "", item).strip()
            if ":" in skill and skill.split(":", 1)[0].casefold() in {
                "languages", "programming languages", "frameworks", "libraries", "tools",
                "databases", "cloud", "platforms", "technologies",
            }:
                skill = skill.split(":", 1)[1].strip()
            if skill and len(skill) <= 100 and skill.casefold() not in {value.casefold() for value in skills}:
                skills.append(skill)
            if len(skills) == 50:
                break
        if skills:
            extracted["skills"] = skills

    education = sections.get("education", "")[:4000].strip()
    experience = sections.get("experience", "")[:8000].strip()
    if education:
        extracted["education"] = education
    if experience:
        extracted["experience"] = experience

    urls = re.findall(
        r"(?:(?:https?://)?(?:www\.)?)(?:github\.com|linkedin\.com)/[^\s<>()|•,;]+",
        text,
        re.IGNORECASE,
    )
    for url in urls:
        clean_url = url.rstrip(".,;:)")
        if not clean_url.casefold().startswith(("http://", "https://")):
            clean_url = f"https://{clean_url}"
        lowered = clean_url.casefold()
        if "github.com/" in lowered and "github" not in extracted:
            extracted["github"] = clean_url
        elif "linkedin.com/" in lowered and "linkedin" not in extracted:
            extracted["linkedin"] = clean_url

    portfolio_label = re.search(
        r"(?:portfolio|personal website|website)\s*[:\-]\s*"
        r"((?:(?:https?://)?(?:www\.)?)[^\s<>()|•,;]+)",
        text,
        re.IGNORECASE,
    )
    if portfolio_label:
        portfolio_url = portfolio_label.group(1).rstrip(".,;:)")
        if not portfolio_url.casefold().startswith(("http://", "https://")):
            portfolio_url = f"https://{portfolio_url}"
        extracted["portfolio"] = portfolio_url

    return extracted


def profile_for_user(user: dict) -> CandidateProfile:
    account_profile = user.get("candidateProfile") or {}
    resume = user.get("resume") or {}
    profile = _extract_resume_profile(str(resume.get("text") or ""))
    profile.update(
        {
            key: value
            for key, value in account_profile.items()
            if value not in (None, "", [])
        }
    )
    profile["fullName"] = account_profile.get("fullName") or user.get("name") or profile.get("fullName", "")
    profile["email"] = account_profile.get("email") or user.get("email") or profile.get("email")
    return CandidateProfile.model_validate(profile)


def _answer_for_question(question: dict, profile: CandidateProfile, resume_name: str) -> str:
    if question.get("sensitive"):
        return ""

    key = re.sub(r"[^a-z0-9]+", "_", f"{question.get('key', '')} {question.get('label', '')}".lower()).strip("_")
    value: Optional[str] = None
    if any(term in key for term in ("first_name", "given_name")):
        value = profile.full_name.split(" ", 1)[0]
    elif any(term in key for term in ("last_name", "family_name")):
        value = profile.full_name.split(" ", 1)[1] if " " in profile.full_name else ""
    elif any(term in key for term in ("full_name", "candidate_name", "applicant_name")) or key == "name":
        value = profile.full_name
    elif "email" in key:
        value = str(profile.email or "")
    elif any(term in key for term in ("phone", "mobile")):
        value = profile.phone or ""
    elif any(term in key for term in ("location", "city", "address")):
        value = profile.location or ""
    elif "github" in key:
        value = str(profile.github or "")
    elif "linkedin" in key:
        value = str(profile.linkedin or "")
    elif any(term in key for term in ("portfolio", "website", "personal_site")):
        value = str(profile.portfolio or "")
    elif "education" in key:
        value = profile.education or ""
    elif "experience" in key:
        value = profile.experience or ""
    elif "skill" in key:
        value = ", ".join(profile.skills)
    elif "resume" in key and question.get("type") == "input_file":
        value = resume_name
    if value and question.get("options"):
        normalized_value = value.casefold()
        option = next(
            (item for item in question["options"] if item.get("label", "").casefold() == normalized_value),
            None,
        )
        return str(option["value"]) if option else ""
    return value or ""


def missing_information(
    profile: CandidateProfile,
    questions: list[dict],
    answers: dict[str, str],
    confirmed_sensitive_fields: set[str],
    has_resume: bool,
    provider: Optional[ApplicationProvider] = None,
) -> list[str]:
    missing: list[str] = []
    if not profile.full_name.strip():
        missing.append("Full name")
    if not profile.email:
        missing.append("Email")
    if not has_resume:
        missing.append("Selected resume")

    form_provider = provider or ApplicationProvider("")
    missing.extend(form_provider.validate(questions, answers, confirmed_sensitive_fields))
    return list(dict.fromkeys(missing))


def resume_version(text: str, original_file_sha256: str = "") -> str:
    source = original_file_sha256 or text
    return hashlib.sha256(source.encode("utf-8")).hexdigest() if source else ""


def job_description_version(job: dict) -> str:
    source = "\0".join(
        str(job.get(key) or "")
        for key in ("title", "company", "location", "description")
    )
    return hashlib.sha256(source.encode("utf-8")).hexdigest() if source.strip("\0") else ""


def profile_version(user: dict) -> str:
    serialized = profile_for_user(user).model_dump(by_alias=True, mode="json")
    source = json.dumps(serialized, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


def _cover_letter(job: dict, profile: CandidateProfile, excerpts: list[str]) -> str:
    title = " ".join(str(job.get("title") or "the role").split())[:200]
    company = " ".join(str(job.get("company") or "the company").split())[:200]
    name = " ".join(profile.full_name.split())[:100]
    lines = [
        "Dear Hiring Team,",
        "",
        f"I am applying for {title} at {company}.",
    ]
    if excerpts:
        lines.extend(["", "My resume includes these relevant details:", *[f"- {item}" for item in excerpts]])
    else:
        lines.extend(["", "Please review my attached resume for my background."])
    lines.extend(["", "Thank you for considering my application.", ""])
    if name:
        lines.extend(["Sincerely,", name])
    return "\n".join(lines)


def prepare_application(job: dict, user: dict) -> dict:
    resume = user.get("resume") or {}
    resume_text = str(resume.get("text") or "")
    profile = profile_for_user(user)
    provider = get_application_provider(str(job.get("link") or ""))
    questions = provider.fetch_questions()
    resume_name = str(resume.get("filename") or "Resume.pdf")
    answers = {
        question["key"]: _answer_for_question(question, profile, resume_name)
        for question in questions
    }
    excerpts = select_resume_evidence(resume_text, job)
    profile_payload = profile.model_dump(by_alias=True, mode="json")
    missing = missing_information(profile, questions, answers, set(), bool(resume_text), provider)
    return {
        "jobId": str(job["_id"]),
        "jobTitle": job.get("title"),
        "company": job.get("company"),
        "jobLocation": job.get("location"),
        "source": job.get("source"),
        "jobLink": job.get("link"),
        "matchScore": job.get("matchScore", 0),
        "atsProvider": provider.key,
        "atsLabel": provider.label,
        "applicationUrl": provider.application_url,
        "submissionMethod": "manual",
        "submissionSupported": provider.submission_supported,
        "submissionMessage": provider.submission_message,
        "questions": questions,
        "answers": answers,
        "confirmedSensitiveFields": [],
        "missingInformation": missing,
        "profile": profile_payload,
        "resume": {
            "filename": resume_name,
            "version": resume_version(
                resume_text,
                str(resume.get("originalFileSha256") or resume.get("originalFileB64") or ""),
            ),
            "uploadedAt": resume.get("uploadedAt"),
        },
        "jobDescriptionVersion": job_description_version(job),
        "profileVersion": profile_version(user),
        "experienceSummary": "\n".join(excerpts),
        "coverLetter": _cover_letter(job, profile, excerpts),
        "status": "NEEDS_REVIEW",
    }
