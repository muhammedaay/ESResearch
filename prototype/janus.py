"""Independent finite-drop piston paths. API inputs SI, solver µm, µs, Pa, pJ."""

import math
import platform
import re
from itertools import accumulate
import numpy as np
from charged import Invalid, require, number, encode, sha, noop, LIMIT

PATHS = "esresearch.janus-paths/1.0"
APERTURE = "esresearch.pinned-aperture/1.0"
MAX_CALLS = 100000
MAX_STEPS = 6000
FLOOR = 1e-9
PI = math.pi
ASSUMPTIONS = "Synthetic fixed circular footprint, minor cap, vented gas, prefilled access excluded from inventory. One-sided advancing angles, no retreat, inertia, evaporation, gravity drive or downstream suction. Internal arrival only. Unvalidated transient geometry."
SCREEN = "Independent minor-cap geometry only. No prediction of entry, contact-line rupture, liquid bridge or breakthrough. No activation of paths."


def exact(d, keys):
    require(
        type(d) is dict and set(d) == set(keys.split()),
        "Missing or unexpected Janus fields.",
    )


def scalar(d, k, lo, hi):
    return number(
        d[k],
        lo,
        hi,
        f"Require {k} in [{lo:g}, {hi:g}] in SI or declared angular units.",
    )


def validate(d):
    require(
        type(d) is dict and d.get("accepted") is True,
        "Confirm the selected model assumptions.",
    )
    if d.get("schema") == APERTURE:
        exact(d, "schema accepted radius gap pressure gamma limit available")
        b = scalar(d, "radius", 1e-8, 0.01)
        scalar(d, "gap", 0, 0.1)
        scalar(d, "pressure", 0, 1e9)
        scalar(d, "gamma", 1e-4, 1)
        if d["limit"] is not None:
            scalar(d, "limit", 0, b)
        scalar(d, "available", 0, 0.001)
        return
    exact(d, "schema accepted a height gamma mu rho window cutoff faces paths")
    require(d["schema"] == PATHS, "Unsupported study version.")
    a = scalar(d, "a", 1e-6, 0.01)
    scalar(d, "height", 1e-8, a)
    scalar(d, "gamma", 1e-4, 1)
    scalar(d, "mu", 1e-5, 100)
    if d["rho"] is not None:
        scalar(d, "rho", 1, 1e4)
    scalar(d, "window", 1e-9, 10)
    scalar(d, "cutoff", 1e-8, 0.99)
    faces = d["faces"]
    require(
        type(faces) is list
        and len(faces) == 2
        and all(
            type(f) is str and re.fullmatch(r"[\w][\w .-]{0,15}", f) and f == f.strip()
            for f in faces
        )
        and faces[0].casefold() != faces[1].casefold(),
        "Use two distinct face labels, up to 16 characters.",
    )
    paths = d["paths"]
    require(type(paths) is list and 1 <= len(paths) <= 32, "Require 1–32 paths.")
    ids = set()
    total = 0
    for p in paths:
        exact(p, "id face radius access count segments")
        name = p["id"]
        require(
            type(name) is str
            and re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,11}", name)
            and name.casefold() not in ids,
            "Unique path IDs must start with a letter and use at most 12 ASCII letters, digits, - or _.",
        )
        ids.add(name.casefold())
        require(
            p["face"] in ("A", "B", "through"),
            "Choose through or an accessible storage face.",
        )
        require(
            type(p["count"]) is int and 1 <= p["count"] <= 32,
            "Count must be an integer from 1 to 32.",
        )
        total += p["count"]
        scalar(p, "radius", 1e-8, 0.01)
        scalar(p, "access", 1e-8, 0.1)
        require(
            type(p["segments"]) is list and 1 <= len(p["segments"]) <= 8,
            "Use 1–8 serial segments.",
        )
        for seg in p["segments"]:
            exact(seg, "length angle")
            scalar(seg, "length", 1e-8, 0.1)
            scalar(seg, "angle", 0, 180)
    require(total <= 32, "More than 32 physical paths.")
    require(
        any(p["face"] == "through" for p in paths), "Include at least one through path."
    )
    for face in "AB":
        require(
            opening(d, face) <= 1,
            f"Face {face} opening area exceeds droplet footprint.",
        )


