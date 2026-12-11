from __future__ import annotations

import asyncio
import tempfile
import unittest
from datetime import date
from io import BytesIO
from unittest.mock import patch

from fastapi import HTTPException
from starlette.datastructures import UploadFile

import backend.routes.apply as apply_routes
import backend.services.security as security
from backend.models.application import ApplicationDraftUpdate, CandidateProfile
from backend.services.application_preparation import profile_for_user
from backend.testing.in_memory_database import InMemoryDatabase


class ApplicationPreparationFlowTests(unittest.TestCase):
    def test_resume_upload_stores_private_storage_reference_not_file_bytes_in_firestore(self):
        database = InMemoryDatabase()
        user = {
            "_id": "user-1",
            "email": "candidate@example.com",
            "name": "Candidate",
        }
        asyncio.run(database.users.insert_one(user))
        uploaded_file = UploadFile(
            filename="candidate.pdf",
            file=BytesIO(b"%PDF-test"),
        )

        with (
            patch.object(apply_routes, "get_database", return_value=database),
            patch.object(
                apply_routes,
                "parse_resume_bytes",
                return_value={"text": "Python experience.", "pageCount": 1, "preview": "Python", "sections": []},
            ),
            patch.object(
                apply_routes,
                "upload_resume_file",
                return_value="resumes/user-1/test/candidate.pdf",
            ),
            patch.object(apply_routes, "parse_resume_profile", return_value={"technical_skills": ["python"]}),
        ):
            result = asyncio.run(apply_routes.upload_resume(uploaded_file, user))

        stored_user = asyncio.run(database.users.find_one({"_id": "user-1"}))
        stored_resume = stored_user["resume"]
        self.assertEqual(stored_resume["filename"], "candidate.pdf")
        self.assertEqual(stored_resume["storagePath"], "resumes/user-1/test/candidate.pdf")
        self.assertEqual(stored_resume["text"], "Python experience.")
        self.assertEqual(stored_resume["pageCount"], 1)
        self.assertEqual(stored_resume["fileSize"], len(b"%PDF-test"))
        self.assertEqual(stored_resume["version"], 1)
        self.assertEqual(stored_resume["profile"], {"technical_skills": ["python"]})
        self.assertEqual(len(stored_resume["originalFileSha256"]), 64)
        self.assertNotIn("originalFileB64", stored_resume)
        self.assertEqual(result["resume"]["filename"], "candidate.pdf")
        self.assertEqual(result["resume"]["version"], 1)

    def test_resume_upload_after_reupload_bumps_version_and_replaces_document(self):
        database = InMemoryDatabase()
        user = {
            "_id": "user-1",
            "email": "candidate@example.com",
            "name": "Candidate",
            "resume": {"filename": "old.pdf", "text": "old", "version": 3, "staleKey": True},
        }
        asyncio.run(database.users.insert_one(user))
        uploaded_file = UploadFile(filename="new.pdf", file=BytesIO(b"%PDF-new"))

        with (
            patch.object(apply_routes, "get_database", return_value=database),
            patch.object(
                apply_routes,
                "parse_resume_bytes",
                return_value={"text": "New text.", "pageCount": 2, "preview": "New", "sections": []},
            ),
            patch.object(apply_routes, "upload_resume_file", return_value="resumes/user-1/new.pdf"),
            patch.object(apply_routes, "parse_resume_profile", return_value={"technical_skills": []}),
        ):
            asyncio.run(apply_routes.upload_resume(uploaded_file, user))

        stored_resume = asyncio.run(database.users.find_one({"_id": "user-1"}))["resume"]
        self.assertEqual(stored_resume["filename"], "new.pdf")
        self.assertEqual(stored_resume["version"], 4)
        self.assertNotIn("staleKey", stored_resume)

    def test_auto_apply_creates_review_draft_idempotently_without_submission(self):
        with tempfile.TemporaryDirectory() as directory:
            database = InMemoryDatabase()
            job_id = asyncio.run(
                database.jobs.insert_one(
                    {
                        "userId": "user-1",
                        "title": "Python Engineer",
                        "company": "Example Corp",
                        "location": "Noida",
                        "source": "greenhouse",
                        "link": "https://boards.greenhouse.io/example/jobs/123",
                        "description": "Python API development",
                        "matchScore": 82,
                    }
                )
            ).inserted_id
            user = {
                "_id": "user-1",
                "name": "Candidate",
                "email": "candidate@example.com",
                "resume": {
                    "filename": "candidate.pdf",
                    "text": "Python API project experience.",
                    "uploadedAt": "2026-01-01T00:00:00+00:00",
                },
                "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
            }

            with (
                patch.object(apply_routes, "get_database", return_value=database),
                patch.object(security, "get_database", return_value=database),
                patch(
                    "backend.services.application_providers.greenhouse.GreenhouseApplicationProvider.fetch_questions",
                    return_value=[],
                ),
                patch("backend.services.application_preparation.select_resume_evidence", return_value=[]),
            ):
                first = asyncio.run(
                    apply_routes.auto_apply_to_job(
                        apply_routes.AutoApplyRequest(jobId=job_id),
                        user,
                    )
                )
                second = asyncio.run(
                    apply_routes.auto_apply_to_job(
                        apply_routes.AutoApplyRequest(jobId=job_id),
                        user,
                    )
                )

            self.assertEqual(first["application"]["status"], "NEEDS_REVIEW")
            self.assertEqual(first["application"]["appliedAt"], None)
            self.assertEqual(first["application"]["resume"]["filename"], "candidate.pdf")
            self.assertEqual(first["application"]["coverLetter"].count("Python API project experience."), 0)
            self.assertEqual(first["application"]["id"], second["application"]["id"])
            self.assertEqual(len(asyncio.run(database.applications.find({"userId": "user-1"}).to_list())), 1)

    def test_changed_job_refreshes_draft_but_manual_handoff_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            database = InMemoryDatabase()
            job_id = asyncio.run(
                database.jobs.insert_one(
                    {
                        "userId": "user-1",
                        "title": "Python Engineer",
                        "company": "Example Corp",
                        "link": "https://employer.example/jobs/123",
                        "description": "Original description",
                    }
                )
            ).inserted_id
            user = {
                "_id": "user-1",
                "name": "Candidate",
                "email": "candidate@example.com",
                "resume": {"filename": "candidate.pdf", "text": "Python experience."},
                "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
            }

            with (
                patch.object(apply_routes, "get_database", return_value=database),
                patch.object(security, "get_database", return_value=database),
                patch("backend.services.application_preparation.select_resume_evidence", return_value=[]),
            ):
                initial = asyncio.run(
                    apply_routes.auto_apply_to_job(apply_routes.AutoApplyRequest(jobId=job_id), user)
                )["application"]
                asyncio.run(
                    database.jobs.update_one(
                        {"_id": job_id},
                        {"$set": {"description": "Updated description"}},
                    )
                )
                refreshed = asyncio.run(
                    apply_routes.auto_apply_to_job(apply_routes.AutoApplyRequest(jobId=job_id), user)
                )["application"]
                refreshed_storage = asyncio.run(
                    database.applications.find_one({"_id": initial["id"]})
                )

                asyncio.run(
                    database.applications.update_one(
                        {"_id": initial["id"]},
                        {"$set": {"status": "MANUAL_REQUIRED"}},
                    )
                )
                asyncio.run(
                    database.jobs.update_one(
                        {"_id": job_id},
                        {"$set": {"description": "Changed after handoff"}},
                    )
                )
                preserved = asyncio.run(
                    apply_routes.auto_apply_to_job(apply_routes.AutoApplyRequest(jobId=job_id), user)
                )["application"]
                preserved_storage = asyncio.run(
                    database.applications.find_one({"_id": initial["id"]})
                )

            self.assertNotEqual(initial["statusHistory"], refreshed["statusHistory"])
            self.assertEqual(len(refreshed["statusHistory"]), 2)
            self.assertEqual(preserved["status"], "MANUAL_REQUIRED")
            self.assertEqual(
                preserved_storage["jobDescriptionVersion"],
                refreshed_storage["jobDescriptionVersion"],
            )

    def test_user_cannot_prepare_another_users_job(self):
        with tempfile.TemporaryDirectory() as directory:
            database = InMemoryDatabase()
            job_id = asyncio.run(
                database.jobs.insert_one(
                    {
                        "userId": "other-user",
                        "title": "Private job",
                        "company": "Example Corp",
                        "link": "https://employer.example/jobs/123",
                    }
                )
            ).inserted_id
            user = {
                "_id": "user-1",
                "name": "Candidate",
                "email": "candidate@example.com",
                "usage": {"dailyCount": 0, "lastReset": date.today().isoformat()},
            }
            with (
                patch.object(apply_routes, "get_database", return_value=database),
                patch.object(security, "get_database", return_value=database),
            ):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(
                        apply_routes.auto_apply_to_job(
                            apply_routes.AutoApplyRequest(jobId=job_id),
                            user,
                        )
                    )
            self.assertEqual(raised.exception.status_code, 404)

    def test_submit_endpoint_never_marks_an_unsupported_provider_submitted(self):
        with tempfile.TemporaryDirectory() as directory:
            database = InMemoryDatabase()
            application_id = asyncio.run(
                database.applications.insert_one(
                    {
                        "userId": "user-1",
                        "jobLink": "https://jobs.lever.co/acme/job-id",
                        "status": "READY",
                        "submissionSupported": False,
                        "jobTitle": "Engineer",
                        "company": "Acme",
                    }
                )
            ).inserted_id
            user = {"_id": "user-1"}
            with patch.object(apply_routes, "get_database", return_value=database):
                with self.assertRaises(HTTPException) as raised:
                    asyncio.run(apply_routes.submit_application(application_id, user))

            stored = asyncio.run(database.applications.find_one({"_id": application_id}))
            self.assertEqual(raised.exception.status_code, 409)
            self.assertEqual(stored["status"], "READY")

    def test_profile_and_sensitive_answer_input_validation(self):
        profile = CandidateProfile(fullName="Candidate", email="candidate@example.com")
        draft = ApplicationDraftUpdate(
            profile=profile,
            coverLetter="Applying for the role.",
            answers={"work_authorization": "Yes"},
            confirmedSensitiveFields=["work_authorization"],
        )
        self.assertEqual(draft.profile.email, "candidate@example.com")
        self.assertEqual(draft.confirmed_sensitive_fields, ["work_authorization"])
        with self.assertRaises(ValueError):
            CandidateProfile(fullName="Candidate", email="not-an-email")

    def test_candidate_profile_prefills_explicit_resume_details(self):
        user = {
            "resume": {
                "text": "\n".join(
                    [
                        "Maya Sharma",
                        "Phone: +91 98765 43210",
                        "Location: Noida, Uttar Pradesh",
                        "Email: maya@example.com",
                        "Portfolio: https://maya.example",
                        "GitHub: https://github.com/mayasharma",
                        "LinkedIn: https://linkedin.com/in/mayasharma",
                        "EDUCATION",
                        "B.Tech in Computer Science, ABC University",
                        "SKILLS",
                        "Python, FastAPI, SQL",
                        "EXPERIENCE",
                        "Backend Intern at Example Labs",
                        "PROJECTS",
                        "Job matching application",
                    ]
                )
            }
        }

        profile = profile_for_user(user)
        self.assertEqual(profile.full_name, "Maya Sharma")
        self.assertEqual(profile.phone, "+91 98765 43210")
        self.assertEqual(profile.location, "Noida, Uttar Pradesh")
        self.assertEqual(profile.email, "maya@example.com")
        self.assertEqual(profile.education, "B.Tech in Computer Science, ABC University")
        self.assertEqual(profile.skills, ["Python", "FastAPI", "SQL"])
        self.assertEqual(profile.experience, "Backend Intern at Example Labs")
        self.assertEqual(str(profile.github), "https://github.com/mayasharma")
        self.assertEqual(str(profile.linkedin), "https://linkedin.com/in/mayasharma")
        self.assertEqual(str(profile.portfolio), "https://maya.example/")

    def test_saved_candidate_profile_values_override_resume_prefill(self):
        profile = profile_for_user(
            {
                "candidateProfile": {"location": "Delhi"},
                "resume": {"text": "Location: Noida\n"},
            }
        )
        self.assertEqual(profile.location, "Delhi")

    def test_candidate_profile_extracts_combined_contact_lines_and_bare_links(self):
        user = {
            "resume": {
                "text": "\n".join(
                    [
                        "Candidate Name",
                        "Phone: +91 90000 00000 | Location: Noida, Uttar Pradesh",
                        "candidate@example.com",
                        "Portfolio: candidate.example",
                        "GitHub: github.com/candidate",
                        "LinkedIn: linkedin.com/in/candidate",
                        "EDUCATION",
                        "B.Tech in Computer Science, Example University",
                        "SKILLS",
                        "Python, React",
                        "INTERNSHIP EXPERIENCE",
                        "Software engineering intern at Example Company",
                    ]
                )
            }
        }

        profile = profile_for_user(user)
        self.assertEqual(profile.phone, "+91 90000 00000")
        self.assertEqual(profile.location, "Noida, Uttar Pradesh")
        self.assertEqual(profile.email, "candidate@example.com")
        self.assertEqual(profile.education, "B.Tech in Computer Science, Example University")
        self.assertEqual(profile.skills, ["Python", "React"])
        self.assertEqual(profile.experience, "Software engineering intern at Example Company")
        self.assertEqual(str(profile.portfolio), "https://candidate.example/")
        self.assertEqual(str(profile.github), "https://github.com/candidate")
        self.assertEqual(str(profile.linkedin), "https://linkedin.com/in/candidate")
        self.assertIsNone(profile.application_preferences)

    def test_resume_document_uploaded_at_is_utc_aware(self):
        from datetime import datetime, timezone
        from backend.models.user import ResumeDocument

        doc = ResumeDocument(
            filename="resume.pdf",
            contentType="application/pdf",
            text="Python developer",
            storagePath="resumes/u1/resume.pdf",
            originalFileSha256="abc123",
        )
        self.assertIsNotNone(doc.uploaded_at.tzinfo)
        self.assertEqual(doc.uploaded_at.tzinfo, timezone.utc)
        self.assertLessEqual(doc.uploaded_at, datetime.now(timezone.utc))

    def test_background_tasks_are_tracked_logged_and_cancelled_on_shutdown(self):
        import backend.routes.apply as apply_routes

        async def run():
            apply_routes._background_tasks.clear()

            async def failing():
                raise RuntimeError("boom")

            with patch.object(apply_routes.logger, "error") as log_error:
                task = apply_routes._track_background_task(failing())
                await asyncio.gather(task, return_exceptions=True)
                await asyncio.sleep(0)
                self.assertNotIn(task, apply_routes._background_tasks)
                log_error.assert_called_once()

            started = asyncio.Event()

            async def long_running():
                started.set()
                await asyncio.sleep(60)

            pending_task = apply_routes._track_background_task(long_running())
            await started.wait()
            self.assertIn(pending_task, apply_routes._background_tasks)
            await apply_routes.cancel_background_tasks()
            self.assertTrue(pending_task.cancelled())
            self.assertEqual(len(apply_routes._background_tasks), 0)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
