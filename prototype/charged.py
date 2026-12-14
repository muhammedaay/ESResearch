"""Feng (2002) Newtonian straight jet. Pure SI boundary-value study."""

import math
import platform
from dataclasses import dataclass, asdict, replace
import numpy as np
import hashlib
import json


# Keep the isolated numerical process independent of Pint and web imports.
class Invalid(ValueError):
    pass


def require(value, message="Check charged jet request keys."):
    if not value:
        raise Invalid(message)


def fields(data, keys):
    require(type(data) is dict and set(data) == set(keys.split()))


def number(value, lo, hi, label):
    require(
        type(value) in (float, int) and lo <= value <= hi and math.isfinite(value),
        label,
    )
    return float(value)


def encode(obj):
    return json.dumps(
        obj, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
    ).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def noop():
    pass


VERSION = "esresearch.charged-jet/1.0"
LIMIT = 4 * 1024**2
NODES = 2600
UNITS = dict(
    flow="m³/s",
    current="A",
    radius="m",
    span="m",
    density="kg/m³",
    viscosity="Pa s",
    tension="N/m",
    conductivity="S/m",
    liquid="F/m",
    ambient="F/m",
    gravity="m/s²",
    external="V/m",
    charge="C/m²",
)
BOUNDS = [
    (1e-14, 1e-4),
    (-0.01, 0.01),
    (1e-7, 0.01),
    (1e-5, 1),
    (1, 5000),
    (1e-5, 1e4),
    (1e-5, 1),
    (1e-12, 10),
    (1e-12, 1e-7),
    (1e-12, 1e-8),
    (-100, 100),
    (-1e8, 1e8),
    (-0.1, 0.1),
]


@dataclass(frozen=True)
class Groups:
    Re: float
    We: float
    G: float
    Pe: float
    Ae: float
    beta: float
    chi: float
    F: float
    inlet: float


def scale(data):
    fields(data, "schema accepted " + " ".join(UNITS))
    require(
        data["schema"] == VERSION and data["accepted"] is True,
        "Confirm the straight-jet assumptions.",
    )
    q, i, r, length, rho, eta, gamma, K, el, ea, g, E, s = [
        number(data[key], lo, hi, f"{key} must be {lo:g} to {hi:g} {UNITS[key]}")
        for key, (lo, hi) in zip(UNITS, BOUNDS)
    ]
    require(i * E > 0, "Supply aligned, nonzero jet current and background field.")
    require(el > ea, "Liquid permittivity must exceed ambient permittivity.")
    v = q / (math.pi * r * r)
    e = i / (math.pi * r * r * K)
    require(abs(e) > 1e-12, "Singular current scale.")
    p = Groups(
        rho * v * r / eta,
        rho * v * v * r / gamma,
        g * r / v**2,
        2 * ea * v / (K * r),
        ea * e**2 / (rho * v * v),
        el / ea - 1,
        length / r,
        E / e,
        s / (ea * e),
    )
    require(
        10 <= p.chi <= 500 and 0.1 <= p.beta <= 500,
        "Require 10 ≤ L/R₀ ≤ 500 and 0.1 ≤ β ≤ 500.",
    )
    require(1e-6 <= p.Pe <= 0.1, "Electric Pe outside 10⁻⁶ to 0.1.")
    require(
        all(1e-7 <= x <= 1e4 for x in (p.Re, p.We, p.Ae, p.F)) and abs(p.G) <= 1e6,
        "Outside bounded Re, We, electric or gravity range.",
    )
    require(
        0 < p.Pe * p.inlet < 1,
        "Inlet convective current fraction must lie strictly between zero and one.",
    )
    return p, dict(v0=v, E0=e, sigma0=ea * e, R0=r)


