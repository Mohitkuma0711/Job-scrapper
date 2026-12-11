import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import asyncpg

import backend.database as database_module
from backend.database import DuplicateRecordError, SupabaseCollection


class FakeConnection:
    def __init__(self):
        self.executed = []
        self.fetchrow_result = {"id": "application-1"}

    async def execute(self, query, *params):
        self.executed.append((query, params))

    async def fetchrow(self, query, *params):
        self.executed.append((query, params))
        return self.fetchrow_result

    async def fetch(self, query, *params):
        self.executed.append((query, params))
        return []


class FakeAcquire:
    def __init__(self, connection):
        self.connection = connection

    async def __aenter__(self):
        return self.connection

    async def __aexit__(self, *_):
        return None


class FakePool:
    def __init__(self, connection):
        self.connection = connection

    def acquire(self):
        return FakeAcquire(self.connection)


class SupabaseDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.connection = FakeConnection()
        self.previous_pool = database_module.pool
        database_module.pool = FakePool(self.connection)

    def tearDown(self):
        database_module.pool = self.previous_pool

    def test_update_one_unsets_and_sets_nested_paths(self):
        asyncio.run(
            SupabaseCollection("users").update_one(
                {"_id": "user-1"},
                {"$set": {"resume": {"filename": "a.pdf"}, "resume.version": 2}, "$unset": ["resume.storagePath"]},
            )
        )

        query, params = self.connection.executed[0]
        self.assertIn("data = data || $2::jsonb", query)
        self.assertIn("jsonb_set(data, $3::text[], $4::jsonb, true)", query)
        self.assertIn("data = data #- $5::text[]", query)
        self.assertEqual(json.loads(params[1]), {"resume": {"filename": "a.pdf"}})
        self.assertEqual(params[2], ["resume", "version"])
        self.assertEqual(json.loads(params[3]), 2)
        self.assertEqual(params[4], ["resume", "storagePath"])

    def test_update_one_with_nothing_to_set_still_builds_valid_clause(self):
        asyncio.run(SupabaseCollection("users").update_one({"_id": "user-1"}, {"$set": {}, "$unset": ["resume.text"]}))

        query, params = self.connection.executed[0]
        self.assertIn("data = data || $2::jsonb", query)
        self.assertIn("data = data #- $3::text[]", query)
        self.assertEqual(json.loads(params[1]), {})
        self.assertEqual(params[2], ["resume", "text"])

    def test_user_insert_uses_supabase_user_id_and_normalized_email(self):
        result = asyncio.run(
            SupabaseCollection("users").insert_one(
                {"_id": "supabase-user-id", "email": "Person@Example.com", "name": "Applicant"}
            )
        )

        query, params = self.connection.executed[0]
        self.assertIn("INSERT INTO jobsdeck_users", query)
        self.assertEqual(result.inserted_id, "supabase-user-id")
        self.assertEqual(params[0], "supabase-user-id")
        self.assertEqual(params[1], "person@example.com")
        self.assertEqual(json.loads(params[2])["_id"], "supabase-user-id")

    def test_duplicate_user_insert_is_reported_as_duplicate_record(self):
        async def raise_unique_violation(query, *params):
            raise asyncpg.UniqueViolationError("duplicate key")

        self.connection.execute = raise_unique_violation
        with self.assertRaises(DuplicateRecordError):
            asyncio.run(
                SupabaseCollection("users").insert_one(
                    {"_id": "supabase-user-id", "email": "person@example.com"}
                )
            )

    def test_json_filters_are_parameterized(self):
        collection = SupabaseCollection("applications")
        where_clause, params = collection._where_clause(
            {"userId": "uid-1", "status": "READY' OR true --"}
        )

        self.assertEqual(
            where_clause,
            "WHERE user_id = $1 AND data ->> $2 = $3",
        )
        self.assertEqual(params, ["uid-1", "status", "READY' OR true --"])

    def test_conditional_update_is_atomic_and_owner_scoped(self):
        result = asyncio.run(
            SupabaseCollection("applications").update_one_if(
                {"_id": "application-1", "userId": "uid-1"},
                {"status": "READY"},
                {"status": "SUBMITTING", "updatedAt": "2025-01-01T00:00:00+00:00"},
            )
        )

        query, params = self.connection.executed[0]
        self.assertTrue(result)
        self.assertIn("UPDATE jobsdeck_applications", query)
        self.assertIn("data @> jsonb_build_object($3::text, $4::jsonb)", query)
        self.assertEqual(params[0:2], ("application-1", "uid-1"))
        self.assertEqual(params[2], "status")
        self.assertEqual(json.loads(params[3]), "READY")

    def test_update_one_uses_atomic_jsonb_merge(self):
        asyncio.run(
            SupabaseCollection("users").update_one(
                {"_id": "user-1"},
                {"$set": {"name": "Updated Name"}},
            )
        )

        self.assertEqual(len(self.connection.executed), 1)
        query, params = self.connection.executed[0]
        self.assertIn("UPDATE jobsdeck_users SET data = data || $2::jsonb", query)
        self.assertEqual(params[0], "user-1")
        self.assertEqual(json.loads(params[1]), {"name": "Updated Name"})

    def test_concurrent_updates_to_different_fields_both_persist(self):
        stored_row = {
            "id": "user-1",
            "email": "person@example.com",
            "data": {"_id": "user-1", "email": "person@example.com", "name": "Original"},
        }

        class MergingConnection(FakeConnection):
            async def execute(self, query, *params):
                await asyncio.sleep(0)
                self.executed.append((query, params))
                if query.startswith("UPDATE ") and "data = data ||" in query:
                    patch_data = json.loads(params[1])
                    stored_row["data"] = {**stored_row["data"], **patch_data}

            async def fetchrow(self, query, *params):
                await asyncio.sleep(0)
                self.executed.append((query, params))
                if query.startswith("UPDATE ") and "data = data ||" in query:
                    patch_data = json.loads(params[1])
                    stored_row["data"] = {**stored_row["data"], **patch_data}
                    return dict(stored_row)
                return None

        merging = MergingConnection()
        database_module.pool = FakePool(merging)

        async def run_concurrent():
            collection = SupabaseCollection("users")
            await asyncio.gather(
                collection.update_one({"_id": "user-1"}, {"$set": {"fieldA": "alpha"}}),
                collection.find_one_and_update({"_id": "user-1"}, {"$set": {"fieldB": "beta"}}),
            )

        asyncio.run(run_concurrent())
        self.assertEqual(stored_row["data"]["fieldA"], "alpha")
        self.assertEqual(stored_row["data"]["fieldB"], "beta")
        self.assertEqual(stored_row["data"]["name"], "Original")
        self.assertTrue(all(q.startswith("UPDATE ") for q, _ in merging.executed))

    def test_database_requires_supabase_connection_without_local_fallback(self):
        with patch(
            "backend.database.get_settings",
            return_value=SimpleNamespace(supabase_db_url=None),
        ):
            with self.assertRaisesRegex(RuntimeError, "SUPABASE_DB_URL"):
                asyncio.run(database_module.connect_to_database())

if __name__ == "__main__":
    unittest.main()
