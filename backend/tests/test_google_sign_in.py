import unittest
from types import SimpleNamespace
from unittest.mock import ANY, patch

from google.auth.exceptions import TransportError
from fastapi import HTTPException

from backend.integrations.google_identity import (
    GoogleIdentityUnavailableError,
    GoogleIdentityVerificationError,
    VerifiedGoogleIdentity,
    verify_google_identity,
)
from backend.models.user import GoogleSignInRequest
from backend.routes import auth


class GoogleIdentityVerificationTests(unittest.TestCase):
    @patch("backend.integrations.google_identity.id_token.verify_oauth2_token")
    def test_verifies_and_normalizes_google_claims(self, verify_token):
        verify_token.return_value = {
            "iss": "https://accounts.google.com",
            "sub": "google-user-123",
            "email": "Applicant@Example.com",
            "email_verified": True,
            "name": "Applicant",
        }

        identity = verify_google_identity("a" * 120, "client-id")

        self.assertEqual(identity.subject, "google-user-123")
        self.assertEqual(str(identity.email), "Applicant@example.com")
        verify_token.assert_called_once_with("a" * 120, ANY, audience="client-id")

    @patch("backend.integrations.google_identity.id_token.verify_oauth2_token")
    def test_rejects_unverified_email_and_wrong_issuer(self, verify_token):
        for claim_updates in (
            {"email_verified": False},
            {"iss": "https://attacker.example"},
        ):
            claims = {
                "iss": "https://accounts.google.com",
                "sub": "google-user-123",
                "email": "applicant@example.com",
                "email_verified": True,
            }
            claims.update(claim_updates)
            verify_token.return_value = claims

            with self.subTest(claim_updates=claim_updates):
                with self.assertRaises(GoogleIdentityVerificationError):
                    verify_google_identity("a" * 120, "client-id")

    @patch("backend.integrations.google_identity.id_token.verify_oauth2_token")
    def test_reports_google_verification_network_failure(self, verify_token):
        verify_token.side_effect = TransportError("network unavailable")

        with self.assertRaises(GoogleIdentityUnavailableError):
            verify_google_identity("a" * 120, "client-id")


class InMemoryUsers:
    def __init__(self, users=None):
        self.documents = list(users or [])

    async def find_one(self, filter_):
        for document in self.documents:
            if all(document.get(key) == value for key, value in filter_.items()):
                return document
        return None

    async def insert_one(self, document):
        stored = {**document, "_id": f"user-{len(self.documents) + 1}"}
        self.documents.append(stored)
        return type("InsertResult", (), {"inserted_id": stored["_id"]})()

    async def update_one(self, filter_, update):
        document = await self.find_one(filter_)
        if document:
            document.update(update.get("$set", {}))


class GoogleAccountLinkingTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.identity = VerifiedGoogleIdentity.model_validate(
            {
                "sub": "google-user-123",
                "email": "applicant@example.com",
                "email_verified": True,
                "name": "Applicant",
            }
        )
        self.database = type("Database", (), {})()
        self.database.users = InMemoryUsers()
        self.database.users_collection = self.database.users

    @patch("backend.routes.auth.get_database")
    async def test_creates_google_only_account_without_password(self, get_database):
        get_database.return_value = self.database

        user = await auth._get_or_create_google_user(self.identity)

        self.assertEqual(user["email"], "applicant@example.com")
        self.assertEqual(user["googleSub"], "google-user-123")
        self.assertNotIn("hashedPassword", user)

    @patch("backend.routes.auth.get_database")
    async def test_links_matching_verified_email_account(self, get_database):
        get_database.return_value = self.database
        existing_user = {
            "_id": "existing-user",
            "email": "applicant@example.com",
            "hashedPassword": "existing-hash",
        }
        self.database.users.documents.append(existing_user)

        user = await auth._get_or_create_google_user(self.identity)

        self.assertEqual(user["_id"], "existing-user")
        self.assertEqual(user["googleSub"], "google-user-123")
        self.assertEqual(user["hashedPassword"], "existing-hash")

    @patch("backend.routes.auth.get_database")
    async def test_does_not_replace_a_different_linked_google_account(self, get_database):
        get_database.return_value = self.database
        self.database.users.documents.append(
            {
                "_id": "existing-user",
                "email": "applicant@example.com",
                "googleSub": "another-google-user",
            }
        )

        with self.assertRaises(HTTPException) as raised:
            await auth._get_or_create_google_user(self.identity)

        self.assertEqual(raised.exception.status_code, 409)


class GoogleSignInEndpointTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_service_unavailable_when_not_configured(self):
        payload = GoogleSignInRequest(credential="a" * 120)
        with patch("backend.routes.auth.get_settings", return_value=SimpleNamespace(google_client_id=None)):
            with self.assertRaises(HTTPException) as raised:
                await auth.google_sign_in(payload)

        self.assertEqual(raised.exception.status_code, 503)

    async def test_rejects_unverified_google_credential(self):
        payload = GoogleSignInRequest(credential="a" * 120)
        settings = SimpleNamespace(google_client_id="client-id")
        with patch("backend.routes.auth.get_settings", return_value=settings):
            with patch(
                "backend.routes.auth.verify_google_identity",
                side_effect=GoogleIdentityVerificationError,
            ):
                with self.assertRaises(HTTPException) as raised:
                    await auth.google_sign_in(payload)

        self.assertEqual(raised.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
