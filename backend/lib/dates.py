"""Server-side date helpers. The pod clock is UTC — anchor "today" here, never in the browser."""

import os
from datetime import datetime, timezone
from zoneinfo import ZoneInfo


def app_zone(tz: str | None = None) -> ZoneInfo:
    """Reporting timezone (APP_TZ env, else UTC). Day/week/month buckets are cut in this zone."""
    return ZoneInfo(tz or os.environ.get("APP_TZ", "UTC"))


def today_iso(tz: str | None = None) -> str:
    """Today's date as YYYY-MM-DD in `tz` (default: APP_TZ env, else UTC)."""
    return datetime.now(app_zone(tz)).strftime("%Y-%m-%d")


def to_zone(value: datetime, zone: ZoneInfo) -> datetime:
    """Mongo returns naive UTC datetimes; make them aware and convert to the reporting zone."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(zone)
