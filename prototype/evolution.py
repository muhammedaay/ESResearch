"""Conditional steady material-parcel kinematics. No force or material closure."""

import math
from morph import fields, require, number, noop, sha, encode

SCHEMA = "esresearch.jet/1.0"
ASSUME = "Prescribed constant axial strain and effective solvent loss. Steady inlet, uniform circular section, additive incompressible volumes, one solvent, no polymer loss."
NOTE = "Equivalent dry diameter assumes complete solvent removal at this length without extra stretching. No finite-time drying endpoint for a solvent-bearing parcel. Straight prescribed distance only. No EHD, machine prediction or measured fiber."


def preset():
    return dict(
        schema=SCHEMA,
        diameterUM=10,
        fraction=0.09,
        speedMS=0.5,
        strainPerS=120,
        lossPerS=200,
        durationMS=20,
        samples=201,
        accept=False,
    )


def calculate(q, tick=noop):
    fields(
        q,
        "schema diameterUM fraction speedMS strainPerS lossPerS durationMS samples accept",
    )
    require(
        q["schema"] == SCHEMA and q["accept"] is True,
        "Confirm the prescribed parcel assumptions.",
    )
    d = (
        number(q["diameterUM"], 0.001, 1e5, "Initial diameter must be 0.001–100000 µm.")
        * 1e-6
    )
    f = number(
        q["fraction"],
        1e-9,
        1,
        "Use a same-state polymer volume fraction from 1e−9 to 1.",
    )
    u = number(
        q["speedMS"], 1e-9, 1e5, "Supply a positive independent velocity in m/s."
    )
    a, k = [
        number(q[n], 0, 1e9, "Prescribed rates must be 0–10⁹ per second.")
        for n in ("strainPerS", "lossPerS")
    ]
    T = number(q["durationMS"], 0, 10000, "Duration must be 0–10000 ms.") * 0.001
    n = q["samples"]
    require(type(n) is int and 2 <= n <= 501, "Use 2–501 samples.")
    require(max(a, k) * T <= 40, "Keep both rate × duration products ≤40.")
    require(
        (T == 0 and q["durationMS"] == 0) or T >= 1e-12,
        "Duration too small to resolve.",
    )
    require(
        max(a, k) * T / (n - 1) <= 0.5,
        "Increase samples to resolve the faster time scale.",
    )
    feed = math.pi * d * d * u / 4
    states = []
    for j in range(n if T else 1):
        tick()
        t = T * (j / (n - 1))
        at = a * t
        stretch = math.exp(at)
        remaining = math.exp(-k * t)
        solvent = (1 - f) * remaining
        v = f + solvent
        wet = d * math.sqrt(v / stretch)
        dry = d * math.sqrt(f / stretch)
        speed = u * stretch
        distance = u * t * (math.expm1(at) / at if at else 1)
        flux = math.pi / 4 * wet**2 * speed * f / v
        require(math.isclose(flux, feed * f, rel_tol=1e-12), "Polymer balance failed.")
        states.append(
            dict(
                timeS=t,
                wetM=wet,
                dryEqM=dry,
                polymer=f / v,
                solvent=solvent / v,
                remaining=remaining if f < 1 else None,
                stretch=stretch,
                volumeRatio=v,
                speedMS=speed,
                distanceM=distance,
                polymerFluxM3S=flux,
                wetNM=wet * 1e9,
                dryEqNM=dry * 1e9,
                timeMS=t * 1000,
            )
        )
    return dict(
        schema="esresearch.jet-result/1.0",
        request=q,
        states=states,
        feedM3S=feed,
        assumptions=ASSUME,
        limitations=NOTE,
        method="Exact parcel balance · project model 1.0. Wu et al. 2011 is context only. Remaining is relative to initial solvent.",
    )


def handoff(r, index):
    require(
        r["schema"] == "esresearch.jet-result/1.0"
        and type(index) is int
        and 0 <= index < len(r["states"])
    )
    point = r["states"][index]
    detail = dict(
        schema="esresearch.jet-mark/1.0",
        request=r["request"],
        resultSHA256=sha(encode(r)),
        index=index,
        state=point,
        assumptions=r["assumptions"],
        limitations=r["limitations"],
    )
    return dict(
        studio="S3",
        id=sha(encode(detail)) + ":0",
        index=index,
        values=dict(d=point["dryEqM"] * 1e6),
        role="Hypothetical equivalent dry diameter at selected state",
        result=detail,
    )


def restore(d):
    fields(d, "schema request index")
    require(d["schema"] == "esresearch.jet-mark/1.0")
    return handoff(calculate(d["request"]), d["index"])
