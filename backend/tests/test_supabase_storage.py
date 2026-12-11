import unittest
from types import SimpleNamespace
from unittest.mock import patch

import requests

import backend.storage as storage
from backend.storage import ResumeStorageError, upload_resume_file


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self.payload = payload or {}

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError("sensitive storage response", response=self)

    def json(self):
        return self.payload


class SupabaseStorageTests(unittest.TestCase):
    def setUp(self):
        storage._ready_buckets.clear()
        self.settings = SimpleNamespace(
            supabase_url="https://project.supabase.co/",
            supabase_service_role_key="service-role-secret",
            supabase_storage_bucket="jobsdeck-private-resumes",
        )

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.post")
    def test_signed_url_is_absolute_and_quoted(self, post_request, get_settings):
        post_request.return_value = FakeResponse(200, {"signedURL": "/object/sign/jobsdeck-private-resumes/resumes/u/a%20b.pdf?token=x"})
        get_settings.return_value = self.settings

        url = storage.create_resume_signed_url("resumes/u/a b.pdf", 300)

        called_url = post_request.call_args.args[0]
        self.assertIn("/storage/v1/object/sign/jobsdeck-private-resumes/resumes/u/a%20b.pdf", called_url)
        self.assertEqual(post_request.call_args.kwargs["json"], {"expiresIn": 300})
        self.assertEqual(
            url,
            "https://project.supabase.co/storage/v1/object/sign/jobsdeck-private-resumes/resumes/u/a%20b.pdf?token=x",
        )

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.post")
    def test_signed_url_failure_is_sanitized(self, post_request, get_settings):
        post_request.return_value = FakeResponse(403)
        get_settings.return_value = self.settings

        with self.assertRaises(ResumeStorageError) as raised:
            storage.create_resume_signed_url("resumes/u/a.pdf")
        self.assertNotIn("service-role-secret", str(raised.exception))

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.delete")
    def test_delete_removes_the_stored_object(self, delete_request, get_settings):
        delete_request.return_value = FakeResponse(200)
        get_settings.return_value = self.settings

        storage.delete_resume_file("resumes/u/a b.pdf")

        called_url = delete_request.call_args.args[0]
        self.assertIn("/storage/v1/object/jobsdeck-private-resumes/resumes/u/a%20b.pdf", called_url)
        self.assertEqual(delete_request.call_args.kwargs["headers"]["apikey"], "service-role-secret")

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.delete")
    def test_delete_failure_is_sanitized(self, delete_request, get_settings):
        delete_request.return_value = FakeResponse(500)
        get_settings.return_value = self.settings

        with self.assertRaises(ResumeStorageError) as raised:
            storage.delete_resume_file("resumes/u/a.pdf")
        self.assertNotIn("service-role-secret", str(raised.exception))

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.delete")
    def test_delete_treats_a_missing_object_as_success(self, delete_request, get_settings):
        delete_request.return_value = FakeResponse(404)
        get_settings.return_value = self.settings

        storage.delete_resume_file("resumes/u/gone.pdf")

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.post")
    @patch("backend.storage.requests.get")
    def test_creates_private_bucket_and_uses_safe_resume_object_path(
        self,
        get_request,
        post_request,
        get_settings,
    ):
        get_settings.return_value = self.settings
        get_request.return_value = FakeResponse(404)
        post_request.side_effect = [FakeResponse(200), FakeResponse(200)]

        object_name = upload_resume_file(
            "user/1",
            "../candidate resume.pdf",
            "application/pdf",
            b"%PDF-test",
        )

        self.assertTrue(object_name.startswith("resumes/user%2F1/"))
        self.assertTrue(object_name.endswith("/candidate%20resume.pdf"))
        create_request = post_request.call_args_list[0]
        self.assertFalse(create_request.kwargs["json"]["public"])
        self.assertEqual(
            create_request.kwargs["json"]["allowed_mime_types"],
            ["application/pdf", "application/vnd.openxmlformats-officedocument.wordprocessingml.document"],
        )
        upload_request = post_request.call_args_list[1]
        self.assertIn("jobsdeck-private-resumes", upload_request.args[0])
        self.assertEqual(upload_request.kwargs["headers"]["Authorization"], "Bearer service-role-secret")
        self.assertEqual(upload_request.kwargs["data"], b"%PDF-test")

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.post")
    @patch("backend.storage.requests.get")
    def test_refuses_to_upload_to_a_public_bucket(self, get_request, post_request, get_settings):
        get_settings.return_value = self.settings
        get_request.return_value = FakeResponse(200, {"public": True})

        with self.assertRaisesRegex(ResumeStorageError, "must be private"):
            upload_resume_file("user-1", "resume.pdf", "application/pdf", b"%PDF-test")

        post_request.assert_not_called()

    @patch("backend.storage.get_settings")
    @patch("backend.storage.requests.post")
    @patch("backend.storage.requests.get")
    def test_storage_errors_are_sanitized(self, get_request, post_request, get_settings):
        get_settings.return_value = self.settings
        get_request.return_value = FakeResponse(404)
        post_request.side_effect = [FakeResponse(200), FakeResponse(403)]

        with self.assertLogs("backend.storage", level="ERROR") as captured:
            with self.assertRaisesRegex(ResumeStorageError, "could not save"):
                upload_resume_file("user-1", "resume.pdf", "application/pdf", b"%PDF-test")

        self.assertIn("type=HTTPError", captured.output[0])
        self.assertIn("status=403", captured.output[0])
        self.assertNotIn("sensitive storage response", captured.output[0])


if __name__ == "__main__":
    unittest.main()
