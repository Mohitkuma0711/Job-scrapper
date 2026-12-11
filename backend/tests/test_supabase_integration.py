"""Opt-in integration test against a real Supabase Postgres instance.

Skipped unless SUPABASE_TEST_DB_URL is set. It never reads backend/.env, and it
cleans up the single user row it creates (the _it_ prefix makes it identifiable).
"""

import asyncio
import os
import unittest
import uuid

import asyncpg

import backend.database as database_module
from backend.database import SupabaseDatabase

TEST_DB_URL = os.environ.get("SUPABASE_TEST_DB_URL", "").strip()


@unittest.skipUnless(TEST_DB_URL, "SUPABASE_TEST_DB_URL is not set")
class SupabaseResumeRoundTripTests(unittest.TestCase):
    def setUp(self):
        self.user_id = str(uuid.uuid4())
        self.pool = asyncio.run(asyncpg.create_pool(dsn=TEST_DB_URL, min_size=1, max_size=2, statement_cache_size=0))
        self.previous_pool = database_module.pool
        database_module.pool = self.pool
        self.db = SupabaseDatabase(self.pool)

    def tearDown(self):
        try:
            asyncio.run(self.pool.execute("DELETE FROM jobsdeck_users WHERE id = $1", self.user_id))
        finally:
            database_module.pool = self.previous_pool
            asyncio.run(self.pool.close())

    def _read_resume(self):
        return asyncio.run(self.db.users.find_one({"_id": self.user_id}))

    def _store(self, resume):
        asyncio.run(
            self.db.users.update_one(
                {"_id": self.user_id},
                {"$set": {"resume": resume}},
            )
        )

    def test_upload_read_replace_delete_round_trip(self):
        asyncio.run(
            self.db.users.insert_one({"_id": self.user_id, "email": f"_it_{self.user_id}@example.com", "name": "IT"})
        )

        first = {
            "filename": "first.pdf",
            "storagePath": "resumes/it/first.pdf",
            "text": "Python.",
            "version": 1,
            "profile": {"technical_skills": ["python"]},
        }
        self._store(first)
        stored = self._read_resume()["resume"]
        self.assertEqual(stored["filename"], "first.pdf")
        self.assertEqual(stored["storagePath"], "resumes/it/first.pdf")
        self.assertEqual(stored["text"], "Python.")
        self.assertEqual(stored["version"], 1)
        self.assertEqual(stored["profile"], {"technical_skills": ["python"]})

        second = {**first, "filename": "second.pdf", "storagePath": "resumes/it/second.pdf", "version": 2}
        self._store(second)
        stored = self._read_resume()["resume"]
        self.assertEqual(stored["filename"], "second.pdf")
        self.assertEqual(stored["version"], 2)

        asyncio.run(self.db.users.update_one({"_id": self.user_id}, {"$unset": ["resume"]}))
        self.assertNotIn("resume", self._read_resume())


if __name__ == "__main__":
    unittest.main()