def opening(d, face):
    return math.fsum(
        p["count"] * (p["radius"] / d["a"]) ** 2
        for p in d["paths"]
        if p["face"] in ("through", face)
    )


def volume(a, h):
    return PI * h * (3 * a * a + h * h) / 6


def height(a, v):
    return 2 * a * math.sinh(math.asinh(3 * v / (PI * a**3)) / 3)


def pressure(a, h, g):
    return 4 * g * h / (a * a + h * h)


def entry(r, theta, g):
    return 0.0 if theta == 90 else -2 * g * math.cos(math.radians(theta)) / r


def rate(r, mu, drive):
    return r * r * max(0.0, drive) / (8e6 * mu)


def aperture(d):
    b, g, p, gap, limit = (
        d[k] for k in ("radius", "gamma", "pressure", "gap", "limit")
    )
    ceiling = 2 * g / b
    sag = None
    if p <= ceiling:
        u = p / ceiling
        sag = b * u / (1 + math.sqrt((1 - u) * (1 + u)))
    target = gap <= b
    need = pressure(b, gap, g) if target else None
    amount = volume(b, gap) if target else None
    reasons = []
    if not target:
        reasons.append("Gap outside minor-cap domain")
    if sag is None:
        reasons.append("No minor-cap equilibrium")
    if target and p < need:
        reasons.append("Insufficient pressure")
    if target and d["available"] < amount:
        reasons.append("Insufficient liquid for gap")
    if limit is not None and (
        gap > limit or (sag is not None and p > pressure(b, limit, g))
    ):
        reasons.append("Pinning range exceeded")
    return dict(
        ceiling=ceiling,
        sag=sag,
        curvature=p / g if sag is not None else None,
        sagVolume=volume(b, sag) if sag is not None else None,
        required=need,
        volume=amount,
        pressureMargin=p - need if target else None,
        volumeMargin=d["available"] - amount if target else None,
        status="unavailable"
        if reasons
        else "conditional"
        if limit is None
        else "geometrically reachable",
        reasons=reasons or (["Unknown pinning limit"] if limit is None else []),
        assumptions=SCREEN,
    )


def group(raw, face, g):
    reverse = raw["face"] == "through" and face == "B"
    segs = raw["segments"][::-1] if reverse else raw["segments"]
    r = raw["radius"] * 1e6
    return dict(
        id=raw["id"],
        ids=[f"{raw['id']}.{i + 1}" for i in range(raw["count"])],
        through=raw["face"] == "through",
        radius=r,
        access=raw["access"] * 1e6,
        area=PI * r * r * raw["count"],
        ends=list(accumulate(s["length"] * 1e6 for s in segs)),
        pc=[entry(raw["radius"], s["angle"], g) for s in segs],
    )


