"""The service as it is actually invoked.

Integration tests drive the real handler through the real auth policy,
router and idempotency guards, with the broker, cache and database
replaced in memory. The code under test is the code that runs in the
cluster; only what it talks to is local.

Skippable at build time through RUN_INTEGRATION_TESTS, for an
environment where even the in-memory stand-ins cannot start. Unit tests
never are.
"""

import json

import pytest
from fabric_py.dev import LocalRun, cron_event, http_event

from service import handler


@pytest.fixture
def run():
    with LocalRun(
        service_name="oaf-service",
        exchange="oaf_ex",
        countries=["ke"],
    ) as local:
        yield local


def post(body, path="/v1/things"):
    response = handler.handle(http_event(body, path=path))
    return response["statusCode"], json.loads(response["body"])


def test_a_caller_without_credentials_is_refused(run):
    """The real auth policy runs here, not a stand-in for it."""
    from fabric_py.dev.local import _Delivery

    response = handler.handle(_Delivery({"externalId": "A-1"}, {}, path="/v1/things"))

    assert response["statusCode"] == 401


def test_accepted_work_reaches_the_broker(run):
    status, body = post({"externalId": "A-1", "country": "ke"})

    assert status == 202
    assert body["reference"]
    assert [key for key, _ in run.broker.published] == ["oaf.ke.thing.add"]


def test_the_same_request_twice_is_recorded_once(run):
    post({"externalId": "A-1", "country": "ke"})
    status, body = post({"externalId": "A-1", "country": "ke"})

    assert status == 202
    assert len(run.broker.published) == 1, "the second call announces nothing"


def test_an_unknown_thing_answers_404(run):
    status, _ = post(None, path="/v1/things/nope")

    assert status == 404


def test_the_clock_sweeps_what_was_left_behind(run):
    response = handler.handle(cron_event())

    assert json.loads(response["body"])["status"] == "swept"


def test_the_service_describes_itself(run):
    """Every service answers these, with no credentials and no wiring."""
    for path in ("/describe", "/openapi.json", "/asyncapi.json"):
        response = handler.handle(http_event(None, method="GET", path=path))
        assert response["statusCode"] == 200, path
