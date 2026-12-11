import asyncio
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from backend.supabase_auth import SupabaseAuthUnavailableError, SupabaseTokenError
from backend.services.security import get_current_user
from backend.testing.in_memory_database import InMemoryDatabase


class SupabaseAuthTests(unittest.TestCase):
    def setUp(self):
        self.database = InMemoryDatabase()
        self.credentials = HTTPAuthorizationCredentials(
            scheme="Bearer",
            credentials="supabase-access-token",
        )

    def verify_as(self, claims):
        with (
            patch("backend.services.security.get_database", return_value=self.database),
            patch("backend.services.security.verify_supabase_access_token", return_value=claims),
        ):
            return asyncio.run(get_current_user(self.credentials))

    def test_supabase_user_id_is_the_profile_id(self):
        user = self.verify_as(
            {
                "id": "supabase-user-123",
                "email": "Applicant@Example.com",
                "name": "Applicant",
            }
        )

        self.assertEqual(user["_id"], "supabase-user-123")
        self.assertEqual(user["email"], "applicant@example.com")
        self.assertEqual(user["name"], "Applicant")
        self.assertNotIn("hashedPassword", user)

    def test_rejects_token_without_supabase_user_claims(self):
        with (
            patch("backend.services.security.verify_supabase_access_token", return_value={"sub": "uid"}),
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(get_current_user(self.credentials))

        self.assertEqual(raised.exception.status_code, 401)

    def test_invalid_supabase_token_returns_unauthorized(self):
        with (
            patch(
                "backend.services.security.verify_supabase_access_token",
                side_effect=SupabaseTokenError,
            ),
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(get_current_user(self.credentials))

        self.assertEqual(raised.exception.status_code, 401)

    def test_supabase_verification_outage_returns_service_unavailable(self):
        with (
            patch(
                "backend.services.security.verify_supabase_access_token",
                side_effect=SupabaseAuthUnavailableError,
            ),
            self.assertRaises(HTTPException) as raised,
        ):
            asyncio.run(get_current_user(self.credentials))

        self.assertEqual(raised.exception.status_code, 503)


if __name__ == "__main__":
    unittest.main()
