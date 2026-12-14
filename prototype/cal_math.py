"""Application-layer analysis. Coordinates and Jacobians never replace core outputs."""

import math
import numpy as np
from cal_routes import (
    check,
    exact,
    num,
    domain,
    inputs,
    convert,
    coordinate,
    beta,
    record,
    forward,
    Refusal,
    si,
)


def jac(r, d, y):
    i = r["index"]
    if i == 0:
        return {k: math.prod(v for t, v in d.items() if t != k) for k in d}
    if i == 1:
        e = 1 - d["void_fraction"]
        return dict(
            dry_mass=1 / (d["area"] * d["solid_density"] * e),
            area=-y / d["area"],
            solid_density=-y / d["solid_density"],
            void_fraction=y / e,
        )
    if i == 2:
        return {k: (y - 1 if k == "dry_mass" else 1 - y) / v for k, v in d.items()}
    g = "throat_radius" if "throat_radius" in d else "throat_diameter"
    t = d["wall_angle"]
    return {
        "surface_tension": y / d["surface_tension"],
        g: -y / d[g],
        "wall_angle": (2 if g == "throat_radius" else 4)
        * d["surface_tension"]
        * (0 if t == math.pi else math.sin(t))
        / d[g],
    }


def factor(a, n):
    check(
        type(a) is list
        and len(a) == n
        and all(type(row) is list and len(row) == n for row in a),
        "Covariance dimensions must match active variables or rows",
    )
    C = np.array([[num(v) for v in row] for row in a])
    check(np.all(C.diagonal() > 0), "Positive variances required")
    s = np.sqrt(C.diagonal())
    R = C / s[:, None] / s[None, :]
    check(
        np.all(np.isfinite(R)) and np.max(np.abs(R - R.T)) <= 1e-13,
        "Asymmetric covariance",
    )
    try:
        L = np.linalg.cholesky((R + R.T) * 0.5)
    except np.linalg.LinAlgError:
        raise Refusal(
            "Positive definite covariance required. No regularization."
        ) from None
    return s[:, None] * L


def ridge(r, d):
    if r["index"] == 0:
        return dict(
            label="η × unknown feed scale · rank 1 at positive delivery",
            axes=["feed scale", "capture"],
            xy=[
                [s, d["capture"] / s]
                for s in np.linspace(max(0.25, d["capture"]), 2, 41)
            ],
        )
    if r["index"] == 3:
        g = "throat_radius" if "throat_radius" in d else "throat_diameter"
        b = beta({"parameter": "wall_angle", "id": "angle"}, d["wall_angle"])
        return dict(
            label="cos θ / size · rank ≤ 1 with both unknown",
            axes=[g + " (m)", "angle (rad)"],
            xy=[
                [d[g] * s, math.acos(b * s)]
                for s in np.linspace(0.1, 2, 81)
                if abs(b * s) <= 1
            ],
        )
    if r["index"] == 2:
        return dict(
            label="Independent envelope void required · inverse-derived targets are circular",
            axes=[],
            xy=[],
        )
    z = d["solid_density"] * (1 - d["void_fraction"])
    return dict(
        label="ρ(1−ε) constant · rank 1 for positive mass",
        axes=["void fraction", "density (kg/m³)"],
        xy=[[e, z / (1 - e)] for e in np.linspace(0, 0.96, 65)],
    )