def rates(p, U):
    y, t, w, k = U
    R = np.exp(y)
    v = np.exp(-2 * y)
    E = v * (1 - w)
    S = w * R / p.Pe
    traction = (
        S * R * (k + w * t) / p.Pe - p.beta * E * (k * v + 2 * E * t) + 2 * S * E / R
    )
    dt = (2 * v * v * t + p.G + t / (p.We * R) + p.Ae * traction) * p.Re / (6 * v)
    dk = 2 * ((p.F - E) / math.log(p.chi) - R**2 * (k + 2 * w * t) / p.Pe) / p.beta
    return np.array((t, dt, k, dk))


def boundary(p, a, b):
    return np.array(
        [
            a[0],
            a[2] - p.inlet * p.Pe,
            b[1] + 0.25 / p.chi,
            1 - b[2] - p.F * np.exp(2 * b[0]),
        ]
    )


def step(p, x, u, tol, check, history, cap):
    from scipy.integrate import solve_bvp

    def rhs(_, state):
        check()
        return rates(p, state)

    check()
    require(
        len(history) < 40 and len(x) <= cap, "Continuation or mesh budget exceeded."
    )
    with np.errstate(over="raise", invalid="raise", divide="raise"):
        sol = solve_bvp(
            rhs,
            lambda a, b: boundary(p, a, b),
            x,
            u,
            tol=tol,
            bc_tol=1e-10,
            max_nodes=cap,
        )
    check()
    require(sol.success, f"Stage {len(history) + 1} refused. {sol.message}")
    rms = float(max(sol.rms_residuals))
    require(
        np.all(np.isfinite(sol.y))
        and np.all(np.isfinite(sol.rms_residuals))
        and rms <= tol,
        "Invalid collocation state or RMS.",
    )
    history.append(
        dict(
            stage=len(history) + 1,
            Pe=p.Pe,
            F=p.F,
            w_in=p.Pe * p.inlet,
            chi=p.chi,
            nodes=len(sol.x),
            tol=tol,
            rms=rms,
            status=sol.status,
            iterations=sol.niter,
        )
    )
    return sol


def branch(p, check=noop, alt=False, cap=NODES):
    history = []
    n, a, stages, tol = (250, 0.24, 18, 1e-8) if alt else (213, 0.25, 15, 2e-8)
    x = np.r_[0, np.geomspace(1e-6, p.chi, n)]
    h = 1 + x
    u = np.array([-a * np.log(h), -a / h, 1 - h ** (-2 * a), 2 * a * h ** (-2 * a - 1)])
    for j in range(stages):
        f = j / (stages - 1)
        pe = 0.02 * (p.Pe / 0.02) ** f
        fraction = (
            0.04 * (1 - f) + p.Pe * p.inlet * f
            if p.Pe * p.inlet > 0.04
            else (0.04 if pe * p.inlet > 0.04 else pe * p.inlet)
        )
        q = (
            replace(p, Pe=pe, F=1 + (p.F - 1) * f, inlet=fraction / pe)
            if j < stages - 1
            else p
        )
        sol = step(q, x, u, 1e-5, check, history, cap)
        x, u = sol.x, sol.y
    return step(p, x, u, tol, check, history, cap), history


def balances(p, U, D):
    # Residual reconstruction uses spline derivatives, never the collocation RHS.
    y, _, w, _ = U
    dy, dt, dw, dk = D
    r = np.exp(y)
    v = 1 / r**2
    s = w * r / p.Pe
    e = (1 - w) / r**2
    de = -v * dw - 2 * e * dy
    ds = (dw * r + w * r * dy) / p.Pe
    forces = dict(
        inertia=-2 * v * v * dy,
        gravity=np.full_like(r, p.G),
        viscous=-6 * v * dt / p.Re,
        capillary=dy / (p.We * r),
        normal=p.Ae * s * ds,
        polarization=p.Ae * p.beta * e * de,
        shear=2 * p.Ae * e * s / r,
    )
    electric = [
        e,
        -np.full_like(r, p.F),
        math.log(p.chi) * r * (ds + s * dy),
        math.log(p.chi) * p.beta * dk / 2,
    ]
    return forces, electric


