"""Public affirmation collection storage backed by the shared SurrealDB instance.

This module deliberately does not use personal_store.py or the shared Store API.
"""

from __future__ import annotations

import base64
import json
import os
import re
import secrets
import threading
import time
from typing import Any

import requests


_IDENTIFIER = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")


class CollectionStoreError(RuntimeError):
    """Raised when the public collection database cannot be accessed."""


class SurrealCollectionStore:
    def __init__(self) -> None:
        self.db_url = os.environ.get("DB_URL", "http://127.0.0.1:8010").rstrip("/")
        self.db_user = os.environ.get("DB_USER", "root")
        self.db_password = os.environ.get("DB_PASSWORD", "")
        self.namespace = os.environ.get("COLLECTIONS_DB_NAMESPACE", "afsp")
        self.database = os.environ.get("COLLECTIONS_DB_DATABASE", "public_collections")
        self.session = requests.Session()
        self._ready = False
        self._ready_lock = threading.Lock()

        if not _IDENTIFIER.fullmatch(self.namespace):
            raise ValueError("COLLECTIONS_DB_NAMESPACE contains an invalid identifier")
        if not _IDENTIFIER.fullmatch(self.database):
            raise ValueError("COLLECTIONS_DB_DATABASE contains an invalid identifier")

    def _headers(self, scope: str) -> dict[str, str]:
        credentials = base64.b64encode(
            f"{self.db_user}:{self.db_password}".encode("utf-8")
        ).decode("ascii")
        headers = {
            "Authorization": f"Basic {credentials}",
            "Accept": "application/json",
            "Content-Type": "text/plain; charset=utf-8",
        }
        if scope in ("namespace", "database"):
            headers["Surreal-NS"] = self.namespace
        if scope == "database":
            headers["Surreal-DB"] = self.database
        return headers

    def _query(
        self,
        sql: str,
        params: dict[str, str | int] | None = None,
        scope: str = "database",
    ) -> list[Any]:
        if not self.db_password:
            raise CollectionStoreError(
                "Public collections are not configured: DB_PASSWORD is missing"
            )

        try:
            response = self.session.post(
                f"{self.db_url}/sql",
                params=params or {},
                headers=self._headers(scope),
                data=sql,
                timeout=15,
            )
            response.raise_for_status()
            payload = response.json()
        except requests.RequestException as exc:
            raise CollectionStoreError(f"SurrealDB request failed: {exc}") from exc
        except ValueError as exc:
            raise CollectionStoreError("SurrealDB returned invalid JSON") from exc

        if not isinstance(payload, list):
            raise CollectionStoreError("SurrealDB returned an unexpected response")

        for statement in payload:
            if isinstance(statement, dict) and statement.get("status") == "ERR":
                detail = statement.get("detail") or statement.get("result") or "unknown error"
                raise CollectionStoreError(f"SurrealQL failed: {detail}")

        return [
            statement.get("result") if isinstance(statement, dict) else None
            for statement in payload
        ]

    def ensure_ready(self) -> None:
        if self._ready:
            return
        with self._ready_lock:
            if self._ready:
                return
            self._query(
                f"DEFINE NAMESPACE IF NOT EXISTS {self.namespace};",
                scope="root",
            )
            self._query(
                f"DEFINE DATABASE IF NOT EXISTS {self.database};",
                scope="namespace",
            )
            self._query(
                """
                DEFINE TABLE IF NOT EXISTS public_collections SCHEMALESS;
                DEFINE INDEX IF NOT EXISTS public_collections_id
                  ON TABLE public_collections FIELDS collectionId UNIQUE;
                """,
                scope="database",
            )
            self._ready = True

    @staticmethod
    def _decode(row: dict[str, Any], include_uids: bool) -> dict[str, Any]:
        raw_uids = row.get("uidsJson", row.get("uids", []))
        if isinstance(raw_uids, str):
            try:
                uid_list = json.loads(raw_uids)
            except json.JSONDecodeError:
                uid_list = []
        elif isinstance(raw_uids, list):
            # SurrealDB may return a JSON-bound value as a native array.
            uid_list = raw_uids
        else:
            uid_list = []

        if not isinstance(uid_list, list):
            uid_list = []
        uid_list = [
            uid for uid in uid_list
            if isinstance(uid, str) and uid
        ]

        stored_count = row.get("uidCount")
        uid_count = (
            stored_count
            if isinstance(stored_count, int) and stored_count >= 0
            else len(uid_list)
        )
        # The actual UID data is authoritative when it is present.
        if uid_list:
            uid_count = len(uid_list)

        value = {
            "id": str(row.get("collectionId", "")),
            "name": str(row.get("name", "")),
            "description": str(row.get("description", "")),
            "uid_count": uid_count,
            "created_at": row.get("createdAt"),
            "updated_at": row.get("updatedAt"),
        }
        if include_uids:
            value["uid_list"] = uid_list
        return value

    def list_collections(self) -> list[dict[str, Any]]:
        self.ensure_ready()
        results = self._query(
            "SELECT * FROM public_collections ORDER BY updatedAt DESC;"
        )
        rows = results[0] if results and isinstance(results[0], list) else []
        return [
            self._decode(row, include_uids=False)
            for row in rows
            if isinstance(row, dict)
        ]

    def get_collection(self, collection_id: str) -> dict[str, Any] | None:
        self.ensure_ready()
        results = self._query(
            'SELECT * FROM type::record("public_collections", $id) LIMIT 1;',
            {"id": collection_id},
        )
        rows = results[0] if results and isinstance(results[0], list) else []
        if not rows or not isinstance(rows[0], dict):
            return None
        return self._decode(rows[0], include_uids=True)

    def create_collection(
        self,
        name: str,
        description: str,
        uid_list: list[str],
    ) -> dict[str, Any]:
        self.ensure_ready()
        collection_id = secrets.token_urlsafe(16)
        now = int(time.time() * 1000)
        self._query(
            """
            CREATE type::record("public_collections", $id) CONTENT {
              collectionId: $id,
              name: $name,
              description: $description,
              uidsJson: $uids_json,
              uidCount: <int> $uid_count,
              createdAt: <int> $now,
              updatedAt: <int> $now
            };
            """,
            {
                "id": collection_id,
                "name": name,
                "description": description,
                "uids_json": json.dumps(uid_list, ensure_ascii=False),
                "uid_count": len(uid_list),
                "now": now,
            },
        )
        result = self.get_collection(collection_id)
        if result is None:
            raise CollectionStoreError("Collection was created but could not be read back")
        return result

    def update_collection(
        self,
        collection_id: str,
        name: str,
        description: str,
        uid_list: list[str],
    ) -> dict[str, Any] | None:
        self.ensure_ready()
        now = int(time.time() * 1000)
        results = self._query(
            """
            UPDATE type::record("public_collections", $id)
            SET
              name = $name,
              description = $description,
              uidsJson = $uids_json,
              uidCount = <int> $uid_count,
              updatedAt = <int> $now
            RETURN AFTER;
            """,
            {
                "id": collection_id,
                "name": name,
                "description": description,
                "uids_json": json.dumps(uid_list, ensure_ascii=False),
                "uid_count": len(uid_list),
                "now": now,
            },
        )
        rows = results[0] if results and isinstance(results[0], list) else []
        if not rows:
            return None
        return self.get_collection(collection_id)

    def delete_collection(self, collection_id: str) -> bool:
        self.ensure_ready()
        results = self._query(
            'DELETE type::record("public_collections", $id) RETURN BEFORE;',
            {"id": collection_id},
        )
        rows = results[0] if results and isinstance(results[0], list) else []
        return bool(rows)


public_collections = SurrealCollectionStore()