def propagate(r, d, J, u, tick):
    exact(u, "law sd covariance seed draws")
    law = u["law"]
    check(
        law
        in (
            "independent normal",
            "independent uniform",
            "joint normal",
            "linear independent",
            "linear covariance",
        ),
        "Choose a joint law or independence assumption",
    )
    keys = list(d)
    if law in ("joint normal", "linear covariance"):
        check(not u["sd"])
        L = factor(u["covariance"], len(keys))
    else:
        check(u["covariance"] is None)
        exact(u["sd"], " ".join(keys))
        sd = [num(u["sd"][k]) for k in keys]
        check(
            min(sd) >= 0 and max(sd) > 0,
            "Declare each standard uncertainty in SI. Enter zero for fixed inputs.",
        )
        L = np.diag(sd)
    v = np.array([J[k] for k in keys]) @ L
    result = dict(
        linear=num(math.hypot(*v)),
        order=keys,
        law=law,
        covariance=(L @ L.T).tolist(),
        interval="none · local standard uncertainty only",
    )
    if law.startswith("linear"):
        return result
    n, seed = u["draws"], u["seed"]
    check(
        type(n) is int and 2 <= n <= 2048 and type(seed) is int and 0 <= seed < 2**32,
        "Use 2–2048 draws and an unsigned 32-bit seed",
    )
    rng = np.random.Generator(np.random.PCG64(seed))
    z = (
        rng.uniform(-math.sqrt(3), math.sqrt(3), (n, len(keys)))
        if law == "independent uniform"
        else rng.standard_normal((n, len(keys)))
    )
    samples = z @ L.T + np.array([d[k] for k in keys])
    values = []
    rejects = {}
    for row in samples:
        tick()
        try:
            values.append(forward(r, dict(zip(keys, row.tolist()))))
        except (ValueError, ArithmeticError) as exc:
            reason = (
                str(exc)
                if isinstance(exc, Refusal)
                else "Numeric or core domain failure"
            )
            rejects[reason] = rejects.get(reason, 0) + 1
    result.update(
        seed=seed,
        draws=n,
        rng="PCG64",
        numpy=np.__version__,
        invalid=(n - len(values)) / n,
        reasons=rejects,
        conditional="Conditional on valid draws only · no coverage",
        values=values,
    )
    result["bins"] = []
    if len(values) > 1:
        counts, edges = np.histogram(values, bins=min(36, math.isqrt(len(values))))
        result["bins"] = [
            [float((a + b) / 2), int(cnt)]
            for a, b, cnt in zip(edges, edges[1:], counts)
        ]
        s = num(np.std(values, ddof=1).item())
        h = len(values) // 2
        result.update(
            mean=float(np.mean(values)),
            sd=s,
            meanSE=s / math.sqrt(len(values)),
            splitDrift=float(abs(np.mean(values[:h]) - np.mean(values[h:]))),
        )
    return result


def explore(r, q, tick=lambda: None):
    exact(q, "values axes uncertainty")
    d = inputs(r, q["values"])
    out = record(r, d)["calculation"]["outputs"][r["model"]]
    y = out["value"]
    J = jac(r, d, y)
    sens = [
        dict(
            name=k,
            value=d[k],
            unit=si(k),
            absolute=num(v),
            relative=num(v * d[k] / y) if d[k] and y else None,
        )
        for k, v in J.items()
    ]
    axes = q["axes"]
    check(type(axes) is list and 1 <= len(axes) <= 2)
    grid = []
    names = []
    active = []
    for a in axes:
        exact(a, "key low high")
        k = a["key"]
        check(
            k in d and k not in names and num(a["low"]) < num(a["high"]),
            "Choose distinct axes with ascending limits",
        )
        names.append(k)
        unit = q["values"][k]["unit"]
        active.append(num(q["values"][k]["value"]))
        grid.append(
            [
                (float(v), convert(k, float(v), unit))
                for v in np.linspace(
                    num(a["low"]), num(a["high"]), 17 if len(axes) == 2 else 49
                )
            ]
        )
    points = []
    warnings = set(out["warnings"])
    from itertools import product

    for pt in product(*grid):
        tick()
        try:
            o = record(r, {**d, **dict(zip(names, [s for v, s in pt]))})["calculation"][
                "outputs"
            ][r["model"]]
            z = o["value"]
            warnings.update(o["warnings"])
        except (ArithmeticError, ValueError):
            z = None
        points.append([*[v for v, s in pt], z])
    return dict(
        active=active,
        value=y,
        points=points,
        holes=sum(x[-1] is None for x in points),
        sensitivity=sens,
        warnings=sorted(warnings),
        ridge=ridge(r, d),
        uncertainty=propagate(r, d, J, q["uncertainty"], tick)
        if q["uncertainty"] is not None
        else None,
    )