def peak(a):
    return float(np.max(np.abs(a)))


def defect(terms):
    return peak(np.sum(terms, axis=0) / np.maximum(1, np.sum(np.abs(terms), axis=0)))


def inspect(p, sol):
    x = sol.x
    z = np.unique(
        np.r_[
            x,
            *[x[:-1] + f * np.diff(x) for f in (0.13, 0.37, 0.5, 0.69, 0.91)],
            np.geomspace(1e-9, p.chi, 2000),
            np.linspace(0, p.chi, 2001),
        ]
    )
    u = sol.sol(z)
    d = sol.sol(z, 1)
    y, t, w, k = u
    r = np.exp(y)
    v = 1 / r**2
    e = (1 - w) * v
    s = w * r / p.Pe
    require(
        np.isfinite([*u, *d, r, v, e, s]).all()
        and min(r) > 0
        and min(w) > 0
        and max(w) < 1,
        "Nonfinite or opposing current components. Restricted branch refused.",
    )
    loads, field = balances(p, u, d)
    inertia, *terms = loads.values()
    defects = dict(
        momentum=defect([-inertia, *terms]),
        field=defect(field),
        radius=defect([d[0], -t]),
        fraction=defect([d[2], -k]),
    )
    bc = [
        float(y[0]),
        float(w[0] - p.Pe * p.inlet),
        float(t[-1] * p.chi + 0.25),
        float(e[-1] / p.F - 1),
    ]
    mass = peak(r**2 * v - 1)
    current = peak(e * r**2 + p.Pe * r * v * s - 1)
    require(
        all(a <= 1e-5 for a in defects.values()),
        f"Independent differential defect exceeded 1e-5. {defects}",
    )
    require(
        peak(bc) <= 1e-8 and mass <= 1e-10 and current <= 1e-10,
        "Boundary or conservation residual refused.",
    )
    slope = abs(r * d[0])
    return dict(
        samples=len(z),
        defects=defects,
        bc=bc,
        mass=mass,
        current=current,
        maxSlope=peak(slope),
        maxAspect=peak(r / p.chi),
        convective=[float(min(w)), float(max(w))],
        conductive=[float(1 - max(w)), float(1 - min(w))],
        outlet={key: float(val[-1]) for key, val in loads.items()},
    )


def profile(p, sol, sc):
    z = np.unique(np.r_[0, np.geomspace(1e-7, p.chi, 480), np.linspace(0, p.chi, 401)])
    u = sol.sol(z)
    d = sol.sol(z, 1)
    y, t, w, k = u
    r = np.exp(y)
    v = r**-2
    e = (1 - w) * v
    s = w * r / p.Pe
    loads, _ = balances(p, u, d)
    slope = abs(r * d[0])
    a = dict(
        z=z * sc["R0"],
        radius=r * sc["R0"],
        diameter=2 * r * sc["R0"],
        speed=v * sc["v0"],
        strain=-2 * v * d[0] * sc["v0"] / sc["R0"],
        total=e * sc["E0"],
        external=np.full_like(e, p.F * sc["E0"]),
        charge=s * sc["sigma0"],
        convective=w,
        conductive=1 - w,
        slope=slope,
        aspect=r / p.chi,
        localRe=p.Re / r,
        **loads,
    )
    return {name: val.tolist() for name, val in a.items()}


def compare(p, sol, check):
    changes = []
    for key in ("chi", "inlet"):
        q = replace(p, **{key: getattr(p, key) * 1.05})
        if q.chi > 500 or q.Pe * q.inlet >= 1:
            changes.append(dict(variable=key, refused="Perturbation outside domain"))
            continue
        x = sol.x * (q.chi / p.chi)
        x[-1] = q.chi
        hist = []
        try:
            other = step(q, x, sol.y, 2e-8, check, hist, NODES)
            diag = inspect(q, other)
        except (Invalid, FloatingPointError) as err:
            check()
            changes.append(dict(variable=key, refused=str(err)))
        else:
            changes.append(
                dict(
                    variable=key,
                    factor=1.05,
                    outletRatio=math.exp(other.y[0, -1] - sol.y[0, -1]),
                    diagnostics=diag,
                    solver=hist,
                )
            )
    return changes


