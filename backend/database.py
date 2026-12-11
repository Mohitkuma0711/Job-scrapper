from __future__ import annotations

import asyncio
import json
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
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


def _schema_statements(schema: str) -> list[str]:
    """Split this project's simple DDL file into independently committed statements."""
    return [statement.strip() for statement in schema.split(";") if statement.strip()]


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


class AsyncQuery:
    def __init__(self, collection: "SupabaseCollection", filter_: Optional[dict] = None):
        self.collection = collection
        self.filter = filter_ or {}
        self.sort_key: Optional[str] = None
        self.sort_descending = True

    def sort(self, key: str, direction: int = -1) -> "AsyncQuery":
        self.sort_key = key
        self.sort_descending = direction < 0
        return self

    async def to_list(self, length: Optional[int] = None) -> list[dict]:
        rows = await self.collection._select_rows(
            filter_=self.filter,
            sort_key=self.sort_key,
            sort_descending=self.sort_descending,
            limit=length,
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

    async def update_one(self, filter_: dict, update: dict) -> None:
        document = await self.find_one(filter_)
        if document is None:
            return
        await self._save_document({**document, **_serialize_value(update.get("$set", {}))})

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        if self.collection_name not in {"applications", "users"}:
            raise ValueError("Conditional updates are only supported for user and application records.")
        if not filter_ or set(filter_) - {"_id", "userId"}:
            raise ValueError("Conditional updates require an owner-scoped record ID.")
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")

        where_clause, params = self._where_clause(filter_)
        conditions = [where_clause.removeprefix("WHERE ")]
        for key, value in expected_data.items():
            params.extend((key, json.dumps(_serialize_value(value), ensure_ascii=False)))
            conditions.append(f"data @> jsonb_build_object(${len(params) - 1}::text, ${len(params)}::jsonb)")
        params.append(_json_payload(updates))
        update_param = len(params)
        if self.collection_name == "applications":
            params.append(_coerce_datetime(updates.get("updatedAt")) or datetime.now(timezone.utc))
            set_clause = f"data = data || ${update_param}::jsonb, updated_at = ${len(params)}"
        else:
            set_clause = f"data = data || ${update_param}::jsonb"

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
        document = await self.find_one(filter_)
        if document is not None:
            updated = {**document, **_serialize_value(update.get("$set", {}))}
            await self._save_document(updated)
            return updated
        if not upsert:
            return None

        document = {
            **{key: value for key, value in filter_.items() if key != "_id"},
            **_serialize_value(update.get("$setOnInsert", {})),
            **_serialize_value(update.get("$set", {})),
        }
        document_id = str(filter_.get("_id") or uuid.uuid4())
        document["_id"] = document_id
        try:
            await self.insert_one(document)
        except DuplicateRecordError:
            existing = await self.find_one(filter_)
            if existing is None:
                raise
            updated = {**existing, **_serialize_value(update.get("$set", {}))}
            await self._save_document(updated)
            return updated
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
    ) -> list[asyncpg.Record]:
        if pool is None:
            raise RuntimeError("Supabase database pool is not initialized.")
        where_clause, params = self._where_clause(filter_)
        if limit is not None:
            params.append(max(0, int(limit)))
            limit_clause = f"LIMIT ${len(params)}"
        else:
            limit_clause = ""

        if self.collection_name == "users":
            select_clause = "id, data, email"
        elif self.collection_name == "jobs":
            select_clause = "id, data, created_at, updated_at, user_id, link"
        else:
            select_clause = "id, data, applied_at, updated_at, user_id, job_link"
        query = (
            f"SELECT {select_clause} FROM {self.table_name} "
            f"{where_clause} {self._order_by_clause(sort_key, sort_descending)} {limit_clause}"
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
    schema_path = Path(__file__).resolve().parents[1] / "supabase" / "schema.sql"
    try:
        schema = schema_path.read_text(encoding="utf-8")
        async with database_pool.acquire() as connection:
            # The shared Supabase pooler has a short default statement timeout.
            # Run each idempotent DDL statement independently so a completed table
            # creation is not rolled back because a later index operation is slow.
            await connection.execute("SET statement_timeout = '60s'")
            for statement in _schema_statements(schema):
                await connection.execute(statement)
    except (OSError, asyncpg.PostgresError, ValueError) as exc:
        await database_pool.close()
        raise RuntimeError(
            "Could not initialize the JobsDeck Supabase tables. Check SUPABASE_DB_URL and database permissions."
        ) from exc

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
