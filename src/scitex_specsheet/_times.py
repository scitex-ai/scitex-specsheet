"""Parse timestamps consistently on all supported Python versions."""

from datetime import datetime


def parse_iso_time(stamp: str) -> datetime:
    """Read an ISO timestamp, including the UTC suffix used by Git."""
    if stamp.endswith("Z"):
        stamp = stamp[:-1] + "+00:00"
    return datetime.fromisoformat(stamp)
