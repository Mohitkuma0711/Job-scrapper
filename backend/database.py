from __future__ import annotations

import json
import os
import uuid
import threading
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import asyncpg

from backend.config import get_settings

pool: Optional[asyncpg.Pool] = None
database: Optional["SupabaseDatabase"] = None


class DuplicateRecordError(RuntimeError):
    pass


@dataclass
class InsertOneResult:
    inserted_id: str


def _database_url() -> str:
    settings = get_settings()
    return (
        settings.supabase_db_url
        or os.getenv("DATABASE_URL")
        or os.getenv("SUPABASE_DATABASE_URL")
        or ""
    )


def _serialize_value(value: Any) -> Any:
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.isoformat()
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
        candidate = value.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(candidate)
        except ValueError:
            return None
        return parsed if parsed.tzinfo is not None else parsed.replace(tzinfo=timezone.utc)
    return None


def _json_payload(document: dict) -> str:
    return json.dumps(_serialize_value(document), ensure_ascii=False)


def _merge_document(document: dict, updates: dict[str, Any]) -> dict:
    return {**document, **updates}


class AsyncQuery:
    def __init__(self, collection: "SupabaseCollection", filter_: Optional[dict] = None):
        self.collection = collection
        self.filter = filter_ or {}
        self.sort_key: Optional[str] = None
        self.sort_descending = True

    def sort(self, key: str, direction: int):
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
    def __init__(self, table_name: str):
        self.table_name = table_name

    def find(self, filter_: Optional[dict] = None) -> AsyncQuery:
        return AsyncQuery(self, filter_)

    async def create_index(self, *args, **kwargs) -> None:
        return None

    async def insert_one(self, document: dict) -> InsertOneResult:
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        row_id = str(document.get("_id") or uuid.uuid4())
        stored_document = _merge_document(document, {"_id": row_id})

        try:
            async with pool.acquire() as connection:
                if self.table_name == "users":
                    await connection.execute(
                        """
                        INSERT INTO users (id, email, data)
                        VALUES ($1, $2, $3::jsonb)
                        """,
                        row_id,
                        stored_document["email"].lower(),
                        _json_payload(stored_document),
                    )
                elif self.table_name == "jobs":
                    await connection.execute(
                        """
                        INSERT INTO jobs (id, user_id, link, created_at, updated_at, data)
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        """,
                        row_id,
                        str(stored_document.get("userId", "")),
                        stored_document.get("link", ""),
                        _coerce_datetime(stored_document.get("createdAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(stored_document.get("updatedAt")) or datetime.now(timezone.utc),
                        _json_payload(stored_document),
                    )
                else:
                    await connection.execute(
                        """
                        INSERT INTO applications (id, user_id, job_link, applied_at, updated_at, data)
                        VALUES ($1, $2, $3, $4, $5, $6::jsonb)
                        """,
                        row_id,
                        str(stored_document.get("userId", "")),
                        stored_document.get("jobLink", ""),
                        _coerce_datetime(stored_document.get("appliedAt")) or datetime.now(timezone.utc),
                        _coerce_datetime(stored_document.get("updatedAt")) or datetime.now(timezone.utc),
                        _json_payload(stored_document),
                    )
        except asyncpg.UniqueViolationError as exc:
            raise DuplicateRecordError(str(exc)) from exc

        return InsertOneResult(inserted_id=row_id)

    async def find_one(self, filter_: Optional[dict] = None) -> Optional[dict]:
        rows = await self._select_rows(filter_=filter_, limit=1)
        if not rows:
            return None
        return self._row_to_document(rows[0])

    async def update_one(self, filter_: dict, update: dict) -> None:
        document = await self.find_one(filter_)
        if document is None:
            return None

        updated_document = _merge_document(document, update.get("$set", {}))
        await self._save_document(updated_document)
        return None

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        if self.table_name not in {"applications", "users"}:
            raise ValueError("Conditional updates are only supported for user and application records.")
        if not filter_ or set(filter_) - {"_id", "userId"}:
            raise ValueError("Conditional updates require an owner-scoped record ID.")
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        where_clause, params = self._where_clause(filter_)
        conditions = [where_clause.removeprefix("WHERE ")] if where_clause else []
        for key, value in expected_data.items():
            params.append(json.dumps({key: value}, ensure_ascii=False))
            conditions.append(f"data @> ${len(params)}::jsonb")
        params.append(_json_payload(updates))
        update_param = len(params)
        table_name = self.table_name
        if table_name == "applications":
            params.append(_coerce_datetime(updates.get("updatedAt")) or datetime.now(timezone.utc))
            updated_at_param = len(params)
            set_clause = f"data = data || ${update_param}::jsonb, updated_at = ${updated_at_param}"
        else:
            set_clause = f"data = data || ${update_param}::jsonb"
        query = f"UPDATE {table_name} SET {set_clause} WHERE {' AND '.join(conditions)} RETURNING id"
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

        if document is None:
            if not upsert:
                return None

            document = _merge_document(
                filter_,
                {
                    **update.get("$setOnInsert", {}),
                    **update.get("$set", {}),
                },
            )
            document.setdefault("_id", str(uuid.uuid4()))
            await self.insert_one(document)
            return await self.find_one({"_id": document["_id"]})

        updated_document = _merge_document(document, update.get("$set", {}))
        await self._save_document(updated_document)
        return updated_document

    async def _save_document(self, document: dict) -> None:
        if self.table_name == "users":
            await self._save_user(document)
        elif self.table_name == "jobs":
            await self._save_job(document)
        else:
            await self._save_application(document)

    async def _save_user(self, document: dict) -> None:
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        async with pool.acquire() as connection:
            await connection.execute(
                """
                UPDATE users
                SET email = $2,
                    data = $3::jsonb
                WHERE id = $1
                """,
                str(document["_id"]),
                document.get("email", "").lower(),
                _json_payload(document),
            )

    async def _save_job(self, document: dict) -> None:
        created_at = _coerce_datetime(document.get("createdAt")) or datetime.now(timezone.utc)
        updated_at = _coerce_datetime(document.get("updatedAt")) or datetime.now(timezone.utc)
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        async with pool.acquire() as connection:
            await connection.execute(
                """
                UPDATE jobs
                SET user_id = $2,
                    link = $3,
                    created_at = $4,
                    updated_at = $5,
                    data = $6::jsonb
                WHERE id = $1
                """,
                str(document["_id"]),
                str(document.get("userId", "")),
                document.get("link", ""),
                created_at,
                updated_at,
                _json_payload(document),
            )

    async def _save_application(self, document: dict) -> None:
        applied_at = _coerce_datetime(document.get("appliedAt")) or datetime.now(timezone.utc)
        updated_at = _coerce_datetime(document.get("updatedAt")) or datetime.now(timezone.utc)
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        async with pool.acquire() as connection:
            await connection.execute(
                """
                UPDATE applications
                SET user_id = $2,
                    job_link = $3,
                    applied_at = $4,
                    updated_at = $5,
                    data = $6::jsonb
                WHERE id = $1
                """,
                str(document["_id"]),
                str(document.get("userId", "")),
                document.get("jobLink", ""),
                applied_at,
                updated_at,
                _json_payload(document),
            )

    def _column_for_filter(self, key: str) -> Optional[str]:
        mapping = {
            "_id": "id",
            "id": "id",
            "userId": "user_id",
            "jobLink": "job_link",
            "link": "link",
            "email": "email",
            "createdAt": "created_at",
            "updatedAt": "updated_at",
            "appliedAt": "applied_at",
        }
        return mapping.get(key)

    def _order_by_clause(self, key: Optional[str], descending: bool) -> str:
        if not key:
            return "ORDER BY id DESC"

        column = self._column_for_filter(key)
        if column:
            direction = "DESC" if descending else "ASC"
            return f"ORDER BY {column} {direction}"

        direction = "DESC" if descending else "ASC"
        return f"ORDER BY (data ->> '{key}') {direction}"

    def _where_clause(self, filter_: Optional[dict]) -> tuple[str, list[Any]]:
        if not filter_:
            return "", []

        clauses: list[str] = []
        params: list[Any] = []
        for key, value in filter_.items():
            column = self._column_for_filter(key)
            params.append(value)
            if column:
                clauses.append(f"{column} = ${len(params)}")
            else:
                clauses.append(f"data ->> '{key}' = ${len(params)}::text")

        return "WHERE " + " AND ".join(clauses), params

    async def _select_rows(
        self,
        filter_: Optional[dict] = None,
        sort_key: Optional[str] = None,
        sort_descending: bool = True,
        limit: Optional[int] = None,
    ) -> list[asyncpg.Record]:
        if pool is None:
            raise RuntimeError("Database pool is not initialized.")
        where_clause, params = self._where_clause(filter_)
        order_clause = self._order_by_clause(sort_key, sort_descending)
        limit_clause = f"LIMIT {int(limit)}" if limit is not None else ""

        if self.table_name == "users":
            select_clause = "SELECT id, data, email"
        elif self.table_name == "jobs":
            select_clause = "SELECT id, data, created_at, updated_at, user_id, link"
        else:
            select_clause = "SELECT id, data, applied_at, updated_at, user_id, job_link"

        sql = f"{select_clause} FROM {self.table_name} {where_clause} {order_clause} {limit_clause}"
        async with pool.acquire() as connection:
            return await connection.fetch(sql, *params)

    def _row_to_document(self, row: asyncpg.Record) -> dict:
        data = row["data"]
        if isinstance(data, str):
            data = json.loads(data)
        elif data is None:
            data = {}
        else:
            data = dict(data)

        document = {**data, "_id": row["id"]}

        if self.table_name == "users":
            document["email"] = row["email"] or document.get("email")
            return document

        if self.table_name == "jobs":
            document["userId"] = row["user_id"] or document.get("userId")
            document["link"] = row["link"] or document.get("link")
            document["createdAt"] = row["created_at"] or document.get("createdAt")
            document["updatedAt"] = row["updated_at"] or document.get("updatedAt")
            return document

        document["userId"] = row["user_id"] or document.get("userId")
        document["jobLink"] = row["job_link"] or document.get("jobLink")
        document["appliedAt"] = row["applied_at"] or document.get("appliedAt")
        document["updatedAt"] = row["updated_at"] or document.get("updatedAt")
        return document


class SupabaseDatabase:
    def __init__(self, pool: asyncpg.Pool):
        self.pool = pool
        self.users = SupabaseCollection("users")
        self.jobs = SupabaseCollection("jobs")
        self.applications = SupabaseCollection("applications")


class LocalCollection:
    def __init__(self, database: "LocalDatabase", table_name: str):
        self.database = database
        self.table_name = table_name

    @property
    def records(self) -> dict[str, dict]:
        return self.database.data[self.table_name]

    def find(self, filter_: Optional[dict] = None) -> AsyncQuery:
        return AsyncQuery(self, filter_)

    async def create_index(self, *args, **kwargs) -> None:
        return None

    async def insert_one(self, document: dict) -> InsertOneResult:
        row_id = str(document.get("_id") or uuid.uuid4())
        stored_document = _merge_document(document, {"_id": row_id})

        if self.table_name == "users":
            email = stored_document.get("email", "").lower()
            if any(record.get("email", "").lower() == email for record in self.records.values()):
                raise DuplicateRecordError("duplicate email")
            stored_document["email"] = email
        elif self.table_name == "jobs":
            self._ensure_unique_pair(stored_document, "userId", "link")
        else:
            self._ensure_unique_pair(stored_document, "userId", "jobLink")

        self.records[row_id] = _serialize_value(stored_document)
        self.database.save()
        return InsertOneResult(inserted_id=row_id)

    async def find_one(self, filter_: Optional[dict] = None) -> Optional[dict]:
        rows = await self._select_rows(filter_=filter_, limit=1)
        if not rows:
            return None
        return self._row_to_document(rows[0])

    async def update_one(self, filter_: dict, update: dict) -> None:
        document = await self.find_one(filter_)
        if document is None:
            return None

        updated_document = _merge_document(document, update.get("$set", {}))
        await self._save_document(updated_document)
        return None

    async def update_one_if(self, filter_: dict, expected_data: dict, updates: dict) -> bool:
        if self.table_name not in {"applications", "users"}:
            raise ValueError("Conditional updates are only supported for user and application records.")
        if not filter_ or set(filter_) - {"_id", "userId"}:
            raise ValueError("Conditional updates require an owner-scoped record ID.")
        with self.database._conditional_update_lock:
            document = await self.find_one(filter_)
            if document is None or any(document.get(key) != value for key, value in expected_data.items()):
                return False
            await self._save_document(_merge_document(document, updates))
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

            document = _merge_document(
                filter_,
                {
                    **update.get("$setOnInsert", {}),
                    **update.get("$set", {}),
                },
            )
            document.setdefault("_id", str(uuid.uuid4()))
            await self.insert_one(document)
            return await self.find_one({"_id": document["_id"]})

        updated_document = _merge_document(document, update.get("$set", {}))
        await self._save_document(updated_document)
        return updated_document

    async def _save_document(self, document: dict) -> None:
        self.records[str(document["_id"])] = _serialize_value(document)
        self.database.save()

    def _ensure_unique_pair(self, document: dict, first_key: str, second_key: str) -> None:
        first_value = str(document.get(first_key, ""))
        second_value = document.get(second_key, "")
        for record in self.records.values():
            if str(record.get(first_key, "")) == first_value and record.get(second_key, "") == second_value:
                raise DuplicateRecordError(f"duplicate {first_key}/{second_key}")

    def _matches(self, document: dict, filter_: Optional[dict]) -> bool:
        if not filter_:
            return True
        return all(str(document.get(key)) == str(value) for key, value in filter_.items())

    async def _select_rows(
        self,
        filter_: Optional[dict] = None,
        sort_key: Optional[str] = None,
        sort_descending: bool = True,
        limit: Optional[int] = None,
    ) -> list[dict]:
        rows = [record for record in self.records.values() if self._matches(record, filter_)]
        sort_field = sort_key or "_id"
        rows.sort(key=lambda item: str(item.get(sort_field, "")), reverse=sort_descending)
        if limit is not None:
            rows = rows[: int(limit)]
        return rows

    def _row_to_document(self, row: dict) -> dict:
        return dict(row)


class LocalDatabase:
    def __init__(self, path: Optional[str] = None):
        self.path = Path(path or os.getenv("LOCAL_DB_PATH") or ".localdb.json")
        self.data = self._load()
        self._conditional_update_lock = threading.Lock()
        self.users = LocalCollection(self, "users")
        self.jobs = LocalCollection(self, "jobs")
        self.applications = LocalCollection(self, "applications")

    def _load(self) -> dict[str, dict]:
        if not self.path.exists():
            return {"users": {}, "jobs": {}, "applications": {}}

        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {"users": {}, "jobs": {}, "applications": {}}

        return {
            "users": loaded.get("users", {}),
            "jobs": loaded.get("jobs", {}),
            "applications": loaded.get("applications", {}),
        }

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")


async def _ensure_schema() -> None:
    statements = [
        """
        CREATE TABLE IF NOT EXISTS users (
            id text PRIMARY KEY,
            email text NOT NULL UNIQUE,
            data jsonb NOT NULL DEFAULT '{}'::jsonb
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS jobs (
            id text PRIMARY KEY,
            user_id text NOT NULL,
            link text NOT NULL,
            created_at timestamptz NOT NULL DEFAULT NOW(),
            updated_at timestamptz NOT NULL DEFAULT NOW(),
            data jsonb NOT NULL DEFAULT '{}'::jsonb,
            UNIQUE (user_id, link)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS applications (
            id text PRIMARY KEY,
            user_id text NOT NULL,
            job_link text NOT NULL,
            applied_at timestamptz NOT NULL DEFAULT NOW(),
            updated_at timestamptz NOT NULL DEFAULT NOW(),
            data jsonb NOT NULL DEFAULT '{}'::jsonb,
            UNIQUE (user_id, job_link)
        )
        """,
        "CREATE INDEX IF NOT EXISTS jobs_user_created_idx ON jobs (user_id, created_at DESC)",
        "CREATE INDEX IF NOT EXISTS applications_user_applied_idx ON applications (user_id, applied_at DESC)",
        "DROP INDEX IF EXISTS users_clerk_id_unique_idx",
    ]

    async with pool.acquire() as connection:
        for statement in statements:
            await connection.execute(statement)


async def connect_to_database() -> SupabaseDatabase:
    global pool, database

    if database is not None:
        return database

    settings = get_settings()
    database_url = _database_url()
    if not database_url:
        if settings.debug:
            database = LocalDatabase()
            return database
        raise RuntimeError(
            "Missing SUPABASE_DB_URL or DATABASE_URL. Set your Supabase PostgreSQL connection string in backend/.env."
        )

    try:
        pool = await asyncpg.create_pool(dsn=database_url, min_size=1, max_size=5)
        await _ensure_schema()
        database = SupabaseDatabase(pool)
    except Exception:
        if not settings.debug:
            raise
        pool = None
        database = LocalDatabase()

    return database


async def close_database_connection() -> None:
    global pool, database

    if pool is not None:
        await pool.close()

    pool = None
    database = None


def get_database() -> SupabaseDatabase:
    if database is None:
        raise RuntimeError("Supabase database is not connected. Start the FastAPI app before using the database.")
    return database


# Backward-compatible aliases to avoid breaking older imports.
connect_to_mongo = connect_to_database
close_mongo_connection = close_database_connection
