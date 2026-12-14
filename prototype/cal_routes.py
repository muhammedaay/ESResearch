"""Closed calibration contracts. The original cards own every forward evaluation."""

import math
import re
import simple
from esresearch.domain.units import SPECS, normalize, number
from esresearch.models import MODELS


class Refusal(ValueError):
    """Only constant, data-free explanations reach the client."""


def check(ok, message="Unexpected columns or request fields. Check the template."):
    if not ok:
        raise Refusal(message)


def exact(obj, keys):
    check(type(obj) is dict and set(obj) == set(keys.split()))


def num(v):
    if type(v) is str:
        check(
            len(v) <= 40
            and re.fullmatch(
                r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?", v
            ),
            "Use a finite decimal with a point. Blanks are missing.",
        )
        raw = v
        v = float(v)
        check(v or not re.search("[1-9]", raw.lower().split("e")[0]), "Underflow")
    try:
        return number(v)
    except (ValueError, OverflowError, TypeError):
        raise Refusal("Finite number required") from None


def si(k):
    return "fraction" if SPECS[k].si == "dimensionless" else SPECS[k].si


def convert(k, v, u):
    if k == "pressure":
        check(u in ("Pa", "kPa"), "Pressure requires Pa or kPa")
        return num(num(v) * (1000 if u == "kPa" else 1))
    check(u in SPECS[k].units, "Wrong unit for physical column")
    return num(normalize(k, num(v), u).magnitude)


def domain(k, v):
    num(v)
    if k == "pressure":
        return
    check(
        v >= 0
        and (
            v > 0
            or k
            in (
                "capture",
                "feed_flow",
                "feed_time",
                "feed_concentration",
                "dry_mass",
                "wall_angle",
                "void_fraction",
            )
        ),
        "Outside physical domain",
    )
    check(
        not (
            k == "void_fraction"
            and v >= 1
            or k == "capture"
            and v > 1
            or k == "wall_angle"
            and v > math.pi
        ),
        "Fraction or angle outside physical domain",
    )


MODELS4 = ["M07.predicted_mass", "M07.thickness", "M08.void", "M11.entry"]
TARGET = ["dry_mass", "thickness", "void_fraction", "pressure"]
CORE = "7759e4e866edbfb7ef9a86bfa7d2f5cae36a8bbc"
BASIS = [
    "Same footprint, independent conditioned net mass, actual Q, final dry-solids concentration, active time and no unknown feed scale.",
    "Conditioned dry mass and footprint, independent thickness at matched load and condition, other material parameter fixed independently.",
    "Actual conditioned mat, positive measured envelope at documented load and method, independent dry envelope void measurement. No inverse target or connected-pore interpretation.",
    "Independent signed liquid minus gas pressure and datum, vented circular throat, matched tension and temperature, independent geometry or internal advancing angle. No apparent mat angle, inferred pore or ramp midpoint.",
]
ROUTES = {}


def register(key, index, p, inputs, linear, limits):
    m = MODELS4[index]
    card = MODELS[m].card
    t = TARGET[index]
    fields = {
        k: dict(unit=u, value=v, units=SPECS[k].units, si=si(k), basis=SPECS[k].basis)
        for k, (u, v) in inputs.items()
    }
    ROUTES[key] = dict(
        id=key,
        index=index,
        model=m,
        version=card.version,
        formula=card.equation,
        assumptions=card.assumptions,
        basis=BASIS[index],
        parameter=p,
        unit=si(p),
        limits=limits,
        target=t,
        response="fraction" if index == 2 else card.unit,
        fields=fields,
        linear=linear,
    )


