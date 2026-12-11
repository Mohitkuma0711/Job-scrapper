from __future__ import annotations

import threading
import uuid
from typing import Any, Optional

from backend.database import DuplicateRecordError, InsertOneResult


def _split_path(path: str) -> list[str]:
    segments = [segment for segment in str(path).split(".") if segment]
    if not segments:
        raise ValueError(f"Invalid update path: {path!r}")
    return segments


def _unset_paths(update: dict) -> list[str]:
    unset = update.get("$unset") or {}
    return list(unset.keys()) if isinstance(unset, dict) else [str(path) for path in unset]


def _assign(document: dict, path: str, value) -> None:
    segments = _split_path(path)
    target = document
    for segment in segments[:-1]:
        child = target.get(segment)
        if not isinstance(child, dict):
            child = {}
            target[segment] = child
        target = child
    target[segments[-1]] = value


def _remove(document: dict, path: str) -> None:
    segments = _split_path(path)
    target = document
    for segment in segments[:-1]:
        target = target.get(segment)
        if not isinstance(target, dict):
            return
    target.pop(segments[-1], None)


def _apply_operators(document: dict, update: dict) -> dict:
    """Mirror the SQL: top-level keys replace wholesale, dotted keys set nested values, $unset removes paths."""
    top_level = {}
    nested = {}
    for path, value in update.get("$set", {}).items():
        target = nested if "." in str(path) else top_level
        target[path] = value
    merged = {**document, **top_level}
    for path, value in nested.items():
        _assign(merged, path, value)
    for path in _unset_paths(update):
        _remove(merged, path)
    return merged


class InMemoryQuery:
    def __init__(self, collection: "InMemoryCollection", filter_: Optional[dict] = None):
        self.collection = collection
        self.filter = filter_ or {}
        self.sort_key: Optional[str] = None
        self.sort_descending = True
        self._offset: int = 0

    def sort(self, key: str, direction: int = -1) -> "InMemoryQuery":
        self.sort_key = key
        self.sort_descending = direction < 0
        return self

    def skip(self, offset: int) -> "InMemoryQuery":
        self._offset = max(0, int(offset))
        return self

    async def to_list(self, length: Optional[int] = None) -> list[dict]:
        rows = [
            dict(document)
            for document in self.collection.records.values()
            if self.collection._matches(document, self.filter)
        ]
        rows.sort(
            key=lambda item: str(item.get(self.sort_key or "_id", "")),
            reverse=self.sort_descending,
        )
        sliced = rows[self._offset :]
        return sliced if length is None else sliced[: max(0, length)]


class InMemoryCollection:
    def __init__(self, database: "InMemoryDatabase", collection_name: str):
        self.database = database
        self.collection_name = collection_name

    @property
    def records(self) -> dict[str, dict]:
        return self.database.data[self.collection_name]

    def find(self, filter_: Optional[dict] = None) -> InMemoryQuery:
        return InMemoryQuery(self, filter_)

    async def find_one(self, filter_: Optional[dict] = None) -> Optional[dict]:
        rows = await InMemoryQuery(self, filter_).to_list(1)
        return rows[0] if rows else None

    async def insert_one(self, document: dict) -> InsertOneResult:
        stored = {**document, "_id": str(document.get("_id") or uuid.uuid4())}
        if self.collection_name == "users":
            email = str(stored.get("email", "")).strip().lower()
            if any(str(record.get("email", "")).lower() == email for record in self.records.values()):
                raise DuplicateRecordError("duplicate email")
            stored["email"] = email
        else:
            unique_field = "link" if self.collection_name == "jobs" else "jobLink"
            for record in self.records.values():
                if (
                    str(record.get("userId", "")) == str(stored.get("userId", ""))
                    and record.get(unique_field) == stored.get(unique_field)
                ):
                    raise DuplicateRecordError("duplicate owner and job key")
        self.records[stored["_id"]] = stored
        return InsertOneResult(inserted_id=stored["_id"])

    async def update_one(self, filter_: dict, update: dict) -> None:
        document = await self.find_one(filter_)
        if document is not None:
            self.records[document["_id"]] = _apply_operators(document, update)

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        with self.database._lock:
            document = next(
                (
                    record
                    for record in self.records.values()
                    if self._matches(record, filter_)
                ),
                None,
            )
            if document is None or any(document.get(key) != value for key, value in expected_data.items()):
                return False
            self.records[document["_id"]] = {**document, **updates}
            return True

    async def find_one_and_update(
        self,
        filter_: dict,
        update: dict,
        upsert: bool = False,
        return_document: Any = None,
    ) -> Optional[dict]:
        document = await self.find_one(filter_)
        if document is None:
            if not upsert:
                return None
            document = _apply_operators(
                {**{key: value for key, value in filter_.items() if key != "_id"}, **update.get("$setOnInsert", {})},
                update,
            )
            document_id = str(filter_.get("_id") or uuid.uuid4())
            self.records[document_id] = {**document, "_id": document_id}
            return dict(self.records[document_id])
        updated = _apply_operators(document, update)
        self.records[document["_id"]] = updated
        return dict(updated)

    @staticmethod
    def _matches(document: dict, filter_: dict) -> bool:
        return all(str(document.get(key)) == str(value) for key, value in filter_.items())


class InMemoryDatabase:
    def __init__(self):
        self.data = {"users": {}, "jobs": {}, "applications": {}}
        self._lock = threading.Lock()
        self.users = InMemoryCollection(self, "users")
        self.jobs = InMemoryCollection(self, "jobs")
        self.applications = InMemoryCollection(self, "applications")
