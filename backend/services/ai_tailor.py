from __future__ import annotations

import asyncio
import json
import math
import re
from collections import Counter
from typing import Optional

from openai import OpenAI

from backend.config import get_settings

MODEL_NAME = "gpt-4o-mini"


def _extract_json_block(raw_text: str) -> dict:
    cleaned = raw_text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    if cleaned.startswith("{") and cleaned.endswith("}"):
        return json.loads(cleaned)

    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not match:
        raise ValueError("OpenAI response did not include valid JSON.")
    return json.loads(match.group(0))


def _tokenize(text: str) -> list[str]:
    return re.findall(r"[a-zA-Z][a-zA-Z0-9\+\#\.]{2,}", text.lower())


def _heuristic_keywords(text: str, limit: int = 8) -> list[str]:
    blacklist = {"with", "your", "have", "that", "this", "from", "about", "role", "team", "work"}
    counts = Counter(token for token in _tokenize(text) if token not in blacklist)
    return [word for word, _ in counts.most_common(limit)]


def _fallback_cover_letter(job: dict, shared_keywords: list[str]) -> str:
    job_title = job.get("title", "the role")
    company = job.get("company", "your team")
    keyword_text = ", ".join(shared_keywords[:4]) if shared_keywords else "problem solving and execution"
    return (
        f"Dear Hiring Team,\n\n"
        f"I am excited to apply for {job_title} at {company}. My background aligns well with the role's focus on "
        f"{keyword_text}, and I enjoy translating fast-moving requirements into dependable execution. "
        f"I have experience adapting my work to match business needs, collaborating with stakeholders, and learning "
        f"new tools quickly when the outcome matters. I would welcome the opportunity to bring that energy to your team "
        f"and contribute from day one.\n\n"
        f"Thank you for your time and consideration.\n"
    )


def _fallback_tailor(resume_text: str, job: dict) -> dict:
    resume_tokens = set(_tokenize(resume_text))
    job_keywords = _heuristic_keywords(job.get("description", ""))
    shared_keywords = [keyword for keyword in job_keywords if keyword in resume_tokens]

    base_score = 32 + min(len(shared_keywords) * 9, 48)
    keyword_bonus = 10 if any(token in resume_tokens for token in ["python", "react", "fastapi", "mongodb"]) else 0
    match_score = max(15, min(base_score + keyword_bonus, 95))

    bullet_candidates = [
        line.strip("-•* ").strip()
        for line in resume_text.splitlines()
        if line.strip().startswith(("-", "•", "*")) and len(line.strip()) > 8
    ]
    tailored_bullets = bullet_candidates[:3]
    if not tailored_bullets:
        tailored_bullets = [
            "Aligned prior project work with the job's core requirements and delivery expectations.",
            "Highlighted hands-on execution, stakeholder collaboration, and measurable impact.",
            "Reframed relevant experience around the strongest matching tools and responsibilities.",
        ]

    return {
        "tailoredBullets": tailored_bullets,
        "coverLetter": _fallback_cover_letter(job, shared_keywords),
        "matchScore": int(math.floor(match_score)),
    }


async def tailor_resume_for_job(resume_text: str, job: dict) -> dict:
    settings = get_settings()

    if not settings.openai_api_key:
        return _fallback_tailor(resume_text, job)

    client = OpenAI(api_key=settings.openai_api_key)
    prompt = (
        "Given this resume text:\n"
        f"{resume_text[:12000]}\n\n"
        "And this job listing:\n"
        f"Title: {job.get('title', '')}\n"
        f"Company: {job.get('company', '')}\n"
        f"Description: {job.get('description', '')[:9000]}\n\n"
        "Return JSON only with the exact keys tailored_bullets (list of 3 concise strings), "
        "cover_letter (150 words max), and match_score (integer from 0 to 100)."
    )

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model=MODEL_NAME,
            max_tokens=1024,
            temperature=0.4,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are an expert recruiter and resume writer. "
                        "Return valid JSON only, with no markdown fences or extra explanation."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        raw_text = response.choices[0].message.content or ""
        payload = _extract_json_block(raw_text)
        return {
            "tailoredBullets": payload.get("tailored_bullets", [])[:3],
            "coverLetter": payload.get("cover_letter", ""),
            "matchScore": max(0, min(int(payload.get("match_score", 0)), 100)),
        }
    except Exception:
        return _fallback_tailor(resume_text, job)


def _fallback_ui_copy(context: str, user_name: Optional[str]) -> dict:
    if context == "access":
        return {
            "headline": "Unlimited auto-apply is active",
            "subheadline": "Every account can use resume tailoring, job discovery, and auto-apply without a daily cap.",
            "cta": "Keep applying",
        }
    return {
        "headline": f"Welcome back, {user_name}" if user_name else "Welcome back",
        "subheadline": "Matches, applications, and search settings in one place.",
        "cta": "Find fresh matches",
    }


async def generate_ui_copy(context: str, user_name: Optional[str], metrics: Optional[dict] = None) -> dict:
    settings = get_settings()
    metrics = metrics or {}

    if not settings.openai_api_key:
        return _fallback_ui_copy(context, user_name)

    client = OpenAI(api_key=settings.openai_api_key)
    prompt = (
        "Write interface copy for a job automation platform.\n"
        f"Context: {context}\n"
        f"User name: {user_name or 'User'}\n"
        f"Metrics: {json.dumps(metrics)}\n\n"
        "Return JSON only with headline, subheadline, and cta.\n"
        "Rules: plain sentences, no marketing language, no emoji, no exclamation marks, "
        "no claims beyond Metrics, no filler words like seamless, robust, empower, or momentum."
    )

    try:
        response = await asyncio.to_thread(
            client.chat.completions.create,
            model=MODEL_NAME,
            max_tokens=300,
            temperature=0.8,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You write plain, short interface copy. Return valid JSON only. "
                        "Say what the screen shows; do not sell."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
        )
        raw_text = response.choices[0].message.content or ""
        return _extract_json_block(raw_text)
    except Exception:
        return _fallback_ui_copy(context, user_name)
