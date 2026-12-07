from __future__ import annotations

import re
from datetime import datetime, timezone
from html import escape
from urllib.parse import urlsplit


def render_application_confirmation(
    user: dict,
    application: dict,
    *,
    manual: bool = False,
    frontend_url: str = "https://jobsdeck.app",
) -> tuple[str, str, str]:
    title = _clean(application.get("jobTitle")) or "Job application"
    company = _clean(application.get("company")) or "employer"
    subject_prefix = "Manual application confirmed" if manual else "Application Submitted"
    subject = f"{subject_prefix} — {title} at {company}"
    name = _clean((user.get("candidateProfile") or {}).get("fullName") or user.get("name")) or "there"
    submitted_at = _format_date(application.get("appliedAt"))
    details = [
        ("Job Title", _clean(application.get("jobTitle"))),
        ("Company", _clean(application.get("company"))),
        ("Location", _clean(application.get("jobLocation"))),
        ("Application Date and Time", submitted_at),
        ("Resume Used", _clean((application.get("resume") or {}).get("filename"))),
        ("Match Score", _match_score(application.get("matchScore"))),
    ]
    details = [(label, value) for label, value in details if value]
    job_url = _safe_job_url(application.get("jobLink"))
    if manual:
        lead = "You confirmed that you completed this application on the employer's website. JobsDeck did not submit it."
        status_text = "Manual submission confirmed by you"
    else:
        lead = "Great news! Your application has been successfully submitted through JobsDeck."
        status_text = "Successfully submitted"
    details.append(("Application Status", status_text))

    text_lines = [f"Hi {name},", "", lead, "", "Here are your application details:", ""]
    text_lines.extend(f"{label}: {value}" for label, value in details)
    if job_url:
        text_lines.extend(["", f"Original Job Posting: {job_url}"])
    text_lines.extend(
        [
            "",
            "You can visit JobsDeck to review your application history and track your progress.",
            "",
            "Your next opportunity starts with JobsDeck.",
            "",
            "Regards,",
            "Team JobsDeck",
        ]
    )

    detail_rows = "".join(
        "<tr>"
        f'<td style="padding:10px 12px;color:#64748b;font-size:14px;border-bottom:1px solid #e2e8f0;">{escape(label)}</td>'
        f'<td style="padding:10px 12px;color:#0f172a;font-size:14px;font-weight:600;border-bottom:1px solid #e2e8f0;">{escape(value)}</td>'
        "</tr>"
        for label, value in details
    )
    job_link_html = (
        f'<p style="margin:22px 0 0;"><a href="{escape(job_url, quote=True)}" style="color:#2563eb;">View original job posting</a></p>'
        if job_url
        else ""
    )
    dashboard_link = _safe_job_url(frontend_url)
    dashboard_html = (
        f'<a href="{escape(dashboard_link, quote=True)}" style="color:#2563eb;">JobsDeck</a>'
        if dashboard_link
        else "JobsDeck"
    )
    html_body = (
        '<!doctype html><html><body style="margin:0;background:#f1f5f9;font-family:Arial,sans-serif;color:#0f172a;">'
        '<div style="max-width:620px;margin:0 auto;padding:24px 12px;">'
        '<div style="background:#ffffff;border:1px solid #e2e8f0;border-radius:16px;padding:28px;">'
        '<div style="font-size:20px;font-weight:700;color:#172554;">JobsDeck</div>'
        f'<p style="margin:24px 0 8px;">Hi {escape(name)},</p>'
        f'<p style="line-height:1.6;">{escape(lead)}</p>'
        '<p style="margin:22px 0 8px;font-weight:700;">Here are your application details:</p>'
        f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:collapse;">{detail_rows}</table>'
        f"{job_link_html}"
        f'<p style="margin:26px 0 0;line-height:1.6;">You can visit {dashboard_html} to review your application history and track your progress.</p>'
        '<p style="margin:16px 0 0;">Your next opportunity starts with JobsDeck.</p>'
        '<p style="margin:26px 0 0;">Regards,<br>Team JobsDeck</p>'
        "</div></div></body></html>"
    )
    return subject, "\n".join(text_lines), html_body


def _clean(value) -> str:
    if not isinstance(value, (str, int, float)):
        return ""
    return re.sub(r"[\r\n\t]+", " ", str(value)).strip()[:1000]


def _format_date(value) -> str:
    if isinstance(value, datetime):
        submitted_at = value
    elif isinstance(value, str):
        try:
            submitted_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return ""
    else:
        return ""
    if submitted_at.tzinfo is None:
        submitted_at = submitted_at.replace(tzinfo=timezone.utc)
    return submitted_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def _match_score(value) -> str:
    if isinstance(value, (int, float)) and 0 <= value <= 100:
        return f"{value:g}%"
    return ""


def _safe_job_url(value) -> str:
    if not isinstance(value, str):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    if parsed.scheme not in {"https", "http"} or not parsed.hostname or parsed.username or parsed.password:
        return ""
    return value
