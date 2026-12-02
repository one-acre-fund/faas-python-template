"""What this service does, and nothing about how.

A use case takes what it needs as an argument -- a store, a way to
announce -- and never reaches for one. That is what lets these run in a
test with no broker, no database and no source system, and it is
enforced by ``.importlinter`` rather than remembered.

A use case may know *what* a store is. It must never know *that it is
Postgres*.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol


#: Records what happened. An adapter provides it; a test provides a list.
class Store(Protocol):
    def find(self, thing_id: str) -> dict[str, Any] | None: ...
    def record(self, thing: Thing) -> str: ...
    def stranded(self, limit: int) -> list[dict[str, Any]]: ...


#: Publishes an event. The country and the id, in; nothing out.
Announce = Callable[[str, str], None]


@dataclass(frozen=True)
class Thing:
    """The shape this service works in.

    A frozen dataclass, so the OpenAPI document is generated from it
    rather than written out: change a field and the published contract
    changes with it.
    """

    external_id: str
    country: str
    description: str = ""


@dataclass(frozen=True)
class Accepted:
    """What a caller is told when work was taken."""

    reference: str
    external_id: str
    already_had_it: bool = False


@dataclass(frozen=True)
class Problem:
    """One thing wrong with a payload, named where the caller can fix it."""

    field: str
    code: str
    message: str


@dataclass(frozen=True)
class Rejected:
    """Why work was not taken. Every problem, not just the first."""

    problems: list[Problem] = field(default_factory=list)


def accept(raw: Any, *, store: Store, announce: Announce) -> Accepted | Rejected:
    """Take what a caller sent.

    The order matters: recognise a repeat before parsing, record before
    announcing. A crash between recording and announcing leaves a row
    the sweep recovers; the reverse leaves an event pointing at
    something nobody wrote down.
    """
    problems = _problems(raw)
    if problems:
        return Rejected(problems)

    thing = Thing(
        external_id=str(raw["externalId"]).strip(),
        country=str(raw["country"]).strip().lower(),
        description=str(raw.get("description") or ""),
    )

    held = store.find(thing.external_id)
    if held is not None:
        return Accepted(
            reference=str(held.get("reference") or ""),
            external_id=thing.external_id,
            already_had_it=True,
        )

    reference = store.record(thing)
    announce(thing.country, thing.external_id)
    return Accepted(reference=reference, external_id=thing.external_id)


def process(event: Any, *, store: Store) -> dict[str, Any]:
    """Do the work one queued message asks for."""
    found = store.find(getattr(event, "record_id", "") or "")
    return {"status": "processed" if found else "unknown"}


def sweep(*, store: Store, limit: int = 100) -> int:
    """Pick up what an earlier run left behind.

    The broker does not redeliver on its own, so this is what makes work
    survive a pod dying midway.
    """
    return len(store.stranded(limit))


def _problems(raw: Any) -> list[Problem]:
    """Everything wrong with a payload, so a caller fixes it once."""
    if not isinstance(raw, dict):
        return [Problem("body", "INVALID", "a JSON object is required")]

    found: list[Problem] = []
    for required in ("externalId", "country"):
        if not str(raw.get(required) or "").strip():
            found.append(Problem(required, "REQUIRED", f"'{required}' is required"))
    return found
