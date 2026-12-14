"""Explicit browser responses only. Never use run stores or publication services."""

import hashlib
import io
import platform
import re
import zipfile
import numpy as np
from fastapi.responses import Response
from cal_routes import CORE, check, exact, domain, num, beta
from cal_session import canonical, digest, loads, screen, MAX_ROWS, MAX_BYTES

SCHEMA = "esresearch.calibration-artifact/1.0"
SCOPE = "Fitted scenario only. No verified observation, coverage interval or validation claim. Preserve the external data separately."


def contract(r):
    return dict(
        schema=SCHEMA,
        core=CORE,
        route=r["id"],
        model=r["model"],
        version=r["version"],
        parameter=r["parameter"],
        unit=r["unit"],
        response=r["response"],
        physical=r["limits"],
        estimator="scalar-linear/1.0",
        role="fitted",
        limitations=SCOPE,
        basis=r["basis"],
    )


def manifest(r, s):
    f, p = s["fit"], s["plan"]
    h = s.get("assessment")
    summary = (
        {k: v for k, v in h.items() if k not in ("details", "headers")} if h else None
    )
    fields = "estimate status objective information unconstrained beta uncertainty dof jacobianNorm domain".split()
    body = dict(
        **contract(r),
        python=platform.python_version(),
        numpy=np.__version__,
        bounds=p["bounds"],
        baseline=p["baseline"],
        plan=s["planDigest"],
        training=p["training"],
        scope=p["scope"],
        method=p["method"],
        groups=screen(s["training"])["groups"],
        rows=s["training"]["count"],
        eligible=p["infer"],
        assessment=summary,
        result={k: f[k] for k in fields},
        uncertaintyMethod="Conditional delta SD where supported. Exact predictors, OLS residual scale or known response covariance. No interval.",
    )
    return dict(payload=body, sha256=digest(body))


def real(x):
    check(type(x) in (float, int))
    return num(x)


