from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Optional

import asyncpg

from backend.config import get_settings

pool: Optional[asyncpg.Pool] = None
database: Optional["SupabaseDatabase"] = None

_TABLES = {
    "users": "jobsdeck_users",
    "jobs": "jobsdeck_jobs",
    "applications": "jobsdeck_applications",
}
_COLUMNS = {
    "_id": "id",
    "id": "id",
    "userId": "user_id",
    "email": "email",
    "link": "link",
    "jobLink": "job_link",
    "createdAt": "created_at",
    "updatedAt": "updated_at",
    "appliedAt": "applied_at",
}
_SORTABLE_JSON_FIELDS = {"status", "name", "company", "title"}


class DuplicateRecordError(RuntimeError):
    pass


@dataclass
class InsertOneResult:
    inserted_id: str


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _serialize_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_serialize_value(item) for item in value]
    return value


def _coerce_datetime(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
    if isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return None


def _json_payload(document: dict) -> str:
    return json.dumps(_serialize_value(document), ensure_ascii=False)


def _unset_paths(update: dict) -> list[str]:
    unset = update.get("$unset") or {}
    return list(unset.keys()) if isinstance(unset, dict) else [str(path) for path in unset]


class AsyncQuery:
    def __init__(self, collection: "SupabaseCollection", filter_: Optional[dict] = None):
        self.collection = collection
        self.filter = filter_ or {}
        self.sort_key: Optional[str] = None
        self.sort_descending = True
        self._offset: int = 0

    def sort(self, key: str, direction: int = -1) -> "AsyncQuery":
        self.sort_key = key
        self.sort_descending = direction < 0
        return self

    def skip(self, offset: int) -> "AsyncQuery":
        self._offset = max(0, int(offset))
        return self

    async def to_list(self, length: Optional[int] = None) -> list[dict]:
        rows = await self.collection._select_rows(
            filter_=self.filter,
            sort_key=self.sort_key,
            sort_descending=self.sort_descending,
            limit=length,
            offset=self._offset,
        )
        return [self.collection._row_to_document(row) for row in rows]


class SupabaseCollection:
    def __init__(self, collection_name: str):
        if collection_name not in _TABLES:
            raise ValueError(f"Unknown database collection: {collection_name}")
        self.collection_name = collection_name
        self.table_name = _TABLES[collection_name]

    def find(self, filter_: Optional[dict] = None) -> AsyncQuery:
        return AsyncQuery(self, filter_)

    async def create_index(self, *args, **kwargs) -> None:
        return None

    async def insert_one(self, document: dict) -> InsertOneResult:
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")

        row_id = str(document.get("_id") or uuid.uuid4())
        stored = {**_serialize_value(document), "_id": row_id}
        try:
            async with pool.acquire() as connection:
                if self.collection_name == "users":
                    email = str(stored.get("email", "")).strip().lower()
                    if not email:
                        raise ValueError("A user record must have an email address.")
                    await connection.execute(
                        f"""
                        INSERT INTO {self.table_name} (id, email, data)
                        VALUES ($1, $2, $3::jsonb)
                        """,
                        row_id,
                        email,
                        _json_payload(stored),
                    )
                elif self.collection_name == "jobs":
                    await connection.execute(
                        f"""
                        INSERT INTO {self.table_name} (id, user_id, link, created_at, updated_at, data)
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        """,
                        row_id,
                        str(stored.get("userId", "")),
                        str(stored.get("link", "")),
                        _coerce_datetime(stored.get("createdAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(stored.get("updatedAt")) or datetime.now(timezone.utc),
                        _json_payload(stored),
                    )
                else:
                    await connection.execute(
                        f"""
                        INSERT INTO {self.table_name} (id, user_id, job_link, applied_at, updated_at, data)
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        """,
                        row_id,
                        str(stored.get("userId", "")),
                        str(stored.get("jobLink", "")),
                        _coerce_datetime(stored.get("appliedAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(stored.get("updatedAt")) or datetime.now(timezone.utc),
                        _json_payload(stored),
                    )
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateRecordError("A record with the same unique key already exists.") from exc

        return InsertOneResult(inserted_id=row_id)

    async def find_one(self, filter_: Optional[dict] = None) -> Optional[dict]:
        rows = await self._select_rows(filter_=filter_, limit=1)
        return self._row_to_document(rows[0]) if rows else None

    @staticmethod
    def _split_path(path: str) -> list[str]:
        segments = [segment for segment in str(path).split(".") if segment]
        if not segments:
            raise ValueError(f"Invalid update path: {path!r}")
        return segments

    def _build_update_set_clause(self, updates: dict, params: list[Any]) -> str:
        # jsonb || is shallow: a top-level key replaces whatever was stored under it.
        serialized = _serialize_value(updates)
        top_level = {key: value for key, value in serialized.items() if "." not in key}
        nested = {key: value for key, value in serialized.items() if "." in key}
        params.append(json.dumps(top_level, ensure_ascii=False))
        assignments = [f"data = data || ${len(params)}::jsonb"]
        if nested:
            for path, value in nested.items():
                segments = self._split_path(path)
                params.extend((segments, json.dumps(_serialize_value(value), ensure_ascii=False)))
                assignments.append(
                    f"data = jsonb_set(data, ${len(params) - 1}::text[], ${len(params)}::jsonb, true)"
                )

        if self.collection_name == "users":
            if "email" in serialized:
                params.append(str(serialized.get("email", "")).strip().lower())
                assignments.append(f"email = ${len(params)}")
        elif self.collection_name == "jobs":
            if "userId" in serialized:
                params.append(str(serialized.get("userId", "")))
                assignments.append(f"user_id = ${len(params)}")
            if "link" in serialized:
                params.append(str(serialized.get("link", "")))
                assignments.append(f"link = ${len(params)}")
            if "createdAt" in serialized:
                params.append(_coerce_datetime(serialized.get("createdAt")) or datetime.now(timezone.utc))
                assignments.append(f"created_at = ${len(params)}")
            params.append(_coerce_datetime(serialized.get("updatedAt")) or datetime.now(timezone.utc))
            assignments.append(f"updated_at = ${len(params)}")
        else:
            if "userId" in serialized:
                params.append(str(serialized.get("userId", "")))
                assignments.append(f"user_id = ${len(params)}")
            if "jobLink" in serialized:
                params.append(str(serialized.get("jobLink", "")))
                assignments.append(f"job_link = ${len(params)}")
            if "appliedAt" in serialized:
                params.append(_coerce_datetime(serialized.get("appliedAt")) or datetime.now(timezone.utc))
                assignments.append(f"applied_at = ${len(params)}")
            params.append(_coerce_datetime(serialized.get("updatedAt")) or datetime.now(timezone.utc))
            assignments.append(f"updated_at = ${len(params)}")

        return ", ".join(assignments)

    def _build_unset_clause(self, paths: list[str], params: list[Any]) -> list[str]:
        assignments = []
        for path in paths:
            segments = self._split_path(path)
            params.append(segments)
            assignments.append(f"data = data #- ${len(params)}::text[]")
        return assignments

    async def _atomic_update_one(
        self,
        filter_: dict,
        updates: dict,
        *,
        returning: bool = False,
        unset: Optional[list[str]] = None,
    ) -> Optional[asyncpg.Record]:
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")
        where_clause, params = self._where_clause(filter_)
        set_clause = self._build_update_set_clause(updates, params)
        if unset:
            set_clause = ", ".join([set_clause, *self._build_unset_clause(unset, params)])
        target_clause = (
            f"WHERE id IN (SELECT id FROM {self.table_name} {where_clause} ORDER BY id DESC LIMIT 1)"
            if where_clause
            else f"WHERE id IN (SELECT id FROM {self.table_name} ORDER BY id DESC LIMIT 1)"
        )
        suffix = " RETURNING *" if returning else ""
        query = f"UPDATE {self.table_name} SET {set_clause} {target_clause}{suffix}"
        try:
            async with pool.acquire() as connection:
                if returning:
                    return await connection.fetchrow(query, *params)
                await connection.execute(query, *params)
                return None
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateRecordError("A record with the same unique key already exists.") from exc

    async def update_one(self, filter_: dict, update: dict) -> None:
        updates = update.get("$set", {})
        unset = _unset_paths(update)
        if not updates and not unset:
            return
        await self._atomic_update_one(filter_, updates, returning=False, unset=unset)

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        if self.collection_name not in {"applications", "users"}:
            raise ValueError("Conditional updates are only supported for user and application records.")
        if not filter_ or set(filter_) - {"_id", "userId"}:
            raise ValueError("Conditional updates require an owner-scoped record ID.")
        if "$unset" in updates:
            raise ValueError("Conditional updates only support a $set update.")
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")

        where_clause, params = self._where_clause(filter_)
        conditions = [where_clause.removeprefix("WHERE ")]
        for key, value in expected_data.items():
            params.extend((key, json.dumps(_serialize_value(value), ensure_ascii=False)))
            conditions.append(f"data @> jsonb_build_object(${len(params) - 1}::text, ${len(params)}::jsonb)")
        set_clause = self._build_update_set_clause(updates, params)

        query = (
            f"UPDATE {self.table_name} SET {set_clause} "
            f"WHERE {' AND '.join(conditions)} RETURNING id"
        )
        async with pool.acquire() as connection:
            result = await connection.fetchrow(query, *params)
        return result is not None

    async def find_one_and_update(
        self,
        filter_: dict,
        update: dict,
        upsert: bool = False,
        return_document: Any = None,
    ) -> Optional[dict]:
        updates = update.get("$set", {})
        unset = _unset_paths(update)
        if updates or unset:
            row = await self._atomic_update_one(filter_, updates, returning=True, unset=unset)
            if row is not None:
                return self._row_to_document(row)
            if not upsert:
                return None
        elif not upsert:
            return None

        document = {
            **{key: value for key, value in filter_.items() if key != "_id"},
            **_serialize_value(update.get("$setOnInsert", {})),
            **_serialize_value(updates),
        }
        document_id = str(filter_.get("_id") or uuid.uuid4())
        document["_id"] = document_id
        try:
            await self.insert_one(document)
        except DuplicateRecordError:
            row = await self._atomic_update_one(filter_, updates, returning=True)
            if row is None:
                raise
            return self._row_to_document(row)
        return await self.find_one({"_id": document_id})

    async def _save_document(self, document: dict) -> None:
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")

        row_id = str(document["_id"])
        payload = _json_payload(document)
        try:
            async with pool.acquire() as connection:
                if self.collection_name == "users":
                    await connection.execute(
                        f"UPDATE {self.table_name} SET email = $2, data = $3::jsonb WHERE id = $1",
                        row_id,
                        str(document.get("email", "")).strip().lower(),
                        payload,
                    )
                elif self.collection_name == "jobs":
                    await connection.execute(
                        f"""
                        UPDATE {self.table_name}
                        SET user_id = $2, link = $3, created_at = $4, updated_at = $5, data = $6::jsonb
                        WHERE id = $1
                        """,
                        row_id,
                        str(document.get("userId", "")),
                        str(document.get("link", "")),
                        _coerce_datetime(document.get("createdAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(document.get("updatedAt")) or datetime.now(timezone.utc),
                        payload,
                    )
                else:
                    await connection.execute(
                        f"""
                        UPDATE {self.table_name}
                        SET user_id = $2, job_link = $3, applied_at = $4, updated_at = $5, data = $6::jsonb
                        WHERE id = $1
                        """,
                        row_id,
                        str(document.get("userId", "")),
                        str(document.get("jobLink", "")),
                        _coerce_datetime(document.get("appliedAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(document.get("updatedAt")) or datetime.now(timezone.utc),
                        payload,
                    )
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateRecordError("A record with the same unique key already exists.") from exc

    def _where_clause(self, filter_: Optional[dict]) -> tuple[str, list[Any]]:
        if not filter_:
            return "", []

        clauses = []
        params: list[Any] = []
        for key, value in filter_.items():
            column = _COLUMNS.get(key)
            if column:
                params.append(value)
                clauses.append(f"{column} = ${len(params)}")
            else:
                params.extend((key, str(value)))
                clauses.append(f"data ->> ${len(params) - 1} = ${len(params)}")
        return "WHERE " + " AND ".join(clauses), params

    def _order_by_clause(self, key: Optional[str], descending: bool) -> str:
        direction = "DESC" if descending else "ASC"
        column = _COLUMNS.get(key or "")
        if column:
            return f"ORDER BY {column} {direction}"
        if key in _SORTABLE_JSON_FIELDS:
            return f"ORDER BY data ->> '{key}' {direction}"
        return "ORDER BY id DESC"

    async def _select_rows(
        self,
        filter_: Optional[dict] = None,
        sort_key: Optional[str] = None,
        sort_descending: bool = True,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[asyncpg.Record]:
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")
        where_clause, params = self._where_clause(filter_)
        if limit is not None:
            params.append(max(0, int(limit)))
            limit_clause = f"LIMIT ${len(params)}"
        else:
            limit_clause = ""
        if offset > 0:
            params.append(int(offset))
            offset_clause = f"OFFSET ${len(params)}"
        else:
            offset_clause = ""

        if self.collection_name == "users":
            select_clause = "id, data, email"
        elif self.collection_name == "jobs":
            select_clause = "id, data, created_at, updated_at, user_id, link"
        else:
            select_clause = "id, data, applied_at, updated_at, user_id, job_link"
        query = (
            f"SELECT {select_clause} FROM {self.table_name} "
            f"{where_clause} {self._order_by_clause(sort_key, sort_descending)} {limit_clause} {offset_clause}"
        )
        async with pool.acquire() as connection:
            return await connection.fetch(query, *params)

    def _row_to_document(self, row: asyncpg.Record) -> dict:
        data = row["data"]
        if isinstance(data, str):
            data = json.loads(data)
        document = {**(dict(data) if data else {}), "_id": str(row["id"])}

        if self.collection_name == "users":
            document["email"] = row["email"] or document.get("email")
        else:
            document["userId"] = row["user_id"] or document.get("userId")
            if self.collection_name == "jobs":
                document["link"] = row["link"] or document.get("link")
                document["createdAt"] = row["created_at"] or document.get("createdAt")
                document["updatedAt"] = row["updated_at"] or document.get("updatedAt")
            else:
                document["jobLink"] = row["job_link"] or document.get("jobLink")
                document["appliedAt"] = row["applied_at"] or document.get("appliedAt")
                document["updatedAt"] = row["updated_at"] or document.get("updatedAt")
        return document


class SupabaseDatabase:
    def __init__(self, database_pool: asyncpg.Pool):
        self.pool = database_pool
        self.users = SupabaseCollection("users")
        self.jobs = SupabaseCollection("jobs")
        self.applications = SupabaseCollection("applications")


async def connect_to_database() -> SupabaseDatabase:
    global database, pool
    if database is not None:
        return database

    database_url = get_settings().supabase_db_url
    if not database_url:
        raise RuntimeError("SUPABASE_DB_URL is required to connect the JobsDeck database.")

    database_pool = await asyncpg.create_pool(
        dsn=database_url,
        min_size=1,
        max_size=10,
        statement_cache_size=0,
    )
    try:
        async with database_pool.acquire() as connection:
            missing_tables = []
            for table_name in _TABLES.values():
                exists = await connection.fetchval("SELECT to_regclass($1)", f"public.{table_name}")
                if exists is None:
                    missing_tables.append(table_name)
            if missing_tables:
                raise RuntimeError(
                    "JobsDeck database tables are missing. Run supabase/schema.sql in the Supabase SQL Editor "
                    f"before starting the API (missing: {', '.join(missing_tables)})."
                )
    except (OSError, asyncpg.PostgresError, ValueError) as exc:
        await database_pool.close()
        raise RuntimeError(
            "Could not initialize the JobsDeck Supabase tables. Check SUPABASE_DB_URL and database permissions."
        ) from exc
    except RuntimeError:
        await database_pool.close()
        raise

    pool = database_pool
    database = SupabaseDatabase(database_pool)
    return database


async def close_database_connection() -> None:
    global database, pool
    if pool is not None:
        await pool.close()
    database = None
    pool = None


def get_database() -> SupabaseDatabase:
    if database is None:
        raise RuntimeError("Supabase is not connected. Start the FastAPI app before using the database.")
    return database
