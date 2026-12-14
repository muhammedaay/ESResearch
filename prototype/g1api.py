"""Authenticated G1 actions, attached inside the existing loopback session."""

from collections import OrderedDict
from threading import Lock
from typing import Literal
from fastapi import Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from esresearch.adapters.records import decode
import g1
import simple
import g1store
import history
import delivery


class Applied(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    action: Literal["save", "md", "zip"]


class SavedWorkflow(BaseModel):
    model_config = ConfigDict(extra="forbid")
    workflow: str = Field(pattern="^" + history.ID + "$")
    action: Literal["open", "replay", "zip", "md"]


class Consent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    target: Literal["feed_concentration", "dry_mass"]
    confirmed: StrictBool


def register(app, remember, scans, share=None):
    cache = OrderedDict()
    guard = Lock()

    def publish(w):
        remember(cache, w["digest"], w, 12)
        if share:
            share("G1", w)
        for rec in w["records"].values():
            remember(scans, rec["record_sha256"], rec, 156)
        return {**g1.view(w), "balance": simple.balance(w["scenario"])}

    @app.post("/api/g1-profile")
    def profile():
        return {**g1.profile(), "sample": simple.example()}

    @app.post("/api/g1-apply")
    async def apply(req: Request):
        from starlette.concurrency import run_in_threadpool

        try:
            w = await run_in_threadpool(
                g1.evaluate, simple.process(decode(await req.body()))
            )
            return publish(w)
        except (ValueError, ArithmeticError, TypeError) as e:
            return JSONResponse({"error": str(e)[:180]}, 422)

    @app.post("/api/g1-transfer")
    def accept(c: Consent):
        if not c.confirmed:
            return JSONResponse({"error": "Explicit consent required."}, 422)
        with guard:
            w = cache.get(c.digest)
            if not w or c.target not in w["offers"] or w["errors"] or w["failures"]:
                return JSONResponse(
                    {"error": "Unavailable transfer. Apply a valid draft first."}, 409
                )
            return publish(g1.evaluate(w["scenario"], w, c.target))

    @app.post("/api/g1-applied")
    def applied(q: Applied):
        with guard:
            w = cache.get(q.digest)
            if not w or w["errors"] or w["failures"]:
                return JSONResponse(
                    {
                        "error": "Expired or malformed snapshot. Check fields and apply again."
                    },
                    409,
                )
            try:
                if q.action == "save":
                    return dict(saved=g1store.save(w))
                return delivery.deliver(
                    g1store.path_for(w["workflow"]), g1store.files(w), q.action
                )
            except FileExistsError:
                return JSONResponse(
                    {"error": "Already saved. See workflow history."}, 409
                )
            except Exception:
                return JSONResponse(
                    {
                        "error": "Archive unavailable. Check local storage and scenario size."
                    },
                    409,
                )

    @app.post("/api/g1-history")
    def listing():
        with guard:
            return g1store.listing()

    @app.post("/api/g1-saved")
    def saved(q: SavedWorkflow):
        with guard:
            try:
                if q.action == "replay":
                    return g1store.replay(q.workflow)
                w, content = g1store.read(q.workflow)
                if q.action == "open":
                    return {**w, "axes": {}}
                return delivery.deliver(g1store.path_for(q.workflow), content, q.action)
            except Exception:
                return JSONResponse(
                    {
                        "error": "Workflow missing, changed or incompatible. Review the original archive."
                    },
                    409,
                )
