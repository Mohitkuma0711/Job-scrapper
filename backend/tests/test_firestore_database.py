import asyncio
import unittest
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from google.api_core.exceptions import AlreadyExists, Forbidden

import backend.database as database_module
from backend.database import DuplicateRecordError, FirestoreCollection
from backend.storage import ResumeStorageError, upload_resume_file


class FakeSnapshot:
    def __init__(self, reference, data):
        self.reference = reference
        self.id = reference.id
        self.exists = data is not None
        self._data = deepcopy(data)

    def to_dict(self):
        return deepcopy(self._data)


class FakeDocumentReference:
    def __init__(self, client, collection_name, document_id):
        self.client = client
        self.collection_name = collection_name
        self.id = document_id

    def get(self, transaction=None):
        data = self.client.data[self.collection_name].get(self.id)
        return FakeSnapshot(self, data)

    def create(self, data):
        if self.id in self.client.data[self.collection_name]:
            raise AlreadyExists("Document already exists.")
        self.client.data[self.collection_name][self.id] = deepcopy(data)


class FakeTransaction:
    def create(self, reference, data):
        reference.create(data)

    def set(self, reference, data):
        reference.client.data[reference.collection_name][reference.id] = deepcopy(data)

    def delete(self, reference):
        reference.client.data[reference.collection_name].pop(reference.id, None)


class FakeQuery:
    def __init__(self, client, collection_name, filters=None, sort=None):
        self.client = client
        self.collection_name = collection_name
        self.filters = list(filters or [])
        self.sort = sort
        self.max_results = None

    def where(self, *, filter):
        return FakeQuery(
            self.client,
            self.collection_name,
            [*self.filters, filter],
            self.sort,
        )

    def order_by(self, field, direction):
        query = FakeQuery(
            self.client,
            self.collection_name,
            self.filters,
            (str(field), direction),
        )
        query.max_results = self.max_results
        return query

    def limit(self, count):
        query = FakeQuery(self.client, self.collection_name, self.filters, self.sort)
        query.max_results = count
        return query

    def stream(self, transaction=None):
        rows = []
        for document_id, data in self.client.data[self.collection_name].items():
            if all(
                (
                    document_id if item.field_path == "__name__" else data.get(item.field_path)
                )
                == item.value
                for item in self.filters
            ):
                reference = FakeDocumentReference(self.client, self.collection_name, document_id)
                rows.append(FakeSnapshot(reference, data))

        if self.sort:
            field, direction = self.sort
            rows.sort(
                key=lambda snapshot: str(
                    snapshot.id if field == "__name__" else (snapshot.to_dict() or {}).get(field, "")
                ),
                reverse=direction == "DESCENDING",
            )
        return iter(rows[: self.max_results] if self.max_results is not None else rows)


class FakeCollectionReference(FakeQuery):
    def __init__(self, client, collection_name):
        super().__init__(client, collection_name)

    def document(self, document_id):
        return FakeDocumentReference(self.client, self.collection_name, str(document_id))


class FakeFirestoreClient:
    def __init__(self):
        self.data = {}

    def collection(self, collection_name):
        self.data.setdefault(collection_name, {})
        return FakeCollectionReference(self, collection_name)


class TestFirestoreCollection(FirestoreCollection):
    def _run_transaction(self, callback):
        return callback(FakeTransaction())


class FirestoreDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.client = FakeFirestoreClient()

    def collection(self, name):
        return TestFirestoreCollection(self.client, name)

    def test_firestore_project_is_required_without_a_local_database_fallback(self):
        with patch(
            "backend.database.get_settings",
            return_value=SimpleNamespace(firebase_project_id=None),
        ):
            with self.assertRaisesRegex(RuntimeError, "FIREBASE_PROJECT_ID"):
                database_module._create_firestore_client()

    def test_user_email_is_unique_and_case_insensitive(self):
        users = self.collection("users")
        asyncio.run(users.insert_one({"email": "Person@Example.com", "name": "Candidate"}))

        with self.assertRaises(DuplicateRecordError):
            asyncio.run(users.insert_one({"email": "person@example.com", "name": "Another"}))

        user = asyncio.run(users.find_one({"email": "person@example.com"}))
        self.assertEqual(user["name"], "Candidate")
        self.assertEqual(user["email"], "person@example.com")

    def test_conditional_update_only_applies_once_for_expected_state(self):
        applications = self.collection("applications")
        application_id = asyncio.run(
            applications.insert_one(
                {"userId": "user-1", "jobLink": "https://example.com/job", "status": "READY"}
            )
        ).inserted_id

        first_update = asyncio.run(
            applications.update_one_if(
                {"_id": application_id, "userId": "user-1"},
                {"status": "READY"},
                {"status": "SUBMITTING"},
            )
        )
        duplicate_update = asyncio.run(
            applications.update_one_if(
                {"_id": application_id, "userId": "user-1"},
                {"status": "READY"},
                {"status": "SUBMITTING"},
            )
        )

        self.assertTrue(first_update)
        self.assertFalse(duplicate_update)
        self.assertEqual(asyncio.run(applications.find_one({"_id": application_id}))["status"], "SUBMITTING")

    def test_unique_job_upsert_reuses_document_id(self):
        jobs = self.collection("jobs")
        query = {"userId": "user-1", "link": "https://example.com/job"}
        first = asyncio.run(
            jobs.find_one_and_update(query, {"$set": {"title": "Engineer"}}, upsert=True)
        )
        second = asyncio.run(
            jobs.find_one_and_update(query, {"$set": {"title": "Senior Engineer"}}, upsert=True)
        )

        self.assertEqual(first["_id"], second["_id"])
        self.assertEqual(len(asyncio.run(jobs.find({"userId": "user-1"}).to_list())), 1)
        self.assertEqual(second["title"], "Senior Engineer")

    @patch("backend.storage.firebase_credentials", return_value=None)
    @patch("backend.storage.get_settings")
    @patch("backend.storage.storage.Client")
    def test_resume_file_upload_uses_private_bucket_and_safe_object_path(
        self,
        client_factory,
        get_settings,
        _credentials,
    ):
        get_settings.return_value = SimpleNamespace(
            firebase_project_id="jobsdeck-test",
            firebase_storage_bucket="jobsdeck-test.appspot.com",
        )
        client = client_factory.return_value
        blob = client.bucket.return_value.blob.return_value

        object_name = upload_resume_file(
            "user-1",
            "../candidate.pdf",
            "application/pdf",
            b"%PDF-test",
        )

        self.assertTrue(object_name.startswith("resumes/user-1/"))
        self.assertTrue(object_name.endswith("/candidate.pdf"))
        blob.upload_from_string.assert_called_once_with(
            b"%PDF-test",
            content_type="application/pdf",
            if_generation_match=0,
            timeout=30,
        )

    @patch("backend.storage.firebase_credentials", return_value=None)
    @patch("backend.storage.get_settings")
    @patch("backend.storage.storage.Client", side_effect=Forbidden("permission denied"))
    def test_resume_storage_failure_logs_only_exception_type_and_status(
        self,
        _client_factory,
        get_settings,
        _credentials,
    ):
        get_settings.return_value = SimpleNamespace(
            firebase_project_id="jobsdeck-test",
            firebase_storage_bucket="jobsdeck-test.appspot.com",
        )

        with self.assertLogs("backend.storage", level="ERROR") as captured:
            with self.assertRaises(ResumeStorageError):
                upload_resume_file("user-1", "candidate.pdf", "application/pdf", b"%PDF-test")

        self.assertIn("type=Forbidden", captured.output[0])
        self.assertIn("status=403", captured.output[0])
        self.assertNotIn("permission denied", captured.output[0])


if __name__ == "__main__":
    unittest.main()
