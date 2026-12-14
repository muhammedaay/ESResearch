"""Only fixed names and generated numeric data. In-memory downloads."""

import csv
import io
import zipfile
from fastapi.responses import Response
from morph import require, fields, encode, sha


def line_data(r, p):
    if "sweep" in r:
        fields(p, "")
        q = r["request"]
        k = q["axis"]
        return k + " (" + q["inputs"][k]["unit"] + ")", "Dry diameter (nm)", r["sweep"]
    fields(p, "component index")
    k, i = p["component"], p["index"]
    require(
        k in ("phi", "Er", "Ez", "magnitude")
        and type(i) is int
        and 0 <= i < len(r["r"])
    )
    return (
        "z (m)",
        k + (" (V)" if k == "phi" else " (V/m)") + f" at r = {r['r'][i]:.6g} m",
        [(z, row[i]) for z, row in zip(r["z"], r[k], strict=True)],
    )


def plot(xlabel, ylabel, rows, reference=0):
    vs = [y for _, y in rows if y is not None]
    require(vs, "No available profile at this radius.")
    lo, hi = min(vs), max(vs)
    if hi - lo <= max(abs(hi), abs(lo), 1, reference) * 1e-8:
        margin = max(abs(hi) * 0.1, 1e-8, reference * 0.01)
        hi += margin
        lo -= margin
    a, b = rows[0][0], rows[-1][0]
    path = ""
    op = "M"
    for x, y in rows:
        if y is None:
            op = "M"
            continue
        path += f"{op}{115 + 620 * (x - a) / (b - a):.3f},{317 - 242 * (y - lo) / (hi - lo):.3f}"
        op = "L"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400" width="800" height="400">
<rect width="800" height="400" fill="white"/><g fill="#182d43" font-family="sans-serif" font-size="15">
<text x="32" y="30">ESResearch · Synthetic conditional study</text><text x="115" y="59">{ylabel}</text>
<text x="106" y="80" text-anchor="end">{hi:.5g}</text><text x="106" y="321" text-anchor="end">{lo:.5g}</text>
<text x="115" y="340">{a:.5g}</text><text x="735" y="340" text-anchor="end">{b:.5g}</text>
<text x="425" y="361" text-anchor="middle">{xlabel}</text><text x="30" y="388">Uncalibrated · See manifest for assumptions and numerical limits</text></g>
<path stroke="#556e82" d="M115 75V317H735" fill="none"/><path d="{path}" fill="none" stroke="#0861a1" stroke-width="2.5"/></svg>""".encode()


def deliver(result, payload, tick):
    fields(payload, "format profile")
    ext = payload["format"]
    require(ext in ("json", "svg", "zip"))
    reference = (
        result.get("nominal", 0) if payload["profile"].get("component") != "phi" else 0
    )
    data = line_data(result, payload["profile"])
    meta = dict(
        schema="esresearch.physics-snapshot/1.0",
        profile=payload["profile"],
        result=result,
    )
    raw = encode(dict(payload=meta, sha256=sha(encode(meta))))
    tick()
    if ext == "svg":
        raw = plot(*data, reference)
    if ext == "zip":
        table = io.StringIO()
        writer = csv.writer(table)
        writer.writerow(data[:2])
        writer.writerows(data[2])
        content = {
            "manifest.json": raw,
            "profile.csv": table.getvalue().encode(),
            "profile.svg": plot(*data, reference),
        }
        content["SHA256SUMS"] = "".join(
            sha(v) + "  " + k + "\n" for k, v in content.items()
        ).encode()
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as pack:
            for k, v in content.items():
                tick()
                pack.writestr(zipfile.ZipInfo(k), v, compress_type=zipfile.ZIP_DEFLATED)
        raw = out.getvalue()
    require(len(raw) <= 4 * 1024 * 1024)
    digest = sha(raw)
    name = "Fiber" if "sweep" in result else "Field"
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="ESResearch-{name}-{digest[:12]}.{ext}"',
            "X-Content-SHA256": digest,
        },
    )
