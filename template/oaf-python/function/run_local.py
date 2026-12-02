#!/usr/bin/env python3
"""See this service work, on your laptop, with nothing installed.

    python function/run_local.py

No OpenFaaS, no Kubernetes, no broker, no database. Those are replaced
with in-memory stand-ins; the handler, the use cases and the adapters
are the real ones. A local run that exercised different code would
prove nothing.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from fabric_py.dev import LocalRun, cron_event, http_event  # noqa: E402

from service import handler  # noqa: E402


def step(number, title, detail):
    print(f"\n  STEP {number}: {title}")
    print(f"  {detail}")


def call(event):
    return json.loads(handler.handle(event)["body"])


def main():
    print()
    print("=" * 70)
    print("  A request arrives, is recorded, and is announced")
    print("=" * 70)

    with LocalRun(service_name="oaf-service", exchange="oaf_ex", countries=["ke"]) as run:
        step(1, "A caller sends work", "Validated, recorded, then announced -- in that order.")
        answer = call(http_event({"externalId": "A-1", "country": "ke"}, path="/v1/things"))
        print(f"     -> {answer['status']}  reference {answer['reference']}")
        for key, _ in run.broker.published:
            print(f"     published {key}")

        step(2, "The same work arrives again", "A lost response, a retry, a resend.")
        answer = call(http_event({"externalId": "A-1", "country": "ke"}, path="/v1/things"))
        print(f"     -> {answer['status']}  (nothing written or announced twice)")

        step(3, "A payload with faults", "Every problem at once, so it is fixed in one pass.")
        answer = call(http_event({}, path="/v1/things"))
        for problem in answer["errors"]:
            print(f"     {problem['field']}: {problem['message']}")

        step(4, "The clock ticks", "Picking up whatever an earlier run left behind.")
        print(f"     -> {call(cron_event())}")

        step(5, "The service describes itself", "No annotations, no wiring.")
        described = call(http_event(None, method="GET", path="/describe"))
        print(f"     {described['name']} · triggers "
              f"{[t['kind'] for t in described['triggers']]}")

    print("""
  WHAT TO DO NEXT
  ------------------------------------------------------------
  Your code:        function/src/service/
  What deploys:     function/manifest.yaml
  Run the tests:    pytest function/tests
  The API page:     /docs on a deployed service
""")


if __name__ == "__main__":
    main()
