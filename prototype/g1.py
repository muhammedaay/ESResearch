"""G1 synthetic workflow. Mapping and orchestration only, never a second model."""

import re
from datetime import datetime, UTC
from uuid import uuid4
from esresearch.domain.units import registry, SPECS
from copy import deepcopy

import service
from registry import ROWS, descriptor
from esresearch.adapters.records import decode, encode, sha
from esresearch.domain.contract import SCHEMA, check, parse_one

VERSION = "1.0.0"
MODELS = tuple(k for k in ROWS if k[:3] in {"M01", "M03", "M05", "M07", "M08"})
ROLES = {
    m: ROWS[m][2].replace("component.solvent", "component.*").split() for m in MODELS
}
# Include the inverse observation in each provenance screen, never as a calculated input.
ROLES["M07.thickness"].append("?thickness")
ROLES["M08.void"].append("?void_fraction")
FIXED = {s.lstrip("?") for roles in ROLES.values() for s in roles if "*" not in s}
CONTEXT = {
    "component_role.*": "",
    "component_density.*": "g/mL kg/m^3",
    "component_temp.*": "°C K",
    "spinning_duration": "min h s",
    "mix_duration": "min h s",
    "continuous_mix": "",
    "feed_from_setting": "",
    "continuous_feed": "",
    "jet_flow": "mL/h mL/min uL/min",
    "jet_current": "uA nA pA mA A",
    "jet_tension": "mN/m N/m",
    "jet_permittivity": "F/m",
    "material": "",
    "supplier": "",
    "grade": "",
    "molecular_weight": "g/mol kg/mol",
    "viscosity": "mPa.s Pa.s",
    "conductivity": "uS/cm mS/cm S/m",
    "instrument": "",
    "needle": "",
    "collector": "",
    "collector_width": "mm cm m",
    "collector_length": "mm cm m",
    "collector_rpm": "rpm Hz",
    "pump_setting": "mL/h uL/min mL/min",
    "ambient": "°C K",
    "humidity": "%",
    "supply_setting": "kV V",
    "ref_id": "",
    "test_id": "",
    "gauge_load": "N mN kPa",
    "support_id": "",
    "sem_diameter": "nm um",
    "orientation": "",
    "component_label.*": "",
    "component_grade.*": "",
    "component_volume.*": "mL uL L",
}
SUFFIX = r"[A-Za-z0-9_-]{1,40}"
ID = r"SYN-[A-Za-z0-9_-]{1,48}"
IDS = {"id", "lot", "batch", "run", "mat"}
FIELDS = {"version", "mode", "synthetic", "revision", "inputs", "context"} | IDS


def matches(k, role):
    if role.endswith(".*"):
        return k.startswith(role[:-1]) and bool(
            re.fullmatch(SUFFIX, k[len(role) - 1 :])
        )
    return k == role


def context_key(k):
    return next((role for role in CONTEXT if matches(k, role)), None)


def profile():
    fields = {
        k: descriptor(k) for k in sorted(FIXED | {"component.solvent", "elapsed.t0"})
    }
    for k, v in CONTEXT.items():
        fields[k] = dict(kind="context", basis=k, units=v.split()) if v else {}
    return dict(
        version=VERSION,
        fields=fields,
        roles=ROLES,
        context=list(CONTEXT),
        models=MODELS,
    )


def sample():
    inputs = {}
    for name in ("solution", "checks_window", "jet", "mat", "partial"):
        for k, e in decode(
            (service.ROOT / "fixtures/synthetic" / (name + ".json")).read_bytes()
        )["inputs"].items():
            if name != "partial" or k == "charged_volume":
                inputs[k] = e
    # Composite teaching data. Feed concentration and net mass are deliberately separate.
    context = {
        k: dict(
            value=v, source="SYN-" + k, origin="assumed", verification="provisional"
        )
        for k, v in {
            "material": "rPET",
            "component_label.solvent": "Solvent A",
            "ref_id": "Jet-A",
            "test_id": "Jet-B",
            "support_id": "Support-A",
            "collector": "Flat plate",
        }.items()
    }
    return dict(inputs=inputs, context=context)


def bounded(obj, depth=0):
    check(depth <= 7, "Workflow nesting limit")
    if isinstance(obj, dict):
        check(
            len(obj)
            <= (
                300
                if depth == 1 and any(k.startswith("component_") for k in obj)
                else 120
            ),
            "Too many fields",
        )
        for k, v in obj.items():
            check(isinstance(k, str) and len(k) <= 80, "Invalid field name")
            bounded(v, depth + 1)
    elif isinstance(obj, list):
        check(len(obj) <= 64, "Use up to 64 rows")
        for v in obj:
            bounded(v, depth + 1)
    elif isinstance(obj, str):
        check(len(obj) <= 240 and obj.isprintable(), "Use short printable text")
    else:
        check(type(obj) in (int, float, bool, type(None)), "Invalid field type")


