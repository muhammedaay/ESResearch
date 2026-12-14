"""Finite-domain saturated Stokes measurements. All authoritative fields in SI, ZYX."""

import math
import numpy as np
import mac
import diffusion
import time
import platform
import morph
from morph import noop, sha, bits, require, number, fields, encode

CAP = 131072

SCHEMA = "esresearch.stokes/1.0"
ASSUME = "Steady creeping flow of one fully saturating, incompressible Newtonian fluid. Rigid no-slip walls. Sealed sides and pressure-work ends."
NOTE = "Finite ROI only. Staircase and one-cell passages can dominate error. No tensor, wetting, rectification, filtration or empirical inference."


def experiment(solid, h, q, tick=noop):
    estimate = mac.guard(solid.shape)
    axis = "ZYX".index(q["axis"])
    labels, counts = diffusion.components(np.moveaxis(solid, axis, 0), tick)
    n, y, x = labels.shape
    dp, mu, mid, rho = (
        q[k] for k in ("dropPa", "viscosityPaS", "offsetPa", "densityKgM3")
    )
    span = labels == 4
    tick()
    pressure = abs(dp)
    scale = pressure * h / mu
    gross = y * x * h**2
    length = n * h
    state = (
        "zero drive"
        if not dp
        else "blocked geometry"
        if not counts["spanning"]
        else "converged"
    )
    if state == "converged":
        arrays, stats = mac.compute(span, math.copysign(1.0, dp), tick)
        for a in arrays[:3]:
            a *= scale
        p = arrays[3]
        p *= pressure
        p += mid
    else:
        arrays = [
            np.zeros(tuple(m + int(i == k) for i, m in enumerate(span.shape)))
            for k in range(3)
        ]
        p = np.full(span.shape, float(mid))
        stats = dict(
            iterations=0,
            momentum=None,
            continuity=None,
            absoluteDivergence=0.0,
            planeError=None,
            estimatedResidual=None,
            energyError=None,
            workStar=0.0,
            lossStar=0.0,
            ratesStar=[0.0] * (n + 1),
        )
    p[labels < 2] = np.nan
    p[labels == 2] = mid + dp / 2
    p[labels == 3] = mid - dp / 2
    rates = [v * scale * h * h for v in stats.pop("ratesStar")]
    flow = rates[0]
    K = mu * length * flow / (dp * gross) if dp else None
    # Restore original axes as well as original face component names.
    order = "ZYX"[axis] + "ZYX".replace(q["axis"], "")

    def restore(a):
        return np.moveaxis(a, 0, axis)

    fields = {k: restore(a) for k, a in zip(order, arrays[:3])}
    bound = math.sqrt(sum(float(np.max(abs(a))) ** 2 for a in fields.values()))
    fields.update(pressure=restore(p), labels=restore(labels))
    re = rho * bound * max(solid.shape) * h / mu if rho is not None else None
    power = mu * scale**2 * h
    stats.update(
        workW=power * stats.pop("workStar"),
        dissipationW=power * stats.pop("lossStar"),
        maxDivergencePerS=stats["absoluteDivergence"] * scale / h,
    )
    tick()
    return dict(
        state=state,
        axis=q["axis"],
        dropPa=dp,
        minPa=mid + dp / 2,
        maxPa=mid - dp / 2,
        shapeZYX=list(solid.shape),
        pitchM=h,
        maskSHA256=sha(bits(solid)),
        lengthM=length,
        areaM2=gross,
        components=counts,
        spanningCells=int(span.sum()),
        estimatedBytes=estimate,
        flowM3S=flow,
        flowNLS=flow * 1e12,
        superficialMS=flow / gross,
        conductance=flow / dp if dp else None,
        kM2=K,
        kUM2=K * 1e12 if dp else None,
        speedBoundMS=bound,
        reBound=re,
        screen="Density absent · inertia unchecked"
        if re is None
        else "Inertia may matter"
        if re >= 0.1
        else "Small bound under assumed inputs",
        profile=[
            dict(positionUM=j * h * 1e6, rateM3S=v, rateNLS=v * 1e12)
            for j, v in enumerate(rates)
        ],
        diagnostics=stats,
    ), fields


def preset():
    return dict(
        schema=SCHEMA,
        source="",
        axis="Z",
        dropPa=10.0,
        offsetPa=0.0,
        viscosityPaS=0.001,
        densityKgM3=None,
        reverse=False,
        refine=False,
        accept=False,
    )


def budget(shape):
    size = mac.guard(shape)
    require(
        math.prod(shape) <= CAP,
        "Hydraulic grid exceeds 131072 cells. Disable refinement or explicitly select a smaller S1 volume.",
    )
    return size


def freeze(snapshot):
    budget(snapshot[1].shape)
    return diffusion.freeze(snapshot)


def binary(a):
    return a.astype("u1" if a.dtype == np.uint8 else "<f8", copy=False).tobytes()


def fingerprint(data):
    return {
        k: dict(shapeZYX=list(a.shape), sha256=sha(binary(a)), bytes=a.nbytes)
        for k, a in data.items()
    }


