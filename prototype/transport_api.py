"""One volatile transport analysis per authenticated local application."""

import secrets
import threading
import time
from issue import study_error, tagged
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import evolution
import capillary
import diffusion
import transport_export
import hydraulic
import hydro_api
from morph import encode, sha, fields, require, Invalid

MODES = dict(jet=evolution, channel=capillary, diffusion=diffusion, hydraulic=hydraulic)


class Session:
    def __init__(self, morphology, ttl=900):
        self.morphology = morphology
        self.lock = threading.RLock()
        self.worker = threading.Lock()
        self.ttl = ttl
        self.closed = False
        self.serial = 0
        self.key = self.timer = self.source = self.result = None
        self.data = self.study = None

    def clear(self, key=None, end=False, serial=None):
        with self.lock:
            if (
                key is not None
                and key != self.key
                or serial is not None
                and serial != self.serial
            ):
                return
            if self.timer:
                self.timer.cancel()
            self.serial += 1
            self.key = self.timer = self.source = self.result = None
            self.data = self.study = None
            if end:
                self.closed = True

    def arm(self):
        if self.timer:
            self.timer.cancel()
        self.serial += 1
        self.timer = threading.Timer(
            self.ttl, self.clear, kwargs={"serial": self.serial}
        )
        self.timer.daemon = True
        self.timer.start()

    def run(self, d):
        with self.lock:
            require(not self.closed and type(d) is dict)
            op = d.get("action")
            if op == "catalog":
                fields(d, "action")
                return {
                    k: dict(preset=m.preset(), assumptions=m.ASSUME, limitations=m.NOTE)
                    for k, m in MODES.items()
                }
            if op in ("start", "freeze", "freezeHydraulic"):
                fields(d, "action" if op == "start" else "action key maskSHA256")
                source = None
                if op != "start":
                    s = self.morphology
                    with s.lock:
                        require(
                            s.key
                            and s.key == d["key"]
                            and s.snapshot
                            and d["maskSHA256"]
                            == s.snapshot[0]["metrics"]["maskSHA256"],
                            "S1 source expired or changed. Generate again.",
                        )
                        source = (
                            hydraulic.freeze(s.snapshot)
                            if op == "freezeHydraulic"
                            else diffusion.freeze(s.snapshot)
                        )
                self.clear()
                self.source = source
                self.study = {
                    "start": None,
                    "freeze": "diffusion",
                    "freezeHydraulic": "hydraulic",
                }[op]
                self.key = secrets.token_hex(16)
                self.arm()
                return dict(key=self.key, info=source[0] if source else None)
            fields(d, "action key payload")
            require(
                self.key and d["key"] == self.key,
                "Study expired. Start again or select geometry in S1.",
            )
            q = d["payload"]
            if op == "cancel":
                fields(q, "")
                self.clear()
                return dict(cancelled=True)
            source = self.source
            current = self.result
            data = self.data
            if op == "calculate":
                self.result = self.data = None
                current = data = None
                fields(q, "studio request")
                mode = q["studio"]
                require(
                    mode in MODES
                    and (mode == self.study if source else mode in ("jet", "channel")),
                    "Select a matching S1 study first.",
                )
            else:
                require(
                    (
                        op in ("export", "transfer")
                        or (op == "section" and data is not None)
                    )
                    and current
                    and type(q) is dict
                    and q.get("digest") == sha(encode(current)),
                    "No matching applied study.",
                )
            self.arm()
            serial = self.serial
        begin = time.monotonic()

        def tick():
            guard(self.serial == serial, "Study superseded or cancelled.")
            require(
                time.monotonic() - begin < 25,
                "Study exceeded 25 seconds. Reduce the domain.",
            )

        with self.worker:
            tick()
            if data is not None and op in ("export", "section"):
                response = (
                    hydro_api.section(current, q, data)
                    if op == "section"
                    else hydro_api.deliver(current, q, data, source, tick)
                )
                tick()
                return response
            if op == "export":
                response = transport_export.deliver(current, q, source, tick)
                tick()
                return response
            if op == "transfer":
                fields(q, "consent digest index")
                require(q["consent"] is True)
                mark = evolution.handoff(current, q["index"])
                tick()
                return dict(
                    id=mark["id"],
                    diameter=mark["values"]["d"],
                    request=dict(
                        schema="esresearch.jet-mark/1.0",
                        request=current["request"],
                        index=q["index"],
                    ),
                )
            req = q["request"]
            data = None
            if mode == "hydraulic":
                # Only present a field hint for an authenticated, live,
                # correctly shaped request. The solver also validates all bounds.
                if (
                    type(req) is dict
                    and req.keys() == hydraulic.preset().keys()
                    and req["accept"] is True
                    and req["schema"] == hydraulic.SCHEMA
                    and req["source"] == source[0]["manifestSHA256"]
                    and req["axis"] in ("X", "Y", "Z")
                    and type(req["refine"]) is type(req["reverse"]) is bool
                ):
                    v = req["viscosityPaS"]
                    if type(v) not in (int, float) or not 1e-6 <= v <= 1e4:
                        raise tagged(
                            Invalid(
                                "Use dynamic viscosity between 1e−6 and 10000 Pa s."
                            ),
                            "hydraulic.viscosity",
                            "input",
                            "viscosityPaS",
                        )
                result, data = hydraulic.solve(source, req, tick)
            else:
                result = (
                    diffusion.solve(source, req, tick)
                    if source
                    else MODES[mode].calculate(req, tick)
                )
            raw = encode(result)
            require(len(raw) < 4 * 1024 * 1024 - 4096, "Study exceeds response budget.")
            with self.lock:
                tick()
                self.result = result
                self.data = data
                return dict(
                    digest=sha(raw),
                    result=result,
                    ms=round(1000 * (time.monotonic() - begin), 2),
                )


def guard(ok, message):
    if not ok:
        raise tagged(Invalid(message), "study.expired", "expired")


def register(app, morphology):
    session = Session(morphology)

    @app.post("/api/transport")
    async def transport(request: Request):
        try:
            body = await request.json()
            require(not request.url.query)
            out = await run_in_threadpool(session.run, body)
            return out if isinstance(out, Response) else JSONResponse(out)
        except Invalid as exc:
            return study_error(exc, "transport", body)
        except Exception:
            return JSONResponse(
                {"error": "Invalid study. Check units and choices."}, 422
            )

    return session