def reuse(r, q):
    exact(q, "text consent")
    check(
        q["consent"] is True
        and type(q["text"]) is str
        and len(q["text"].encode()) <= MAX_BYTES,
        "Explicit consent and a compact artifact required",
    )
    obj = loads(q["text"])
    exact(obj, "payload sha256")
    a = obj["payload"]
    check(digest(a) == obj["sha256"], "Artifact digest mismatch")
    c = contract(r)
    exact(
        a,
        " ".join(c)
        + " python numpy bounds baseline plan training scope method groups rows eligible assessment result uncertaintyMethod",
    )
    check(
        all(a[k] == v for k, v in c.items()),
        "Check route, core, card, unit and artifact version",
    )
    check(
        a["scope"] in ("synthetic", "external")
        and a["method"] in ("OLS", "WLS", "GLS")
        and type(a["eligible"]) is bool
    )
    for key in ("python", "numpy"):
        check(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", a[key]))
    check(
        a["uncertaintyMethod"]
        == "Conditional delta SD where supported. Exact predictors, OLS residual scale or known response covariance. No interval."
    )
    for k in ("training", "plan"):
        check(re.fullmatch("[a-f0-9]{64}", a[k]))

    def counts(b):
        check(
            type(b["rows"]) is int
            and type(b["groups"]) is int
            and 0 <= b["groups"] <= b["rows"] <= MAX_ROWS
            and b["rows"] > 0
        )

    counts(a)
    v = a["result"]
    exact(
        v,
        "estimate status objective information unconstrained beta uncertainty dof jacobianNorm domain",
    )
    check(
        v["status"] in ("boundary", "near boundary", "interior", "algebraic inverse")
        and type(v["dof"]) is int
        and v["dof"] == a["rows"] - 1
    )
    p = real(v["estimate"])
    k = r["parameter"]
    domain(k, p)
    check(
        np.isclose(
            beta(r, p),
            real(v["beta"]),
            rtol=1e-9,
            atol=1e-15 if k == "wall_angle" else 0,
        )
    )
    check(
        real(v["objective"]) >= 0
        and real(v["information"]) > 0
        and real(v["jacobianNorm"]) >= 0
    )
    real(v["unconstrained"])
    if v["uncertainty"] is not None:
        check(
            a["eligible"] and v["status"] == "interior" and real(v["uncertainty"]) >= 0
        )
    if a["baseline"] is not None:
        domain(k, real(a["baseline"]))
    exact(a["bounds"], "low high")
    check(type(v["domain"]) is list and len(v["domain"]) == 2)
    lo, hi = v["domain"]
    check(real(lo) >= 0 and lo <= p and (hi is None or real(hi) >= p and hi > lo))
    if r["id"] == "envelope":
        check(lo > 0)
    elif a["bounds"]["low"] is None:
        check(lo == 0)
    cap = {"capture": 1.0, "angle": np.pi, "porosity": 1.0}.get(r["id"])
    if a["bounds"]["high"] is None:
        check(hi == cap)
    for key, value in zip(("low", "high"), (lo, hi)):
        if a["bounds"][key] is not None:
            domain(k, real(a["bounds"][key]))
            check(a["bounds"][key] == value)
    h = a["assessment"]
    if h is not None:
        exact(h, "digest groups rows interval metrics baseline")
        counts(h)
        check(
            a["eligible"]
            and h["groups"] == h["rows"]
            and type(h["interval"]) is bool
            and re.fullmatch("[a-f0-9]{64}", h["digest"])
            and h["digest"] != a["training"]
        )
        check((a["baseline"] is None) == (h["baseline"] is None))
        for scores in [h["metrics"]] + (
            [h["baseline"]] if h["baseline"] is not None else []
        ):
            if h["interval"]:
                exact(scores, "compatible")
                check(
                    type(scores["compatible"]) is int
                    and 0 <= scores["compatible"] <= h["rows"]
                )
            else:
                exact(scores, "bias mae rmse")
                real(scores["bias"])
                check(real(scores["mae"]) >= 0 and real(scores["rmse"]) >= 0)
    return dict(value=p, unit=r["unit"], role="fitted scenario", digest=obj["sha256"])


def figure(r, s, fmt):
    from matplotlib.figure import Figure

    fig = Figure(figsize=(7.2, 3.9), layout="constrained")
    ax, bx = fig.subplots(1, 2)
    y = [t["y"] for t in s["training"]["rows"]]
    z = s["fit"]["predictions"]
    ax.scatter(y, z, color="#214993")
    v = [min(y + z), max(y + z)]
    ax.plot(v, v, ls="--", color="#52667d")
    bx.axhline(0, lw=0.8, color="#52667d")
    bx.scatter(range(1, len(z) + 1), s["fit"]["residuals"], color="#214993")
    u = " (" + r["response"] + ")"
    ax.set(xlabel="Target" + u, ylabel="Prediction" + u)
    bx.set(xlabel="Training sequence", ylabel="Prediction − target" + u)
    for a in (ax, bx):
        a.grid(alpha=0.18)
    fig.suptitle(
        r["model"]
        + "  /  "
        + s["plan"]["method"]
        + "  /  "
        + s["plan"]["scope"]
        + " training only"
    )
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt)
    fig.clear()
    return buf.getvalue()


def deliver(r, s, q):
    exact(q, "format consent")
    fmt = q["format"]
    check(fmt in ("json", "zip", "pdf", "svg") and type(q["consent"]) is bool)
    check(
        fmt == "json" or q["consent"],
        "Raw rows or plotted observations require explicit consent",
    )
    artifact = canonical(manifest(r, s))
    if fmt == "json":
        raw = artifact
    elif fmt == "zip":
        files = {
            "artifact.json": artifact,
            **{
                k + ".json": canonical(s[k])
                for k in (
                    "training",
                    "plan",
                    "fit",
                    "holdout",
                    "assessment",
                    "holdRecords",
                )
                if k in s
            },
        }
        files["diagnostics.svg"] = figure(r, s, "svg")
        files["SHA256SUMS"] = "".join(
            hashlib.sha256(b).hexdigest() + "  " + k + "\n"
            for k, b in sorted(files.items())
        ).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for k, v in files.items():
                archive.writestr(k, v)
        raw = buf.getvalue()
    else:
        raw = figure(r, s, fmt)
    check(len(raw) <= 8 * 1024 * 1024, "Export exceeds 8 MiB")
    sha = hashlib.sha256(raw).hexdigest()
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="ESResearch-'
            + r["id"]
            + "-"
            + sha[:12]
            + "."
            + fmt
            + '"',
            "X-Content-SHA256": sha,
        },
    )
