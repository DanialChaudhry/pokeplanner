"""Optional cooperative control without changing simulation randomness."""

from collections.abc import Callable
from threading import Event

from platinum.domain import reject


class WorkControl:
    def __init__(self, progress: Callable[[int, int], None] | None = None):
        """Pair a cancellation signal with an optional progress callback."""
        self.cancelled = Event()
        self.progress = progress

    def check(self) -> None:
        """Stop the analysis if cancellation was requested since the last check."""
        if self.cancelled.is_set():
            raise reject("ANALYSIS_CANCELLED", "Analysis cancelled; no partial result published")

    def report(self, completed: int, total: int) -> None:
        """Check cancellation before reporting the latest completed trial count."""
        self.check()
        if self.progress is not None:
            self.progress(completed, total)
