"""Separate display projection and deterministic, in-memory browser exports."""

import base64
import csv
import io
import math
import zipfile
import numpy as np
from fastapi.responses import Response
from morph import LIMITS, require, fields, sha, bits, encode, noop

COLORS = [
    "#79c9eb",
    "#edaf67",
    "#79dab1",
    "#c3a3f8",
    "#ee939e",
    "#b5da79",
    "#aabdf3",
    "#dbbb99",
]


def b64(b):
    return base64.b64encode(b).decode("ascii")


def exposed(a, face):
    # Faces in -X,+X,-Y,+Y,-Z,+Z order, including each slab's cut surfaces.
    axis = 2 - face // 2
    near = np.roll(a, -1 if face % 2 else 1, axis=axis)
    edge = [slice(None)] * 3
    edge[axis] = -1 if face % 2 else 0
    near[tuple(edge)] = False
    return a & ~near


def viewer(snapshot, tick=noop):
    m, solid, _ = snapshot
    slabs = m["metrics"]["layers"]
    parts = np.split(solid, [t["offset"] for t in slabs[1:]])
    counts = []
    for part in parts:
        tick()
        counts.append(int(sum(np.count_nonzero(exposed(part, f)) for f in range(6))))
    step = max(1, math.ceil(sum(counts) / LIMITS["faces"]))
    streams = []
    start = 0
    for part, t in zip(parts, slabs):
        buf = bytearray()
        for f in range(6):
            tick()
            idx = np.flatnonzero(exposed(part, f))
            pick = idx[(-start) % step :: step]
            start += len(idx)
            z, y, x = np.unravel_index(pick, part.shape)
            buf.extend(
                np.column_stack((x, y, z + t["offset"], np.full(len(x), f)))
                .astype("u1")
                .tobytes()
            )
        streams.append(b64(buf))
    return dict(
        schema="esresearch.morphology-view/1.0",
        stride=step,
        faceCounts=counts,
        faces=streams,
        colors=COLORS[: len(slabs)],
        mask=b64(bits(solid)),
    )


def labels(snapshot):
    m, a, _ = snapshot
    result = a.astype(np.uint8)
    for i, t in enumerate(m["metrics"]["layers"]):
        z = t["offset"]
        result[z : z + t["shape"][2]] *= i + 1
    return result


def section(snapshot, plane, index):
    require(
        plane in ("XY", "XZ", "YZ") and type(index) is int,
        "Choose a plane and an integer slice.",
    )
    a = labels(snapshot)
    axis = ["XY", "XZ", "YZ"].index(plane)
    require(0 <= index < a.shape[axis], "Slice outside ROI.")
    return np.take(a, index, axis=axis)


def svg(snapshot, plane, index):
    a = section(snapshot, plane, index)
    h = snapshot[0]["metrics"]["h"]
    rows, cols = a.shape
    path = [""] * 8
    for j, row in enumerate(a[::-1]):
        bounds = np.flatnonzero(np.diff(np.r_[0, row, 0]))
        for i, end in zip(bounds, bounds[1:]):
            if row[i]:
                path[row[i] - 1] += f"M{i} {j}H{end}v1H{i}Z"
    title = f"Synthetic Boolean union · {plane} · index {index} · center {(index + 0.5) * h:g} µm · {cols * h:g} × {rows * h:g} µm · h {h:g} µm"
    shapes = "".join(f'<path fill="{c}" d="{d}"/>' for c, d in zip(COLORS, path) if d)
    scale = 840 / max(rows, cols)
    y = 58 + rows * scale
    bar = max(1, cols // 5)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 {y + 64}"><title>{title}</title><rect width="100%" height="100%" fill="#0e171e"/>'
        f'<g fill="#edf5fb" font-family="sans-serif" font-size="17"><text x="35" y="31">{title}</text>'
        f'<g transform="translate(35 48) scale({scale})" shape-rendering="crispEdges"><rect width="{cols}" height="{rows}" fill="#05090c" />{shapes}</g>'
        f'<rect x="35" y="{y}" height="4" width="{bar * scale}"/><text x="35" y="{y + 29}">{bar * h:g} µm · right +{plane[0]}, up +{plane[1]} · virtual section only</text></g></svg>'
    ).encode()


