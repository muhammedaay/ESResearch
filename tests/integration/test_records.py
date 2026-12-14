import hashlib
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from esresearch._build import LOCK_SHA256
from esresearch.adapters import records
from esresearch.domain.contract import ContractError

ROOT = Path(__file__).resolve().parents[2]


def invoke(*args, expected=0):
    p = subprocess.run(
        [sys.executable, "-m", "esresearch", *map(str, args)],
        check=False,
        capture_output=True,
    )
    assert p.returncode == expected, (p.stderr, p.stdout)
    return json.loads(p.stdout or p.stderr)


def test_commands_and_unicode(tmp_path, load):
    raw = (
        json.dumps(load("partial"), ensure_ascii=False, indent=2)
        .replace("\n", "\r\n")
        .encode("utf-8-sig")
    )
    source = tmp_path / "ölçüm deneme µ.json"
    source.write_bytes(raw)
    assert (
        invoke("validate", source)["outputs"]["M05.ratio"]["availability"] == "blocked"
    )
    dest = Path(invoke("calculate", source, "--out", tmp_path / "runs")["run"])
    assert (dest / "input.json").read_bytes() == raw == source.read_bytes()
    assert "test_current:unknown" in (dest / "report.md").read_text(encoding="utf-8")
    assert invoke("replay", dest)["exact_science_hash"]
    assert "M01.wt" in invoke("catalog")["models"]


def test_invalid_cli(tmp_path, load):
    doc = load("jet")
    p = tmp_path / "bad.json"
    doc["inputs"]["gap"]["value"] = 0
    p.write_bytes(records.encode(doc))
    assert (
        invoke("validate", p, expected=2)["outputs"]["M05.field"]["availability"]
        == "invalid"
    )
    p.write_bytes(b'{"duplicate":1,"duplicate":2}')
    assert (
        "duplicate"
        in invoke("calculate", p, "--out", tmp_path / "runs", expected=2)["error"]
    )
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize(
    "s", [b"NaN", b"Infinity", b"-Infinity", b"1e999", b'{"k":1,"k":1}', b'"\\udfff"']
)
def test_strict_json(s):
    with pytest.raises(ContractError):
        records.decode(s)


def test_offline_replay(tmp_path, load, monkeypatch):
    def offline(*args, **kw):
        raise AssertionError("unexpected network activity")

    monkeypatch.setattr(socket.socket, "connect", offline)
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    for name in ("pressure", "checks", "mat", "solution", "partial", "jet", "pair"):
        doc = load(name)
        folders = [
            records.save(records.encode(doc, b), tmp_path) for b in (True, False)
        ]
        assert folders[0] != folders[1]
        a, b = [records.decode((f / "result.json").read_bytes()) for f in folders]
        assert a["science_sha256"] == b["science_sha256"]
        assert a["raw_sha256"] != b["raw_sha256"]
        assert a["input_sha256"] == b["input_sha256"]
        assert records.replay(folders[0])["match"]
        assert records.replay(folders[0])["environment_changes"] == []


def test_environment_drift(tmp_path, load, monkeypatch):
    folder = records.save(records.encode(load("mat")), tmp_path)
    monkeypatch.setattr(records.platform, "machine", lambda: "different")
    result = records.replay(folder)
    assert result["match"] and "/machine" in result["environment_changes"]


def test_difference(tmp_path, load, monkeypatch):
    folder = records.save(records.encode(load("jet")), tmp_path)
    real = records.evaluate

    def changed(doc):
        x = real(doc)
        x["outputs"]["M05.field"]["value"] += 1
        return x

    monkeypatch.setattr(records, "evaluate", changed)
    result = records.replay(folder)
    assert not result["match"] and "/outputs/M05.field/value" in result["differences"]


@pytest.mark.parametrize("file", ["result.json", "input.json"])
def test_tamper(tmp_path, load, file):
    folder = records.save(records.encode(load("jet")), tmp_path)
    path = folder / file
    obj = records.decode(path.read_bytes())
    obj["id"] = "changed"
    path.write_bytes(records.encode(obj))
    with pytest.raises(ContractError):
        records.replay(folder)


def test_no_overwrite(tmp_path, load, monkeypatch):
    monkeypatch.setattr(records.uuid, "uuid4", lambda: "new-id")
    folder = records.save(records.encode(load("jet")), tmp_path)
    before = (folder / "input.json").read_bytes()
    with pytest.raises(FileExistsError):
        records.save(records.encode(load("mat")), tmp_path)
    assert (folder / "input.json").read_bytes() == before
    assert list(tmp_path.iterdir()) == [folder]


def test_atomic_failure(tmp_path, load, monkeypatch):
    def fail(record):
        raise OSError("injected")

    monkeypatch.setattr(records, "markdown", fail)
    with pytest.raises(OSError):
        records.save(records.encode(load("jet")), tmp_path)
    assert not list(tmp_path.iterdir())


def test_lock_fingerprint():
    assert (
        hashlib.sha256(
            (ROOT / "uv.lock").read_bytes().replace(b"\r\n", b"\n")
        ).hexdigest()
        == LOCK_SHA256
    )


def test_plain_import(tmp_path):
    p = subprocess.run(
        [
            sys.executable,
            "-c",
            "import esresearch,sys; assert 'pint' not in sys.modules",
        ],
        cwd=tmp_path,
        check=False,
        capture_output=True,
    )
    assert p.returncode == 0, p.stderr
    assert not list(tmp_path.iterdir())