def study(data, check=noop):
    p, sc = scale(data)
    try:
        import scipy

        require(
            scipy.__version__ == "1.18.1" and np.__version__ == "2.5.5",
            "Requires the locked SciPy and NumPy environment.",
        )
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            base, h = branch(p, check)
            diag = inspect(p, base)
            other, h2 = branch(p, check, True)
            alt = inspect(p, other)
            a = base.sol(np.union1d(base.x, other.x))
            b = other.sol(np.union1d(base.x, other.x))
            delta = peak((a - b) / np.maximum(1, abs(b)))
            field_delta = peak((1 - a[2]) / (1 - b[2]) * np.exp(2 * (b[0] - a[0])) - 1)
            require(
                max(delta, field_delta) <= 2e-5,
                "Initialization or refinement selected incompatible branches.",
            )
            rows = profile(p, base, sc)
            for key in ("convective", "conductive"):
                rows[key] = [f * data["current"] for f in rows[key]]
            sensitivity = compare(p, base, check)
    except ImportError as exc:
        raise Invalid("Charged jet requires the isolated SciPy installation.") from exc
    except (ArithmeticError, np.linalg.LinAlgError) as exc:
        raise Invalid(
            "Numerical range or factorization failure. No profile accepted."
        ) from exc
    check()
    result = dict(
        schema=VERSION + "-result",
        inputs=data,
        input_sha256=sha(encode(data)),
        units=UNITS,
        groups=asdict(p),
        scales=sc,
        profile=rows,
        mesh=dict(
            z=base.x.tolist(), state=base.y.tolist(), rms=base.rms_residuals.tolist()
        ),
        diagnostics=diag,
        refinement=dict(diagnostics=alt, scaled_delta=delta, field_delta=field_delta),
        continuation=[h, h2],
        sensitivity=sensitivity,
        versions=dict(
            python=platform.python_version(),
            numpy=np.__version__,
            scipy=scipy.__version__,
        ),
        limits=dict(
            seconds=25, nodes=NODES, stages=40, profile=2001, bytes=LIMIT, slender=0.1
        ),
        reference="Feng 2002 DOI 10.1063/1.1510664, Newtonian Eqs 11–17, uniform background",
        equations=[
            "R²v=1",
            "ER²+Pe Rvσ=1",
            "vv'=G+3(R²v')'/(Re R²)+R'/(We R²)+Ae(σσ'+βEE'+2Eσ/R)",
            "E=F-ln(χ)[(σR)'-β(ER²)''/2]",
        ],
        boundary=["y(0)=0", "w(0)=Pe σin/σ0", "χt(χ)=-1/4", "E(χ)=F"],
        qualification="Mathematical wet profile only. Ad hoc inlet and asymptotic exit. Unvalidated steady isothermal Newtonian straight jet. No drying, bending or physical transfer.",
        columns="SI z, radius and diameter m, speed m/s, strain 1/s, total and external V/m, charge C/m², currents A. Remaining dimensionless. Momentum RHS terms sum to inertia. Mesh z/R0 and [ln R*, t, w, k]. BC residuals y, fraction, log slope and E/F-1. Mask slope or aspect > 0.1.",
    )
    require(len(encode(result)) <= LIMIT, "Study exceeds download bound.")
    return result


if __name__ == "__main__":
    import sys
    import time

    deadline = time.monotonic() + 25

    def check():
        require(time.monotonic() < deadline, "Solver deadline reached.")

    try:
        result = study(json.load(sys.stdin), check)
        sys.stdout.buffer.write(encode(result))
    except Invalid as err:
        sys.stdout.buffer.write(encode(dict(error=str(err))))