def advance(d, face, check=noop, rtol=1e-10, divisions=100):
    from scipy.integrate import solve_ivp

    paths = [
        group(p, face, d["gamma"])
        for p in sorted(d["paths"], key=lambda p: p["id"])
        if p["face"] in ("through", face)
    ]
    n = len(paths)
    area = np.array([p["area"] for p in paths])
    ell = np.array([p["access"] for p in paths])
    r = np.array([p["radius"] for p in paths])
    a, h0 = d["a"] * 1e6, d["height"] * 1e6
    g, mu, rho = d["gamma"], d["mu"], d["rho"]
    v0 = volume(a, h0)
    e0 = g * PI * (a * a + h0 * h0)
    window = d["window"] * 1e6
    cutoff = v0 * d["cutoff"]
    idx = [0] * n
    done = set()
    initial_done = frozenset()
    times = []
    events = []
    pieces = []
    state = np.zeros(n + 2)
    now = 0.0
    calls = steps = 0
    max_ca = 0.0
    max_re = None if rho is None else 0.0
    bo = None if rho is None else rho * 9.80665 * d["a"] ** 2 / g

    def decode(u):
        # Invert U = ell*x + x²/2 without cancellation.
        return 2 * u[:n] / (ell + np.sqrt(ell**2 + 2 * u[:n]))

    def pd(v):
        return pressure(a, h0 if v == v0 else height(a, v), g * 1e6)

    def record(kind, j=None):
        events.append(
            dict(
                time=now,
                kind=kind,
                id=paths[j]["id"] if j is not None else None,
                segment=idx[j] if j is not None else None,
            )
        )

    def pc_at(j, stage):
        seq = paths[j]["pc"]
        return seq[stage] if stage < len(seq) else None

    def speed(x, j, pc, p):
        return 0.0 if pc is None else rate(r[j], mu, p - pc) / (ell[j] + x[j])

    def flux_state(x, p, stages):
        return [speed(x, j, pc_at(j, stages[j]), p) for j in range(n)]

    # One restart per completed segment or permanent arrest.
    for _ in range(2 + n + sum(len(path["ends"]) for path in paths)):
        check()
        x = decode(state)
        v = v0 - area @ x
        p = pd(v)
        active = []
        for j in range(n):
            if j in done:
                continue
            pc = pc_at(j, idx[j])
            if p <= pc or math.isclose(p, pc, rel_tol=2e-15):
                done.add(j)
                record("pinned", j)
            else:
                active.append(j)
        # The restart decision also governs diagnostics and the right limit
        # of the preceding knot. Preserve it independently of later events.
        accepted_done = frozenset(done)
        if now == 0:
            initial_done = accepted_done
        else:
            times[-1] = (*times[-1][:3], accepted_done)
        if not active:
            status = "pinned" if now else "blocked"
            break
        if max(p - pc_at(j, idx[j]) for j in active) <= FLOOR:
            status = "rate limit"
            record(status)
            break
        stages = idx.copy()
        vel = np.where([j in active for j in range(n)], flux_state(x, p, idx), 0.0)
        max_ca = max(max_ca, max(vel) * mu / g)
        if rho is not None:
            max_re = max(max_re, float(max(2 * r * 1e-6 * vel * rho / mu)))
        # Within a segment p decreases and wetted resistance increases.
        pc = np.array([pc_at(j, idx[j]) if j in active else 0 for j in range(n)])
        mask = np.array([j in active for j in range(n)])

        def rhs(t, u):
            nonlocal calls
            calls += 1
            check()
            require(calls <= MAX_CALLS, "RHS evaluation budget exceeded.")
            xx = decode(u)
            # Continue only the trial RHS through zero to bracket the earlier cutoff.
            trial = pd(max(0.0, v0 - area @ xx))
            drive = np.maximum(trial - pc, 0) * mask
            du = r * r * drive / (8e6 * mu)
            q = area * du / (ell + xx)
            out = np.empty_like(u)
            out[:n] = du
            out[-2] = sum(q) / v0
            out[-1] = drive @ q * 1e-6 / e0
            return out

        ends = {j: paths[j]["ends"][idx[j]] for j in active}
        targets = {j: L * (ell[j] + L / 2) for j, L in ends.items()}
        roots = [lambda t, u, j=j: targets[j] - u[j] for j in active]
        roots.append(lambda t, u: v0 - area @ decode(u) - cutoff)
        highest = max(pc[j] for j in active)
        lowest = min(pc[j] for j in active)
        arrest = highest if highest > lowest + FLOOR else lowest + FLOOR
        if arrest > 0:
            roots.append(lambda t, u: pd(v0 - area @ decode(u)) - arrest)
        for root in roots:
            root.direction = -1
            root.terminal = True
        sol = solve_ivp(
            rhs,
            (now, window),
            state,
            method="DOP853",
            max_step=window / divisions,
            rtol=rtol,
            atol=rtol * 1e-4,
            dense_output=True,
            events=roots,
        )
        steps += len(sol.t) - 1
        require(
            sol.success
            and steps <= MAX_STEPS
            and sol.t[-1] > now
            and np.all(np.isfinite(sol.y)),
            "Integration failed or step budget exceeded.",
        )
        now = float(sol.t[-1])
        state = sol.y[:, -1].copy()
        pieces.append((now, sol.sol, stages, accepted_done))
        x = decode(state)
        arrived = False
        for j, L in ends.items():
            if abs(x[j] - L) <= 1e-8 and (sol.status == 1 or abs(x[j] - L) <= 1e-12):
                # Impose the known root coordinate, never project an overshoot.
                state[j] = targets[j]
                idx[j] += 1
                full = idx[j] == len(paths[j]["ends"])
                if full:
                    done.add(j)
                arrived |= full and paths[j]["through"]
                record(
                    ("arrival" if paths[j]["through"] else "full")
                    if full
                    else "transition",
                    j,
                )
            else:
                require(x[j] < L, "Unresolved segment event.")
        v = v0 - area @ decode(state)
        dry = abs(v - cutoff) <= 1e-10 * v0
        require(v > 0 and (dry or v > cutoff), "Unresolved depletion event.")
        if dry:
            record("cutoff")
        p = pd(v)
        for j in range(n):
            if (
                j not in done
                and not (
                    highest <= lowest + FLOOR
                    and arrest > 0
                    and len(sol.t_events[-1])
                    and j in active
                    and idx[j] == stages[j]
                )
                and pc_at(j, idx[j])
                >= p - (1e-9 if sol.status and highest > lowest + FLOOR else 0)
            ):
                done.add(j)
                record("pinned", j)
        if now == window:
            record("window")
        times.append((now, state.copy(), idx.copy(), done.copy()))
        if arrived or dry or len(done) == n or now == window:
            status = (
                "arrival"
                if arrived
                else "cutoff"
                if dry
                else "pinned"
                if len(done) == n
                else "window"
            )
            break
        if not any(e["time"] == now for e in events):
            require(
                abs(p - arrest) < 1e-6 and highest <= lowest + FLOOR,
                "Unresolved pressure event.",
            )
            status = "rate limit"
            record(status)
            break
    else:
        raise Invalid("Event budget exceeded.")
    # State sampling remains inside the lifetime of the accepted integration.
    at = {t: (u, ii, dd) for t, u, ii, dd in times}
    knots = [piece[0] for piece in pieces]

    def sample(t):
        if t == 0:
            u = np.zeros(n + 2)
            ii = [0] * n
            dd = initial_done
        elif t in at:
            u, ii, dd = at[t]
        else:
            k = int(np.searchsorted(knots, t))
            _, fn, ii, dd = pieces[k]
            u = fn(t)
        xx = decode(u)
        work = side = through = 0.0
        for j, path in enumerate(paths):
            start = 0.0
            for m in range(ii[j]):
                end = path["ends"][m]
                work += area[j] * (end - start) * path["pc"][m] * 1e-6
                start = end
            if ii[j] == len(path["ends"]):
                require(abs(xx[j] - start) <= 1e-8, "Unresolved end.")
                xx[j] = start
            else:
                if u[j] == start * (ell[j] + start / 2):
                    xx[j] = start
                require(
                    start <= xx[j] <= path["ends"][ii[j]], "Outside active segment."
                )
                work += area[j] * (xx[j] - start) * path["pc"][ii[j]] * 1e-6
            if path["through"]:
                through += area[j] * xx[j]
            else:
                side += area[j] * xx[j]
        used = side + through
        v = v0 - used
        require(0 < v <= v0 and v >= cutoff - 1e-10 * v0, "Invalid droplet volume.")
        h = h0 if used == 0 else height(a, v)
        p = pd(v)
        release = g * 6 * used * (h0 + h) / (3 * a * a + h0 * h0 + h * h + h * h0)
        visc = u[-1] * e0
        residual = release - work - visc
        energy = abs(residual) / max(abs(work), visc, release, 1e-8 * e0)
        mass = abs(volume(a, h) + used - v0) / v0
        mismatch = abs(used / v0 - u[-2])
        require(mass <= 1e-10 and mismatch <= 1e-7, "Volume or integrated flux defect.")
        require(
            energy <= 1e-6 and visc >= 0,
            f"Pressure work residual {energy:.3g} outside tolerance.",
        )
        q = [
            float(val * area[j]) if j not in dd else 0.0
            for j, val in enumerate(flux_state(xx, p, ii))
        ]
        return dict(
            t=t,
            x=xx.tolist(),
            stage=ii,
            q=q,
            drop=float(v),
            height=h,
            angle=math.degrees(2 * math.atan(h / a)),
            pressure=p,
            side=float(side),
            through=float(through),
            flux=float(u[-2] * v0),
            release=float(release),
            work=float(work),
            dissipation=float(visc),
            residual=float(residual),
            energy=float(energy),
            mass=float(mass),
            mismatch=float(mismatch),
        )

    summary = dict(
        paths=paths,
        face=face,
        opening=opening(d, face),
        status=status,
        duration=now,
        arrival=now if status == "arrival" else None,
        events=events,
        steps=steps,
        calls=calls,
        Re=max_re,
        Ca=max_ca,
        Bo=bo,
        warnings=[
            label
            for label, value, threshold in [
                ("Re > 1", max_re, 1),
                ("Ca > 0.01", max_ca, 0.01),
                ("Bo > 0.1", bo, 0.1),
            ]
            if value is not None and value > threshold
        ],
        initial=v0,
    )
    return summary, sample


