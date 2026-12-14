"""S2 1.0. Integrated annular finite volume, SI at the boundary, arrays [z,r]."""

import math
import numpy as np
from morph import require, number, fields, noop, Invalid

TOL = 1e-12
MAX_ITER = 2400


def system(nr, nz, R, H, base, top, side, fixed, level):
    # Common factor 2π ε max(R,H) omitted. Free/fixed faces use half cells.
    dr, dz = R / nr, H / nz
    r = (np.arange(nr) + 0.5) * dr
    scale = max(R, H)
    free = ~fixed
    diagonal = np.zeros((nz, nr))
    load = np.zeros_like(diagonal)
    contacts = np.zeros_like(load)

    def boundary(idx, g, value):
        g = g * free[idx]
        diagonal[idx] += g
        load[idx] += g * value
        contacts[idx] += g

    def couple(first, last, k):
        pair = free[first] & free[last]
        v = k * pair
        diagonal[first] += v
        diagonal[last] += v
        boundary(first, 2 * k * fixed[last], level)
        boundary(last, 2 * k * fixed[first], level)
        return v

    radial = couple(np.s_[:, :-1], np.s_[:, 1:], np.arange(1, nr) * dz / scale)
    axial = couple(np.s_[:-1, :], np.s_[1:, :], r * dr / dz / scale)
    boundary(0, 2 * r * dr / dz / scale, base)
    boundary(-1, 2 * r * dr / dz / scale, top)
    if side is not None:
        boundary(np.s_[:, -1], 2 * nr * dz / scale, side)
    # Fixed slots are zero work padding. All free vertical runs are anchored.
    require(free.any() and np.all(diagonal[free] > 0))
    diagonal[fixed] = 1

    def apply(x):
        y = diagonal * x
        y[:, 1:] -= radial * x[:, :-1]
        y[:, :-1] -= radial * x[:, 1:]
        y[1:] -= axial * x[:-1]
        y[:-1] -= axial * x[1:]
        return y

    return apply, diagonal, load, contacts


def norm(x):
    return math.sqrt(float(np.sum(x * x)))


def pcg(system, tick=noop, limit=MAX_ITER):
    apply, diag, b, contacts = system
    x = np.zeros_like(b)
    residual = b.copy()
    scale = norm(b) or 1.0
    direction = residual / diag
    rho = np.sum(direction * residual)
    for it in range(limit + 1):
        tick()
        if norm(residual) <= TOL * scale:
            residual = b - apply(x)
            true = norm(residual) / scale
            if true <= TOL:
                imbalance = float(abs((contacts * x - b).sum()) / (abs(b).sum() or 1))
                require(imbalance < 1.0e-7, "Boundary flux balance failed.")
                return x, dict(
                    iterations=it,
                    residual=true,
                    flux=imbalance,
                    converged=True,
                    tolerance=TOL,
                )
            direction = residual / diag
            rho = np.sum(direction * residual)
        if it == limit:
            break
        w = apply(direction)
        denom = np.sum(direction * w)
        require(
            denom > 0 and math.isfinite(denom), "Solver lost positive definiteness."
        )
        alpha = rho / denom
        x += alpha * direction
        residual -= alpha * w
        z = residual / diag
        next_rho = np.sum(z * residual)
        direction = z + direction * (next_rho / rho)
        rho = next_rho
    raise Invalid("Convergence limit reached. No field published.")


def gradient(x, R, H, base, top, side, fixed):
    nz, nr = x.shape
    y = np.pad(x, 1, mode="edge")
    y[0, 1:-1] = 2 * base - x[0]
    y[-1, 1:-1] = 2 * top - x[-1]
    if side is not None:
        y[1:-1, -1] = 2 * side - x[:, -1]
    bad = fixed.copy()
    bad[:, 1:] |= fixed[:, :-1]
    bad[:, :-1] |= fixed[:, 1:]
    bad[1:] |= fixed[:-1]
    bad[:-1] |= fixed[1:]
    er = (y[1:-1, :-2] - y[1:-1, 2:]) * (nr / (2 * R))
    ez = (y[:-2, 1:-1] - y[2:, 1:-1]) * (nz / (2 * H))
    er[bad] = ez[bad] = np.nan
    return er, ez


def preset(needle=False):
    q = dict(
        schema="esresearch.field/1.0",
        geometry="needle" if needle else "plates",
        voltage=12,
        vUnit="kV",
        unit="mm",
        gap=150,
        outer=100,
        nr=40,
        nz=60,
        source=None,
    )
    if needle:
        q.update(
            outer=32, height=48, gap=16, radius=4, length=20, nr=32, nz=48, voltage=1.2
        )
    return q


