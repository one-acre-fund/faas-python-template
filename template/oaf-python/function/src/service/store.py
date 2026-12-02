"""Where work is recorded.

The adapter side of the dependency rule: this knows it is Postgres, and
nothing above it does. Every service on the platform writes to the same
``sync_status_logs`` table, so an operator answers "what happened to
this?" the same way whichever service they are looking at.
"""

from __future__ import annotations

from typing import Any

from fabric_py.runtime import Context
from fabric_py.sync import SyncLedger, SyncRecord

from .usecases import Thing

#: The name this service's rows carry. Shared by every function that
#: works on the same records, because it is part of the cache key as
#: well as the column -- two names means two views of one thing.
LEDGER_SERVICE = "oaf-service"

SOURCE = "caller"
TARGET = "downstream"


class Store:
    """The ledger, in the shape the use cases asked for."""

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx
        self.ledger = SyncLedger(
            service=LEDGER_SERVICE,
            source=SOURCE,
            target=TARGET,
            country=ctx.country or "",
        )

    def find(self, thing_id: str) -> dict[str, Any] | None:
        return self.ledger.get(self._key(thing_id))

    def record(self, thing: Thing) -> str:
        """Write the row before the work starts.

        It is the proof the work was in flight when a pod died, which is
        what the sweep looks for.
        """
        reference = f"{thing.country.upper()}-{thing.external_id}"
        self.ledger.begin(
            SyncRecord(
                event_key=self._key(thing.external_id),
                source=SOURCE,
                target=TARGET,
                source_id=thing.external_id,
                reference_number=reference,
                service_name=LEDGER_SERVICE,
                remark={"thing": {"id": thing.external_id, "country": thing.country}},
            )
        )
        return reference

    def stranded(self, limit: int) -> list[dict[str, Any]]:
        """Rows left pending past the stale threshold."""
        return self.ledger.stuck_pending(limit=limit)

    def _key(self, thing_id: str) -> str:
        """One key per record, so a repeat is recognised rather than rewritten."""
        return f"{SOURCE}:{thing_id}"
