"""Source adapters. Each exposes pure `parse_*` functions (tested offline) and a `fetch()` that performs I/O."""

from dataclasses import dataclass, field
from datetime import datetime

from macro_lab.store import Obs


@dataclass
class FetchResult:
    observations: list[Obs] = field(default_factory=list)
    raw_paths: list[str] = field(default_factory=list)
    source_published_at: datetime | None = None
    not_modified: bool = False  # source confirmed nothing changed since last fetch (HTTP 304)
    notes: list[str] = field(default_factory=list)
    # Parts of a multi-part source that failed while others succeeded; the run is recorded as `partial`
    # (not a success), so the scheduler retries it, but the successful parts are still stored.
    errors: list[str] = field(default_factory=list)
