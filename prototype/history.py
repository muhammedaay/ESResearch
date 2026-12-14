"""Only canonical synthetic run folders under the configured workspace."""

import os
import re
import shutil
import tempfile
from pathlib import Path

from esresearch.adapters.records import decode, encode, markdown, replay, sha
from esresearch.domain.contract import parse
from esresearch.models import MODELS

from explore import folder

ID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}"
FILES = {"input.json": 131072, "result.json": 1048576, "report.md": 524288}


def check(ok):
    if not ok:
        raise ValueError("Run integrity or format failure")


def safe(p):
    return not (p.is_symlink() or p.is_junction())


def read_files(path, allowed):
    """Read only fixed regular files. Finder may add metadata on folder open."""
    check(safe(path) and path.is_dir())
    parent = path.stat()
    names = set()
    for child in path.iterdir():
        if child.name in {".DS_Store", "desktop.ini"}:
            check(safe(child) and child.is_file())
            continue
        check(child.name in allowed)
        names.add(child.name)
    check(names == set(allowed))
    contents = {}
    for name, limit in allowed.items():
        p = path / name
        check(safe(p) and p.is_file())
        before = p.stat()
        check(before.st_nlink == 1 and 0 < before.st_size <= limit)
        with p.open("rb") as fp:
            opened = os.fstat(fp.fileno())
            check(os.path.samestat(before, opened) and opened.st_nlink == 1)
            contents[name] = fp.read(limit + 1)
        check(len(contents[name]) == before.st_size)
    check(safe(path) and os.path.samestat(parent, path.stat()))
    return contents


def read(run, source="Runs"):
    check(source in ("Runs", "Inbox") and re.fullmatch(ID, run))
    path = folder(source) / run
    contents = read_files(path, FILES)
    r = decode(contents["result.json"])
    raw = contents["input.json"]
    check(r["run_id"] == run and sha(raw) == r["raw_sha256"])
    check(sha(encode(r["input"])) == r["input_sha256"] == sha(encode(decode(raw))))
    check(
        sha(encode({k: r[k] for k in ("input", "calculation", "schema_version")}))
        == r["science_sha256"]
    )
    check(
        sha(encode({k: v for k, v in r.items() if k != "record_sha256"}))
        == r["record_sha256"]
    )
    doc = r["input"]
    check(doc["synthetic"] is True and len(doc["inputs"]) <= 100)
    parse(doc, MODELS)
    calc = r["calculation"]
    check(
        calc["synthetic"] is True
        and calc["mode"] == doc["mode"]
        and set(calc["outputs"]) == set(doc["requests"])
    )
    for k, o in calc["outputs"].items():
        check(
            o["model"]["id"] == k
            and isinstance(o["model"]["version"], str)
            and isinstance(o["unit"], str)
        )
        v = o["value"]
        if isinstance(v, dict):
            for end in ["lower", "upper"]:
                check(
                    type(v[end]) in (float, int, type(None))
                    and type(v[end + "_inclusive"]) is bool
                )
        else:
            check(type(v) in (float, int, type(None)))
    check(isinstance(r["created_utc"], str))
    contents["report.md"].decode("utf-8")
    return r, contents


def persist(r, contents=None):
    parent = folder("Runs")
    run = r["run_id"]
    check(re.fullmatch(ID, run))
    dest = parent / run
    if contents is None:
        contents = {
            "input.json": encode(r["input"]),
            "result.json": encode(r, True) + b"\n",
            "report.md": markdown(r).encode(),
        }
    check(sha(contents["input.json"]) == r["raw_sha256"])
    stage = Path(tempfile.mkdtemp(dir=parent, prefix=".partial-"))
    try:
        for name, limit in FILES.items():
            check(0 < len(contents[name]) <= limit)
            (stage / name).write_bytes(contents[name])
        if dest.exists() or not safe(dest):
            raise FileExistsError("Already saved")
        stage.rename(dest)
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    return run


def listing():
    parent = folder("Runs", create=False)
    ids = sorted(
        (
            p
            for p in (parent.iterdir() if parent.exists() else ())
            if re.fullmatch(ID, p.name) and safe(p) and p.is_dir()
        ),
        key=lambda p: p.stat().st_mtime_ns,
        reverse=True,
    )
    rows = []
    for path in ids[:100]:
        try:
            r, _ = read(path.name)
            rows.append(
                dict(
                    run=path.name,
                    location=str(path),
                    models=r["input"]["requests"],
                    mode=r["input"]["mode"],
                    created=r["created_utc"],
                )
            )
        except Exception:
            rows.append(dict(run=path.name, corrupt=True))
    return dict(rows=rows, total=len(ids), inbox=str(folder("Inbox", create=False)))


def inspect_run(run, action, other=None):
    if action == "import":
        rec, files = read(run, "Inbox")
        return {"saved": persist(rec, files)}
    r, _ = read(run)
    if action == "open":
        return r
    if action == "replay":
        return replay(folder("Runs") / run)
    s, _ = read(other)

    def signature(data):
        return [
            (k, v["model"]["version"], v["unit"])
            for k, v in sorted(data["calculation"]["outputs"].items())
        ]

    reasons = []
    if signature(r) != signature(s):
        reasons.append("Model, version or unit differs")
    if r["input"]["mode"] != s["input"]["mode"]:
        reasons.append("Context differs")
    if r["input_sha256"] != s["input_sha256"]:
        reasons.append("Conditions or evidence differ")
    if r["science_sha256"] != s["science_sha256"]:
        reasons.append("Scientific digest differs")
    return dict(first=r, second=s, reasons=reasons)
