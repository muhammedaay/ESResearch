import time
import io
import json
import zipfile
import subprocess
from concurrent.futures import ThreadPoolExecutor
import pytest
from cal_test import post as post
from janus_test import example, AP
import xml.etree.ElementTree as ET
from janus_api import deliver, Session, Invalid, sha, encode, LIMIT


SI = example()


@pytest.mark.parametrize("payload", [SI, AP])
def test_session(request, payload):
    call = request.getfixturevalue("post")
    begin = dict(action="start")
    for opts, status in [
        ({"Authorization": "Bearer invalid"}, 401),
        ({"Origin": "https://invalid.example"}, 403),
        ({"method": "GET"}, 403),
    ]:
        call(begin, "janus", status, **opts)
    call(dict(action="x" * 65536), "janus", 413)
    call(begin, "janus?file=x", 422)
    call(begin | dict(path="PRIVATE_HINT"), "janus", 422)

    def act(op, key, q, status=200):
        return call(dict(action=op, key=key, payload=q), "janus", status)

    key = call(begin, "janus")["key"]
    act("calculate", "bad", payload, 422)
    act("calculate", key, payload | dict(file="PRIVATE_HINT"), 422)
    key = call(begin, "janus")["key"]
    d = act("calculate", key, payload)
    assert sha(encode(d["result"])) == d["digest"] and d["result"][
        "input_sha256"
    ] == sha(encode(payload))
    act("calculate", key, payload, 422)
    q = dict(digest=d["digest"], format="zip")
    for update in [dict(digest="other"), dict(format="../"), dict(path="/tmp")]:
        act("export", key, q | update, 422)
    z = act("export", key, q)
    assert z == act("export", key, q) and len(z) <= LIMIT
    reordered = dict(reversed(list(d["result"].items())))
    assert deliver(reordered, q).body == z
    with zipfile.ZipFile(io.BytesIO(z)) as archive:
        assert ET.fromstring(archive.read("profile.svg")).tag.endswith("svg")
        rows = archive.read("profile.csv").splitlines()
        if payload == SI:
            assert len(rows) == 1 + sum(len(r["states"]) for r in d["result"]["runs"])
        else:
            assert len(rows) == 2
        assert not archive.testzip()
        for line in archive.read("SHA256SUMS").decode().splitlines():
            h, n = line.split("  ")
            raw = archive.read(n)
            assert (
                sha(raw) == h
                and act("export", key, q | dict(format=n.split(".")[1])) == raw
            )
            assert all(
                a not in raw
                for a in (
                    key.encode(),
                    b"/Users",
                    b"/home/",
                    b"/private/",
                    b"Authorization",
                )
            )
        assert json.loads(archive.read("manifest.json")) == dict(
            result=d["result"], digest=d["digest"]
        )
    act("cancel", key, {})
    act("export", key, q, 422)


@pytest.mark.parametrize("how", ["cancel", "expire", "supersede", "end"])
def test_cleanup(how):
    s = Session(ttl=0.22 if how == "expire" else 900)
    start = dict(action="start")
    k = s.run(start)
    with ThreadPoolExecutor(1) as ex:
        pending = ex.submit(s.run, k | dict(action="calculate", payload=SI))
        until = time.monotonic() + 2
        while s.proc is None and time.monotonic() < until:
            time.sleep(0.001)
        p = s.proc
        assert p
        if how == "cancel":
            s.run(k | dict(action="cancel", payload={}))
        elif how == "supersede":
            s.run(start)
        elif how == "end":
            s.clear(end=True)
        with pytest.raises(Invalid):
            pending.result(timeout=4)
        print(how, p.pid, p.poll())
        assert p.poll() is not None and s.proc is None and s.result is None
        with pytest.raises(Invalid):
            s.run(k | dict(action="export", payload={}))
        s.clear(end=True)
        with pytest.raises(Invalid):
            s.run(start)


def test_timeout(monkeypatch):
    original = subprocess.Popen.communicate

    def timeout(p, *a, **kw):
        if "timeout" in kw:
            raise subprocess.TimeoutExpired("janus", 25)
        return original(p, *a, **kw)

    monkeypatch.setattr(subprocess.Popen, "communicate", timeout)
    s = Session()
    with pytest.raises(Invalid, match="deadline"):
        s.run(s.run(dict(action="start")) | dict(action="calculate", payload=SI))
    assert s.proc is None and s.key is None and s.result is None


@pytest.mark.parametrize(
    "value",
    [
        dict(source="PRIVATE_HINT"),
        dict(paths=[]),
        dict(rho=False),
        dict(accepted=False),
        dict(a=0),
    ],
)
def test_bad_input_clears_job(value):
    s = Session()
    key = s.run(dict(action="start"))
    with pytest.raises(Invalid):
        s.run(key | dict(action="calculate", payload=SI | value))
    assert s.key is None and s.result is None and s.proc is None


def test_no_partial_result(monkeypatch):
    import janus

    original = janus.advance

    def fail_reverse(d, face, *rest):
        if face == "B":
            raise Invalid("reverse refused")
        return original(d, face, *rest)

    monkeypatch.setattr(janus, "advance", fail_reverse)
    with pytest.raises(Invalid, match="reverse refused"):
        janus.study(SI)


def test_export_size(monkeypatch):
    import janus
    import janus_api

    out = janus.study(AP)
    monkeypatch.setattr(janus_api, "LIMIT", 32)
    with pytest.raises(Invalid, match="4 MiB"):
        deliver(out, dict(format="zip", digest=sha(encode(out))))