def pair(d, check=noop, rtol=1e-10, divisions=100):
    trials = [advance(d, face, check, rtol, divisions) for face in "AB"]
    # Exact shared clock with extra event times. No state after either termination.
    required = {0.0}
    grid = set()
    for trial, _ in trials:
        required.add(trial["duration"])
        required.update(e["time"] for e in trial["events"])
        grid.update(np.linspace(0, trial["duration"], 101).tolist())
    # Two nearly simultaneous arrivals can create adjacent floating-point
    # display ticks. Dense interpolation cannot resolve such differences.
    # Keep every exact event and terminal, never adjust any physical state.
    clock = sorted(required)
    for t in sorted(grid - required):
        if all(abs(t - s) > 32 * math.ulp(max(t, s)) for s in clock):
            clock.append(t)
    ticks = sorted(clock)
    results = []
    for trial, sample in trials:
        states = []
        for t in ticks:
            if t > trial["duration"]:
                break
            check()
            s = sample(t)
            if states:
                prev = states[-1]
                require(
                    s["drop"] <= prev["drop"]
                    and all(x >= y for x, y in zip(s["x"], prev["x"])),
                    "Nonmonotone history refused.",
                )
            states.append(s)
        trial["states"] = states
        trial["defects"] = {
            k: max(s[k] for s in states) for k in ("energy", "mass", "mismatch")
        }
        results.append(trial)
    conductance = math.fsum(
        p["count"]
        * PI
        * p["radius"] ** 4
        / (8 * d["mu"] * (p["access"] + sum(s["length"] for s in p["segments"])))
        for p in d["paths"]
        if p["face"] == "through"
    )
    return dict(
        runs=results,
        clock=ticks,
        conductance=conductance,
        assumptions=ASSUMPTIONS,
        solver=dict(
            method="DOP853",
            rtol=rtol,
            atol=rtol * 1e-4,
            maxStep=d["window"] * 1e6 / divisions,
            steps=MAX_STEPS,
            calls=MAX_CALLS,
            driveFloor=FLOOR,
        ),
    )


def study(d, check=noop):
    validate(d)
    import scipy

    check()
    if d["schema"] == APERTURE:
        out = aperture(d)
        units = "All SI. Curvature is sum of principal curvatures in 1/m."
    else:
        out = pair(d, check)
        units = "Inputs SI and degrees. Results µm, µm², µm³, µs, Pa, pJ and degrees. q is group rate µm³/µs. Flux is integrated volume. Conductance m³/(Pa s). Stage is completed segment count."
    out.update(
        schema=d["schema"] + "-result",
        inputs=d,
        input_sha256=sha(encode(d)),
        units=units,
        versions=dict(
            python=platform.python_version(),
            scipy=scipy.__version__,
            numpy=np.__version__,
        ),
    )
    require(len(encode(out)) < LIMIT - 1024, "Result exceeds 4 MiB. Reduce path count.")
    return out


if __name__ == "__main__":
    import sys
    import json
    import time

    deadline = time.monotonic() + 25

    def check():
        require(time.monotonic() < deadline, "Solver deadline reached.")

    try:
        sys.stdout.buffer.write(encode(study(json.load(sys.stdin), check)))
    except Invalid as exc:
        sys.stdout.buffer.write(encode(dict(error=str(exc))))
