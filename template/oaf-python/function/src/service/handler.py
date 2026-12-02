"""The triggers, and nothing else.

Everything that decides anything lives in ``usecases.py``; everything
that touches the outside world lives beside it in an adapter. This file
only wires them together, which is what keeps the decisions testable
without a broker, a database or Odoo.

    HTTP    POST /v1/things      a caller asks for work
    queue   a message arrives    the platform retries what fails
    cron    the clock ticks      whatever has to happen on a schedule

The platform has already authenticated the caller, parsed the body,
guarded against a repeat and opened a trace before this runs.
"""

from __future__ import annotations

from typing import Any

from fabric_py.runtime import Answer, Context, Router, handler

from . import usecases
from .store import Store

routes = Router()


@routes.post("/v1/things")
@handler.describe(
    tags=["things"],
    responses={"202": usecases.Accepted},
)
def create(ctx: Context, params: dict[str, str], payload: Any) -> Answer:
    """Take what a caller sent and record it.

    The use case returns a decision; turning it into an HTTP status is
    the edge's job, which is why it happens here and not there.
    """
    outcome = usecases.accept(payload, store=Store(ctx), announce=_announce(ctx))

    if isinstance(outcome, usecases.Rejected):
        return Answer(
            422,
            {
                "status": "Rejected",
                "errors": [
                    {"field": p.field, "code": p.code, "message": p.message}
                    for p in outcome.problems
                ],
            },
        )

    return Answer(
        202,
        {
            "status": "Already queued" if outcome.already_had_it else "Queued",
            "reference": outcome.reference,
            "externalId": outcome.external_id,
        },
    )


@routes.get("/v1/things/<thing_id>")
def read(ctx: Context, params: dict[str, str], payload: Any) -> Answer | dict:
    """What happened to one thing. The first question asked in an incident."""
    found = Store(ctx).find(params["thing_id"])
    if found is None:
        return Answer(404, {"error": "no such thing"})
    return found


@handler.on_event(idempotency="both", dedupe_key="ref", lock_key="id", routes=routes)
def handle(event: Any, ctx: Context) -> dict:
    """Answer whichever way this invocation arrived.

    An HTTP call matching a route never reaches here -- the router
    answers it. This is the queue and the clock.
    """
    if ctx.trigger == "cron":
        return {"status": "swept", "count": usecases.sweep(store=Store(ctx))}

    return usecases.process(event, store=Store(ctx))


def _announce(ctx: Context):
    """Publish an event. The country rides on the routing key."""

    def announce(country: str, thing_id: str) -> None:
        ctx.publish(f"{ctx.config('event-prefix', 'oaf')}.{country}.thing.add", {"id": thing_id})

    return announce
