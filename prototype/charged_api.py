"""One volatile job with a hard subprocess deadline and digest-bound exports."""

import io
import json
import secrets
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from issue import study_error, tagged
from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
import charged
from charged import require, fields, sha, encode, Invalid, LIMIT


def chart(result, digest):
    rows = result["profile"]
    z = rows["z"]
    R = rows["radius"]

    def point(i):
        return 64 + 790 * z[i] / z[-1], 325 - 255 * R[i] / max(R)

    path = " ".join("%.5f,%.5f" % point(i) for i in range(len(z)))
    marks = []
    for j in range(len(z) - 1):
        if max(rows["slope"][j], rows["aspect"][j]) > 0.1:
            marks.append(
                f'<rect x="{point(j)[0]}" y="70" width="{point(j + 1)[0] - point(j)[0]}" height="255" fill="#efb061"/>'
            )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 930 408" width="930" height="408"><title>Wet radius versus distance · {digest}</title>'
        '<rect width="930" height="408" fill="white"/><g font-family="sans-serif" fill="#173452">'
        '<text x="64" y="30">S3   Wet radius · mathematical profile only</text>'
        '<text x="64" y="53">Amber intervals start where |dR/dz| or R/L exceeds 0.1</text>'
        + "".join(marks)
        + f'<path d="M64 70 V325 H854" stroke="black" fill="none"/><polyline points="{path}" fill="none" stroke="#0067b2" stroke-width="2"/>'
        f'<text x="4" y="68">{max(R) * 1e6:.3g} µm</text><text x="53" y="345">0</text>'
        f'<text x="752" y="345">z = {z[-1] * 1e3:.5g} mm</text><text x="64" y="381" font-size="13">SHA-256 {digest}</text></g></svg>'
    ).encode()


def deliver(result, q):
    fields(q, "digest format")
    raw = encode(result)
    digest = sha(raw)
    kind = q["format"]
    require(
        kind in ("json", "csv", "svg", "zip") and q["digest"] == digest,
        "Stale study or invalid format.",
    )
    files = {"manifest.json": encode(dict(digest=digest, result=result))}
    # The worker's JSON transport sorts keys. Direct calls must use the same CSV order.
    profile = result["profile"]
    columns = "z radius diameter speed strain total external charge convective conductive slope aspect localRe inertia gravity viscous capillary normal polarization shear".split()
    require(set(columns) == set(profile))
    rows = {k: profile[k] for k in columns}
    files["profile.csv"] = (
        ",".join(rows)
        + ",outside_advisory,study_sha256\n"
        + "".join(
            ",".join(map(str, row)) + f",{int(max(s, a) > 0.1)},{digest}\n"
            for row, s, a in zip(zip(*rows.values()), rows["slope"], rows["aspect"])
        )
    ).encode()
    files["profile.svg"] = chart(result, digest)
    if kind == "zip":
        files["SHA256SUMS"] = "".join(
            sha(v) + "  " + k + "\n" for k, v in files.items()
        ).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as archive:
            for name, data in files.items():
                archive.writestr(
                    zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED
                )
        body = buf.getvalue()
    else:
        body = files["manifest.json" if kind == "json" else "profile." + kind]
    require(0 < len(body) <= LIMIT, "Download exceeds limit.")
    h = sha(body)
    return Response(
        body,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="charged-{h[:12]}.{kind}"',
            "X-Content-SHA256": h,
        },
    )


class Session:
    def __init__(self, ttl=900):
        self.lock = threading.RLock()
        self.worker = threading.Lock()
        self.key = self.timer = self.proc = self.result = None
        self.ttl = ttl
        self.closed = False

    def clear(self, key=None, end=False):
        with self.lock:
            if key is not None and key != self.key:
                return
            self.closed |= end
            if self.timer:
                self.timer.cancel()
            if self.proc and self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait()
            self.proc = self.timer = self.result = self.key = None

    def run(self, d):
        action = d.get("action")
        with self.lock:
            require(not self.closed, "Session closed.")
            if action == "start":
                fields(d, "action")
                self.clear()
                self.used = False
                self.key = secrets.token_hex(16)
                self.timer = threading.Timer(self.ttl, self.clear, args=(self.key,))
                self.timer.daemon = True
                self.timer.start()
                return dict(key=self.key)
            fields(d, "action key payload")
            key = d["key"]
            q = d["payload"]
            guard(
                self.key and self.key == key, "Study expired or cancelled. Solve again."
            )
            if action == "cancel":
                fields(q, "")
                self.clear()
                return dict(cancelled=True)
            if action == "export":
                require(self.result is not None)
                return deliver(self.result, q)
            require(action == "calculate" and not self.used)
            self.used = True
            charged.scale(q)
        begin = time.monotonic()
        try:
            with self.worker:
                with self.lock:
                    guard(key == self.key, "Cancelled.")
                    proc = subprocess.Popen(
                        [sys.executable, "-E", "-s", "-B", str(Path(charged.__file__).resolve())],
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    self.proc = proc
                try:
                    raw, _ = proc.communicate(
                        encode(q), timeout=max(0, 25 - (time.monotonic() - begin))
                    )
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise tagged(
                        Invalid("25 s deadline reached. No profile retained."),
                        "worker.deadline",
                        "resource",
                    )
                finally:
                    with self.lock:
                        if self.proc is proc:
                            self.proc = None
                with self.lock:
                    guard(key == self.key, "Cancelled.")
                    require(
                        proc.returncode == 0 and 0 < len(raw) < LIMIT - 1024,
                        "Numerical worker failed.",
                    )
                    obj = json.loads(raw)
                    if "error" in obj:
                        raise tagged(
                            Invalid(obj["error"]), "worker.numerical", "solver"
                        )
                    require(
                        obj["input_sha256"] == sha(encode(q))
                        and obj["schema"] == charged.VERSION + "-result"
                    )
                    ms = (time.monotonic() - begin) * 1000
                    require(ms <= 25000, "Solver deadline exceeded.")
                    self.result = obj
                    return dict(result=obj, digest=sha(raw), ms=ms)
        except Exception:
            self.clear(key)
            raise


def guard(ok, message):
    if not ok:
        raise tagged(Invalid(message), "study.expired", "expired")


def register(app):
    session = Session()

    @app.post("/api/charged")
    async def job(request: Request):
        try:
            body = await request.json()
            require(not request.url.query)
            value = await run_in_threadpool(session.run, body)
            return value if isinstance(value, Response) else JSONResponse(value)
        except Invalid as err:
            return study_error(err, "charged", body)
        except Exception:
            return JSONResponse(
                dict(
                    error="Charged jet refused. Check inputs and solver installation."
                ),
                422,
            )

    return session
