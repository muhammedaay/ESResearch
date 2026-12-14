"""Deterministic study downloads. No user-defined filenames or paths."""

import csv
import io
import platform
import zipfile
import numpy as np
from fastapi.responses import Response
from morph import fields, encode, sha, require, bits


def graph(title, rows, x, keys):
    lo = min(0, min(r[k] for k in keys for r in rows))
    hi = max(0, max(r[k] for k in keys for r in rows))
    if hi == lo:
        hi = 1
    end = rows[-1][x]
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="850" height="410" viewBox="0 0 850 410"><rect width="100%" height="100%" fill="white"/><g font-family="sans-serif" font-size="15" fill="#132d45">',
        f'<text x="22" y="30">ESResearch · {title} · Synthetic study</text><path d="M120 85V320H805" fill="none" stroke="black"/>',
        f'<text x="112" y="93" text-anchor="end">{hi:.5g}</text><text x="112" y="320" text-anchor="end">{lo:.5g}</text><text x="120" y="342">0</text><text x="805" y="342" text-anchor="end">{end:.5g}</text><text x="400" y="356">{x}</text>',
    ]
    for i, k in enumerate(keys):
        color = ["#036896", "#ae4222"][i]
        pts = [
            f"{120 + 685 * r[x] / (end or 1):.4f},{320 - 235 * (r[k] - lo) / (hi - lo):.4f}"
            for r in rows
        ]
        px, py = pts[-1].split(",")
        svg.append(
            f'<text x="{120 + i * 230}" y="62" fill="{color}">{k}</text><polyline points="{" ".join(pts)}" stroke="{color}" stroke-width="2" fill="none"/><circle cx="{px}" cy="{py}" r="3" fill="{color}"/>'
        )
    return "".join(
        svg
        + [
            '<text x="22" y="390">Conditional calculation · Assumptions and diagnostics in manifest.json</text></g></svg>'
        ]
    ).encode()


def deliver(r, p, source, tick):
    fields(p, "format digest mask")
    ext = p["format"]
    require(
        ext in ("json", "csv", "svg", "zip")
        and type(p["mask"]) is bool
        and (not p["mask"] or (source and ext == "zip"))
    )
    if source:
        title, x, keys = "Diffusion", "positionUM", ["rateMolS"]
        rows = r["base"]["faces"]
    elif "segments" in r:
        title, x, keys = "Channel", "timeUS", ["forwardUM", "reverseUM"]
        rows = r["states"]
    else:
        title, x, keys = "Jet", "timeMS", ["wetNM", "dryEqNM"]
        rows = r["states"]
    payload = dict(
        schema="esresearch.transport-snapshot/1.0",
        result=r,
        resultSHA256=p["digest"],
        requestSHA256=sha(encode(r["request"])),
        environment=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            architecture=platform.machine(),
            system=platform.system(),
        ),
    )
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    files = {
        "manifest.json": encode(dict(payload=payload, sha256=sha(encode(payload)))),
        "profile.csv": table.getvalue().encode(),
        "profile.svg": graph(title, rows, x, keys),
    }
    if ext == "zip":
        if p["mask"]:
            mask = bits(source[1][1])
            require(sha(mask) == r["source"]["maskSHA256"])
            files["solid.bits"] = mask
        files["SHA256SUMS"] = "".join(
            sha(v) + "  " + k + "\n" for k, v in files.items()
        ).encode()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as z:
            for k, v in files.items():
                tick()
                z.writestr(zipfile.ZipInfo(k), v, compress_type=zipfile.ZIP_DEFLATED)
        raw = out.getvalue()
    else:
        raw = files["manifest.json" if ext == "json" else "profile." + ext]
    require(len(raw) <= 4 * 1024 * 1024)
    digest = sha(raw)
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="ESResearch-{title}-{digest[:12]}.{ext}"',
            "X-Content-SHA256": digest,
        },
    )