def limits(r, rows, bounds):
    k = r["id"]
    lo = max(coordinate(r, t["d"]) for t in rows) if k == "envelope" else 0.0
    hi = {"capture": 1.0, "angle": math.pi, "porosity": 1.0}.get(k)
    exact(bounds, "low high")
    a, b = bounds["low"], bounds["high"]
    if a is not None:
        a = num(a)
        domain(r["parameter"], a)
        check(a >= lo, "Lower bound below physical limit")
        lo = a
    if b is not None:
        b = num(b)
        domain(r["parameter"], b)
        check(hi is None or b <= hi, "Upper bound exceeds physical limit")
        hi = b
    check(hi is None or hi > lo, "Empty parameter domain")
    return lo, hi


def inverse(k, b):
    if k == "capture":
        return b
    if k == "angle":
        return math.acos(b) if -1 <= b <= 1 else None
    if b <= 0:
        return None
    p = 1 - 1 / b if k == "porosity" else 1 / b
    if not math.isfinite(p) or (k == "porosity" and p >= 1):
        return None
    return num(p)


def envelope_edge(rows, lo, hi):
    """Match M08's product order. Repair only division/product roundoff at lo."""
    pairs = [(t["d"]["dry_mass"], t["d"]["area"] * t["d"]["thickness"]) for t in rows]
    if max(m / area_h for m, area_h in pairs) != lo:
        return lo
    p = lo
    for _ in range(3):  # at most two successor values, never past a user cap
        if not math.isfinite(p) or (hi is not None and p > hi):
            break
        if all(area_h * p >= m for m, area_h in pairs):
            return p
        p = math.nextafter(p, math.inf)
    return None


def predict(r, d, p):
    full = {**d, r["parameter"]: p}
    rec = record(r, full)
    y = rec["calculation"]["outputs"][r["model"]]["value"]
    z = num(coordinate(r, d) * beta(r, p))
    if r["index"] == 2:
        z = 1 - z
    check(
        math.isclose(y, z, rel_tol=1e-11, abs_tol=2e-15 if r["index"] == 2 else 0),
        "Core parity failure. Check numeric scales.",
    )
    return y, rec


def whitening(rows, plan):
    n = len(rows)
    method = plan["method"]
    C = plan["covariance"]
    check(
        method in ("OLS", "WLS", "GLS"), "EIV, robust and censored estimators deferred"
    )
    if C is not None:
        check(
            method == "GLS"
            and all(t.get("u") is None and t.get("common") is None for t in rows),
            "Use one GLS covariance specification",
        )
        return factor(C, n)
    if method == "OLS":
        check(
            all(t.get("common") is None for t in rows),
            "Choose GLS for a shared response component",
        )
        return None
    u = [t.get("u") for t in rows]
    check(
        all(v is not None and v > 0 for v in u),
        "Supply a positive response SD for each row",
    )
    if method == "WLS":
        check(
            all(t.get("common") is None for t in rows), "Common component requires GLS"
        )
        return np.diag(u)
    z = [t.get("common") for t in rows]
    check(None not in z, "Supply signed common loadings per row or a full covariance")
    return factor((np.diag(np.square(u)) + np.outer(z, z)).tolist(), n)


