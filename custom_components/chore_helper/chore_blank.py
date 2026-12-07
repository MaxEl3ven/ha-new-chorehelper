"""Entity for a manually-scheduled chore."""

from __future__ import annotations

from datetime import date

from .chore import Chore


class BlankChore(Chore):
    """Chore without a schedule: due dates come only from `add_date`."""

    def _find_candidate_date(self, day1: date) -> date | None:
        return None
