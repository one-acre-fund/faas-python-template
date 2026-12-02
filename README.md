# One Acre Fund Python template

A microservice, not a function. `faas-cli new --lang oaf-python` gives
you a package with layers, tests that run in the build, a manifest that
generates the deployment, and a page that documents the service — before
you have written a line.

```bash
faas-cli template pull https://github.com/one-acre-fund/faas-python-template
faas-cli new my-service --lang oaf-python
```

## What you get

```
my-service/
  index.py                 the process. Never edited by a service.
  function/
    src/service/
      handler.py           the triggers, and nothing else
      usecases.py          what this service decides
      store.py             what it touches
    tests/unit/            no broker, no database — run in the build
    tests/integration/     the real handler, stand-ins behind it
    manifest.yaml          what deploys
    run_local.py           the whole service on a laptop
    .importlinter          the dependency rule, enforced
    pyproject.toml         one lint and test configuration
```

## What the platform already does

A service writes none of this:

| | |
|---|---|
| authentication | API key, cron and queue connectors |
| idempotency | dedupe claim, entity lock, ledger |
| failure | transient, needs-fix, permanent — the class decides the retry |
| observability | structured logs with PII masking, Elastic APM traces |
| configuration | feature flags, per-entity runtime overrides |
| documentation | `/docs`, `/openapi.json`, `/asyncapi.json`, `/describe` |
| health | `/healthz` |

## The build is the gate

The image does not build unless all four pass:

```
ruff check              style and likely bugs
lint-imports            the dependency rule
pytest tests/unit       with coverage, written to coverage.xml
pytest tests/integration    skippable with RUN_INTEGRATION_TESTS=false
```

A service whose own tests fail is never pushed, and the coverage number
on a README is measured rather than claimed.

## The rule worth knowing

A use case may know *what* a store is. It must never know *that it is
Postgres*. That is why `usecases.py` takes what it needs as arguments
and imports neither `store` nor `fabric` — and why its tests need no
infrastructure to run.

`.importlinter` makes that a build failure rather than a review comment.
