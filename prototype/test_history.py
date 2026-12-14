import pytest
from esresearch.adapters.records import encode, save, sha

import history as h
import registry
import service


@pytest.fixture
def saved(tmp_path, monkeypatch):
    monkeypatch.setenv("ES_HOME", str(tmp_path / "çalışma"))
    r = service.apply("M05.field", "teaching", registry.PAGES["M05.field"]["initial"])
    return h.persist(r)


def test_roundtrip(saved):
    r, files = h.read(saved)
    assert h.inspect_run(saved, "replay")["exact_science_hash"]
    assert h.read(saved)[1] == files
    with pytest.raises(FileExistsError):
        h.persist(r)
    second = save(files["input.json"], h.folder("Runs")).name
    assert not h.inspect_run(saved, "compare", second)["reasons"]
    raw = (service.ROOT / "fixtures/synthetic/pair.json").read_bytes()
    other = save(raw, h.folder("Inbox")).name
    h.inspect_run(other, "import")
    assert h.read(other)[1]["input.json"] == raw
    assert h.inspect_run(saved, "compare", other)["reasons"]
    assert len(h.listing()["rows"]) == 3
    for path in ["../x", saved + "/..", "/etc", "X" * 80]:
        with pytest.raises(ValueError):
            h.read(path)


def test_corrupt(saved):
    path = h.folder("Runs") / saved
    r, _ = h.read(saved)
    r["environment"]["os"] = "Different"
    r.pop("record_sha256")
    r["record_sha256"] = sha(encode(r))
    (path / "result.json").write_bytes(encode(r))
    replay = h.inspect_run(saved, "replay")
    assert replay["environment_changes"] and replay["exact_science_hash"]
    (path / "input.json").write_text("{}")
    with pytest.raises(ValueError):
        h.read(saved)
    assert h.listing()["rows"][0]["corrupt"]


def test_atomic(saved, monkeypatch):
    r, _ = h.read(saved)

    def fail(*args):
        raise OSError("write failure")

    monkeypatch.setattr(h.Path, "write_bytes", fail)
    with pytest.raises(OSError):
        h.persist(r)
    assert [p.name for p in h.folder("Runs").iterdir()] == [saved]