def fit(r, rows, plan, tick=lambda: None):
    k = r["id"]
    lo, hi = limits(r, rows, plan["bounds"])
    L = whitening(rows, plan)
    x = np.array([coordinate(r, t["d"]) for t in rows], float)
    y = np.array([t["y"] for t in rows], float)
    if k == "envelope":
        y = 1 - y

    def whiten(a):
        return a if L is None else np.linalg.solve(L, a)

    a, z = whiten(x), whiten(y)
    scale = float(np.max(abs(a)))
    if scale == 0:
        return dict(
            status="unidentifiable",
            information=0,
            flatObjective=num(float(z @ z)),
            reason="Zero design column. Vary delivery or move away from 90°.",
        )
    h = a / scale
    den = float(h @ h)
    info = num(scale**2 * den)
    check(info > 0, "Information underflow")
    b0 = num(float(h @ z) / den / scale)
    inc = k in ("capture", "porosity")
    lower = beta(r, lo) if inc else (beta(r, hi) if hi is not None else 0.0)
    upper = (
        (None if hi == 1 and k == "porosity" else beta(r, hi))
        if inc
        else (beta(r, lo) if lo > 0 or k == "angle" else None)
    )
    b = max(lower, b0)
    if upper is not None:
        b = min(b, upper)
    base = dict(
        information=info,
        unconstrained=b0,
        unconstrainedParameter=inverse(k, b0),
        domain=[lo, hi],
        beta=b,
        dof=len(rows) - 1,
    )
    if b == 0 and not inc and k != "angle":
        return dict(
            **base,
            status="no finite estimate",
            reason="Reciprocal optimum reaches the open zero limit.",
        )

    def unavailable():
        return dict(
            **base,
            status="no finite estimate",
            reason="No representable parameter preserves the fitted slope within the physical and supplied bounds.",
        )

    hit = b in (lower, upper)
    # Retain the computed slope. At floating-point resolution an active
    # constraint cannot reliably be distinguished from an interior solution.
    near = not hit and any(
        abs(b - edge) <= 16 * max(math.ulp(edge), math.ulp(b))
        for edge in (lower, upper)
        if edge is not None
    )
    p = (
        (lo if inc else hi)
        if b == lower
        else ((hi if inc else lo) if b == upper else inverse(k, b))
    )
    if p is None or p < lo or (hi is not None and p > hi):
        return unavailable()
    if k == "envelope" and p == lo:
        p = envelope_edge(rows, lo, hi)
        if p is None:
            return unavailable()
        if p != lo:
            hit = True
            base["numericalLower"] = p
            base["beta"] = b = beta(r, p)
    domain(r["parameter"], p)
    if not math.isclose(
        beta(r, p), b, rel_tol=1e-9, abs_tol=1e-15 if k == "angle" else 0
    ):
        return unavailable()
    vals = []
    extra = []
    records = []
    warnings = set()
    for t in rows:
        tick()
        pred, rec = predict(r, t["d"], p)
        warnings.update(rec["calculation"]["outputs"][r["model"]]["warnings"])
        records.append(rec)
        vals.append(pred)
        J = jac(r, {**t["d"], r["parameter"]: p}, pred)
        extra.append(sum((J[key] * s) ** 2 for key, s in t.get("ux", {}).items()))
    err = np.array(vals) - np.array([t["y"] for t in rows])
    residual = whiten(err)
    objective = num(float(residual @ residual))
    scale2 = (
        1 if L is not None else (objective / (len(rows) - 1) if len(rows) > 1 else None)
    )
    C = (
        L @ L.T
        if L is not None
        else (
            np.eye(len(rows)) * scale2
            if scale2 is not None and plan["infer"] and not hit
            else None
        )
    )
    ub = up = None
    if not hit and not near and plan["infer"] and len(rows) > 1 and not any(extra):
        ub = math.sqrt(scale2 / info)
        if k == "angle" and 1 - abs(b) <= ub:
            warnings.add("Slope SD reaches an acos endpoint. No angle SD reported.")
        else:
            up = num(
                ub
                * (
                    1
                    if k == "capture"
                    else (1 / math.sqrt(1 - b * b) if k == "angle" else 1 / b**2)
                )
            )
    end = hi if hi is not None else max(2 * p, lo + abs(p))
    profile = []
    for v in sorted(
        set(np.linspace(base.get("numericalLower", lo), end, 81).tolist() + [p])
    ):
        try:
            w = a * beta(r, v) - z
            obj = num(float(w @ w))
        except (ArithmeticError, ValueError):
            obj = None
        profile.append([v, obj])
    return dict(
        **base,
        status="boundary"
        if hit
        else "near boundary"
        if near
        else ("algebraic inverse" if len(rows) == 1 else "interior"),
        estimate=p,
        objective=objective,
        profile=profile,
        predictions=vals,
        residuals=err.tolist(),
        records=records,
        warnings=sorted(warnings),
        uncertainty=up,
        slopeSD=ub,
        predictorVariance=extra,
        residualCovariance=(C + np.diag(extra)).tolist() if C is not None else None,
        jacobianNorm=math.hypot(
            *[
                jac(r, {**t["d"], r["parameter"]: p}, y)[r["parameter"]]
                for t, y in zip(rows, vals)
            ]
        ),
    )
