"""Strict JSON, explicit run folders and integrity-checked replay."""

import hashlib
import json
import platform
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from decimal import Decimal
from importlib.metadata import version
from pathlib import Path

from .. import __version__
from .._build import LOCK_SHA256
from ..domain.contract import SCHEMA, SUPPORTED, ContractError, check
from ..workflows.evaluate import compare, evaluate


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(data, pretty=False):
    return json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        allow_nan=False,
        indent=2 if pretty else None,
        separators=None if pretty else (",", ":"),
    ).encode("utf-8")


def decode(raw):
    def unique(pairs):
        d = {}
        for k, v in pairs:
            check(k not in d, f"duplicate key {k}")
            d[k] = v
        return d

    def decimal_token(token):
        value = float(token)
        if value == 0 and Decimal(token) != 0:
            raise ContractError("JSON floating point underflow")
        return value

    def invalid(token):
        raise ContractError(f"nonfinite constant {token}")

    try:
        data = json.loads(
            raw.decode("utf-8-sig"),
            object_pairs_hook=unique,
            parse_constant=invalid,
            parse_float=decimal_token,
        )
        encode(data)
        return data
    except (UnicodeError, ValueError, RecursionError) as err:
        raise ContractError(f"invalid JSON: {err}") from err


def fingerprint():
    root = Path(__file__).resolve().parents[1]
    sources = {
        f.relative_to(root).as_posix(): sha(f.read_bytes().replace(b"\r\n", b"\n"))
        for f in root.rglob("*.py")
    }
    packages = ("pint", "flexcache", "flexparser", "platformdirs", "typing_extensions")
    return {
        "package": __version__,
        "code_sha256": sha(encode(sources)),
        "release_lock_sha256": LOCK_SHA256,
        "python": platform.python_version(),
        "os": platform.system(),
        "os_release": platform.release(),
        "machine": platform.machine(),
        "packages": {name: version(name) for name in packages},
    }


def make_record(raw):
    snapshot = decode(raw)
    calculation = evaluate(snapshot)
    core = {"schema_version": SCHEMA, "input": snapshot, "calculation": calculation}
    record = {
        **core,
        "run_id": str(uuid.uuid4()),
        "created_utc": datetime.now(UTC).isoformat(),
        "raw_sha256": sha(raw),
        "input_sha256": sha(encode(snapshot)),
        "science_sha256": sha(encode(core)),
        "environment": fingerprint(),
    }
    record["record_sha256"] = sha(encode(record))
    return record


def markdown(record):
    calc = record["calculation"]
    lines = [
        "# Electrospinning calculation",
        "",
        f"Run {record['run_id']} | {record['created_utc']} | {calc['mode']} | Synthetic = {calc['synthetic']}",
        "",
        "Derived results only. No procedure approval or experimental validation.",
        "",
        f"Procedure review — {calc['procedure_review']}",
        "",
    ]
    for name, o in calc["outputs"].items():
        model = o["model"]
        lines.extend(
            [f"## {name} · v{model['version']}", "", f"**{o['availability']}**  "]
        )
        v = o["value"]
        if isinstance(v, dict):
            left = "[" if v["lower_inclusive"] else "("
            right = "]" if v["upper_inclusive"] else ")"
            lower = v["lower"] if v["lower"] is not None else "−∞"
            upper = v["upper"] if v["upper"] is not None else "+∞"
            v = f"{left}{lower}, {upper}{right}"
        lines.extend(
            [
                f"{v} {o['unit']}" if v is not None else f"Reason — {o['reason']}",
                "",
                f"Input support — {o['support']}",
                f"Qualifiers — {json.dumps(o['qualifiers'], sort_keys=True)}",
                f"Limitations — {', '.join(o['limitations']) or 'none recorded'}",
                "",
                f"{o['evidence_class']} | {o['calibration']} | Input states {', '.join(o['input_verification'])}",
                "",
                f"`{model['equation']}`",
                "",
                model["reference"],
                "",
                model["assumptions"],
                "",
            ]
        )
        lines.extend(f"- {w}" for w in o["warnings"])
        lines.extend(["", "Inputs used", ""])
        for k, d in o["dependencies"].items():
            q = calc["normalized"].get(k)
            val = (
                f"{q['value']} {q['unit']}"
                if q
                else json.dumps(record["input"]["inputs"].get(k, {}).get("value"))
            )
            lines.append(
                f"- {k} = {val} | {d['origin']} | {d['verification']} | {d['source']}"
            )
        lines.append("")
    lines.extend(
        [
            "## Reproduction",
            "",
            f"Scientific hash `{record['science_sha256']}`",
            "",
            "Consult result.json for the input snapshot, dependency versions and code hashes.",
        ]
    )
    return "\n".join(lines) + "\n"


def save(raw, parent):
    record = make_record(raw)
    parent = Path(parent)
    parent.mkdir(parents=True, exist_ok=True)
    dest = parent / record["run_id"]
    stage = Path(tempfile.mkdtemp(prefix=".partial-", dir=parent))
    try:
        (stage / "input.json").write_bytes(raw)
        (stage / "result.json").write_bytes(encode(record, True) + b"\n")
        (stage / "report.md").write_bytes(markdown(record).encode("utf-8"))
        if dest.exists():
            raise FileExistsError(dest)
        stage.rename(dest)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return dest


def replay(folder):
    folder = Path(folder)
    saved = decode((folder / "result.json").read_bytes())
    check(isinstance(saved, dict), "result object required")
    digest = saved.pop("record_sha256", None)
    check(digest == sha(encode(saved)), "result integrity failure")
    raw = (folder / "input.json").read_bytes()
    check(sha(raw) == saved["raw_sha256"], "raw input changed")
    check(
        sha(encode(saved["input"]))
        == saved["input_sha256"]
        == sha(encode(decode(raw))),
        "snapshot mismatch",
    )
    check(saved["schema_version"] in SUPPORTED, "unsupported record version")
    core = {key: saved[key] for key in ("schema_version", "input", "calculation")}
    check(saved["science_sha256"] == sha(encode(core)), "scientific hash mismatch")
    new = make_record(raw)
    differences = compare(saved["calculation"], decode(encode(new["calculation"])))
    drift = compare(saved["environment"], new["environment"])
    missing = [k for k, v in saved["input"]["inputs"].items() if v["value"] is None]
    return {
        "run_id": saved["run_id"],
        "record_schema": saved["schema_version"],
        "current_schema": SCHEMA,
        "match": not differences and saved["schema_version"] == SCHEMA,
        "exact_science_hash": saved["science_sha256"] == new["science_sha256"],
        "differences": differences,
        "environment_changes": drift,
        "unresolved_inputs": missing,
        "unavailable": {
            k: v["reason"]
            for k, v in saved["calculation"]["outputs"].items()
            if v["availability"] != "available"
        },
        "source_check": "embedded snapshots only, external evidence not retrieved",
    }
