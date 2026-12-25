"""Offline-first synchronization architecture for future Firebase Android sync.

IMPORTANT:
- Local SQLite is ALWAYS the primary source of truth.
- The desktop application runs 100% offline with ZERO runtime dependency on Firebase.
- Every local create/update/delete appends an entry into `sync_queue`.
- When Firebase Auth & Firestore are enabled in a future release, supply a
  concrete `CloudSyncAdapter` implementation to flush `sync_queue` safely.
"""

from __future__ import annotations

import json
import socket
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from database.db import DatabaseManager
from database.repositories import SettingsRepository, SyncQueueRepository


@dataclass
class SyncReport:
    online: bool
    configured: bool
    pending_count: int
    synced_count: int = 0
    failed_count: int = 0
    message: str = ""


class CloudSyncAdapter(ABC):
    """Contract for future Firebase Authentication + Firestore sync client."""

    @abstractmethod
    def upsert_document(self, user_id: str, collection: str, doc_id: str, payload: dict[str, Any]) -> None:
        """Push an upsert to Firestore at users/{user_id}/{collection}/{doc_id}."""

    @abstractmethod
    def delete_document(self, user_id: str, collection: str, doc_id: str) -> None:
        """Delete a document from Firestore at users/{user_id}/{collection}/{doc_id}."""


class SyncService:
    """Manages local sync queue inspection and future automatic cloud flushing."""

    SYNCABLE_COLLECTIONS = {
        "subjects",
        "tasks",
        "classes",
        "timetable",
        "papers",
        "study_sessions",
        "reminders",
    }

    def __init__(self, db: DatabaseManager, adapter: CloudSyncAdapter | None = None) -> None:
        self.db = db
        self.queue = SyncQueueRepository(db)
        self.settings = SettingsRepository(db)
        self.adapter = adapter

    @staticmethod
    def has_internet(timeout: float = 1.5) -> bool:
        try:
            with socket.create_connection(("8.8.8.8", 53), timeout=timeout):
                return True
        except OSError:
            return False

    def get_status(self) -> dict[str, Any]:
        pending = self.queue.count_pending()
        enabled = self.settings.get("firebase_sync_enabled", "false").lower() == "true"
        user_id = self.settings.get("firebase_user_id", "")
        return {
            "enabled": enabled,
            "configured": bool(enabled and user_id and self.adapter is not None),
            "pending_count": pending,
            "firebase_user_id": user_id,
            "mode": "Offline-First (SQLite Primary)",
        }

    def flush_pending(self) -> SyncReport:
        pending_items = self.queue.list_pending(limit=200)
        enabled = self.settings.get("firebase_sync_enabled", "false").lower() == "true"
        user_id = self.settings.get("firebase_user_id", "")

        if not enabled or not user_id or self.adapter is None:
            return SyncReport(
                online=False,
                configured=False,
                pending_count=len(pending_items),
                message="Cloud sync is optional and currently disabled. All records remain safely stored locally in SQLite.",
            )

        if not self.has_internet():
            return SyncReport(
                online=False,
                configured=True,
                pending_count=len(pending_items),
                message="Offline. Pending changes remain queued locally.",
            )

        synced = 0
        failed = 0
        for item in pending_items:
            collection = item["entity_type"]
            if collection not in self.SYNCABLE_COLLECTIONS:
                self.queue.mark_synced(item["id"])
                continue
            try:
                if item["operation"] == "delete":
                    self.adapter.delete_document(user_id, collection, item["entity_id"])
                else:
                    payload = json.loads(item["payload_json"] or "{}")
                    self.adapter.upsert_document(user_id, collection, item["entity_id"], payload)
                self.queue.mark_synced(item["id"])
                synced += 1
            except Exception as exc:
                self.queue.mark_failed(item["id"], str(exc))
                failed += 1

        return SyncReport(
            online=True,
            configured=True,
            pending_count=self.queue.count_pending(),
            synced_count=synced,
            failed_count=failed,
            message=f"Synced {synced} record(s), {failed} failed.",
        )
