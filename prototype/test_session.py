import http.client
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

import service


def test_baseline():
    assert (
        service.sweep("teaching")["manifest_sha256"]
        == "f565f877f7a1bc045b68f60cec69f36e47de18acd268e3184b0a74b29f6948ef"
    )


def test_session(tmp_path):
    import os

    for _ in range(2):
        proc = subprocess.Popen(
            [sys.executable, Path(__file__).with_name("server.py"), "--test-session"],
            env=dict(os.environ, ES_HOME=str(tmp_path / "ölçü")),
            stdout=subprocess.PIPE,
            text=True,
        )
        try:
            url = urlsplit(proc.stdout.readline().strip())
            assert url.hostname == "127.0.0.1"
            auth = url.fragment

            def post(action, expected, body=b"{}", **changes):
                conn = http.client.HTTPConnection(url.hostname, url.port, timeout=10)
                headers = {
                    "Origin": "http://" + url.netloc,
                    "Authorization": "Bearer " + auth,
                    "Content-Type": "application/json",
                }
                headers.update(changes)
                conn.request(
                    "POST",
                    "/api/" + action,
                    body,
                    {k: v for k, v in headers.items() if v},
                )
                r = conn.getresponse()
                data = r.read()
                conn.close()
                assert r.status == expected and url.fragment.encode() not in data
                return json.loads(data)

            post("quit", 401)
            auth = post("session", 200)["session"]
            post("session", 401, Authorization="Bearer " + url.fragment)
            post("inspect", 422, b'{"run":"../","action":"open"}')
            page = post("catalog", 200)["pages"]["M05.field"]
            record = post(
                "apply",
                200,
                json.dumps(
                    {
                        "model": "M05.field",
                        "mode": "teaching",
                        "inputs": page["initial"],
                    }
                ).encode(),
            )["record"]
            assert record["calculation"]["outputs"]["M05.field"]["value"] == 80000
            saved = post(
                "save", 200, json.dumps({"digest": record["record_sha256"]}).encode()
            )
            assert post(
                "inspect",
                200,
                json.dumps({"run": saved["saved"], "action": "replay"}).encode(),
            )["exact_science_hash"]
            for hdr in [
                {"Origin": None},
                {"Host": "localhost"},
                {"Origin": "null"},
                {"Sec-Fetch-Site": "cross-site"},
            ]:
                post("quit", 403, **hdr)
            post("quit", 401, Authorization="Bearer wrong")
            post("quit", 415, **{"Content-Type": "text/plain"})
            post("quit", 413, b"x" * 65537)
            for length, expected in [(None, 413), ("invalid", 400)]:
                conn = http.client.HTTPConnection(url.hostname, url.port, timeout=4)
                conn.putrequest("POST", "/api/quit")
                conn.putheader("Origin", "http://" + url.netloc)
                conn.putheader("Authorization", "Bearer " + auth)
                conn.putheader("Content-Type", "application/json")
                if length:
                    conn.putheader("Content-Length", length)
                conn.endheaders()
                assert conn.getresponse().status == expected
                conn.close()
            for raw in (b"{", b'{"x":1,"x":2}', b"[]", b'{"v":1e999}', b'{"x":NaN}'):
                post("quit", 400, raw)
            post("export", 422)
            post("quit", 200)
            assert proc.wait(timeout=10) == 0
        finally:
            if proc.poll() is None:
                proc.terminate()
