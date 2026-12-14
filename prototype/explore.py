"""Bounded scenario manifests. Every y and every interval comes from a core record."""

import math
import os
import tempfile
import textwrap
from copy import deepcopy
from pathlib import Path

from esresearch.adapters.records import encode, make_record, sha

AXES = {
    "M01.loading": ["charged_volume", "polymer_mass"],
    "M01.wt": ["polymer_mass"],
    "M01.wv": ["final_volume"],
    "M05.field": ["gap", "voltage"],
    "M05.ratio": ["test_flow", "test_current"],
    "M07.predicted_mass": ["feed_time", "capture"],
    "M07.predicted_basis": ["feed_time", "capture"],
    "M07.thickness": ["void_fraction", "solid_density"],
    "M08.void": ["thickness", "area"],
    "M11.entry": ["wall_angle", "throat_radius", "throat_diameter"],
    "M11.head": ["head"],
}


def axes(model, inputs):
    items = {}
    for k in AXES.get(model, []):
        entry = inputs.get(k, {})
        v = entry.get("value")
        if v is None:
            continue
        u = entry["unit"]
        lo, hi = sorted((v * 0.5, v * 1.5)) if v else (0, 1)
        domain = "Positive"
        if k == "wall_angle":
            lo, hi, domain = 0, math.pi if u == "rad" else 180, "0 to π rad (0–180 deg)"
        if k in ("void_fraction", "capture"):
            lo, hi, domain = (
                0,
                100 if u == "%" else 1,
                "0–100%" + (" · void < 100%" if k == "void_fraction" else ""),
            )
        if k == "gap" and u == "cm":
            lo, hi = 5, 30
        if k == "voltage":
            domain = "Signed"
        if k in ("head", "feed_time", "polymer_mass"):
            domain = "Nonnegative"
        items[k] = dict(low=lo, high=hi, unit=u, domain=domain)
    return items


def label(e):
    return (
        str(e["value"] if e["value"] is not None else e["verification"])
        + " "
        + e.get("unit", "")
    )


def observations(rec, model):
    inputs = rec["input"]["inputs"]

    def val(k):
        return label(inputs[k]) if k in inputs else "Omitted"

    if model == "M03.active":
        return [
            ["Recorded", val(row["start"]), val(row["stop"])]
            for row in inputs.get("mixing", {}).get("value") or []
        ]
    if model == "M03.readiness":
        return [
            ["Check", val(r["at"]), r["outcome"]]
            for r in inputs.get("checks", {}).get("value") or []
        ]
    if model == "M13.delta":
        return [
            [k.upper() + " up", val(k + "_status"), val(k + "_time")]
            for k in ["ps", "pet"]
        ]
    if model == "M11.ramp":
        return [
            ["Last no", val("last_no"), "Lower open"],
            ["First yes", val("first_yes"), "Upper inclusive"],
        ]
    return [[k.replace("_", " "), val(k), inputs[k]["verification"]] for k in inputs]


def manifest(rec, axis="", low=0, high=0, count=50):
    doc = rec["input"]
    model = doc["requests"][0]
    out = rec["calculation"]["outputs"][model]
    inputs = doc["inputs"]
    points = []
    rows = []
    marker = None
    if axis:
        if (
            axis not in axes(model, inputs)
            or not 25 <= count <= 100
            or not -1e30 <= low < high <= 1e30
            or len(encode(doc)) * count > 2500000
        ):
            raise ValueError(
                "Use an applied axis, 25–100 points and increasing finite bounds within ±1e30. Reduce large inputs."
            )
        if out["availability"] == "available":
            marker = [inputs[axis]["value"], out["value"]]
        for i in range(count):
            x = low + (high - low) * i / (count - 1) if i < count - 1 else high
            scenario = deepcopy(doc)
            entry = scenario["inputs"][axis]
            scenario["id"] = "SYN-sweep-" + model
            scenario["synthetic"] = True
            scenario["inputs"][axis] = {k: entry[k] for k in ("kind", "unit", "basis")}
            scenario["inputs"][axis].update(
                value=x,
                original=f"{x} {entry['unit']}",
                origin="assumed",
                source="SYN-sweep-" + axis,
                verification="provisional",
            )
            r = make_record(encode(scenario))
            o = r["calculation"]["outputs"][model]
            points.append(
                dict(
                    x=x,
                    y=o["value"],
                    availability=o["availability"],
                    reason=o["reason"],
                    input=scenario,
                    input_sha256=r["input_sha256"],
                    science_sha256=r["science_sha256"],
                )
            )
    else:
        rows = observations(rec, model)
    fixed = [
        k + " = " + label(e).strip()
        for k, e in inputs.items()
        if k != axis and not isinstance(e["value"], list)
    ]
    data = dict(
        model=model,
        version=out["model"]["version"],
        mode=doc["mode"],
        synthetic=True,
        applied_input=doc,
        applied_science=rec["science_sha256"],
        output=out,
        fixed=fixed,
        axis=axis,
        xlabel=axis.replace("_", " ") + " (" + inputs[axis]["unit"] + ")"
        if axis
        else "",
        ylabel=model + " (" + out["unit"] + ")",
        points=points,
        rows=rows,
        marker=marker,
    )
    return dict(data, manifest_sha256=sha(encode(data)))


