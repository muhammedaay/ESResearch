"""Equal bore, prescribed internal angles, liquid-minus-gas gauge."""

import math
from morph import require, fields, number, noop

ASSUME = "Horizontal equal-radius tube. Vented gas, Newtonian liquid, no slip, quasi-steady laminar resistance. Instantaneous change of advancing wall angle."
NOTE = "Viscous idealization. Initial speed is singular. No inertia, gravity, dynamic angles, hysteresis, pinning, gas drag, retreat or evaporation. No network, droplet or water-diode prediction."


def preset():
    return dict(
        schema="esresearch.channel/1.0",
        radiusUM=5,
        viscosityMPas=1,
        tensionMNm=72,
        pressureKPa=15,
        windowUS=0,
        segments=[dict(lengthUM=20, angleDeg=110), dict(lengthUM=80, angleDeg=70)],
        accept=False,
    )


def inverse(start, c):
    if c == 0:
        return 0.0
    if start == 0:
        return math.sqrt(2 * c)
    return 2 * c / (start + math.sqrt(start * start + 2 * c))


def travel(order, mu, r):
    t = s = 0.0
    steps = []
    blocked = None
    for seg in order:
        b = seg["drivePa"]
        if b <= 0:
            blocked = seg["id"]
            break
        length = seg["lengthM"]
        slope = r * r * b / (8 * mu)
        dt = length * (s + length / 2) / slope
        require(t + dt > t, "Transit times cannot be resolved together.")
        steps.append(
            dict(
                id=seg["id"],
                startM=s,
                lengthM=length,
                startS=t,
                endS=t + dt,
                slopeM2S=slope,
            )
        )
        t += dt
        s += length
    return dict(
        order=[v["id"] for v in order],
        steps=steps,
        blockedId=blocked,
        stopM=s,
        elapsedS=t,
        arrivalS=None if blocked else t,
    )


def position(route, t):
    for step in route["steps"]:
        if t < step["endS"]:
            s = step["startM"]
            return s + inverse(s, step["slopeM2S"] * (t - step["startS"]))
    return route["stopM"]


def calculate(q, tick=noop):
    fields(
        q,
        "schema radiusUM viscosityMPas tensionMNm pressureKPa windowUS segments accept",
    )
    require(
        q["schema"] == "esresearch.channel/1.0" and q["accept"] is True,
        "Confirm the horizontal viscous model.",
    )
    r = 1.0e-6 * number(q["radiusUM"], 0.001, 1e4, "Radius must be 0.001–10000 µm.")
    mu = 1.0e-3 * number(
        q["viscosityMPas"], 1e-4, 1e7, "Enter positive viscosity in mPa·s."
    )
    gamma = 1.0e-3 * number(
        q["tensionMNm"], 0.001, 1e4, "Enter positive tension in mN/m."
    )
    dp = 1000 * number(q["pressureKPa"], -1e6, 1e6, "Supply signed pressure in kPa.")
    limit = 1e-6 * number(q["windowUS"], 0, 1e15, "Use zero for the automatic window.")
    require(limit >= 1e-15 or q["windowUS"] == 0, "Window too short.")
    require(
        type(q["segments"]) is list and 1 <= len(q["segments"]) <= 8,
        "Supply 1–8 segments.",
    )
    segments = []
    unit = 8 * mu / (math.pi * r**4)
    for j, v in enumerate(q["segments"]):
        tick()
        fields(v, "lengthUM angleDeg")
        L = (
            number(v["lengthUM"], 0.001, 1e6, "Segment lengths must be positive in µm.")
            * 1e-6
        )
        theta = number(v["angleDeg"], 0, 180, "Use 0–180 degrees through the liquid.")
        pc = 0.0 if theta == 90 else -2 * gamma * math.cos(math.radians(theta)) / r
        segments.append(
            dict(
                id=j + 1,
                lengthM=L,
                angleDeg=theta,
                entryPa=pc,
                drivePa=dp - pc,
                resistancePaSM3=unit * L,
            )
        )
    length = math.fsum(v["lengthM"] for v in segments)
    threshold = max(v["entryPa"] for v in segments)
    routes = [travel(order, mu, r) for order in (segments, segments[::-1])]
    window = limit or max(v["elapsedS"] for v in routes)
    times = sorted(
        {window * (j / 200) for j in range(201)}
        | {v["endS"] for d in routes for v in d["steps"] if v["endS"] <= window}
    )
    for d in routes:
        require((d["arrivalS"] is not None) == (dp > threshold))
        d["windowState"] = (
            "partial"
            if window < d["elapsedS"]
            else ("blocked" if d["blockedId"] else "filled")
        )
        d["arrivalUS"] = None if d["arrivalS"] is None else d["arrivalS"] * 1e6
    states = []
    for t in times:
        tick()
        row = dict(timeS=t, timeUS=t * 1.0e6)
        for name, d in zip(("forward", "reverse"), routes):
            x = position(d, t)
            row[name + "M"] = x
            row[name + "UM"] = x * 1e6
            row[name + "VolumeM3"] = math.pi * r * r * x
            row[name + "Resistance"] = unit * x
        states.append(row)
    return dict(
        schema="esresearch.channel-result/1.0",
        request=q,
        assumptions=ASSUME,
        limitations=NOTE,
        method="Serial Young–Laplace / Hagen–Poiseuille 1.0. Equal-bore no-slip limit. Washburn (1921) for the uniform case. Resistance in Pa s/m³.",
        segments=segments,
        forward=routes[0],
        reverse=routes[1],
        lengthM=length,
        thresholdPa=threshold,
        hypotheticalConductance=1 / (unit * length),
        windowS=window,
        states=states,
        pressurePa=dp,
        radiusM=r,
        viscosityPaS=mu,
        tensionNm=gamma,
    )
