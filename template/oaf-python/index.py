#!/usr/bin/env python
"""The process the watchdog runs.

This file belongs to the template, not to a service. It exists so that
a service is a package with a handler in it, rather than a single
``handler.py`` the platform reaches into -- which is the difference
between writing a microservice and writing a function.

What it does, and why each part is here:

  * puts ``function/`` and ``function/src`` on the path, so a service's
    modules import as packages and their relative imports resolve,
  * imports the handler the service declared, once, at start,
  * serves every method and path, because routing belongs to the
    service and not to this file.

A service never edits this. If something here is wrong for a service,
it is wrong for all of them and belongs in the template.
"""

import os
import sys

from flask import Flask, jsonify, request
from waitress import serve

_HERE = os.path.dirname(os.path.abspath(__file__))
for _path in (os.path.join(_HERE, "function"), os.path.join(_HERE, "function", "src")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

#: Which module holds the handler. Set by the build from the manifest's
#: entrypoint, so a service chooses its own layout.
_MODULE = os.getenv("function_module", "service.handler")

_imported = __import__(_MODULE, fromlist=["handle"])
_handle = _imported.handle

app = Flask(__name__)


class Event:
    """One invocation, as the platform describes it."""

    def __init__(self) -> None:
        self.body = request.get_data()
        self.headers = request.headers
        self.method = request.method
        self.query = request.args
        self.path = request.path


class Context:
    """The process, not the request."""

    def __init__(self) -> None:
        self.hostname = os.getenv("HOSTNAME", "localhost")


@app.route("/", defaults={"path": ""}, methods=["GET", "PUT", "POST", "PATCH", "DELETE"])
@app.route("/<path:path>", methods=["GET", "PUT", "POST", "PATCH", "DELETE"])
def call_handler(path):  # noqa: ARG001 - Flask passes it; the service reads event.path
    return _format(_handle(Event(), Context()))


def _format(response):
    """Turn what a handler returned into what Flask expects."""
    if response is None:
        return "", 200
    if not isinstance(response, dict):
        return response

    body = response.get("body", "")
    if isinstance(body, (dict, list)):
        body = jsonify(body)
    elif not isinstance(body, str):
        body = str(body)

    headers = response.get("headers") or {}
    if isinstance(headers, dict):
        headers = list(headers.items())

    return body, response.get("statusCode", 200), headers


if __name__ == "__main__":
    # Threads, because a handler waits on Odoo, Postgres and the broker
    # far more than it computes.
    serve(app, host="0.0.0.0", port=5000, threads=int(os.getenv("worker_threads", "8")))
