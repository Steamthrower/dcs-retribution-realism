from __future__ import annotations

from enum import Enum


class TossMode(Enum):
    """Per-flight choice for AI toss (loft) bombing. See game/ato/toss.py."""

    AUTO = "auto"
    ON = "on"
    OFF = "off"

    def next(self) -> TossMode:
        """The mode after this one when the Waypoints tab button is clicked."""
        order = [TossMode.AUTO, TossMode.ON, TossMode.OFF]
        return order[(order.index(self) + 1) % len(order)]
