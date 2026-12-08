from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Optional

from google.api_core.exceptions import AlreadyExists
from google.api_core.exceptions import GoogleAPIError
from google.auth.exceptions import DefaultCredentialsError, GoogleAuthError
from google.cloud import firestore
from google.cloud.firestore_v1.base_query import FieldFilter
from google.cloud.firestore_v1.field_path import FieldPath

from backend.config import get_settings
from backend.firebase import firebase_credentials

database: Optional["FirestoreDatabase"] = None


class DuplicateRecordError(RuntimeError):
    pass


@dataclass
class InsertOneResult:
    inserted_id: str


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _serialize_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_serialize_value(item) for item in value]
    return value


def _stable_document_id(collection: str, values: tuple[str, ...]) -> str:
    source = "\0".join((collection, *values))
    return hashlib.sha256(source.encode("utf-8")).hexdigest()


class FirestoreQuery:
    def __init__(self, collection: "FirestoreCollection", filter_: Optional[dict] = None):
        self.collection = collection
        self.filter = filter_ or {}
        self.sort_key: Optional[str] = None
        self.sort_descending = True

    def sort(self, key: str, direction: int = -1) -> "FirestoreQuery":
        self.sort_key = key
        self.sort_descending = direction < 0
        return self

    async def to_list(self, length: Optional[int] = None) -> list[dict]:
        return await asyncio.to_thread(self._to_list_sync, length)

    def _to_list_sync(self, length: Optional[int]) -> list[dict]:
        if length is not None and length <= 0:
            return []

        query = self.collection._build_query(self.filter)
        sort_field = self.sort_key or FieldPath.document_id()
        direction = (
            firestore.Query.DESCENDING
            if self.sort_descending
            else firestore.Query.ASCENDING
        )
        query = query.order_by(sort_field, direction=direction)
        if length is not None:
            query = query.limit(length)
        documents = []
        for item in query.stream():
            document = self.collection._snapshot_to_document(item)
            if document is not None:
                documents.append(document)
        return documents