def envelope(d):
    bounded(d)
    check(len(encode(d)) <= 64000, "Scenario size limit")
    check(
        isinstance(d, dict)
        and set(d) == FIELDS
        and d["synthetic"] is True
        and d["version"] == VERSION
        and d["mode"] in ("teaching", "research"),
        "G1 synthetic schema required",
    )
    check(type(d["revision"]) is int and 0 < d["revision"] <= 10**9, "Invalid revision")
    for k in IDS:
        check(
            isinstance(d[k], str) and re.fullmatch(ID, d[k]),
            "Use SYN- followed by a short identifier for " + k,
        )
    for group in ("inputs", "context"):
        check(isinstance(d[group], dict), group + " object required")
        for k in d[group]:
            valid = (
                context_key(k)
                if group == "context"
                else k in FIXED or matches(k, "elapsed.*") or matches(k, "component.*")
            )
            check(valid, "Unrecognized " + group + " field " + k)
    for role in ("component.*", "elapsed.*"):
        check(
            sum(matches(k, role) for k in d["inputs"]) <= 40,
            "Too many " + role + " rows",
        )


def convert(k, item, context=False):
    check(isinstance(item, dict), "Input object required")
    e = deepcopy(item)
    if "kind" in e:
        for name in ("value", "limit", "std_u"):
            if name in e:
                e[name] = service.numeric(e[name])
    if context:
        key = context_key(k)
        units = CONTEXT[key].split()
        if units:
            check(
                e.get("kind") == "context"
                and e.get("basis") == key
                and e.get("unit") in units,
                "Check recorded unit and basis",
            )
            # Context has a separate unit vocabulary. Check its metadata without a model request.
            from esresearch.domain.units import number
            from esresearch.domain.contract import EMPTY

            meta = deepcopy(e)
            if e.get("value") is not None:
                number(e["value"])
            if "limit" in e:
                check(
                    e.get("verification") == "below_detection"
                    and e.get("value") is None,
                    "Limit requires below detection",
                )
                number(meta.pop("limit"))
                meta["verification"] = "unknown"
            if "std_u" in e:
                check(
                    number(meta.pop("std_u")) >= 0 and e.get("value") is not None,
                    "Check uncertainty",
                )
            check(meta.get("verification") != "below_detection", "Limit required")
            for attr in ("unit", "kind", "basis"):
                del meta[attr]
            check(
                isinstance(meta.pop("original", None), str) and item["original"],
                "Original required",
            )
            if meta.get("value") is not None:
                check(
                    meta.get("verification") not in EMPTY,
                    "Unresolved input requires null",
                )
                meta["value"] = "quantity"
            parse_one("rule", meta)
        else:
            parse_one("rule", e)
        return e
    parse_one(k, e)
    return e


def prepare(d):
    envelope(d)
    errors = {}
    inputs = {}
    for group in ("inputs", "context"):
        for k, e in d[group].items():
            try:
                value = convert(k, e, group == "context")
                if group == "inputs":
                    inputs[k] = value
            except (
                ValueError,
                TypeError,
                ArithmeticError,
                KeyError,
                AttributeError,
            ) as exc:
                errors[k] = str(exc)[:160]
    return inputs, errors


def mapped(d, model, inputs, errors):
    roles = ROLES[model]
    selected = {k for k in d["inputs"] if any(matches(k, r.lstrip("?")) for r in roles)}
    if model.startswith("M03."):
        sequence = "mixing" if model == "M03.active" else "checks"
        times = {
            v
            for row in inputs.get(sequence, {}).get("value") or []
            for k, v in row.items()
            if k != "outcome"
        }
        selected = {k for k in selected if not k.startswith("elapsed.") or k in times}
    # A temperature reference and transitive ancestry must not be lost by projection.
    if any(inputs.get(k, {}).get("temperature_ref") for k in selected):
        selected.add("temperature")
    if model in ("M07.thickness", "M08.void"):
        targets = {"validation_target", "void_validation_target"} & selected
        labels = {inputs[k]["value"] for k in targets if k in inputs}
        while True:
            for k in selected & inputs.keys():
                labels.update([inputs[k]["source"], *inputs[k].get("ancestors", [])])
            extra = {k for k, e in inputs.items() if e["source"] in labels} - selected
            if not extra:
                break
            selected.update(extra)
    bad = {k: errors[k] for k in sorted(selected & errors.keys())}
    if model == "M01.wt":
        # Never close an inventory around a listed component lacking a mass.
        # A null documents the omission and allows a partial workflow to be saved.
        inputs = dict(inputs)
        for k in d["context"]:
            if k.startswith("component_"):
                mass = "component." + k.split(".")[1]
                if mass not in d["inputs"]:
                    selected.add(mass)
                    inputs[mass] = dict(
                        value=None,
                        origin="derived",
                        verification="unknown",
                        source="G1-omission-" + mass,
                        reason="No mass supplied for listed component",
                        original="Mass omitted",
                        kind="component_mass",
                        basis=SPECS["component_mass"].basis,
                    )
    if bad:
        return None, bad
    return dict(
        schema_version=SCHEMA,
        id=d["id"] + "-r" + str(d["revision"]) + "-" + model,
        synthetic=True,
        mode=d["mode"],
        requests=[model],
        inputs={k: inputs[k] for k in sorted(selected) if k in inputs},
        lineage=dict(lots=[d["lot"]], batch=d["batch"], runs=[d["run"]], mat=d["mat"]),
    ), {}


