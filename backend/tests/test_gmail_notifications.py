from __future__ import annotations

import base64
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from email import policy
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from backend.database import LocalDatabase
from backend.integrations.gmail.gmail_oauth import GMAIL_SEND_SCOPE, authorization_url
from backend.integrations.gmail.gmail_client import GmailDeliveryError, send_gmail_message
from backend.integrations.gmail.gmail_oauth import (
    GmailOAuthError,
    create_oauth_state,
    decrypt_refresh_token,
    encrypt_refresh_token,
    read_oauth_state,
)
from backend.services.email_template_service import render_application_confirmation
from backend.services.notification_service import (
    record_confirmed_submission,
    retry_application_notification,
)
import backend.routes.gmail as gmail_routes


class GmailOAuthTests(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            jwt_secret_key="test-signing-secret",
            gmail_token_encryption_key=base64.urlsafe_b64encode(b"k" * 32).decode("ascii"),
        )

    def test_oauth_state_is_signed_and_refresh_token_is_user_bound(self):
        expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
        state = create_oauth_state("user-1", "one-time-nonce", expiry, self.settings)
        self.assertEqual(read_oauth_state(state, self.settings)["sub"], "user-1")
        with self.assertRaises(GmailOAuthError):
            read_oauth_state(f"{state}tampered", self.settings)
        expired = create_oauth_state(
            "user-1",
            "expired-nonce",
            datetime.now(timezone.utc) - timedelta(minutes=1),
            self.settings,
        )
        with self.assertRaises(GmailOAuthError):
            read_oauth_state(expired, self.settings)

        encrypted = encrypt_refresh_token("refresh-secret", "user-1", self.settings)
        self.assertNotIn("refresh-secret", encrypted)
        self.assertEqual(decrypt_refresh_token(encrypted, "user-1", self.settings), "refresh-secret")
        with self.assertRaises(GmailOAuthError):
            decrypt_refresh_token(encrypted, "user-2", self.settings)

    def test_oauth_requests_gmail_send_and_identity_scopes_only(self):
        settings = SimpleNamespace(
            gmail_client_id="client-id",
            gmail_client_secret="client-secret",
            gmail_redirect_uri="https://api.jobsdeck.app/api/integrations/gmail/callback",
            gmail_token_encryption_key=self.settings.gmail_token_encryption_key,
            jwt_secret_key=self.settings.jwt_secret_key,
        )
        scopes = parse_qs(urlsplit(authorization_url("state", settings)).query)["scope"][0].split()
        self.assertIn(GMAIL_SEND_SCOPE, scopes)
        self.assertIn("openid", scopes)
        self.assertIn("email", scopes)
        self.assertFalse(any("readonly" in scope or "mail.google.com" in scope for scope in scopes))

class GmailTemplateTests(unittest.TestCase):
    def test_template_uses_distinct_manual_confirmation_wording_and_verified_values(self):
        subject, text_body, html_body = render_application_confirmation(
            {"name": "Candidate"},
            {
                "jobTitle": "<Engineer>",
                "company": "Example Corp",
                "jobLocation": "",
                "appliedAt": "2026-12-08T00:00:00+00:00",
                "resume": {"filename": "resume.pdf"},
                "matchScore": 82,
                "jobLink": "https://jobs.example/apply/123",
            },
            manual=True,
        )
        self.assertIn("Manual application confirmed", subject)
        self.assertIn("You confirmed that you completed this application", text_body)
        self.assertIn("JobsDeck did not submit it", text_body)
        self.assertIn("https://jobs.example/apply/123", text_body)
        self.assertIn("2026-12-08 00:00 UTC", text_body)
        self.assertNotIn("Location:", text_body)
        self.assertIn("&lt;Engineer&gt;", html_body)


