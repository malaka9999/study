"""Offline Windows desktop notification scheduler using QSystemTrayIcon.

Checks local SQLite reminders, task reminders, and upcoming online classes
every 30 seconds without requiring any cloud service or internet connection.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Callable

from database.db import DatabaseManager
from database.repositories import (
    ClassRepository,
    ReminderRepository,
    SettingsRepository,
    TaskRepository,
)


class NotificationService:
    """Evaluates due local reminders and triggers desktop tray notifications."""

    def __init__(
        self,
        db: DatabaseManager,
        notify_callback: Callable[[str, str], None],
    ) -> None:
        self.db = db
        self.notify_callback = notify_callback
        self.settings = SettingsRepository(db)
        self.reminders = ReminderRepository(db)
        self.tasks = TaskRepository(db)
        self.classes = ClassRepository(db)
        self._fired_keys: set[str] = set()

    def check_and_dispatch(self, now: datetime | None = None) -> int:
        if self.settings.get("notifications_enabled", "true").lower() != "true":
            return 0

        current = now or datetime.now()
        dispatched = 0

        # 1. Explicit reminders stored in SQLite
        for rem in self.reminders.list_due(current.isoformat()):
            self.notify_callback(str(rem["title"]), str(rem["message"] or "Scheduled study reminder"))
            self.reminders.mark_notified(rem["id"])
            dispatched += 1

        # 2. Today's tasks with reminder_time HH:MM
        today_str = current.strftime("%Y-%m-%d")
        now_hhmm = current.strftime("%H:%M")
        for task in self.tasks.list_tasks(scope="today", target_date=today_str):
            if task["is_completed"]:
                continue
            rtime = (task.get("reminder_time") or "").strip()
            key = f"task:{task['id']}:{today_str}:{rtime}"
            if rtime == now_hhmm and key not in self._fired_keys:
                self._fired_keys.add(key)
                self.notify_callback(
                    f"Task Reminder — {task.get('subject_name', 'Study')}",
                    str(task["title"]),
                )
                dispatched += 1

        # 3. Upcoming online classes within their configured reminder_minutes
        weekday_name = current.strftime("%A")
        for cls in self.classes.list_all():
            if cls["day_of_week"] != weekday_name:
                continue
            try:
                start_dt = datetime.strptime(f"{today_str} {cls['start_time']}", "%Y-%m-%d %H:%M")
            except ValueError:
                continue
            lead = int(cls.get("reminder_minutes", 15))
            remind_dt = start_dt - timedelta(minutes=lead)
            key = f"class:{cls['id']}:{today_str}:{lead}"
            if remind_dt <= current < start_dt and key not in self._fired_keys:
                self._fired_keys.add(key)
                self.notify_callback(
                    f"Online Class in {lead} min",
                    f"{cls['class_name']} ({cls['start_time']} - {cls['end_time']})",
                )
                dispatched += 1

        return dispatched
