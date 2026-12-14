"""Saturated scalar diffusion on a selected S1 volume. Coordinates in storage order ZYX."""

import base64
import copy
import math
import time
import numpy as np
import morph
from morph import require, fields, number, sha, encode, noop, Invalid

SCHEMA = "esresearch.diffusion/1.0"
ASSUME = "Steady dilute neutral tracer in fully liquid-filled pores, constant D₀. Fixed end concentrations, sealed solids and sides. No reaction, adsorption or advection."
NOTE = "One frozen voxel realization. Diffusion only. No pressure flow, permeability, water directionality or separation inference. τ uses total void fraction and is not path length."


def preset():
    return dict(
        schema=SCHEMA,
        axis="Z",
        reverse=False,
        high=1,
        low=0,
        d0=1e-9,
        compare=False,
        source="",
        accept=False,
    )


def budget(shape):
    require(
        len(shape) == 3
        and min(shape) > 0
        and max(shape) <= 128
        and math.prod(shape) <= 262144,
        "S4 allows ≤128 per axis and ≤262144 cells per grid. Disable refinement or explicitly select a smaller S1 volume.",
    )


def validate(snap):
    manifest, solid, sets = snap
    q = manifest["request"]
    m = manifest["metrics"]
    h, slabs = morph.grid(q)
    shape = [*slabs[0]["shape"][:2], sum(t["shape"][2] for t in slabs)]
    budget(shape)
    require(
        manifest["schema"] == "esresearch.morphology-result/" + morph.VERSION
        and manifest["requestSHA256"] == sha(encode(q))
        and manifest["units"].startswith("µm, µm³,")
        and manifest["storage"].startswith(
            "solid=1, C order ZYX, x fastest, little bit first,"
        )
        and m["shape"] == shape
        and m["h"] == h
        and m["dimensions"] == [h * n for n in shape]
        and solid.dtype == np.bool_
        and solid.shape == tuple(shape[::-1])
        and m["solidCells"] == int(solid.sum())
        and m["maskSHA256"] == sha(morph.bits(solid))
        and len(sets) == len(slabs) == len(m["layers"]),
        "S1 source integrity check failed.",
    )
    marks = []
    for g, layer in zip(sets, m["layers"]):
        require(
            g.info["grainsSHA256"] == layer["grainsSHA256"]
            and len(g.r) == layer["intersecting"]
        )
        # S1 hashes all proposed marks. Also bind the clipped subset retained for rasterization.
        marks.append(sha(np.column_stack((g.a, g.b, g.r)).astype("<f8").tobytes()))
    return dict(
        manifestSHA256=sha(encode(manifest)),
        maskSHA256=m["maskSHA256"],
        requestSHA256=manifest["requestSHA256"],
        shapeZYX=shape[::-1],
        pitchUM=h,
        retainedSHA256=marks,
        seed=q["seed"],
    )


def freeze(snap):
    info = validate(snap)
    clone = copy.deepcopy(snap)
    clone[1].flags.writeable = False
    for g in clone[2]:
        for a in (g.a, g.b, g.r):
            a.flags.writeable = False
    return info, clone


def components(solid, tick):
    n, y, x = solid.shape
    stride = (x + 2) * (y + 2)
    jumps = (-stride, stride, -x - 2, x + 2, -1, 1)
    buf = bytearray(np.pad((~solid).astype("u1"), 1).tobytes())
    counts = [0] * 5
    start = 0
    visits = 0
    while (start := buf.find(b"\x01", start)) >= 0:
        queue = [start]
        buf[start] = 0
        flags = 0
        for i in queue:
            if visits % 2048 == 0:
                tick()
            visits += 1
            if i < 2 * stride:
                flags |= 1
            if i >= (n * stride):
                flags |= 2
            for j in jumps:
                nxt = i + j
                if buf[nxt] == 1:
                    buf[nxt] = 0
                    queue.append(nxt)
        counts[flags + 1] += 1
        # 1 remains the unvisited code until the full scan finishes.
        for i in queue:
            buf[i] = flags + 2
    labels = (
        np.frombuffer(buf, "u1").reshape(n + 2, y + 2, x + 2)[1:-1, 1:-1, 1:-1].copy()
    )
    labels[labels > 0] -= 1
    return labels, dict(zip(("isolated", "minOnly", "maxOnly", "spanning"), counts[1:]))


def pcg(span, tick, limit=2400):
    diag = np.zeros(span.shape)
    pairs = []
    for i in range(3):
        a, b = (
            tuple([slice(None)] * i + [s]) for s in (slice(None, -1), slice(1, None))
        )
        edge = span[a] & span[b]
        diag[a] += edge
        diag[b] += edge
        pairs.append((a, b))
    diag[0] += 2 * span[0]
    diag[-1] += 2 * span[-1]
    rhs = np.zeros_like(diag)
    rhs[0] = 2 * span[0]
    diag[~span] = 1

    def apply(u):
        # Inactive unknowns always zero. Discard their rows after each multiply.
        v = diag * u
        for a, b in pairs:
            v[a] -= u[b]
            v[b] -= u[a]
        v *= span
        return v

    def dot(a, b):
        return float(np.sum(a * b))

    n = len(span)
    u = (1 - (np.arange(n) + 0.5) / n)[:, None, None] * span
    r = rhs - apply(u)
    norm = math.sqrt(dot(rhs, rhs))
    p = r / diag
    rho = dot(p, r)
    for it in range(limit + 1):
        tick()
        if math.sqrt(dot(r, r)) <= norm * 1e-12 or it == limit:
            actual = rhs - apply(u)
            res = math.sqrt(dot(actual, actual)) / norm
            if res <= 1e-10:
                return u, it, res
            if it == limit:
                break
            r = actual
            p = r / diag
            rho = dot(p, r)
        ap = apply(p)
        den = dot(p, ap)
        require(den > 0, "Solver lost positive definiteness.")
        alpha = rho / den
        u += alpha * p
        r -= alpha * ap
        z = r / diag
        new = dot(z, r)
        p = z + (new / rho) * p
        rho = new
    raise Invalid("PCG did not converge. No field available.")