register(
    "capture",
    0,
    "capture",
    dict(
        feed_flow=("mL/h", 1),
        feed_concentration=("g/L", 100),
        feed_time=("h", 1),
        capture=("fraction", 0.8),
    ),
    "x = Q c t · b = η",
    "[0, 1]",
)
env = dict(
    dry_mass=("mg", 30),
    area=("cm^2", 10),
    solid_density=("kg/m^3", 1200),
    void_fraction=("fraction", 0.75),
)
register("porosity", 1, "void_fraction", env, "x = m/(A ρ) · b = 1/(1−ε)", "[0, 1)")
register("density", 1, "solid_density", env, "x = m/[A (1−ε)] · b = 1/ρ", "(0, ∞)")
register(
    "envelope",
    2,
    "solid_density",
    dict(
        dry_mass=("mg", 30),
        area=("cm^2", 10),
        thickness=("um", 100),
        solid_density=("kg/m^3", 1200),
    ),
    "x = m/(A H) · 1−ε = x b · b = 1/ρ",
    "[max m/(A H), ∞)",
)
for key, p, g, n, x, l in [
    (
        "radius",
        "throat_radius",
        "throat_radius",
        10,
        "x = −2 γ cos θ · b = 1/r",
        "(0, ∞)",
    ),
    (
        "diameter",
        "throat_diameter",
        "throat_diameter",
        20,
        "x = −4 γ cos θ · b = 1/d",
        "(0, ∞)",
    ),
    ("angle", "wall_angle", "throat_radius", 10, "x = −2 γ/r · b = cos θ", "[0, π]"),
]:
    register(
        key,
        3,
        p,
        {"surface_tension": ("mN/m", 72), g: ("um", n), "wall_angle": ("deg", 110)},
        x,
        l,
    )


def inputs(r, values):
    exact(values, " ".join(r["fields"]))
    out = {}
    for k, q in values.items():
        exact(q, "unit value")
        out[k] = convert(k, q["value"], q["unit"])
    return out


def cosine(theta):
    return 0.0 if theta == math.pi / 2 else math.cos(theta)


def coordinate(r, d):
    k = r["id"]
    if k == "capture":
        x = d["feed_flow"] * d["feed_concentration"] * d["feed_time"]
    elif k == "porosity":
        x = d["dry_mass"] / (d["area"] * d["solid_density"])
    elif k == "density":
        x = d["dry_mass"] / (d["area"] * (1 - d["void_fraction"]))
    elif k == "envelope":
        x = d["dry_mass"] / (d["area"] * d["thickness"])
    elif k == "angle":
        x = -2 * d["surface_tension"] / d["throat_radius"]
    else:
        x = (
            (-4 if k == "diameter" else -2)
            * d["surface_tension"]
            * cosine(d["wall_angle"])
        )
    return num(x)


def beta(r, p):
    domain(r["parameter"], p)
    if r["id"] == "capture":
        return p
    if r["id"] == "angle":
        return cosine(p)
    return num(1 / (1 - p if r["id"] == "porosity" else p))


def record(r, d):
    m = r["model"]
    exact(d, " ".join(r["fields"]))
    for k, v in d.items():
        domain(k, v)
    q = {k: dict(value=v, unit=si(k)) for k, v in d.items()}
    if r["index"] in (1, 2):
        q["conditioned"] = dict(value=True)
    if r["index"] == 2:
        q["mat_present"] = dict(value=True)
    rec = simple.model(m, q)
    o = rec["calculation"]["outputs"][m]
    check(
        o["availability"] == "available" and o["support"] == "teaching_only",
        "Core unavailable. Check envelope feasibility and physical domain.",
    )
    num(o["value"])
    return rec


def forward(r, d):
    return record(r, d)["calculation"]["outputs"][r["model"]]["value"]


def demo(r, hold=False):
    """Independent fictional fixtures in familiar units, no external data."""
    i = r["index"]
    unit = ["mg", "um", "fraction", "Pa"][i]
    fields = {k: v for k, v in r["fields"].items() if k != r["parameter"]}
    header = [k + "[" + v["unit"] + "]" for k, v in fields.items()] + [
        "target[" + unit + "]",
        "u_target[" + unit + "]",
        "group",
        "source",
    ]
    lines = [",".join(header)]
    for j in range(3):
        d = {k: v["value"] for k, v in fields.items()}
        a = j + 1 + (0.5 if hold else 0)
        if i == 0:
            d["feed_flow"] = a
            y = 80 * a
            u = 2 * a
        elif i == 1:
            d["dry_mass"] = 30 * a
            y = 100 * a
            u = 2
        elif i == 2:
            d["dry_mass"] = 10 * (a + 1)
            y = 1 - (a + 1) / 12
            u = 0.01
        else:
            d["surface_tension"] = [60, 72, 80][j] + (
                (3 if r["id"] == "diameter" else 2) if hold else 0
            )
            y = d["surface_tension"] * 68.40402866513374
            u = 50
        prefix = ("test" if hold else "train") + (r["id"] if i else "")
        lines.append(
            ",".join(
                map(str, [*d.values(), y, u, prefix + str(j), prefix + "src" + str(j)])
            )
        )
    return "\n".join(lines)
