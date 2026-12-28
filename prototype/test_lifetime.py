"""RC3 lifecycle decisions and authenticated real listener tests."""
import http.client
import json
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from websockets.sync.client import connect
from websockets.exceptions import ConnectionClosed, InvalidStatus
import lifetime


@pytest.fixture
def clock(monkeypatch):
    # Never change the OS clock or sleep the host.
    from types import SimpleNamespace
    t = [0., 0.]
    monkeypatch.setattr(lifetime, "time", SimpleNamespace(time=lambda: t[0], monotonic=lambda: t[1]))
    def advance(seconds):
        t[1] += seconds
        t[0] += min(seconds, 1)
    return t, advance


def test_failed_launch_expires(clock):
    s = lifetime.Lifetime()
    clock[1](119)
    assert not s.due()
    clock[1](1)
    assert s.due() and not s.attach("late")


@pytest.mark.parametrize("clean", [True, False])
def test_last_client(clock, clean):
    s = lifetime.Lifetime()
    assert s.attach("a") and s.attach("b")
    s.detach("b", clean)
    clock[1](10000)
    assert not s.due()
    s.detach("a", clean)
    clock[1](6)
    s.detach("a", clean)
    assert not s.due()
    clock[1](1 if clean else 3)
    assert s.due()


def test_restore_and_wake(clock):
    s = lifetime.Lifetime()
    s.attach(1)
    s.detach(1, False)
    clock[0][0] += 3600
    clock[1](3600)
    assert not s.due()
    clock[1](20)
    assert not s.due() and s.attach(2)
    clock[1](2000)
    assert not s.due()
    s.detach(2, True)
    clock[1](5)
    assert s.attach(3)
    clock[1](20)
    assert not s.due()
    s.closing = True
    assert s.due() and not s.attach(4)


def test_socket_security(tmp_path):
    proc = subprocess.Popen([sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
        env=dict(os.environ, ES_HOME=str(tmp_path)), stdout=subprocess.PIPE, text=True)
    try:
        url = urlsplit(proc.stdout.readline().strip())
        origin = "http://" + url.netloc
        uri = "ws://" + url.netloc + "/api/presence"
        def post(path, auth, status):
            c = http.client.HTTPConnection(url.hostname, url.port, timeout=6)
            c.request("POST","/api/"+path,b"{}",{"Origin":origin,"Authorization":"Bearer "+auth,"Content-Type":"application/json"})
            r = c.getresponse()
            assert r.status == status
            data = json.loads(r.read())
            c.close()
            return data
        key = post("session",url.fragment,200)["session"]
        post("session",url.fragment,401)
        post("quit",url.fragment,401)
        for bad in (None, "null", "https://example.invalid"):
            with pytest.raises(InvalidStatus):
                connect(uri, origin=bad, proxy=None)
        with pytest.raises(InvalidStatus):
            connect(uri+"?insecure=1", origin=origin, proxy=None)
        for bad in (url.fragment, b"binary", "wrong"):
            with connect(uri, origin=origin, proxy=None) as ws:
                ws.send(bad)
                with pytest.raises(ConnectionClosed):
                    ws.recv(timeout=4)
                assert ws.close_code == 1008
        with connect(uri, origin=origin, proxy=None) as ws:
            ws.send(key)
            assert ws.recv(timeout=4) == "ready"
            post("quit", "bogus",401)
            assert post("quit",key,200)["closed"]
        assert proc.wait(8) == 0
    finally:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(10)
