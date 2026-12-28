"""Source-free, authenticated Janus slot. No S1 upload or client file paths."""

import csv
import io
import json
import subprocess
import sys
import time
import zipfile
from pathlib import Path
from issue import study_error, tagged
from fastapi import Request
from fastapi.responses import Response, JSONResponse
from starlette.concurrency import run_in_threadpool
import charged_api
import janus
from janus import sha, encode, Invalid, LIMIT, require, exact


def table(result, digest):
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    if "runs" not in result:
        keys = "ceiling curvature sag sagVolume required volume pressureMargin volumeMargin status".split()
        w.writerow(
            [
                "limit_Pa",
                "curvature_per_m",
                "sag_m",
                "sag_m3",
                "required_Pa",
                "required_m3",
                "margin_Pa",
                "margin_m3",
                "status",
                "study_sha256",
            ]
        )
        w.writerow([result[k] for k in keys] + [digest])
    else:
        keys = "t drop height angle pressure through side flux release work dissipation residual energy mass mismatch".split()
        ids = sorted(p["id"] for p in result["inputs"]["paths"])
        w.writerow(
            [
                "inlet",
                "terminal",
                "time_us",
                "drop_um3",
                "height_um",
                "angle_deg",
                "pressure_Pa",
                "through_um3",
                "storage_um3",
                "integrated_um3",
                "release_pJ",
                "work_pJ",
                "dissipation_pJ",
                "residual_pJ",
                "energy_error",
                "mass_error",
                "flux_error",
            ]
            + [
                k + "_" + label
                for k in ids
                for label in ("x_um", "q_um3_per_us", "completed", "entry_Pa")
            ]
            + ["study_sha256"]
        )
        for run in result["runs"]:
            for s in run["states"]:
                extra = {}
                for i, path in enumerate(run["paths"]):
                    stage = s["stage"][i]
                    extra[path["id"]] = [
                        s["x"][i],
                        s["q"][i],
                        stage,
                        path["pc"][stage] if stage < len(path["pc"]) else None,
                    ]
                w.writerow(
                    [run["face"], run["status"]]
                    + [s[k] for k in keys]
                    + [a for key in ids for a in extra.get(key, [None] * 4)]
                    + [digest]
                )
    return buf.getvalue().encode()


def graph(result, digest):
    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="920" height="420" viewBox="0 0 920 420"><rect width="920" height="420" fill="white"/><g font-family="sans-serif" fill="#102c43">'
    ]

    def text(x, y, value):
        parts.append(f'<text x="{x}" y="{y}" font-size="14">{value}</text>')

    if "runs" in result:
        text(60, 32, "Finite droplet · fraction of initial liquid · synthetic paths")
        text(
            60,
            56,
            "Blue = remaining     Orange = side storage     Green = through inventory",
        )
        end = result["clock"][-1]
        for m, run in enumerate(result["runs"]):
            x = 55 + m * 440
            text(
                x,
                90,
                run["face"]
                + " inlet · "
                + run["status"]
                + f" · {run['duration']:.6g} µs",
            )
            parts.append(f'<path d="M{x} 110v220h385" fill="none" stroke="#334e67"/>')
            text(x - 19, 114, "1")
            text(x - 19, 330, "0")
            text(x, 352, "0")
            text(x + 275, 352, f"{end:.6g} µs")
            for key, color in zip(
                ["drop", "side", "through"], ["#0769c1", "#bc5009", "#047558"]
            ):
                pts = [
                    f"{x + 385 * s['t'] / (end or 1):.6g},{330 - 220 * s[key] / run['initial']:.6g}"
                    for s in run["states"]
                ]
                px, py = pts[-1].split(",")
                parts.append(
                    f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{" ".join(pts)}"/><circle cx="{px}" cy="{py}" r="3" fill="{color}"/>'
                )
    else:
        text(50, 35, "Independent pinned aperture · conditional geometry only")
        b = result["inputs"]["radius"]
        text(
            50,
            62,
            f"Radius {b * 1e6:.5g} µm · {result['inputs']['pressure']:.5g} Pa · {result['status']}",
        )
        parts.append(
            '<path d="M60 110H260M660 110H860" stroke="#334e67" stroke-width="8"/>'
        )
        if result["sag"] is not None:
            sag = result["sag"] * 200 / b
            curve = (
                f"A{(40000 + sag * sag) / (2 * sag)} {(40000 + sag * sag) / (2 * sag)} 0 0 0 660 110"
                if sag
                else "H660"
            )
            parts.append(
                f'<path d="M260 110{curve}" stroke="#0769c1" stroke-width="3" fill="none"/>'
            )
            text(55, 350, f"Sag {result['sag'] * 1e6:.6g} µm")
        else:
            text(300, 175, "No minor-cap equilibrium")
        if result["required"] is not None:
            y = 110 + 200 * result["inputs"]["gap"] / b
            parts.append(
                f'<path d="M230 {y}h460" stroke="#bd570a" stroke-dasharray="6 4"/>'
            )
            text(695, y, f"Gap {result['inputs']['gap'] * 1e6:.6g} µm")
    text(50, 391, "Result SHA-256 " + digest)
    return ("".join(parts) + "</g></svg>").encode()