def result(o):
    v = o["value"]
    if isinstance(v, dict):
        lo = v["lower"] if v["lower"] is not None else "−∞"
        hi = v["upper"] if v["upper"] is not None else "+∞"
        v = (
            ("[" if v["lower_inclusive"] else "(")
            + f"{lo}, {hi}"
            + ("]" if v["upper_inclusive"] else ")")
        )
    return (
        str(v) + " " + o["unit"] if v is not None else "No value • " + str(o["reason"])
    )


def home():
    return Path(os.environ.get("ES_HOME", Path.home() / "Documents" / "ESResearch"))


def folder(name, *, create=True):
    p = home() / name
    if (
        p.is_symlink()
        or home().is_symlink()
        or home().is_junction()
        or getattr(p, "is_junction", lambda: False)()
    ):
        raise ValueError("Use a regular workspace directory.")
    if create:
        p.mkdir(parents=True, exist_ok=True)
    return p


def export(data):
    from matplotlib.figure import Figure

    points = data["points"]
    o = data["output"]
    lines = textwrap.wrap("Fixed inputs • " + " · ".join(data["fixed"]), 94)
    lines += textwrap.wrap(o["model"]["assumptions"], 94)
    lines += textwrap.wrap(
        o["support"]
        + " · "
        + (
            " · ".join(f"{k} = {v}" for k, v in o["qualifiers"].items())
            or o["availability"]
        ),
        94,
    )
    lines += ["Manifest SHA-256  " + data["manifest_sha256"]]
    rows = data["rows"]
    if points:
        lines.insert(
            0,
            f"{len(points)} synthetic evaluations · {sum(p['y'] is None for p in points)} unavailable (excluded)",
        )
    else:
        lines = (
            textwrap.wrap("Applied • " + result(o), 94)
            + ["  ·  ".join(r) for r in rows]
            + lines
        )
    h = (4.7 if points else 1.6) + len(lines) * 0.2
    fig = Figure(figsize=(8, h), facecolor="white")
    fig.text(
        0.1,
        1 - 0.48 / h,
        data["model"]
        + "  /  v"
        + data["version"]
        + "    "
        + ("Scenario sweep" if points else "Observation record"),
        size=17,
    )
    fig.text(
        0.1,
        1 - 0.78 / h,
        data["mode"]
        + "  ·  Synthetic  ·  "
        + o["evidence_class"]
        + "  ·  "
        + o["calibration"],
        size=10,
    )
    if points:
        ax = fig.add_axes((0.16, 1 - 3.88 / h, 0.78, 2.82 / h))
        ax.plot(
            [p["x"] for p in points],
            [p["y"] for p in points],
            ".-",
            color="#3A6B67",
            markersize=4,
        )
        if data["marker"]:
            ax.scatter(*data["marker"], marker="D", label="Applied", color="#20242A")
            ax.legend(frameon=False)
        ax.set(xlabel=data["xlabel"], ylabel=data["ylabel"])
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.18)
    for i, line in enumerate(reversed(lines)):
        fig.text(0.1, (0.28 + i * 0.2) / h, line, size=8.4, parse_math=False)
    path = Path(tempfile.mkdtemp(dir=folder("Figures"), prefix=data["model"] + "-"))
    for ext in ["svg", "pdf"]:
        fig.savefig(path / ("figure." + ext))
    (path / "manifest.json").write_bytes(encode(data, True))
    return str(path)