def lattice(solid, h, q, tick=noop, include=True):
    budget(solid.shape)
    axis = "ZYX".index(q["axis"])
    a = np.moveaxis(solid, axis, 0)
    n, y, x = a.shape
    labels, counts = components(a, tick)
    span = labels == 4
    eps = float((~a).mean())
    if counts["spanning"]:
        u, it, res = pcg(span, tick)
        fin = float(2 * (span[0] - u[0]).sum())
        fout = float(2 * u[-1].sum())
        require(min(fin, fout) > 0, "Nonpositive through flux.")
        mismatch = abs(fin - fout) / max(fin, fout)
        factor = fout * n / (y * x)
        require(
            mismatch <= 1e-7
            and factor <= eps + 1e-8
            and u.min() >= -1e-8
            and u.max() <= 1 + 1e-8,
            "Flux balance or physical bounds failed. No field available.",
        )
        interior = ((u[:-1] - u[1:]) * (span[:-1] & span[1:])).sum(axis=(1, 2))
    else:
        it = 0
        u = np.zeros_like(a, dtype=float)
        fin = fout = factor = 0.0
        res = mismatch = None
        interior = np.zeros(n - 1)
    high, low, d0 = q["high"], q["low"], q["d0"]
    scale = d0 * h * 1e-6 * (high - low) * (-1 if q["reverse"] else 1)
    flow = np.r_[fin, interior, fout] * scale
    out = dict(
        shapeZYX=list(solid.shape),
        pitchUM=h,
        maskSHA256=sha(morph.bits(solid)),
        components=counts,
        state="converged" if factor else "no through path",
        iterations=it,
        trueResidual=res,
        relativeMismatch=mismatch,
        porosity=eps,
        spanningPerTotal=float(span.mean()),
        factor=factor,
        effectiveM2S=d0 * factor,
        tau=eps / factor if factor else None,
        minFaceMolS=float(flow[0]),
        maxFaceMolS=float(flow[-1]),
        faces=[dict(positionUM=i * h, rateMolS=float(v)) for i, v in enumerate(flow)],
    )
    if include:
        u[labels == 2] = 1
        c = low + (high - low) * (1 - u if q["reverse"] else u)
        c[labels < 2] = np.nan

        def pack(arr):
            return base64.b64encode(np.moveaxis(arr, 0, axis).tobytes()).decode()

        out.update(concentrationF64LE=pack(c.astype("<f8")), labelsU8=pack(labels))
    tick()
    return out


def solve(source, q, tick=noop):
    end = time.monotonic() + 25

    def check():
        tick()
        require(
            time.monotonic() < end,
            "Diffusion exceeded 25 s. Choose a smaller explicit source.",
        )

    check()
    fields(q, " ".join(preset()))
    require(
        q["schema"] == SCHEMA
        and q["accept"] is True
        and q["axis"] in ("X", "Y", "Z")
        and type(q["reverse"]) is type(q["compare"]) is bool,
        "Select an axis and confirm saturated diffusion assumptions.",
    )
    number(q["d0"], 1e-16, 1e-3, "D₀ must be 1e−16 to 0.001 m²/s.")
    for k in ("low", "high"):
        number(q[k], 0, 1e6, "Use 0–1e6 mol/m³.")
    require(q["high"] > q["low"], "High concentration must exceed low.")
    require(source is not None, "Select an applied S1 geometry first.")
    info, snap = source
    require(
        q["source"] == info["manifestSHA256"] and validate(snap) == info,
        "Source changed. Re-select in S1.",
    )
    manifest, solid, sets = snap
    if q["compare"]:
        budget(tuple(2 * i for i in solid.shape))
    base = lattice(solid, info["pitchUM"], q, check)
    refined = None
    if q["compare"]:
        request = manifest["request"]
        h, slabs = morph.grid(request, True)
        fine, _ = morph.measure(request, h, slabs, sets, check)
        refined = lattice(fine, h, q, check, False)
    return dict(
        schema="esresearch.diffusion-result/1.0",
        algorithm="six-face-fv-jacobi-pcg/1.0",
        request=q,
        requestSHA256=sha(encode(q)),
        source=info,
        manifest=manifest,
        base=base,
        refined=refined,
        assumptions=ASSUME,
        limitations=NOTE,
        storage="Base64 C-order ZYX. Float64 LE mol/m³, NaN for solid or isolated. uint8 labels 0 solid, 1 isolated, 2 min-only, 3 max-only, 4 spanning. Positive rates toward increasing coordinate. Spanning and porosity fractions per total cells.",
        reference="TRANSPORT.md · independent Fickian face balance, conceptual context Cooper et al. 2016, doi:10.1016/j.softx.2016.09.002",
    )