TRANSFERS = {
    "feed_concentration": (
        "M01.wv",
        "g/L",
        "All relevant dry solids are retained polymer. This final solution is the actual feed in the same state.",
    ),
    "dry_mass": (
        "M07.weighed_mass",
        "mg",
        "Gross and tare refer to this same conditioned mat and support.",
    ),
}


def offer(records, target):
    model, unit, declaration = TRANSFERS[target]
    rec = records.get(model)
    if not rec:
        return None
    o = rec["calculation"]["outputs"][model]
    if o["availability"] != "available":
        return None
    value = registry().Quantity(o["value"], o["unit"]).to(unit).magnitude
    if o["value"] and not value:
        return None
    ancestors = sorted(
        {
            label
            for e in rec["input"]["inputs"].values()
            for label in [e["source"], *e.get("ancestors", [])]
        }
    )
    entry = dict(
        value=value,
        unit=unit,
        original=f"{value} {unit}",
        kind=target,
        basis=SPECS[target].basis,
        origin="derived",
        verification="provisional",
        source="G1-" + rec["run_id"],
        ancestors=ancestors,
        method=model,
    )
    try:
        bounded(entry)
        parse_one(target, entry)
    except (ValueError, ArithmeticError):
        return None
    return dict(
        model=model,
        run=rec["run_id"],
        record_sha256=rec["record_sha256"],
        science_sha256=rec["science_sha256"],
        entry=entry,
        declaration=declaration,
        limitations=o["limitations"],
        warnings=o["warnings"],
        support=o["support"],
    )


def evaluate(d, previous=None, target=None):
    inputs, errors = prepare(d)
    transfers = {}
    reuse = {}
    if target is not None:
        check(
            previous
            and not errors
            and previous["scenario"] == d
            and target in previous["offers"],
            "Transfer unavailable",
        )
        transfers = {**previous["transfers"], target: previous["offers"][target]}
        reuse = previous["records"]
        for k, t in transfers.items():
            check(
                k not in inputs and t == offer(reuse, k),
                "Transfer conflicts with supplied value",
            )
            inputs[k] = t["entry"]
    mapped_d = {
        **d,
        "inputs": {**d["inputs"], **{k: t["entry"] for k, t in transfers.items()}},
    }
    records = {}
    failures = {}
    for m in MODELS:
        doc, bad = mapped(mapped_d, m, inputs, errors)
        if bad:
            failures[m] = bad
            continue
        try:
            r = reuse.get(m)
            if not r or r["input"] != doc:
                r = service.record(encode(doc))
            if (
                m == "M05.ratio"
                and r["calculation"]["outputs"][m]["availability"] == "available"
            ):
                jets = [d["context"].get(k, {}) for k in ("ref_id", "test_id")]
                if (
                    any(
                        not e.get("value") or e.get("verification") == "disputed"
                        for e in jets
                    )
                    or jets[0]["value"] == jets[1]["value"]
                ):
                    failures[m] = {
                        "ref_id": "Supply distinct reference and test jet IDs before comparing."
                    }
                    continue
            records[m] = r
        except (ValueError, TypeError, ArithmeticError) as e:
            failures[m] = {"request": str(e)[:180]}
    offers = {
        k: v
        for k in TRANSFERS
        if k not in mapped_d["inputs"] and (v := offer(records, k))
    }
    result = dict(
        workflow=str(uuid4()),
        created=datetime.now(UTC).isoformat(),
        mapping=VERSION,
        scenario=deepcopy(d),
        models=list(MODELS),
        records=records,
        errors=errors,
        failures=failures,
        offers=offers,
        transfers=transfers,
    )
    result["digest"] = sha(encode(result))
    return result


def view(result):
    import explore

    axes = {}
    for m, r in result["records"].items():
        o = r["calculation"]["outputs"][m]
        if o["availability"] == "available":
            axes[m] = {
                k: a
                for k, a in explore.axes(m, r["input"]["inputs"]).items()
                if -1e30 <= a["low"] < a["high"] <= 1e30
            }
    return dict(**result, axes=axes)
