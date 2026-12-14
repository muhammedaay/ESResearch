"""Temporary S2/S3 work slot protected by launcher middleware."""

import threading
import time
import secrets
import math
from issue import study_error, tagged
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import fiber
import field_fv
import physics_export
from morph import fields, require, Invalid, encode, sha


class Session:
    def __init__(self, ttl=900):
        self.lock = threading.RLock()
        self.worker = threading.Lock()
        self.ttl = ttl
        self.timer = None
        self.key = None
        self.result = None
        self.closed = False
        self.g1 = None
        self.serial = 0

    def remember(self, w):
        copy = None
        rec = w["records"].get("M05.field")
        if (
            rec
            and rec["calculation"]["outputs"]["M05.field"]["availability"]
            == "available"
        ):
            inp = rec["input"]["inputs"]
            if all(
                inp[k]["origin"] in ("assumed", "design")
                and inp[k]["verification"] != "disputed"
                for k in ("voltage", "gap")
            ):
                n = rec["calculation"]["normalized"]
                copy = dict(
                    digest=w["digest"],
                    voltage=n["voltage"]["value"],
                    gap=n["gap"]["value"],
                )
        with self.lock:
            if not self.closed:
                self.g1 = copy

    def clear(self, key=None, end=False, serial=None):
        with self.lock:
            if (
                key is not None
                and self.key != key
                or serial is not None
                and serial != self.serial
            ):
                return
            if self.timer:
                self.timer.cancel()
            self.key = self.timer = self.result = None
            self.serial += 1
            if end:
                self.closed = True
                self.g1 = None

    def arm(self):
        if self.timer:
            self.timer.cancel()
        self.serial += 1
        self.timer = threading.Timer(
            self.ttl, self.clear, kwargs=dict(key=self.key, serial=self.serial)
        )
        self.timer.daemon = True
        self.timer.start()

    def run(self, d):
        with self.lock:
            require(not self.closed)
            op = d.get("action")
            if op == "catalog":
                fields(d, "action")
                return dict(
                    field=[field_fv.preset(), field_fv.preset(True)],
                    fiber=[fiber.preset(k) for k in ("mass", "wet")],
                    g1=self.g1,
                    units=fiber.UNITS,
                    assume=fiber.ASSUME,
                )
            if op == "start":
                fields(d, "action")
                self.clear()
                self.key = secrets.token_hex(16)
                self.used = False
                self.arm()
                return dict(key=self.key)
            fields(d, "action key payload")
            require(
                self.key and d["key"] == self.key,
                "Expired or cancelled. Calculate again.",
            )
            q = d["payload"]
            if op == "cancel":
                fields(q, "")
                self.clear()
                return dict(cancelled=True)
            current = self.result
            if op == "calculate":
                require(not self.used, "Already applied.")
                self.used = True
                source = self.g1
            else:
                require(current is not None and op in ("export", "transfer"))
            self.arm()
            serial = self.serial
        begin = time.monotonic()

        def tick():
            guard(serial == self.serial, "Operation cancelled.")
            require(
                time.monotonic() - begin < 25, "Time limit reached. Reduce the grid."
            )

        with self.worker:
            tick()
            if op == "export":
                value = physics_export.deliver(current, q, tick)
                tick()
                return value
            if op == "transfer":
                fields(q, "consent digest")
                require(q["consent"] is True and q["digest"] == sha(encode(current)))
                value = fiber.handoff(current)
                tick()
                return dict(
                    id=value["id"],
                    request=current["request"],
                    diameter=current["dryUM"],
                )
            fields(q, "studio request compare")
            req = q["request"]
            require(type(q["compare"]) is bool and isinstance(req, dict))
            if q["studio"] == "field":
                V, _, _, gap, _, _ = field_fv.checked(req)
                if req["source"] is not None:
                    require(
                        source
                        and req["source"] == source["digest"]
                        and math.isclose(gap, source["gap"], rel_tol=1e-12)
                        and math.isclose(V, source["voltage"], rel_tol=1e-12),
                        "Applied G1 values changed. Copy again or detach.",
                    )
                out = field_fv.solve(req, q["compare"], tick)
                if req["source"] is not None:
                    out["copiedG1"] = source
            else:
                require(q["studio"] == "fiber" and not q["compare"])
                out = fiber.calculate(req, tick)
            raw = encode(out)
            require(len(raw) < 4 * 1024 * 1024 - 1024)
            with self.lock:
                tick()
                self.result = out
                return dict(
                    result=out,
                    digest=sha(raw),
                    ms=round((time.monotonic() - begin) * 1000, 2),
                )


def guard(ok, message):
    if not ok:
        raise tagged(Invalid(message), "study.expired", "expired")


def register(app):
    session = Session()

    @app.post("/api/physics")
    async def job(request: Request):
        try:
            body = await request.json()
            require(not request.url.query)
            out = await run_in_threadpool(session.run, body)
            return out if isinstance(out, Response) else JSONResponse(out)
        except Invalid as exc:
            return study_error(exc, "physics", body)
        except Exception:
            return JSONResponse(
                {"error": "Invalid simulation. Check inputs and units."}, 422
            )

    return session
