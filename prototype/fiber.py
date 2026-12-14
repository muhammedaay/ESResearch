"""Independent conditional strand balances. SI inside, units explicit on all quantities."""

import math
from morph import require, fields, number, encode, sha, noop

UNITS = {
    "flow": {"mL/h": 1e-6 / 3600, "µL/min": 1e-9 / 60},
    "solids": {"kg/m³": 1, "g/L": 1, "g/mL": 1e3},
    "density": {"kg/m³": 1, "g/cm³": 1e3},
    "speed": {"m/s": 1, "cm/s": 0.01},
    "wet": {"µm": 1.0e-6, "nm": 1.0e-9},
    "fraction": {"fraction": 1, "vol%": 0.01},
}
ASSUME = {
    "mass": "Steady single dense circular strand, all dry solids delivered. Dry axial speed supplied independently. Concentration per final feed volume.",
    "wet": "Same wet state, conserved solids, complete solvent removal, unchanged length and dense circular dry section.",
}
EXP = {
    "mass": dict(flow=0.5, solids=0.5, density=-0.5, speed=-0.5),
    "wet": dict(wet=1.0, fraction=0.5),
}
LIMITS = dict(
    flow=(1.0e-18, 1.0e-3),
    solids=(1.0e-9, 1.0e5),
    density=(1.0e-6, 1.0e5),
    speed=(1.0e-9, 1.0e6),
    wet=(1.0e-12, 1.0),
    fraction=(1.0e-12, 1.0),
)


def preset(route):
    values = [1, 100, 1200, 10] if route == "mass" else [2, 0.09]
    return dict(
        schema="esresearch.fiber/1.0",
        route=route,
        inputs={
            k: dict(value=x, unit=next(iter(UNITS[k])))
            for k, x in zip(EXP[route], values, strict=True)
        },
        axis=next(iter(EXP[route])),
        accept=False,
    )


def diameter(a):
    if "wet" in a:
        return a["wet"] * math.sqrt(a["fraction"])
    return math.sqrt(
        4 * a["flow"] * a["solids"] / (math.pi * a["density"] * a["speed"])
    )


def calculate(q, tick=noop):
    fields(q, "schema route inputs accept axis")
    route = q["route"]
    require(q["schema"] == "esresearch.fiber/1.0" and route in ("mass", "wet"))
    require(
        q["accept"] is True,
        "Confirm the selected physical assumptions before calculating.",
    )
    keys = EXP[route]
    fields(q["inputs"], " ".join(keys))
    axis = q["axis"]
    require(type(axis) is str and axis in keys)
    si = {}
    for k in keys:
        entry = q["inputs"][k]
        fields(entry, "unit value")
        unit = entry["unit"]
        require(type(unit) is str and unit in UNITS[k], "Incompatible physical unit.")
        v = (
            number(entry["value"], 1e-18, 1.0e15, "Supply independent positive inputs.")
            * UNITS[k][unit]
        )
        si[k] = number(
            v,
            *LIMITS[k],
            "Use a same-state volume fraction in (0,1]."
            if k == "fraction"
            else "Outside the bounded computational domain.",
        )
    x = q["inputs"][axis]
    factor = UNITS[axis][x["unit"]]
    lo, hi = LIMITS[axis]
    start = max(si[axis] * 0.5, lo)
    stop = min(si[axis] * 1.5, hi)
    sweep = []
    for i in range(61):
        tick()
        value = min(stop, start + (stop - start) * i / 60)
        sweep.append([value / factor, diameter(si | {axis: value}) * 1.0e9])
    d = diameter(si)
    return dict(
        schema="esresearch.fiber-result/1.0",
        request=q,
        si=si,
        assumptions=ASSUME[route],
        elasticities=keys,
        limits="Conditional equivalent dry diameter only. No speed prediction, microscopy outer diameter, population distribution, calibration or field coupling.",
        dryNM=d * 1.0e9,
        dryUM=d * 1.0e6,
        fluxKgS=si["flow"] * si["solids"] if route == "mass" else None,
        sweep=sweep,
        units="SI input map. Sweep pairs in selected input units and nm. Elasticities are d ln(d) / d ln(x).",
    )


def handoff(result):
    require(result["schema"] == "esresearch.fiber-result/1.0")
    digest = sha(encode(result))
    return dict(
        id=digest + ":0",
        studio="S3",
        index=0,
        values=dict(d=result["dryUM"]),
        role="Hypothetical dry diameter only",
        result=result,
    )