def solve(source, q, tick=noop):
    end = time.monotonic() + 25

    def check():
        tick()
        require(
            time.monotonic() < end,
            "Stokes job exceeded 25 seconds. Try a smaller domain or a single drive.",
        )

    check()
    fields(q, " ".join(preset()))
    require(
        q["schema"] == SCHEMA
        and q["axis"] in ("X", "Y", "Z")
        and q["accept"] is True
        and type(q["refine"]) is type(q["reverse"]) is bool,
        "Choose axis and accept saturated Stokes assumptions.",
    )
    dp = number(q["dropPa"], -1e7, 1e7, "Signed drop must be within ±10 MPa.")
    offset = number(q["offsetPa"], -1e7, 1e7, "Use a midpoint pressure within ±10 MPa.")
    require(
        dp == 0 or abs(dp) >= max(1.0e-9, 1.0e-10 * abs(offset)),
        "Pressure difference too small for this datum.",
    )
    number(
        q["viscosityPaS"],
        1.0e-6,
        1.0e4,
        "Use dynamic viscosity between 1e−6 and 10000 Pa s.",
    )
    if q["densityKgM3"] is not None:
        number(
            q["densityKgM3"], 1.0e-3, 1.0e5, "Use a positive density or leave it blank."
        )
    require(
        source and q["source"] == source[0]["manifestSHA256"],
        "Select the applied S1 source again.",
    )
    info, snap = source
    m, a, grains = snap
    budget(a.shape)
    require(info == diffusion.validate(snap), "Frozen source integrity check failed.")
    if q["refine"]:
        budget(tuple(n * 2 for n in a.shape))
        pitch, slabs = morph.grid(m["request"], True)
    h = info["pitchUM"] * 1e-6
    base, data = experiment(a, h, q, check)
    reverse = refined = reciprocity = None
    if q["reverse"]:
        reverse, rev = experiment(a, h, q | dict(dropPa=-dp), check)
        den = math.sqrt(sum(float(np.sum(data[k] ** 2)) for k in "XYZ"))
        err = math.sqrt(sum(float(np.sum((data[k] + rev[k]) ** 2)) for k in "XYZ"))
        flow = base["flowM3S"]
        mismatch = abs(flow + reverse["flowM3S"])
        if flow:
            require(
                err / den <= 1.0e-8 and mismatch / abs(flow) <= 1.0e-8,
                "Independent reversal failed.",
            )
        else:
            require(err == mismatch == 0)
        reciprocity = dict(
            velocityRelative=err / den if den else None,
            rateRelative=mismatch / abs(flow) if flow else None,
            rateAbsoluteM3S=mismatch,
        )
        del rev
    if q["refine"]:
        fine, _ = morph.measure(m["request"], pitch, slabs, grains, check)
        refined, tmp = experiment(fine, pitch * 1.0e-6, q, check)
        del tmp
    for arr in data.values():
        arr.flags.writeable = False
    summary = dict(
        schema="esresearch.stokes-result/1.0",
        algorithm="mac-pressure-work-minres/1.0",
        request=q,
        requestSHA256=sha(encode(q)),
        manifest=m,
        source=info,
        base=base,
        reverse=reverse,
        refined=refined,
        reciprocity=reciprocity,
        fields=fingerprint(data),
        assumptions=ASSUME,
        limitations=NOTE,
        boundary="Componentwise natural ends μ∂n u − pn = −p_res n. Reservoir midpoint removed in solve. Δp = min coordinate minus max. Positive rate toward increasing coordinate.",
        units="SI. K in m² and µm², G m³/(Pa s), profile coordinates µm, Q m³/s and nL/s, pressure Pa, face velocities m/s.",
        storage="Base grid C order ZYX, float64 LE. X, Y, Z on corresponding faces, pressure at cells (NaN on solid or isolated). labels uint8 0 solid, 1 isolated, 2 min only, 3 max only, 4 spanning. solid.bits little bit first. Reverse and h/2 summaries only.",
        environment=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            architecture=platform.machine(),
        ),
        reference="HYDRAULICS.md · project MAC discretization. Context NISTIR 7416 and Paige–Saunders MINRES.",
        limits=dict(
            cells=CAP, axis=64, iterations=mac.LIMIT, seconds=25, solverMiB=128
        ),
    )
    check()
    return summary, data


def section(result, data, plane, index):
    require(plane in ("XY", "XZ", "YZ"), "Select XY, XZ or YZ.")
    axis = ("XY", "XZ", "YZ").index(plane)
    shape = data["labels"].shape
    require(
        type(index) is int and 0 <= index < shape[axis],
        "Section outside selected domain.",
    )

    def cut(a):
        return np.take(a, index, axis=axis)

    labels = cut(data["labels"])
    p = cut(data["pressure"])
    div = np.zeros_like(p)
    values = {}
    h = result["base"]["pitchM"]
    for j, k in enumerate("ZYX"):
        lft, rgt = mac.PAIRS[j]
        a, b = cut(data[k][lft]), cut(data[k][rgt])
        values[k] = (a + b) * 0.5
        div += (b - a) / h
    values.update(
        speed=np.sqrt(sum(x * x for x in values.values())), divergence=div, pressure=p
    )
    # Flatten with increasing row coordinate. Null encodes undefined pressure only.
    return dict(
        schema="esresearch.stokes-section/1.0",
        plane=plane,
        index=index,
        positionUM=(index + 0.5) * h * 1.0e6,
        width=p.shape[1],
        height=p.shape[0],
        labels=labels.ravel().tolist(),
        values={
            k: [float(x) if math.isfinite(x) else None for x in v.ravel()]
            for k, v in values.items()
        },
    )
