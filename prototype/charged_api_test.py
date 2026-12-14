import time
import io
import json
import zipfile
import subprocess
from concurrent.futures import ThreadPoolExecutor
import pytest
from cal_test import post as post
from charged_test import SI
from charged_api import deliver, Session, Invalid, sha, encode, LIMIT


def test_session(request):
    call = request.getfixturevalue("post")
    begin = dict(action="start")
    for opts, status in [
        ({"Authorization": "Bearer invalid"}, 401),
        ({"Origin": "https://invalid.example"}, 403),
        ({"method": "GET"}, 403),
    ]:
        call(begin, "charged", status, **opts)
    call(dict(action="x" * 65536), "charged", 413)
    call(begin, "charged?file=x", 422)
    call(begin | dict(path="PRIVATE_HINT"), "charged", 422)

    def act(op, key, q, status=200):
        return call(dict(action=op, key=key, payload=q), "charged", status)

    key = call(begin, "charged")["key"]
    act("calculate", "bad", SI, 422)
    act("calculate", key, SI | dict(file="PRIVATE_HINT"), 422)
    key = call(begin, "charged")["key"]
    d = act("calculate", key, SI)
    assert sha(encode(d["result"])) == d["digest"] and d["result"][
        "input_sha256"
    ] == sha(encode(SI))
    act("calculate", key, SI, 422)
    q = dict(digest=d["digest"], format="zip")
    for update in [dict(digest="other"), dict(format="../"), dict(path="/tmp")]:
        act("export", key, q | update, 422)
    z = act("export", key, q)
    assert z == act("export", key, q) and len(z) <= LIMIT
    reordered = dict(
        d["result"], profile=dict(reversed(list(d["result"]["profile"].items())))
    )
    assert deliver(reordered, q).body == z
    with zipfile.ZipFile(io.BytesIO(z)) as archive:
        assert archive.read("profile.csv").startswith(b"z,radius,diameter,")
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
            raise subprocess.TimeoutExpired("charged", 25)
        return original(p, *a, **kw)

    monkeypatch.setattr(subprocess.Popen, "communicate", timeout)
    s = Session()
    with pytest.raises(Invalid, match="deadline"):
        s.run(s.run(dict(action="start")) | dict(action="calculate", payload=SI))
    assert s.proc is None and s.key is None and s.result is None


@pytest.mark.parametrize(
    "value", [dict(charge=4e-4), dict(viscosity=0.01), dict(external=10)]
)
def test_failed_branch_withheld(value):
    s = Session()
    key = s.run(dict(action="start"))
    with pytest.raises(Invalid) as exc:
        s.run(key | dict(action="calculate", payload=SI | value))
    print("Rejected", value, str(exc.value))
    assert s.result is None and s.proc is None and s.key is None