class GmailClientTests(unittest.TestCase):
    def test_sends_html_and_plain_text_through_official_gmail_api(self):
        response = SimpleNamespace(status_code=200, headers={}, json=lambda: {"id": "gmail-message-id"})
        with (
            patch("backend.integrations.gmail.gmail_client._refresh_access_token", return_value="access-token"),
            patch("backend.integrations.gmail.gmail_client.requests.post", return_value=response) as sender,
        ):
            message_id = send_gmail_message(
                "user-1",
                {"email": "candidate@gmail.com", "refreshTokenEncrypted": "ciphertext"},
                "Application Submitted — Engineer at Example",
                "Plain text confirmation",
                "<p>HTML confirmation</p>",
                "idempotency-key",
            )

        self.assertEqual(message_id, "gmail-message-id")
        self.assertEqual(
            sender.call_args.args[0],
            "https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        )
        self.assertEqual(sender.call_args.kwargs["headers"]["Authorization"], "Bearer access-token")
        raw_message = sender.call_args.kwargs["json"]["raw"]
        decoded = base64.urlsafe_b64decode(raw_message + "=" * (-len(raw_message) % 4))
        message = BytesParser(policy=policy.default).parsebytes(decoded)
        self.assertEqual(message["To"], "candidate@gmail.com")
        self.assertEqual(message["Message-ID"], "<idempotency-key@jobsdeck.app>")
        self.assertIn("Plain text confirmation", message.get_body(preferencelist=("plain",)).get_content())
        self.assertIn("HTML confirmation", message.get_body(preferencelist=("html",)).get_content())


class GmailNotificationFlowTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp_directory = tempfile.TemporaryDirectory()
        self.database = LocalDatabase(str(Path(self.temp_directory.name) / "database.json"))
        self.user = {
            "_id": "user-1",
            "name": "Candidate",
            "email": "candidate@example.com",
            "applicationNotificationsEnabled": True,
            "gmailConnection": {
                "email": "candidate@gmail.com",
                "refreshTokenEncrypted": "encrypted-refresh-token",
            },
        }

    async def asyncTearDown(self):
        self.temp_directory.cleanup()

    async def _insert_application(self, status: str):
        result = await self.database.applications.insert_one(
            {
                "userId": "user-1",
                "jobId": "job-1",
                "jobLink": "https://jobs.example/apply/123",
                "jobTitle": "Python Engineer",
                "company": "Example Corp",
                "jobLocation": "Noida",
                "matchScore": 85,
                "resume": {"filename": "candidate.pdf"},
                "status": status,
                "submissionMethod": "manual",
            }
        )
        return await self.database.applications.find_one({"_id": result.inserted_id})

    async def test_manual_confirmation_sends_one_distinct_confirmation(self):
        application = await self._insert_application("MANUAL_REQUIRED")
        with (
            patch("backend.services.notification_service.gmail_is_configured", return_value=True),
            patch("backend.services.notification_service.send_gmail_message", return_value="gmail-message-1") as sender,
        ):
            submitted = await record_confirmed_submission(
                self.database,
                self.user,
                application,
                manual=True,
            )
            duplicate = await record_confirmed_submission(
                self.database,
                self.user,
                application,
                manual=True,
            )

        self.assertEqual(submitted["status"], "SUBMITTED")
        self.assertEqual(submitted["submissionMethod"], "manual_confirmed")
        self.assertEqual(submitted["notificationStatus"], "EMAIL_SENT")
        self.assertEqual(submitted["notificationEmail"], "candidate@gmail.com")
        self.assertEqual(duplicate["notificationStatus"], "EMAIL_SENT")
        self.assertEqual(sender.call_count, 1)
        self.assertIn("JobsDeck did not submit it", sender.call_args.args[3])

    async def test_failed_email_can_retry_without_changing_submitted_status(self):
        application = await self._insert_application("SUBMITTING")
        with (
            patch("backend.services.notification_service.gmail_is_configured", return_value=True),
            patch(
                "backend.services.notification_service.send_gmail_message",
                side_effect=[
                    GmailDeliveryError("Rate limited.", retry_safe=True),
                    "gmail-message-2",
                ],
            ) as sender,
        ):
            failed = await record_confirmed_submission(self.database, self.user, application)
            retried = await retry_application_notification(self.database, self.user, failed)

        self.assertEqual(failed["status"], "SUBMITTED")
        self.assertEqual(failed["notificationStatus"], "EMAIL_FAILED")
        self.assertEqual(retried["status"], "SUBMITTED")
        self.assertEqual(retried["notificationStatus"], "EMAIL_SENT")
        self.assertEqual(sender.call_count, 2)

    async def test_unconfirmed_application_never_sends_confirmation(self):
        application = await self._insert_application("FAILED")
        with (
            patch("backend.services.notification_service.gmail_is_configured", return_value=True),
            patch("backend.services.notification_service.send_gmail_message") as sender,
        ):
            unchanged = await record_confirmed_submission(self.database, self.user, application)

        self.assertEqual(unchanged["status"], "FAILED")
        sender.assert_not_called()

    async def test_ambiguous_gmail_delivery_is_not_retried(self):
        application = await self._insert_application("SUBMITTING")
        with (
            patch("backend.services.notification_service.gmail_is_configured", return_value=True),
            patch(
                "backend.services.notification_service.send_gmail_message",
                side_effect=GmailDeliveryError("Delivery is unknown.", retry_safe=False, unknown=True),
            ) as sender,
        ):
            submitted = await record_confirmed_submission(self.database, self.user, application)
            self.assertEqual(submitted["status"], "SUBMITTED")
            self.assertEqual(submitted["notificationStatus"], "EMAIL_UNKNOWN")
            with self.assertRaises(ValueError):
                await retry_application_notification(self.database, self.user, submitted)

        sender.assert_called_once()

    async def test_oauth_callback_verifies_state_and_stores_only_encrypted_refresh_token(self):
        await self.database.users.insert_one({"_id": "user-1", "name": "Candidate", "email": "candidate@example.com"})
        expiry = datetime.now(timezone.utc) + timedelta(minutes=5)
        await self.database.users.update_one(
            {"_id": "user-1"},
            {
                "$set": {
                    "gmailOAuthStateHash": "nonce-hash",
                    "gmailOAuthStateExpiresAt": expiry,
                }
            },
        )
        settings = SimpleNamespace(frontend_base_url="http://localhost:5173")
        with (
            patch.object(gmail_routes, "get_database", return_value=self.database),
            patch.object(gmail_routes, "gmail_is_configured", return_value=True),
            patch.object(gmail_routes, "read_oauth_state", return_value={"sub": "user-1", "nonce": "nonce"}),
            patch.object(gmail_routes, "nonce_hash", return_value="nonce-hash"),
            patch.object(gmail_routes, "exchange_authorization_code", return_value={"access_token": "access", "refresh_token": "refresh"}),
            patch.object(gmail_routes, "verified_google_email", return_value="candidate@gmail.com"),
            patch.object(gmail_routes, "encrypt_refresh_token", return_value="encrypted"),
            patch.object(gmail_routes, "get_settings", return_value=settings),
        ):
            response = await gmail_routes.gmail_callback(
                state="signed-state",
                code="authorization-code",
                error=None,
            )

        stored_user = await self.database.users.find_one({"_id": "user-1"})
        self.assertEqual(response.headers["location"], "http://localhost:5173/dashboard?gmail=connected")
        self.assertEqual(stored_user["gmailConnection"]["email"], "candidate@gmail.com")
        self.assertEqual(stored_user["gmailConnection"]["refreshTokenEncrypted"], "encrypted")
        self.assertNotIn("refreshToken", stored_user["gmailConnection"])
        self.assertIsNone(stored_user["gmailOAuthStateHash"])


if __name__ == "__main__":
    unittest.main()
