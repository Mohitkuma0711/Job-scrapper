import asyncio
import unittest

from backend.testing.in_memory_database import InMemoryDatabase, InMemoryCollection


class InMemoryUpdateSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.database = InMemoryDatabase()
        self.users = InMemoryCollection(self.database, "users")

    def _stored(self, user_id="user-1"):
        return asyncio.run(self.users.find_one({"_id": user_id}))

    def test_set_replaces_top_level_object_wholesale(self):
        asyncio.run(
            self.users.insert_one(
                {
                    "_id": "user-1",
                    "resume": {"filename": "old.pdf", "text": "old", "version": 1, "storagePath": "p/old.pdf"},
                }
            )
        )

        asyncio.run(
            self.users.update_one(
                {"_id": "user-1"},
                {"$set": {"resume": {"filename": "new.pdf", "text": "new", "version": 2}}},
            )
        )

        resume = self._stored()["resume"]
        self.assertEqual(resume, {"filename": "new.pdf", "text": "new", "version": 2})
        self.assertNotIn("storagePath", resume)

    def test_unset_removes_top_level_and_nested_paths(self):
        asyncio.run(
            self.users.insert_one(
                {
                    "_id": "user-1",
                    "resume": {"filename": "a.pdf", "storagePath": "p/a.pdf"},
                    "legacyField": True,
                }
            )
        )

        asyncio.run(self.users.update_one({"_id": "user-1"}, {"$unset": {"resume.storagePath": "", "legacyField": ""}}))
        stored = self._stored()
        self.assertEqual(stored["resume"], {"filename": "a.pdf"})
        self.assertNotIn("legacyField", stored)

    def test_dotted_set_writes_nested_path_without_clobbering_siblings(self):
        asyncio.run(self.users.insert_one({"_id": "user-1", "resume": {"filename": "a.pdf", "version": 1}}))

        asyncio.run(self.users.update_one({"_id": "user-1"}, {"$set": {"resume.version": 2}}))

        self.assertEqual(self._stored()["resume"], {"filename": "a.pdf", "version": 2})

    def test_find_one_and_update_upserts_when_no_document_matches(self):
        result = asyncio.run(
            self.users.find_one_and_update(
                {"_id": "user-2"},
                {"$set": {"resume": {"filename": "a.pdf"}}},
                upsert=True,
            )
        )

        self.assertEqual(result["_id"], "user-2")
        self.assertEqual(self._stored("user-2")["resume"], {"filename": "a.pdf"})


if __name__ == "__main__":
    unittest.main()
