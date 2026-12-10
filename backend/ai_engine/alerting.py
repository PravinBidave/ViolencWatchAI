"""Duplicate-alert suppression for continuous detections (pure python, no torch).

One alert per continuous violent event: an event starts on the first violent window, stays
active through consecutive violent windows (suppressed), and ends after `clear_after`
consecutive non-violent windows. A new event inside `cooldown_seconds` of the last alert is
also suppressed, so a flickering detection cannot spam alerts.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class AlertDecision:
    is_violent: bool
    should_alert: bool
    suppressed: bool
    event_active: bool
    cooldown_remaining: float


class EventTracker:
    def __init__(self, cooldown_seconds: float = 30.0, clear_after: int = 2,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.cooldown_seconds = cooldown_seconds
        self.clear_after = max(1, clear_after)
        self._clock = clock
        self.event_active = False
        self.last_alert_at: float | None = None
        self._clear_streak = 0

    def _remaining(self, now: float) -> float:
        if self.last_alert_at is None:
            return 0.0
        return max(0.0, self.cooldown_seconds - (now - self.last_alert_at))

    def update(self, violence_probability: float, threshold: float) -> AlertDecision:
        now = self._clock()
        if violence_probability >= threshold:
            self._clear_streak = 0
            if not self.event_active:
                self.event_active = True
                if self._remaining(now) == 0.0:
                    self.last_alert_at = now
                    return AlertDecision(True, True, False, True, self._remaining(now))
            return AlertDecision(True, False, True, True, self._remaining(now))
        self._clear_streak += 1
        if self.event_active and self._clear_streak >= self.clear_after:
            self.event_active = False
        return AlertDecision(False, False, False, self.event_active, self._remaining(now))

    def reset(self) -> None:
        self.event_active = False
        self.last_alert_at = None
        self._clear_streak = 0
