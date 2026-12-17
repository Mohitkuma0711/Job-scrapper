import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import backend.routes.apply as apply_routes
import backend.routes.jobs as jobs_routes
import backend.services.security as security
from backend.services.rate_limit import HEAVY_PATHS
from backend.storage import ResumeStorageError
from backend.testing.in_memory_database import InMemoryDatabase

RESUME = {
    "filename": "candidate.pdf",
    "storagePath": "resumes/user-1/abc/candidate.pdf",
    "text": "Python experience.",
    "pageCount": 2,
    "fileSize": 1234,
    "version": 3,
    "uploadedAt": "2026-01-02T03:04:05+00:00",
    "profile": {"full_name": "Sam Candidate", "technical_skills": ["Python", "SQL", "Python"]},
    "originalFileSha256": "a" * 64,
}


def _user(**extra):
    return {"_id": "user-1", "email": "candidate@example.com", "name": "Candidate", "resume": dict(RESUME), **extra}


class ResumeRoutesTests(unittest.TestCase):
    def setUp(self):
        self.database = InMemoryDatabase()
        asyncio.run(self.database.users.insert_one(dict(_user())))

    def _patch_db(self):
        return patch.object(apply_routes, "get_database", return_value=self.database)

    def test_get_resume_returns_metadata_and_profile_summary_only(self):
        with self._patch_db():
            result = asyncio.run(apply_routes.get_resume(_user()))

        resume = result["resume"]
        self.assertEqual(resume["filename"], "candidate.pdf")
        self.assertEqual(resume["pageCount"], 2)
        self.assertEqual(resume["version"], 3)
        self.assertEqual(resume["profileSummary"]["name"], "Sam Candidate")
        self.assertEqual(resume["profileSummary"]["topSkills"], ["Python", "SQL"])
        self.assertNotIn("storagePath", resume)
        self.assertNotIn("text", resume)

    def test_get_resume_falls_back_to_the_account_name_when_the_profile_has_none(self):
        # Parsed profiles carry no name field, which used to crash this route with a NameError.
        user = _user(resume={**RESUME, "profile": {"technical_skills": ["Python"]}})
        with self._patch_db():
            result = asyncio.run(apply_routes.get_resume(user))
        self.assertEqual(result["resume"]["profileSummary"], {"name": "Candidate", "topSkills": ["Python"]})

    def test_get_resume_is_null_without_a_resume(self):
        with self._patch_db():
            result = asyncio.run(apply_routes.get_resume({"_id": "user-1", "name": "Candidate"}))
        self.assertIsNone(result["resume"])

    def test_download_returns_signed_url_for_the_owner(self):
        with (
            self._patch_db(),
            patch.object(apply_routes, "create_resume_signed_url", return_value="https://signed.example/x") as signer,
        ):
            result = asyncio.run(apply_routes.download_resume(_user()))

        signer.assert_called_once_with(RESUME["storagePath"], 300)
        self.assertEqual(result["url"], "https://signed.example/x")
        self.assertEqual(result["filename"], "candidate.pdf")

    def test_download_requires_a_resume(self):
        with self._patch_db():
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(apply_routes.download_resume({"_id": "user-1"}))
        self.assertEqual(raised.exception.status_code, 400)

    def test_delete_removes_file_unsets_resume_and_keeps_application_snapshots(self):
        asyncio.run(self.database.jobs.insert_one({"_id": "job-1", "userId": "user-1", "matchScore": 9, "matchEvaluation": {"x": 1}}))
        asyncio.run(
            self.database.applications.insert_one(
                {"_id": "app-1", "userId": "user-1", "jobId": "job-1", "resumeSnapshot": {"text": "kept"}}
            )
        )

        with (
            self._patch_db(),
            patch.object(apply_routes, "delete_resume_file") as delete_file,
        ):
            result = asyncio.run(apply_routes.delete_resume(_user()))

        delete_file.assert_called_once_with(RESUME["storagePath"])
        self.assertIsNone(result["resume"])
        self.assertNotIn("resume", asyncio.run(self.database.users.find_one({"_id": "user-1"})))
        job = asyncio.run(self.database.jobs.find_one({"_id": "job-1"}))
        self.assertNotIn("matchScore", job)
        self.assertNotIn("matchEvaluation", job)
        app = asyncio.run(self.database.applications.find_one({"_id": "app-1"}))
        self.assertEqual(app["resumeSnapshot"], {"text": "kept"})

    def test_delete_is_idempotent_when_no_resume_is_stored(self):
        asyncio.run(self.database.users.update_one({"_id": "user-1"}, {"$unset": ["resume"]}))
        with self._patch_db(), patch.object(apply_routes, "delete_resume_file") as delete_file:
            result = asyncio.run(apply_routes.delete_resume({"_id": "user-1"}))

        delete_file.assert_not_called()
        self.assertIsNone(result["resume"])

    def test_delete_storage_failure_keeps_the_stored_resume(self):
        with (
            self._patch_db(),
            patch.object(apply_routes, "delete_resume_file", side_effect=ResumeStorageError("could not delete")),
        ):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(apply_routes.delete_resume(_user()))

        self.assertEqual(raised.exception.status_code, 503)
        self.assertEqual(
            asyncio.run(self.database.users.find_one({"_id": "user-1"}))["resume"]["filename"], "candidate.pdf"
        )

    def test_delete_succeeds_when_the_storage_object_is_already_gone(self):
        with (
            self._patch_db(),
            patch.object(apply_routes, "delete_resume_file") as delete_file,
            patch.object(apply_routes, "create_resume_signed_url"),
        ):
            delete_file.return_value = None
            result = asyncio.run(apply_routes.delete_resume(_user()))

        self.assertIsNone(result["resume"])
        self.assertNotIn("resume", asyncio.run(self.database.users.find_one({"_id": "user-1"})))

    def test_discover_requires_a_resume_after_delete(self):
        self._delete_with_resume()
        user = asyncio.run(self.database.users.find_one({"_id": "user-1"}))
        user["preferences"] = {"jobRole": "Python Developer"}
        with patch.object(jobs_routes, "get_database", return_value=self.database):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(jobs_routes.discover_jobs(jobs_routes.JobDiscoveryRequest(), user))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail["code"], "RESUME_REQUIRED")
        self.assertEqual(raised.exception.detail["message"], "Upload a resume to continue")

    def test_prepare_requires_a_resume_after_delete(self):
        asyncio.run(self.database.jobs.insert_one({"_id": "job-1", "userId": "user-1", "link": "https://example.com/j"}))
        self._delete_with_resume()
        user = asyncio.run(self.database.users.find_one({"_id": "user-1"}))
        with self._patch_db(), patch.object(security, "get_database", return_value=self.database):
            with self.assertRaises(HTTPException) as raised:
                asyncio.run(apply_routes.auto_apply_to_job(payload=apply_routes.AutoApplyRequest(jobId="job-1"), current_user=user))

        self.assertEqual(raised.exception.status_code, 400)
        self.assertEqual(raised.exception.detail["code"], "RESUME_REQUIRED")

    def test_resume_delete_is_a_heavy_rate_limited_path(self):
        self.assertIn("/api/resume", HEAVY_PATHS)

    def _delete_with_resume(self):
        with self._patch_db(), patch.object(apply_routes, "delete_resume_file"):
            return asyncio.run(apply_routes.delete_resume(_user()))


if __name__ == "__main__":
    unittest.main()
