"""Session-scoped G2 API. All requests pass through server.boundary."""

import os
from collections import OrderedDict
from threading import Lock
from fastapi.responses import JSONResponse
from fastapi import Request
from esresearch.adapters.records import decode
from esresearch.domain.contract import check
from registry import descriptor
import g2
import g1
import simple
import g2store as archive
import delivery


def register(app, remember, scans, share=None):
    guard = Lock()
    sources = OrderedDict()
    samples = {}
    applied = OrderedDict()

    def keep(w):
        remember(sources, w["digest"], w, 32)
        return g2.mat_info(w)

    def profile(q):
        g2.exact(q, "mode action")
        mode = q["mode"]
        check(mode in g2.MODES, "Check mode")
        if mode not in samples:
            samples[mode] = [g2.example(m, mode) for m in ("PS", "PET")]
        draft = g2.blank(mode)
        draft["layers"] = [g2.layer_for(w) for w in samples[mode]]
        return dict(
            draft=draft,
            examples=simple.examples(),
            samples=[keep(w) for w in samples[mode]],
            prior=bool(os.getenv("ES_G1_SOURCE")),
            manual={
                k: descriptor(k) if k not in g1.CONTEXT else g1.profile()["fields"][k]
                for k in g2.MANUAL
            },
        )

    def dispatch(q):
        check(
            type(q) == dict and q.get("mode", "teaching") == "teaching", "Scenario only"
        )
        op = q.get("action")
        if op == "profile":
            return profile(q)
        if op == "list":
            g2.exact(q, "action mode origin")
            check(q["mode"] in g2.MODES, "Check mode")
            return g2.catalog(q["origin"], q["mode"])
        if op == "select":
            g2.exact(q, "action mode origin uid digest")
            w = g2.ingest(q["origin"], q["uid"])
            check(
                w["digest"] == q["digest"] and w["scenario"]["mode"] == q["mode"],
                "Source changed. Refresh the library.",
            )
            return keep(w)
        if op == "apply":
            g2.exact(q, "action draft")
            w = g2.evaluate(simple.design(q["draft"]), sources)
            remember(applied, w["digest"], w, 10)
            if share:
                share("G2", w)
            for r in w["records"].values():
                remember(scans, r["record_sha256"], r, 156)
            return g2.view(w)
        if op == "history":
            g2.exact(q, "action mode")
            check(q["mode"] in g2.MODES, "Check mode")
            return archive.listing(q["mode"])
        if op in ("save", "zip", "md"):
            g2.exact(q, "action digest")
            w = applied.get(q["digest"])
            if not w:
                return JSONResponse({"error": "Expired snapshot. Apply again."}, 409)
            if op == "save":
                try:
                    return dict(saved=archive.save(w))
                except FileExistsError:
                    return JSONResponse(
                        {"error": "Already saved. Open Design history."}, 409
                    )
            return delivery.deliver(archive.path_for(w["uid"]), archive.files(w), op)
        if op in ("open", "replay", "compare", "download-zip", "download-md"):
            g2.exact(q, "action uid other" if op == "compare" else "action uid")
            uid = q["uid"]
            check(g2.pattern(uid, g2.history.ID), "Invalid design ID")
            if op == "compare":
                return archive.comparison(uid, q["other"])
            if op == "replay":
                return archive.replay(uid)
            w, content = archive.read(uid)
            if op == "open":
                for src in w["sources"].values():
                    keep(src)
                for r in w["records"].values():
                    remember(scans, r["record_sha256"], r, 156)
                return g2.view(w)
            return delivery.deliver(archive.path_for(uid), content, op.split("-")[1])
        raise ValueError("Unknown G2 action")

    @app.post("/api/g2")
    async def endpoint(req: Request):
        from starlette.concurrency import run_in_threadpool

        def call(q):
            with guard:
                try:
                    return dispatch(q)
                except (ValueError, ArithmeticError) as e:
                    return JSONResponse({"error": str(e)[:160]}, 422)
                except Exception:
                    return JSONResponse(
                        {
                            "error": "Check scenario, library integrity and available storage."
                        },
                        409,
                    )

        return await run_in_threadpool(call, decode(await req.body()))