def table(metrics):
    f = io.StringIO(newline="")
    writer = csv.writer(f)
    writer.writerow(
        [
            "slab",
            "label",
            "z_start_um",
            "thickness_um",
            "h_um",
            "lambda_per_um3",
            "expected_void",
            "voxel_void",
            "solid_um3",
            "void_um3",
            "proposed",
            "intersecting",
            "cut_grains",
            "voxel_hits",
            "clipped_axis_um",
            "hypothetical_kg",
        ]
    )
    for i, t in enumerate(metrics["layers"]):
        writer.writerow(
            [
                i + 1,
                t["label"],
                t["offset"] * metrics["h"],
                t["thickness"],
                metrics["h"],
                t["rate"],
                t["target"],
                t["void"],
                t["solidVolume"],
                t["voidVolume"],
                t["proposed"],
                t["intersecting"],
                t["cutGrains"],
                t["voxelHits"],
                t["clippedLength"],
                t["mass"]["kg"] if t["mass"] else "",
            ]
        )
    return f.getvalue().encode()


def deliver(snapshot, comparisons, q, tick):
    fields(q, "format plane index")
    fmt = q["format"]
    require(fmt in ("json", "zip", "csv", "svg"))
    m, a, _ = snapshot
    payload = dict(
        schema="esresearch.morphology-snapshot/1.0", result=m, comparisons=comparisons
    )
    manifest = encode(dict(payload=payload, sha256=sha(encode(payload))))
    if fmt == "json":
        raw = manifest
    elif fmt == "csv":
        raw = table(m["metrics"])
    elif fmt == "svg":
        raw = svg(snapshot, q["plane"], q["index"])
    else:
        files = {
            "manifest.json": manifest,
            "layers.csv": table(m["metrics"]),
            "solid.bits": bits(a),
            "labels.u8": labels(snapshot).tobytes(),
        }
        for name, size in zip(("XY", "XZ", "YZ"), a.shape):
            tick()
            files[name + ".svg"] = svg(snapshot, name, size // 2)
        files["SHA256SUMS"] = "".join(
            sha(b) + "  " + name + "\n" for name, b in sorted(files.items())
        ).encode()
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            for name, b in files.items():
                tick()
                z.writestr(zipfile.ZipInfo(name), b, compress_type=zipfile.ZIP_DEFLATED)
        raw = buf.getvalue()
    tick()
    require(len(raw) <= 8 * 1024 * 1024, "Export exceeds 8 MiB.")
    key = sha(raw)
    return Response(
        raw,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="ESResearch-Morphology-'
            + key[:12]
            + "."
            + fmt
            + '"',
            "X-Content-SHA256": key,
        },
    )


SMOOTH_CAP = 4096


def continuous(snapshot):
    """Only the intersecting frozen marks, XYZ endpoints and radius in grid units."""
    result, _, grains = snapshot
    m = result["metrics"]
    total = sum(len(g.r) for g in grains)
    out = dict(
        schema="esresearch.capsules/1.0", total=total, cap=SMOOTH_CAP, buffers=[]
    )
    if total > SMOOTH_CAP:
        return out
    for slab, g in zip(m["layers"], grains, strict=True):
        xyz = np.column_stack((g.a, g.b, g.r)) / m["h"]
        xyz[:, [2, 5]] += slab["offset"]
        out["buffers"].append(b64(xyz.astype("<f4").tobytes()))
    return out


def nano():
    from morph import preset

    q = preset()
    q.update(unit="nm", width=4000, depth=4000, h=62.5)
    q["layers"][0].update(thickness=2000, marks=[dict(d=250, length=2500, weight=1)])
    return q


def preview(q):
    from morph import grid

    pitch, rows = grid(q)
    nx, ny, _ = rows[0]["shape"]
    nz = sum(a["shape"][2] for a in rows)
    n = nx * ny * nz
    return dict(
        cells=n,
        maskBytes=n,
        ratio=min(m["d"] for a in rows for m in a["marks"]) / pitch,
        expected=sum(a["expected"] for a in rows),
        fine=(n * 8 <= LIMITS["voxels"] and 2 * max(nx, ny, nz) <= LIMITS["axis"]),
    )
