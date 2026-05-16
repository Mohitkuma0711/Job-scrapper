from __future__ import annotations

import time

import requests
from bs4 import BeautifulSoup

from backend.config import get_settings

try:  # pragma: no cover - selenium only used in live environments
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support import expected_conditions as expected
    from selenium.webdriver.support.ui import WebDriverWait
except Exception:  # pragma: no cover - optional dependency at runtime
    webdriver = None
    By = None
    WebDriverWait = None
    expected = None

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)


def _requests_session() -> requests.Session:
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Referer": "https://internshala.com/"})
    return session


def _extract_hidden_fields(html: str) -> dict:
    soup = BeautifulSoup(html, "html.parser")
    values: dict[str, str] = {}
    for field in soup.select("input[type='hidden'][name]"):
        values[field["name"]] = field.get("value", "")
    return values


def _internshala_credentials_present() -> bool:
    settings = get_settings()
    return bool(settings.internshala_email and settings.internshala_password)


def _dry_run_response(job: dict) -> dict:
    return {
        "status": "Pending",
        "message": (
            f"Dry-run mode is enabled. The application for {job.get('title')} was queued and tracked, "
            "but no live submission was made."
        ),
    }


def _submission_screenshot(driver) -> dict:
    return {
        "contentType": "image/png",
        "imageB64": driver.get_screenshot_as_base64(),
        "capturedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def _selenium_submit(job: dict, cover_letter: str) -> dict:
    settings = get_settings()
    if webdriver is None:
        return {
            "status": "Failed",
            "message": "Selenium is not available in this environment for live Internshala submission.",
        }

    options = webdriver.ChromeOptions()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")

    driver = webdriver.Chrome(options=options)
    wait = WebDriverWait(driver, 20)

    try:
        driver.get("https://internshala.com/login/user")
        email_field = wait.until(expected.presence_of_element_located((By.NAME, "email")))
        password_field = driver.find_element(By.NAME, "password")
        email_field.send_keys(settings.internshala_email)
        password_field.send_keys(settings.internshala_password)
        password_field.submit()

        driver.get(job["link"])
        time.sleep(2)

        apply_button = wait.until(
            expected.element_to_be_clickable(
                (
                    By.XPATH,
                    "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'apply')]",
                )
            )
        )
        apply_button.click()
        time.sleep(2)

        textarea = driver.find_elements(By.TAG_NAME, "textarea")
        if textarea:
            textarea[0].clear()
            textarea[0].send_keys(cover_letter[:1200])

        submit_buttons = driver.find_elements(
            By.XPATH,
            "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'submit')]",
        )
        if submit_buttons:
            submit_buttons[-1].click()
            time.sleep(2)

        return {
            "status": "Applied",
            "message": "Internshala application submitted through Selenium automation.",
            "submissionScreenshot": _submission_screenshot(driver),
        }
    except Exception as exc:  # pragma: no cover - depends on third-party DOM
        return {"status": "Failed", "message": f"Live automation could not complete: {exc}"}
    finally:
        driver.quit()


def _requests_submit_internshala(job: dict, cover_letter: str) -> dict:
    settings = get_settings()
    session = _requests_session()

    login_page = session.get("https://internshala.com/login/user", timeout=25)
    login_page.raise_for_status()

    login_payload = _extract_hidden_fields(login_page.text)
    login_payload.update(
        {
            "email": settings.internshala_email,
            "password": settings.internshala_password,
            "remember_me": "1",
        }
    )

    login_response = session.post("https://internshala.com/login/user", data=login_payload, timeout=25)
    login_response.raise_for_status()

    if "logout" not in login_response.text.lower() and "dashboard" not in login_response.text.lower():
        return _selenium_submit(job, cover_letter)

    application_page = session.get(job["link"], timeout=25)
    application_page.raise_for_status()

    payload = _extract_hidden_fields(application_page.text)
    payload.update(
        {
            "cover_letter": cover_letter[:1200],
            "custom_resume_needed": "0",
            "application_source": "resume-autoapply",
        }
    )

    soup = BeautifulSoup(application_page.text, "html.parser")
    form = soup.select_one("form")
    if form and form.get("action"):
        action = form.get("action")
        submit_url = action if action.startswith("http") else f"https://internshala.com{action}"
    else:
        submit_url = job["link"].rstrip("/") + "/apply"

    submit_response = session.post(submit_url, data=payload, timeout=25)
    if submit_response.ok and any(
        phrase in submit_response.text.lower() for phrase in ["application submitted", "already applied", "success"]
    ):
        return {"status": "Applied", "message": "Internshala application submitted through requests automation."}

    return _selenium_submit(job, cover_letter)


def apply_to_job(job: dict, user: dict) -> dict:
    if job.get("source") != "Internshala":
        return {
            "status": "Pending",
            "message": "Auto-apply is only supported for Internshala listings in this version. LinkedIn jobs are tracked for now.",
        }

    settings = get_settings()
    if settings.auto_apply_mode.lower() != "live":
        return _dry_run_response(job)

    if not _internshala_credentials_present():
        return {
            "status": "Failed",
            "message": "Live apply mode requires INTERNSHALA_EMAIL and INTERNSHALA_PASSWORD in the backend .env file.",
        }

    cover_letter = job.get("coverLetter") or (
        f"I am excited to apply for {job.get('title')} at {job.get('company')}. "
        "My experience lines up well with the posted responsibilities, and I would love to contribute."
    )
    return _requests_submit_internshala(job, cover_letter)
