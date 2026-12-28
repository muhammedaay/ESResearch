"""Loopback-only disposable FastAPI session. Only the launcher receives its fragment key."""

import argparse
import asyncio
import hmac
import json
import os
import secrets
import socket
import webbrowser
from typing import Literal

import uvicorn
from lifetime import Lifetime, DesktopServer
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
import sys, re
from pydantic import BaseModel, ConfigDict, Field

import morph_api
import physics_api
import charged_api
import janus_api
import transport_api
import cal_api
import simple
import g1api
import g2api
import delivery
import explore
import history
import service


def unique(items):
    result = dict(items)
    if len(result) != len(items):
        raise ValueError
    return result


def reject(value):
    raise ValueError


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["teaching"]


class Calculation(Context):
    model: str = Field(max_length=50)
    inputs: dict[str, dict]


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class Scan(Export):
    axis: str = Field(max_length=50, default="")
    low: str = Field(max_length=48, default="0")
    high: str = Field(max_length=48, default="0")
    count: int = Field(ge=25, le=100, strict=True, default=50)


class Saved(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["open", "compare", "replay", "import"]
    run: str = Field(pattern="^" + history.ID + "$")
    other: str | None = Field(default=None, pattern="^" + history.ID + "$")


class RunFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str = Field(pattern="^" + history.ID + "$")
    action: Literal["md", "zip", "folder"]


class FigureFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    publication: str = Field(pattern="^[0-9a-f]{32}$")
    action: Literal["pdf", "svg", "zip", "folder"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--test-session",
        action="store_true",
        help="Supply the ephemeral launch URL to a local review harness",
    )
    options = parser.parse_args()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        host = "127.0.0.1:" + str(sock.getsockname()[1])
        origin = "http://" + host
        ticket = secrets.token_urlsafe(32)
        key = secrets.token_urlsafe(32)
        app = FastAPI(openapi_url=None, docs_url=None, redoc_url=None)
        from collections import OrderedDict
        from threading import Lock

        from registry import CATALOG

        life = Lifetime()
        life.register(app, host, key)
        records = OrderedDict()
        series = OrderedDict()
        publications = OrderedDict()
        lock = Lock()

        def remember(store, key, value, limit):
            with lock:
                store[key] = value
                store.move_to_end(key)
                if len(store) > limit:
                    store.popitem(last=False)

        studio_scans = OrderedDict()

        morphology = morph_api.register(app)
        calibration = cal_api.register(app)
        physics = physics_api.register(app)
        charged = charged_api.register(app)
        janus = janus_api.register(app)
        transport = transport_api.register(app, morphology)

        def share_g1(studio, w):
            morphology.remember(studio, w)
            physics.remember(w)

        g1api.register(app, remember, studio_scans, share_g1)
        g2api.register(app, remember, studio_scans, morphology.remember)

        @app.post("/api/session")
        async def exchange():
            nonlocal ticket
            if ticket is None:
                return JSONResponse({"error": "Launch ticket expired"}, 401)
            ticket = None
            return {"session": key}

        @app.post("/api/catalog")
        def catalog():
            return {
                **simple.catalog(CATALOG),
                "startG2": os.environ.get("ES_START_G2") == "1",
                "startG1": os.environ.get("ES_START_G1") == "1",
            }

        @app.post("/api/apply")
        def calculate(d: Calculation):
            try:
                r = simple.model(d.model, d.inputs)
            except (ValueError, TypeError, ArithmeticError) as exc:
                return JSONResponse({"error": "Check draft • " + str(exc)[:180]}, 422)
            remember(records, r["record_sha256"], r, 64)
            return dict(record=r, axes=explore.axes(d.model, r["input"]["inputs"]))

        @app.exception_handler(RequestValidationError)
        async def malformed(req, exc):
            return JSONResponse(
                {"error": "Check the required fields and allowed choices."}, 422
            )

        @app.middleware("http")
        async def protect(req, next_handler):
            try:
                return await next_handler(req)
            except Exception:
                print("ESR_OPERATION_FAILED", file=sys.stderr)
                return JSONResponse(
                    {
                        "code": "operation.failed",
                        "category": "operation",
                        "error": "Operation failed. Check inputs and local storage.",
                    },
                    400,
                )

        @app.middleware("http")
        async def boundary(req: Request, next_handler):
            if life.closing:
                return JSONResponse({"error": "Session closing"}, 503)
            if (
                any(
                    len(req.headers.getlist(k)) > 1
                    for k in (
                        "host",
                        "origin",
                        "authorization",
                        "sec-fetch-site",
                        "content-length",
                        "content-type",
                    )
                )
                or not req.scope["path"].startswith("/")
                or req.headers.get("host") != host
                or req.headers.get("origin", origin) != origin
            ):
                return JSONResponse({"error": "Request context rejected"}, 403)
            if req.method not in ("GET", "HEAD") or req.scope["path"].startswith(
                "/api/"
            ):
                if (
                    req.method != "POST"
                    or req.headers.get("origin") != origin
                    or req.headers.get("sec-fetch-site", "same-origin") != "same-origin"
                ):
                    return JSONResponse({"error": "Same-origin POST required"}, 403)
                expected = ticket if req.scope["path"] == "/api/session" else key
                if not expected or not hmac.compare_digest(
                    req.headers.get("authorization", "").encode(),
                    ("Bearer " + expected).encode(),
                ):
                    return JSONResponse(
                        {"error": "Session authorization required"}, 401
                    )
                if req.headers.get("content-type") != "application/json":
                    return JSONResponse({"error": "JSON required"}, 415)
                size = req.headers.get("content-length", "")
                if (
                    not size.isascii()
                    or not size.isdecimal()
                    or len(size) > 6
                    or int(size) > 65536
                    or "transfer-encoding" in req.headers
                ):
                    return JSONResponse({"error": "Request too large"}, 413)
                try:
                    raw = await asyncio.wait_for(req.body(), timeout=5)
                    data = json.loads(
                        raw.decode(), object_pairs_hook=unique, parse_constant=reject
                    )
                    json.dumps(data, allow_nan=False, ensure_ascii=False).encode()
                    if type(data) != dict or len(raw) != int(size):
                        raise ValueError
                except (ValueError, TimeoutError, RecursionError):
                    return JSONResponse({"error": "Invalid request body"}, 400)
            res = await next_handler(req)
            res.headers.update(
                {
                    "Cache-Control": "no-store",
                    "Referrer-Policy": "no-referrer",
                    "X-Content-Type-Options": "nosniff",
                    "Content-Security-Policy": f"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; font-src 'self' data:; img-src 'self' data: blob:; connect-src 'self' ws://{host}; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'",
                }
            )
            return res

        @app.post("/api/save")
        def save(req: Export):
            r = records.get(req.digest)
            if not r:
                return JSONResponse({"error": "Snapshot expired. Run again."}, 409)
            try:
                with lock:
                    return {"saved": history.persist(r)}
            except FileExistsError:
                return JSONResponse({"error": "Already saved. Check Run history."}, 409)

        @app.post("/api/history")
        def listing():
            return history.listing()

        @app.post("/api/inspect")
        def inspect(req: Saved):
            try:
                with lock:
                    return history.inspect_run(req.run, req.action, req.other)
            except Exception:
                return JSONResponse(
                    {
                        "error": "Check UUID, integrity, synthetic format and duplicate folders."
                    },
                    422,
                )

        @app.post("/api/scan")
        def scan(req: Scan):
            r = records.get(req.digest) or studio_scans.get(req.digest)
            if r is None:
                return JSONResponse({"error": "Snapshot expired. Run again."}, 409)
            try:
                s = explore.manifest(
                    r,
                    req.axis,
                    service.numeric(req.low),
                    service.numeric(req.high),
                    req.count,
                )
            except (ValueError, ArithmeticError) as e:
                return JSONResponse({"error": str(e)[:180]}, 422)
            remember(series, s["manifest_sha256"], s, 6)
            return {
                **s,
                "points": [
                    {
                        k: p[k]
                        for k in ("x", "y", "availability", "reason", "science_sha256")
                    }
                    for p in s["points"]
                ],
            }

        @app.post("/api/export")
        def export(req: Export):
            s = series.get(req.digest)
            if s is None:
                return JSONResponse(
                    {"error": "Figure expired. Refresh the exploration."}, 409
                )
            with lock:
                item = delivery.Publication.archive(s)
            token = secrets.token_hex(16)
            remember(publications, token, item, 64)
            return {
                "folder": str(explore.folder("Figures") / item.directory),
                "publication": token,
            }

        @app.post("/api/run-file")
        def run_file(req: RunFile):
            try:
                _, files = history.read(req.run)
                path = explore.folder("Runs") / req.run
            except (OSError, ValueError, KeyError, TypeError, RecursionError):
                return JSONResponse(
                    {
                        "error": "Run unavailable or damaged. Refresh Run history and check the original files."
                    },
                    409,
                )
            return delivery.deliver(path, files, req.action)

        @app.post("/api/figure-file")
        def figure_file(req: FigureFile):
            item = publications.get(req.publication)
            if item is None:
                return JSONResponse(
                    {"error": "Export expired. Export the applied plot again."}, 409
                )
            try:
                path, files = item.read()
            except (OSError, ValueError):
                return JSONResponse(
                    {
                        "error": "Export missing or changed. Export the applied plot again."
                    },
                    409,
                )
            return delivery.deliver(path, files, req.action)

        @app.post("/api/quit")
        async def stop():
            life.closing = True
            return {"closed": True}

        # Only the built entry point and immutable direct asset names. No path
        # from an HTTP request is ever passed to filesystem resolution.
        root = service.HERE / "dist"
        assets = root / "assets"
        if not history.safe(root) or not history.safe(assets):
            raise RuntimeError("Unsafe application asset directory")
        allowed = {"/": root / "index.html", "/index.html": root / "index.html"}
        for item in assets.iterdir():
            if re.fullmatch(r"[a-zA-Z0-9_.-]+[.](?:js|css|woff2?|ttf)", item.name):
                allowed["/assets/" + item.name] = item

        @app.api_route("/{asset:path}", methods=["GET", "HEAD"])
        def static(request: Request):
            path = allowed.get(request.scope["path"])
            if (
                path is None
                or not all(history.safe(p) for p in (root, path.parent, path))
                or not path.is_file()
            ):
                return JSONResponse({"error": "Asset unavailable"}, 404)
            return FileResponse(path)

        server = DesktopServer(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=sock.getsockname()[1],
                access_log=False,
                # CPython 3.13.5 Proactor can raise WSAECONNRESET before
                # detaching a reset client, stranding Server.wait_closed().
                # This loop serves sockets only. Workers use synchronous Popen.
                loop="asyncio:SelectorEventLoop",
                limit_concurrency=24,
                log_level="critical",
                proxy_headers=False,
                ws="websockets",
                ws_max_size=256,
                ws_max_queue=2,
                ws_per_message_deflate=False,
                ws_ping_interval=12,
                ws_ping_timeout=45,
                timeout_graceful_shutdown=30,
            ),
            life,
            [lambda: morphology.clear(shutdown=True)] + [
                (lambda obj=obj: obj.clear(end=True))
                for obj in (charged, janus, physics, transport, calibration)
            ],
        )
        url = origin + "/#" + ticket
        sock.listen()
        if os.environ.get("ES_DESKTOP_PIPE") == "1":
            import threading

            def monitor():
                # EOF also covers a launcher killed by the operating system.
                try:
                    os.read(sys.stdin.fileno(), 1)
                finally:
                    server.should_exit = True

            threading.Thread(target=monitor, daemon=True).start()
        if options.test_session:
            print(url, flush=True)
        else:
            import threading

            def launch():
                try:
                    if webbrowser.open(url):
                        return
                except Exception:
                    pass
                server.launch_failed = True
                server.should_exit = True

            opener = threading.Timer(0.35, launch)
            opener.daemon = True
            opener.start()
            print(
                "ESResearch local workbench. Close the last tab to finish.",
                flush=True,
            )
        server.run(sockets=[sock])
        if getattr(server, "launch_failed", False):
            raise SystemExit("Cannot open the default browser.")


if __name__ == "__main__":
    main()