class FirestoreCollection:
    _UNIQUE_FIELDS = {
        "users": (
            ("email", "user_email_index"),
            ("googleSub", "google_identity_index"),
        ),
    }

    def __init__(self, client: firestore.Client, collection_name: str):
        self.client = client
        self.collection_name = collection_name
        self.reference = client.collection(collection_name)

    def find(self, filter_: Optional[dict] = None) -> FirestoreQuery:
        return FirestoreQuery(self, filter_)

    async def insert_one(self, document: dict) -> InsertOneResult:
        stored_document = dict(document)
        if self.collection_name == "users" and stored_document.get("email"):
            stored_document["email"] = str(stored_document["email"]).strip().lower()
        document_id = self._document_id(stored_document)
        reference = self.reference.document(document_id)
        payload = self._storage_payload(stored_document)

        try:
            await asyncio.to_thread(self._insert_sync, reference, payload)
        except AlreadyExists as exc:
            raise DuplicateRecordError("A record with the same unique key already exists.") from exc

        return InsertOneResult(inserted_id=document_id)

    def _insert_sync(self, reference, payload: dict) -> None:
        if self.collection_name != "users":
            reference.create(payload)
            return

        def create_user(transaction):
            self._write_user_indexes(transaction, reference.id, None, payload)
            transaction.create(reference, payload)

        self._run_transaction(create_user)

    async def find_one(self, filter_: Optional[dict] = None) -> Optional[dict]:
        return await asyncio.to_thread(self._find_one_sync, filter_ or {})

    def _find_one_sync(self, filter_: dict) -> Optional[dict]:
        indexed_id = self._indexed_user_id(filter_)
        if indexed_id:
            snapshot = self.reference.document(indexed_id).get()
            document = self._snapshot_to_document(snapshot)
            if document and self._matches(document, filter_):
                return document

        if "_id" in filter_:
            snapshot = self.reference.document(str(filter_["_id"])).get()
            document = self._snapshot_to_document(snapshot)
            return document if document and self._matches(document, filter_) else None

        query = self._build_query(filter_).limit(1)
        snapshot = next(query.stream(), None)
        return self._snapshot_to_document(snapshot) if snapshot else None

    async def update_one(self, filter_: dict, update: dict) -> None:
        await asyncio.to_thread(self._update_one_sync, filter_, update.get("$set", {}))

    def _update_one_sync(self, filter_: dict, updates: dict) -> None:
        def update_record(transaction):
            reference, snapshot = self._find_reference_in_transaction(transaction, filter_)
            if snapshot is None or not snapshot.exists:
                return

            current = self._snapshot_to_document(snapshot)
            if current is None:
                return
            if not self._matches(current, filter_):
                return

            merged = {**current, **_serialize_value(updates)}
            if self.collection_name == "users":
                merged["email"] = str(merged.get("email", "")).strip().lower()
                self._write_user_indexes(transaction, reference.id, current, merged)
            transaction.set(reference, self._storage_payload(merged))

        self._run_transaction(update_record)

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        return await asyncio.to_thread(
            self._update_one_if_sync,
            filter_,
            expected_data,
            updates,
        )

    def _update_one_if_sync(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        def update_record(transaction):
            reference, snapshot = self._find_reference_in_transaction(transaction, filter_)
            if snapshot is None or not snapshot.exists:
                return False

            current = self._snapshot_to_document(snapshot)
            if current is None:
                return False
            if not self._matches(current, filter_) or any(
                current.get(key) != value for key, value in expected_data.items()
            ):
                return False

            merged = {**current, **_serialize_value(updates)}
            if self.collection_name == "users":
                merged["email"] = str(merged.get("email", "")).strip().lower()
                self._write_user_indexes(transaction, reference.id, current, merged)
            transaction.set(reference, self._storage_payload(merged))
            return True

        return self._run_transaction(update_record)

    async def find_one_and_update(
        self,
        filter_: dict,
        update: dict,
        upsert: bool = False,
        return_document: Any = None,
    ) -> Optional[dict]:
        return await asyncio.to_thread(
            self._find_one_and_update_sync,
            filter_,
            update,
            upsert,
        )

    def _find_one_and_update_sync(self, filter_: dict, update: dict, upsert: bool) -> Optional[dict]:
        def update_record(transaction):
            reference = self._reference_for_unique_filter(filter_)
            snapshot = reference.get(transaction=transaction) if reference else None
            if snapshot is not None and not snapshot.exists:
                matches = list(self._build_query(filter_).limit(1).stream(transaction=transaction))
                snapshot = matches[0] if matches else None
                if snapshot is not None:
                    reference = snapshot.reference
            if reference is None:
                query = self._build_query(filter_).limit(1)
                matches = list(query.stream(transaction=transaction))
                snapshot = matches[0] if matches else None
                reference = snapshot.reference if snapshot else None

            if snapshot is not None and snapshot.exists:
                current = self._snapshot_to_document(snapshot)
                if current is None:
                    return None
                if not self._matches(current, filter_):
                    return None
                merged = {**current, **_serialize_value(update.get("$set", {}))}
                result_id = reference.id
            elif upsert:
                merged = {
                    key: value
                    for key, value in filter_.items()
                    if key != "_id"
                }
                merged.update(_serialize_value(update.get("$setOnInsert", {})))
                merged.update(_serialize_value(update.get("$set", {})))
                result_id = str(filter_.get("_id") or self._document_id(merged))
                reference = self.reference.document(result_id)
            else:
                return None

            if self.collection_name == "users":
                merged["email"] = str(merged.get("email", "")).strip().lower()
                self._write_user_indexes(
                    transaction,
                    result_id,
                    self._snapshot_to_document(snapshot) if snapshot and snapshot.exists else None,
                    merged,
                )
            transaction.set(reference, self._storage_payload(merged))
            return {**merged, "_id": result_id}

        try:
            return self._run_transaction(update_record)
        except AlreadyExists as exc:
            raise DuplicateRecordError("A record with the same unique key already exists.") from exc

    def _find_reference_in_transaction(self, transaction, filter_: dict):
        if "_id" in filter_:
            reference = self.reference.document(str(filter_["_id"]))
            return reference, reference.get(transaction=transaction)

        query = self._build_query(filter_).limit(1)
        matches = list(query.stream(transaction=transaction))
        if not matches:
            return None, None
        return matches[0].reference, matches[0]

    def _build_query(self, filter_: dict):
        query = self.reference
        for field, value in filter_.items():
            path = FieldPath.document_id() if field == "_id" else field
            query = query.where(filter=FieldFilter(path, "==", _serialize_value(value)))
        return query

    def _indexed_user_id(self, filter_: dict) -> Optional[str]:
        if self.collection_name != "users":
            return None
        if filter_.get("email"):
            index_name, value = "user_email_index", str(filter_["email"]).strip().lower()
        elif filter_.get("googleSub"):
            index_name, value = "google_identity_index", str(filter_["googleSub"])
        else:
            return None

        index_snapshot = self.client.collection(index_name).document(
            self._index_document_id(value)
        ).get()
        if not index_snapshot.exists:
            return None
        return str((index_snapshot.to_dict() or {}).get("userId") or "")

    def _write_user_indexes(self, transaction, document_id: str, previous: Optional[dict], updated: dict) -> None:
        changes = []
        for field, collection_name in self._UNIQUE_FIELDS.get(self.collection_name, ()):
            previous_value = self._index_value(field, (previous or {}).get(field))
            updated_value = self._index_value(field, updated.get(field))
            if not previous_value and not updated_value:
                continue

            if previous_value == updated_value:
                updated_reference = self.client.collection(collection_name).document(
                    self._index_document_id(updated_value)
                )
                updated_snapshot = updated_reference.get(transaction=transaction)
                if updated_snapshot.exists:
                    if (updated_snapshot.to_dict() or {}).get("userId") != document_id:
                        raise DuplicateRecordError(f"A user with this {field} already exists.")
                    continue
                matches = list(
                    self.reference.where(
                        filter=FieldFilter(field, "==", updated_value)
                    ).limit(1).stream(transaction=transaction)
                )
                if matches and matches[0].id != document_id:
                    raise DuplicateRecordError(f"A user with this {field} already exists.")
                changes.append((None, None, updated_reference, updated_value))
                continue

            previous_reference = (
                self.client.collection(collection_name).document(self._index_document_id(previous_value))
                if previous_value
                else None
            )
            updated_reference = (
                self.client.collection(collection_name).document(self._index_document_id(updated_value))
                if updated_value
                else None
            )
            previous_snapshot = (
                previous_reference.get(transaction=transaction)
                if previous_reference is not None
                else None
            )
            updated_snapshot = (
                updated_reference.get(transaction=transaction)
                if updated_reference is not None
                else None
            )
            if (
                updated_snapshot is not None
                and updated_snapshot.exists
                and (updated_snapshot.to_dict() or {}).get("userId") != document_id
            ):
                raise DuplicateRecordError(f"A user with this {field} already exists.")
            if updated_value and (updated_snapshot is None or not updated_snapshot.exists):
                matches = list(
                    self.reference.where(
                        filter=FieldFilter(field, "==", updated_value)
                    ).limit(1).stream(transaction=transaction)
                )
                if matches and matches[0].id != document_id:
                    raise DuplicateRecordError(f"A user with this {field} already exists.")
            changes.append(
                (previous_reference, previous_snapshot, updated_reference, updated_value)
            )

        for previous_reference, previous_snapshot, updated_reference, updated_value in changes:
            if (
                previous_reference is not None
                and previous_snapshot is not None
                and previous_snapshot.exists
                and (previous_snapshot.to_dict() or {}).get("userId") == document_id
            ):
                transaction.delete(previous_reference)
            if updated_reference is not None:
                transaction.set(updated_reference, {"userId": document_id, "value": updated_value})

    def _document_id(self, document: dict) -> str:
        if document.get("_id"):
            return str(document["_id"])
        if self.collection_name == "jobs" and document.get("userId") and document.get("link"):
            return _stable_document_id(
                self.collection_name,
                (str(document["userId"]), str(document["link"])),
            )
        if self.collection_name == "applications" and document.get("userId") and document.get("jobLink"):
            return _stable_document_id(
                self.collection_name,
                (str(document["userId"]), str(document["jobLink"])),
            )
        return str(uuid.uuid4())

    def _reference_for_unique_filter(self, filter_: dict):
        if self.collection_name == "jobs" and filter_.get("userId") and filter_.get("link"):
            document_id = _stable_document_id(
                self.collection_name,
                (str(filter_["userId"]), str(filter_["link"])),
            )
            return self.reference.document(document_id)
        if self.collection_name == "applications" and filter_.get("userId") and filter_.get("jobLink"):
            document_id = _stable_document_id(
                self.collection_name,
                (str(filter_["userId"]), str(filter_["jobLink"])),
            )
            return self.reference.document(document_id)
        if filter_.get("_id"):
            return self.reference.document(str(filter_["_id"]))
        return None

    @staticmethod
    def _index_value(field: str, value: Any) -> Optional[str]:
        if value is None or value == "":
            return None
        return str(value).strip().lower() if field == "email" else str(value)

    @staticmethod
    def _index_document_id(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    @staticmethod
    def _storage_payload(document: dict) -> dict:
        return _serialize_value({key: value for key, value in document.items() if key != "_id"})

    @staticmethod
    def _snapshot_to_document(snapshot) -> Optional[dict]:
        if snapshot is None or not snapshot.exists:
            return None
        return {**(snapshot.to_dict() or {}), "_id": snapshot.id}

    @staticmethod
    def _matches(document: dict, filter_: dict) -> bool:
        return all(
            str(document.get(key)) == str(value)
            for key, value in filter_.items()
        )

    def _run_transaction(self, callback):
        transaction = self.client.transaction()
        return firestore.transactional(callback)(transaction)


class FirestoreDatabase:
    def __init__(self, client: firestore.Client):
        self.client = client
        self.users = FirestoreCollection(client, "users")
        self.jobs = FirestoreCollection(client, "jobs")
        self.applications = FirestoreCollection(client, "applications")


def _create_firestore_client() -> firestore.Client:
    settings = get_settings()
    project_id = settings.firebase_project_id
    if not project_id:
        raise RuntimeError("Missing FIREBASE_PROJECT_ID. Configure your Firebase project before starting the API.")

    try:
        return firestore.Client(
            project=project_id,
            credentials=firebase_credentials("FIRESTORE_EMULATOR_HOST"),
        )
    except DefaultCredentialsError as exc:
        raise RuntimeError(
            "Firestore credentials are unavailable. Set FIREBASE_SERVICE_ACCOUNT_JSON, "
            "configure Application Default Credentials, or use the Firestore emulator."
        ) from exc


async def connect_to_database() -> FirestoreDatabase:
    global database
    if database is not None:
        return database

    client = await asyncio.to_thread(_create_firestore_client)
    try:
        await asyncio.to_thread(client.collection("_system").document("health").get)
    except (GoogleAPIError, GoogleAuthError) as exc:
        await asyncio.to_thread(client.close)
        raise RuntimeError("Could not connect to Firebase Firestore. Check the project and service account.") from exc
    database = FirestoreDatabase(client)
    return database


async def close_database_connection() -> None:
    global database
    if database is not None:
        await asyncio.to_thread(database.client.close)
    database = None


def get_database() -> FirestoreDatabase:
    if database is None:
        raise RuntimeError("Firestore is not connected. Start the FastAPI app before using the database.")
    return database
