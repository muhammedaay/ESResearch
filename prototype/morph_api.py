"""Bounded volatile launcher session. No file, history or publication operations."""

import threading
import time
import secrets
from issue import study_error
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import fiber
import evolution
import math
import morph as geom
import morph_export as export
from morph import Invalid, require, fields, LIMITS


class Session:
    def __init__(self, ttl=LIMITS["ttl"]):
        self.ttl = ttl
        self.lock = threading.RLock()
        self.worker = threading.Lock()
        self.timer = None
        self.epoch = 0
        self.closed = False
        self.sources = {}
        self.clear()

    def clear(self, key=None, shutdown=False):
        with self.lock:
            if key is not None and key != self.key:
                return
            self.epoch += 1
            self.key = None
            self.snapshot = None
            self.comparisons = {}
            self.started = False
            if self.timer:
                self.timer.cancel()
            self.timer = None
            if shutdown:
                self.sources.clear()
                self.closed = True

    def remember(self, studio, w):
        try:
            items = (
                geom.source_profile(w, studio)
                if not w.get("errors") and not w.get("failures")
                else []
            )
        except (ValueError, TypeError, ArithmeticError, KeyError):
            items = []
        with self.lock:
            if not self.closed:
                self.sources[studio] = items

    def arm(self):
        if self.timer:
            self.timer.cancel()
        self.timer = threading.Timer(self.ttl, self.clear, args=[self.key])
        self.timer.daemon = True
        self.timer.start()

    def run(self, d):
        with self.lock:
            require(not self.closed, "Session ended.")
            op = d.get("action")
            if op == "preview":
                fields(d, "action payload")
                return export.preview(d["payload"])
            if op == "catalog":
                fields(d, "action")
                return dict(
                    presets=[geom.preset(k) for k in ("random", "aligned", "bilayer")]
                    + [export.nano()],
                    sources=sum(self.sources.values(), []),
                    limits=LIMITS,
                )
            if op == "start":
                fields(d, "action")
                self.clear()
                self.key = secrets.token_hex(16)
                self.arm()
                return dict(key=self.key)
            fields(d, "action key payload")
            require(
                self.key and d["key"] == self.key,
                "Expired or cancelled. Generate a new geometry.",
            )
            q = d["payload"]
            dry = None
            if op == "linked":
                fields(q, "request dry")
                dry = q["dry"]
                fields(dry, "id request")
                q = q["request"]
                op = "generate"
            if op == "cancel":
                fields(q, "")
                self.clear()
                return dict(cancelled=True)
            require(op in ("generate", "compare", "export"))
            if op == "generate":
                require(not self.started, "Request already consumed.")
                self.started = True
                known = {t["id"]: t for t in sum(self.sources.values(), [])}
            else:
                require(
                    self.snapshot is not None,
                    "Generate geometry before comparison or export.",
                )
            self.epoch += 1
            epoch = self.epoch
            self.arm()
        begin = time.monotonic()

        def tick():
            require(epoch == self.epoch, "Cancelled or superseded.")
            require(
                time.monotonic() - begin < LIMITS["seconds"],
                "25 second deadline reached. Choose a smaller virtual subdomain.",
            )

        with self.worker:
            tick()
            if op == "generate":
                geom.grid(q)
                if dry is not None:
                    item = (
                        evolution.restore(dry["request"])
                        if dry["request"].get("schema") == "esresearch.jet-mark/1.0"
                        else fiber.handoff(fiber.calculate(dry["request"], tick))
                    )
                    attached = [t for t in q["layers"] if t["source"] == item["id"]]
                    require(
                        item["id"] == dry["id"] and len(attached) == 1,
                        "Check transferred diameter origin.",
                    )
                    marks = attached[0]["marks"]
                    require(
                        len(marks) == 1
                        and math.isclose(
                            marks[0]["d"] * (0.001 if q["unit"] == "nm" else 1),
                            item["values"]["d"],
                            rel_tol=1e-12,
                        ),
                        "Diameter changed. Detach to enter independent marks.",
                    )
                    known[item["id"]] = item
                require(
                    all(not t["source"] or t["source"] in known for t in q["layers"]),
                    "Source expired. Copy a current applied scenario or detach.",
                )
                snap = geom.generate(q, tick)
                snap[0]["copiedAssumptions"] = [
                    known[t["source"]] if t["source"] else None for t in q["layers"]
                ]
                display = export.viewer(snap, tick)
                display["continuous"] = export.continuous(snap)
                tick()
                result = dict(
                    manifest=snap[0],
                    viewer=display,
                    elapsedMs=round((time.monotonic() - begin) * 1000, 2),
                )
                require(
                    len(geom.encode(result)) <= 4 * 1024 * 1024,
                    "Display transfer exceeds 4 MiB.",
                )
                with self.lock:
                    tick()
                    self.snapshot = snap
                return result
            with self.lock:
                tick()
                snap = self.snapshot
                comp = self.comparisons.copy()
            if op == "compare":
                fields(q, "kind")
                result = geom.compare(snap, q["kind"], tick)
                with self.lock:
                    tick()
                    self.comparisons[q["kind"]] = result
                return result
            response = export.deliver(snap, comp, q, tick)
            tick()
            return response


def register(app):
    session = Session()

    @app.post("/api/morphology")
    async def operation(request: Request):
        try:
            body = await request.json()
            require(not request.url.query)
            result = await run_in_threadpool(session.run, body)
            return result if isinstance(result, Response) else JSONResponse(result)
        except Invalid as e:
            return study_error(e, "morph", body)
        except Exception:
            return JSONResponse(
                {
                    "error": "Invalid morphology request. Check units and numerical limits."
                },
                422,
            )

    return session
