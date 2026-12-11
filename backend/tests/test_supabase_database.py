import asyncio
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import asyncpg

import backend.database as database_module
from backend.database import DuplicateRecordError, SupabaseCollection, _schema_statements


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

    def test_database_requires_supabase_connection_without_local_fallback(self):
        with patch(
            "backend.database.get_settings",
            return_value=SimpleNamespace(supabase_db_url=None),
        ):
            with self.assertRaisesRegex(RuntimeError, "SUPABASE_DB_URL"):
                asyncio.run(database_module.connect_to_database())

    def test_schema_is_split_into_independent_statements(self):
        statements = _schema_statements("CREATE TABLE test (id int); CREATE INDEX test_idx ON test (id);")

        self.assertEqual(
            statements,
            ["CREATE TABLE test (id int)", "CREATE INDEX test_idx ON test (id)"],
        )


if __name__ == "__main__":
    unittest.main()
