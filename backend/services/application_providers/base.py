from __future__ import annotations

from urllib.parse import urlparse


class ApplicationProvider:
    key = "external"
    label = "Employer website"
    submission_message = "Submit on the employer's website; no authorized submission integration is configured."

    def __init__(self, job_url: str):
        self.job_url = job_url

    @property
    def application_url(self) -> str:
        parsed = urlparse(self.job_url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return ""
        return self.job_url

    @property
    def submission_supported(self) -> bool:
        return False

    def fetch_questions(self) -> list[dict]:
        return []

    def prepare_payload(self, profile: dict, answers: dict[str, str]) -> dict:
        return {
            "name": profile.get("fullName", ""),
            "email": profile.get("email", ""),
            "phone": profile.get("phone", ""),
            "answers": answers,
        }

    def validate(self, questions: list[dict], answers: dict[str, str], confirmed: set[str]) -> list[str]:
        missing: list[str] = []
        for question in questions:
            key = question["key"]
            answer = answers.get(key, "").strip()
            if question.get("required") and not answer:
                missing.append(question["label"])
            if question.get("sensitive") and answer and key not in confirmed:
                missing.append(f"Confirm your answer: {question['label']}")
        return missing

    def public_details(self) -> dict:
        return {
            "atsProvider": self.key,
            "atsLabel": self.label,
            "applicationUrl": self.application_url,
            "submissionMethod": "manual",
            "submissionSupported": self.submission_supported,
            "submissionMessage": self.submission_message,
        }
