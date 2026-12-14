"""Digest-bound slice reads and explicit in-memory hydraulic downloads."""

import csv
import io
import zipfile
from fastapi.responses import Response
import hydraulic
from morph import fields, require, encode, sha, bits
from transport_export import graph

LIMIT = 4 * 1024**2


def section(r, q, data):
    fields(q, "plane index digest")
    result = hydraulic.section(r, data, q["plane"], q["index"])
    require(len(encode(result)) < LIMIT)
    return result


def deliver(r, q, data, source, tick):
    fields(q, "format digest mask full plane index")
    ext = q["format"]
    require(
        ext in ("csv", "json", "zip", "svg")
        and type(q["mask"]) is type(q["full"]) is bool
        and (ext == "zip" or not (q["mask"] or q["full"]))
    )
    view = hydraulic.section(r, data, q["plane"], q["index"])
    payload = dict(
        schema="esresearch.stokes-snapshot/1.0", result=r, resultSHA256=q["digest"]
    )
    files = {
        "manifest.json": encode(dict(payload=payload, sha256=sha(encode(payload))))
    }
    rows = r["base"]["profile"]
    table = io.StringIO()
    writer = csv.DictWriter(table, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    files["profile.csv"] = table.getvalue().encode()
    files["profile.svg"] = graph(
        "Stokes · " + r["base"]["axis"], rows, "positionUM", ["rateNLS"]
    )
    if ext == "zip":
        files["section.json"] = encode(view)
        if q["mask"]:
            raw = bits(source[1][1])
            require(sha(raw) == r["source"]["maskSHA256"])
            files["solid.bits"] = raw
        if q["full"]:
            require(
                sum(a.nbytes for a in data.values()) <= LIMIT,
                "Full fields exceed 4 MiB. Export the selected section instead.",
            )
            for k, a in data.items():
                tick()
                b = hydraulic.binary(a)
                require(sha(b) == r["fields"][k]["sha256"])
                files[k + ".bin"] = b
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
    require(len(raw) <= LIMIT, "Bundle exceeds 4 MiB. Choose a section export.")
    digest = sha(raw)
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f'attachment; filename="ESResearch-Hydraulic-{digest[:12]}.{ext}"',
            "X-Content-SHA256": digest,
        },
    )
