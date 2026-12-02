"""What this service decides.

Unit tests run against the use cases alone -- no broker, no database,
no source system. That is the point of the dependency rule: if these
need infrastructure to run, a decision has leaked into an adapter.

They run inside the image build, so a service that fails them is never
pushed.
"""

import pytest

from service import usecases


class FakeStore:
    """A store, without Postgres. The use cases cannot tell."""

    def __init__(self, held=None):
        self.held = held or {}
        self.recorded = []

    def find(self, thing_id):
        return self.held.get(thing_id)

    def record(self, thing):
        self.recorded.append(thing)
        return f"{thing.country.upper()}-{thing.external_id}"

    def stranded(self, limit):
        return list(self.held.values())[:limit]


@pytest.fixture
def announced():
    sent = []

    def announce(country, thing_id):
        sent.append((country, thing_id))

    announce.sent = sent
    return announce


def test_work_is_recorded_before_it_is_announced(announced):
    """A crash between the two must leave a row, never a lone event."""
    store = FakeStore()

    result = usecases.accept(
        {"externalId": "A-1", "country": "ke"}, store=store, announce=announced
    )

    assert isinstance(result, usecases.Accepted)
    assert store.recorded[0].external_id == "A-1"
    assert announced.sent == [("ke", "A-1")]


def test_a_repeat_is_recognised_rather_than_recorded_twice(announced):
    """The same request arrives again: a lost response, a retry, a resend."""
    store = FakeStore(held={"A-1": {"reference": "KE-A-1"}})

    result = usecases.accept(
        {"externalId": "A-1", "country": "ke"}, store=store, announce=announced
    )

    assert result.already_had_it
    assert store.recorded == [], "nothing is written twice"
    assert announced.sent == [], "and nothing is announced twice"


def test_every_problem_is_reported_at_once(announced):
    """A caller should fix one submission, not discover faults one at a time."""
    result = usecases.accept({}, store=FakeStore(), announce=announced)

    assert isinstance(result, usecases.Rejected)
    # The decision, not the HTTP status: turning this into a 422 is the
    # handler's job, and these tests do not know about HTTP.
    assert {p.field for p in result.problems} == {"externalId", "country"}
    assert all(p.code == "REQUIRED" for p in result.problems)


def test_a_rejected_payload_records_nothing(announced):
    store = FakeStore()

    usecases.accept({"country": "ke"}, store=store, announce=announced)

    assert store.recorded == []
    assert announced.sent == []
