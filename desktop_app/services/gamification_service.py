"""Real-data gamification service: streaks, personal bests, weekly goals, and milestone achievements."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from config import ACHIEVEMENT_DEFS
from database.db import DatabaseManager, utc_now_iso
from database.repositories import AnalyticsRepository, SettingsRepository


def compute_streaks(active_dates: set[str], reference_date: date | None = None) -> tuple[int, int]:
    """Return (current_streak, best_streak) computed strictly from real completion dates."""
    if not active_dates:
        return (0, 0)
    parsed: list[date] = []
    for ds in active_dates:
        try:
            parsed.append(date.fromisoformat(ds))
        except ValueError:
            continue
    if not parsed:
        return (0, 0)

    ordered = sorted(set(parsed))
    # Best streak across all history
    best = 1
    run = 1
    for i in range(1, len(ordered)):
        if (ordered[i] - ordered[i - 1]).days == 1:
            run += 1
            best = max(best, run)
        else:
            run = 1

    # Current streak counting backwards from today (or yesterday if not practiced yet today)
    ref = reference_date or date.today()
    date_set = set(ordered)
    if ref in date_set:
        cursor = ref
    elif (ref - timedelta(days=1)) in date_set:
        cursor = ref - timedelta(days=1)
    else:
        return (0, best)

    current = 0
    while cursor in date_set:
        current += 1
        cursor -= timedelta(days=1)
    return (current, max(best, current))


class GamificationService:
    """Evaluates and persists real achievement badges without ever inventing progress."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db
        self.analytics = AnalyticsRepository(db)
        self.settings = SettingsRepository(db)

    def evaluate(self, metrics: dict[str, Any] | None = None, reference_date: date | None = None) -> dict[str, Any]:
        """Return streak metrics, weekly goal progress, all badges, and any newly unlocked titles."""
        data = metrics or self.analytics.get_dashboard_metrics(reference_date=reference_date)
        active_map: dict[str, int] = data.get("active_question_dates", {})
        current_streak, best_streak = compute_streaks(set(active_map.keys()), reference_date=reference_date)

        total_completed = int(data.get("completed_questions", 0))
        papers_completed = int(data.get("papers_completed", 0))
        best_daily = max(int(data.get("best_daily_questions", 0)), int(self.settings.get("personal_best_daily", "0") or 0))
        if best_daily > int(self.settings.get("personal_best_daily", "0") or 0):
            self.settings.set("personal_best_daily", str(best_daily))

        daily_goal = max(1, int(data.get("daily_goal", 15)))
        best_daily_ratio = int(round((best_daily * 100.0) / daily_goal)) if daily_goal else 0

        try:
            weekly_goal = max(1, int(self.settings.get("weekly_question_goal", "90")))
        except ValueError:
            weekly_goal = 90
        weekly_completed = int(data.get("weekly_questions_completed", 0))

        metric_values = {
            "total_completed": total_completed,
            "best_streak": best_streak,
            "best_daily_ratio": best_daily_ratio,
            "papers_completed": papers_completed,
        }

        newly_unlocked: list[str] = []
        badges: list[dict[str, Any]] = []
        now = utc_now_iso()

        with self.db.transaction() as conn:
            unlocked_rows = {
                str(r["id"]): str(r["unlocked_at"])
                for r in conn.execute("SELECT id, unlocked_at FROM achievements").fetchall()
            }
            for item in ACHIEVEMENT_DEFS:
                aid = str(item["id"])
                target = int(item["target"])
                val = int(metric_values.get(str(item["metric"]), 0))
                meets = val >= target
                unlocked_at = unlocked_rows.get(aid, "")
                if meets and not unlocked_at:
                    conn.execute(
                        "INSERT OR IGNORE INTO achievements (id, unlocked_at) VALUES (?, ?)",
                        (aid, now),
                    )
                    unlocked_at = now
                    newly_unlocked.append(str(item["title"]))
                badges.append(
                    {
                        "id": aid,
                        "title": str(item["title"]),
                        "desc": str(item["desc"]),
                        "color": str(item["color"]),
                        "current": min(val, target),
                        "target": target,
                        "unlocked": bool(unlocked_at),
                        "unlocked_at": unlocked_at,
                    }
                )

        return {
            "current_streak": current_streak,
            "best_streak": best_streak,
            "personal_best_daily": best_daily,
            "weekly_goal": weekly_goal,
            "weekly_completed": weekly_completed,
            "weekly_pct": min(100, int(round((weekly_completed * 100.0) / weekly_goal))),
            "total_completed": total_completed,
            "badges": badges,
            "newly_unlocked": newly_unlocked,
        }
