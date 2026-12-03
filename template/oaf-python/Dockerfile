# A One Acre Fund Python microservice.
#
# Tests run inside the build, so a service that fails them is never
# pushed. Unit tests always run; integration tests can be skipped where
# their stand-ins cannot start.
ARG PYTHON_VERSION=3.12
FROM --platform=${TARGETPLATFORM:-linux/amd64} ghcr.io/openfaas/of-watchdog:0.12.5 AS watchdog
FROM --platform=${TARGETPLATFORM:-linux/amd64} python:${PYTHON_VERSION}-alpine AS build

COPY --from=watchdog /fwatchdog /usr/bin/fwatchdog
RUN chmod +x /usr/bin/fwatchdog

ARG ADDITIONAL_PACKAGE
ARG UPGRADE_PACKAGES

# Where the platform package comes from. The organisation's package
# index is private, so the build is given a URL that already carries a
# short-lived token. It is passed as a secret rather than a build
# argument: a build argument is recorded in the image's history, and
# anyone who can pull the image could read the token out of it.
#
# A build that needs no private package can leave this unset and pip
# falls back to the public index.
RUN if [ "${UPGRADE_PACKAGES}" = "true" ] || [ "${UPGRADE_PACKAGES}" = "1" ]; then apk --no-cache upgrade; fi && \
    apk --no-cache add ${ADDITIONAL_PACKAGE}

RUN addgroup -S app && adduser app -S -G app
RUN chown app /home/app
WORKDIR /home/app/

COPY --chown=app:app index.py           .
COPY --chown=app:app requirements.txt   .
RUN pip install --no-cache-dir -r requirements.txt

COPY --chown=app:app function/requirements.txt     ./function/requirements.txt
COPY --chown=app:app function/requirements-dev.txt ./function/requirements-dev.txt
RUN --mount=type=secret,id=pip_index,required=false,env=PIP_INDEX_URL \
    pip install --no-cache-dir -r function/requirements.txt && \
    pip install --no-cache-dir -r function/requirements-dev.txt

COPY --chown=app:app function/ ./function/

# -- the gate -----------------------------------------------------------------
#
# A service whose own tests fail is not a service. Coverage is written
# where the pipeline collects it, so the number on a README is measured
# rather than claimed.
ARG RUN_INTEGRATION_TESTS="true"
# Set once: import-linter resolves the service's packages the same way
# the tests and the running service do.
ENV PYTHONPATH=/home/app/function/src
RUN cd /home/app/function && \
    ruff check src tests && \
    lint-imports --config .importlinter && \
    python -m pytest tests/unit \
        --cov=src --cov-report=xml:/home/app/coverage.xml -q && \
    if [ "${RUN_INTEGRATION_TESTS}" != "false" ]; then \
        # pytest exits 5 when it collects nothing, which is not a failure:
        # a service may keep every test in tests/unit.
        python -m pytest tests/integration -q || [ $? -eq 5 ]; \
    fi

# -- the image that ships -----------------------------------------------------
#
# Tests and their dependencies stay in the build stage. What runs in the
# cluster carries only what it needs to serve traffic.
FROM --platform=${TARGETPLATFORM:-linux/amd64} python:${PYTHON_VERSION}-alpine AS ship

COPY --from=build /usr/bin/fwatchdog /usr/bin/fwatchdog
RUN addgroup -S app && adduser app -S -G app
WORKDIR /home/app/

COPY --from=build --chown=app:app /home/app/index.py           ./index.py
COPY --from=build --chown=app:app /home/app/requirements.txt   ./requirements.txt
COPY --from=build --chown=app:app /home/app/function           ./function
RUN --mount=type=secret,id=pip_index,required=false,env=PIP_INDEX_URL \
    pip install --no-cache-dir -r requirements.txt && \
    pip install --no-cache-dir -r function/requirements.txt && \
    rm -rf function/tests

# Which module index.py imports at start. Declared so a build argument
# reaches the running container: without it the image falls back to the
# scaffold's own handler and a service never serves.
ARG function_module="service.handler"
ENV function_module="${function_module}"

USER app
ENV fprocess="python index.py"
ENV cgi_headers="true"
ENV mode="http"
ENV upstream_url="http://127.0.0.1:5000"
EXPOSE 8080
HEALTHCHECK --interval=5s CMD [ -e /tmp/.lock ] || exit 1
CMD ["fwatchdog"]
