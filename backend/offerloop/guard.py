"""Keeps other websites from talking to the local server.

Offerloop only listens on 127.0.0.1, but a web page open in your browser can still send requests
to it ("localhost" is reachable from the page). Two simple checks stop that:

1. Host: the request must be addressed to localhost or 127.0.0.1. A page that tricks your browser into
   resolving its own name to 127.0.0.1 ("DNS rebinding") arrives with its own name in the Host header,
   so it's refused. That is what stops such a page from reading your data.
2. Origin on changes (POST, PUT, PATCH, DELETE): browsers say which site a request came from. If it
   isn't localhost, refuse it. That stops another site from clicking Analyse or Quit for you.

Requests with no Origin (the launcher, curl, tests) are allowed: only a browser can be tricked this way.
"""

from __future__ import annotations

import os
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

LOCAL_NAMES = {"127.0.0.1", "localhost", "[::1]", "::1"}
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _allowed_hosts() -> set[str]:
    # Tests add "testserver" here; nothing else should need to.
    extra = {h.strip().lower() for h in os.environ.get("OFFERLOOP_EXTRA_HOSTS", "").split(",") if h.strip()}
    return LOCAL_NAMES | extra


def _host_name(host_header: str) -> str:
    """"127.0.0.1:8770" -> "127.0.0.1"; "[::1]:8770" -> "[::1]"."""
    host = host_header.strip().lower()
    if host.startswith("["):
        return host.split("]")[0] + "]"
    return host.split(":")[0]


def add_local_only_guard(app: FastAPI) -> None:
    allowed = _allowed_hosts()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        if _host_name(request.headers.get("host", "")) not in allowed:
            return JSONResponse({"detail": "Offerloop only answers requests addressed to localhost."}, status_code=403)
        origin = request.headers.get("origin")
        if origin and request.method not in SAFE_METHODS:
            # "null" is what some sandboxed pages send; it never means our own app.
            if (urlsplit(origin).hostname or "") not in {n.strip("[]") for n in allowed}:
                return JSONResponse({"detail": "This request came from another website, so it was refused."}, status_code=403)
        return await call_next(request)