def checked(q):
    require(type(q) is dict and q.get("geometry") in ("needle", "plates"))
    rod = q["geometry"] == "needle"
    fields(
        q,
        "schema geometry voltage vUnit unit gap outer nr nz source"
        + (" height radius length" if rod else ""),
    )
    require(
        q["schema"] == "esresearch.field/1.0"
        and q["vUnit"] in ("V", "kV")
        and q["unit"] in ("mm", "cm")
    )
    nr, nz = q["nr"], q["nz"]
    require(
        all(type(n) is int and 16 <= n <= 160 for n in (nr, nz)),
        "Use 16–160 cells along each axis, including refinement.",
    )
    voltage = number(q["voltage"], -1e6, 1e6, "Enter a signed voltage.") * (
        1 if q["vUnit"] == "V" else 1e3
    )
    require(
        voltage == 0 or 1e-6 <= abs(voltage) <= 1e6,
        "Outside computational voltage range.",
    )

    def length(k):
        return number(
            q[k], 0.01, 1000, "Enter dimensions from 0.01 to 1000 in the selected unit."
        ) * (0.001 if q["unit"] == "mm" else 0.01)

    R, g = length("outer"), length("gap")
    H = length("height") if rod else g
    dr, dz = R / nr, H / nz
    require(0.2 <= dr / dz <= 5, "Choose grid spacing ratio between 0.2 and 5.")
    a = L = 0
    if rod:
        a, L = length("radius"), length("length")
        require(
            a >= 4 * max(dr, dz) * (1 - 1e-12) and g >= 8 * dz * (1 - 1e-12),
            "Underresolved. Use ≥4 cells per tip radius and ≥8 across the gap.",
        )
        require(
            L >= a and R - a >= 3.999999999 * dr and H - g - L >= 3.999999999 * dz,
            "Length includes tip. Leave ≥4 cells to side and top.",
        )
    return voltage, R, H, g, a, L


def plane(q, tick=noop):
    V, R, H, g, a, L = checked(q)
    nr, nz = q["nr"], q["nz"]
    dr, dz = R / nr, H / nz
    r = (np.arange(nr) + 0.5) * dr
    z = (np.arange(nz) + 0.5) * dz
    sign = float(np.sign(V))
    fixed = np.zeros((nz, nr), bool)
    if a:
        fixed = (r[None, :] ** 2 + np.maximum(g + a - z[:, None], 0) ** 2 <= a * a) & (
            z[:, None] <= g + L
        )
        require(fixed.any(), "Unresolved electrode.")
    top, side = (0.0, 0.0) if a else (sign, None)
    tick()
    x, stats = pcg(system(nr, nz, R, H, 0.0, top, side, fixed, sign), tick)
    x[fixed] = sign
    require(
        float(x.min()) >= min(0, sign) - 1e-8 and float(x.max()) <= max(0, sign) + 1e-8,
        "Potential bounds failed.",
    )
    phi = x * abs(V)
    er, ez = gradient(phi, R, H, 0.0, top * abs(V), side, fixed)
    tick()
    # r=0 by even extension, probe between z cell centers.
    probe = {str(k): float(np.interp(k * g, z, ez[:, 0])) for k in (0.25, 0.5, 0.75)}
    require(all(math.isfinite(v) for v in probe.values()))
    stats.update(
        nr=nr,
        nz=nz,
        dr=dr,
        dz=dz,
        cells=nr * nz,
        fixed=int(fixed.sum()),
        probe=probe,
        resolvedGap=float(np.where(fixed)[0].min() * dz) if a else g,
        resolvedRadius=float((np.where(fixed)[1].max() + 1) * dr) if a else 0,
        resolvedEnd=float((np.where(fixed)[0].max() + 1) * dz) if a else g,
    )

    def nullable(arr):
        out = arr.astype(object)
        out[~np.isfinite(arr)] = None
        return out.tolist()

    return dict(
        stats=stats,
        r=r.tolist(),
        z=z.tolist(),
        phi=phi.tolist(),
        Er=nullable(er),
        Ez=nullable(ez),
        magnitude=nullable(np.hypot(er, ez)),
        mask=fixed.astype(int).tolist(),
    )


def solve(q, compare=False, tick=noop):
    from simple import model

    V, R, H, g, a, L = checked(q)
    refined = q | dict(nr=q["nr"] * 2, nz=q["nz"] * 2)
    if compare:
        checked(refined)
    nominal = model(
        "M05.field", dict(voltage=dict(value=V, unit="V"), gap=dict(value=g, unit="m"))
    )["calculation"]["outputs"]["M05.field"]
    require(nominal["availability"] == "available")
    data = plane(q, tick)
    fine = plane(refined, tick)["stats"] if compare else None
    tick()
    return dict(
        schema="esresearch.field-result/1.0",
        request=q,
        domain=dict(R=R, H=H, gap=g, tipRadius=a, length=L, voltage=V),
        nominal=nominal["value"],
        refinement=fine,
        **data,
        boundaries=dict(
            axis="zero radial flux",
            collector="0 V at z=0",
            top="0 V" if a else "applied voltage",
            rim="0 V" if a else "zero radial flux",
            rod="fixed applied voltage" if a else "absent",
        ),
        method="Steady homogeneous charge-free annular FV. Jacobi PCG, 2400 iterations max. Half-cell Dirichlet. M05.field is nominal only.",
        units="SI. Arrays [z,r] ascending cell centers, phi V, Er/Ez/magnitude V/m. Mask 1 conductor. Fields null in conductor and face neighbors. Probe Ez at r=0 (even extension), linearly interpolated at fractions of nominal gap. Flux is absolute net boundary flux divided by absolute RHS sum.",
        limits="Synthetic bounded enclosure. Staircase geometry and edges are grid sensitive. No physical peak, discharge, jet, device safety or EHD prediction.",
    )