def deliver(result, q):
    exact(q, "format digest")
    digest = sha(encode(result))
    kind = q["format"]
    require(
        kind in ("json", "csv", "svg", "zip") and q["digest"] == digest,
        "Invalid format or stale digest.",
    )
    files = {
        "manifest.json": encode(dict(result=result, digest=digest)),
        "profile.csv": table(result, digest),
        "profile.svg": graph(result, digest),
    }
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
    require(0 < len(body) <= LIMIT, "Download exceeds 4 MiB.")
    h = sha(body)
    prefix = "janus" if "runs" in result else "aperture"
    return Response(
        body,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="{prefix}-{h[:12]}.{kind}"',
            "X-Content-SHA256": h,
        },
    )


class Session(charged_api.Session):
    def run(self, d):
        op = d.get("action")
        if op in ("start", "cancel"):
            exact(d, "action" if op == "start" else "action key payload")
            if op == "cancel":
                exact(d["payload"], "")
            return super().run(d)
        exact(d, "action key payload")
        key, q = d["key"], d["payload"]
        with self.lock:
            guard(
                not self.closed and self.key and self.key == key,
                "Expired or cancelled. Calculate again.",
            )
            if op == "export":
                require(self.result is not None, "Apply a study first.")
                return deliver(self.result, q)
            require(
                op == "calculate" and not self.used, "Unknown or repeated operation."
            )
            self.used = True
        begin = time.monotonic()
        try:
            janus.validate(q)
            with self.worker:
                with self.lock:
                    guard(self.key == key, "Cancelled.")
                    self.proc = proc = subprocess.Popen(
                        [sys.executable, "-E", "-s", "-B", str(Path(janus.__file__).resolve())],
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        stdin=subprocess.PIPE,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                try:
                    raw, _ = proc.communicate(
                        encode(q), timeout=max(0, 25 - (time.monotonic() - begin))
                    )
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.communicate()
                    raise tagged(
                        Invalid("25 s deadline exceeded. Neither direction retained."),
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
                        "Solver refused the study. No result retained.",
                    )
                    obj = json.loads(raw)
                    if "error" in obj:
                        raise tagged(
                            Invalid(obj["error"]), "worker.numerical", "solver"
                        )
                    require(
                        obj["schema"] == q["schema"] + "-result"
                        and obj["input_sha256"] == sha(encode(q))
                        and raw == encode(obj),
                        "Invalid worker payload.",
                    )
                    ms = (time.monotonic() - begin) * 1000
                    require(ms <= 25000, "Deadline exceeded.")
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

    @app.post("/api/janus")
    async def job(request: Request):
        try:
            body = await request.json()
            require(not request.url.query, "Query parameters are not supported.")
            out = await run_in_threadpool(session.run, body)
            return out if isinstance(out, Response) else JSONResponse(out)
        except Invalid as exc:
            return study_error(exc, "janus", body)
        except Exception:
            return JSONResponse(
                dict(
                    error="Janus study failed. Verify dimensions and supported ranges."
                ),
                422,
            )

    return session
