"""Service, REST API and CLI against a fake system: no rt-audio, no audio devices needed.

    python3 -m unittest discover -s tests
"""

import http.client
import io
import json
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from quencher import cli  # noqa: E402
from quencher.api import serve  # noqa: E402
from quencher.service import Service  # noqa: E402
from quencher.systems import Metric, OfflineResult, Param, System, Track  # noqa: E402

# A live "engine": prints a stats line every 50 ms, final stats + exit 0 on SIGINT.
FAKE_ENGINE = r"""
import signal, sys, time
n = 0
def stop(*_):
    print(f"callbacks={n} fallback_frames=1 processed_frames=3", flush=True); sys.exit(0)
signal.signal(signal.SIGINT, stop)
print("opening device", flush=True)
while True:
    n += 1; print(f"callbacks={n} fallback_frames=1 processed_frames=3", flush=True); time.sleep(0.05)
"""


class Fake(System):
    id, title, description = "fx", "Fake", "test system"

    def releases(self):
        return ["passthrough", "v1"]

    def sources(self):
        return ["tone"]

    def offline(self, source, releases, workdir):
        x = (0.1 * np.sin(np.arange(4800) / 10)).astype(np.float32)
        return OfflineResult([Track("in", "輸入", x)] + [Track(r, r, x * 0.5, {"n": 1}) for r in releases],
                             note="fake", marker_s=0.05)

    def live_ready(self):
        return True

    def devices(self):
        return [{"index": 0, "name": "<b>Mic</b>", "inputs": 1, "outputs": 0}]

    def live_params(self, release):
        return [Param("seconds", "秒數", "float", 1, 10, 5), Param("frames", "frames", "int", 1, 128 if release == "v1" else 2048)]

    def live_command(self, release, values):
        self.last_values = values
        return [sys.executable, "-c", FAKE_ENGINE]

    def metrics(self):
        return [Metric("callbacks", "callbacks")]

    def derive(self, stats):
        return {"fallback_pct": 25.0}


class ServiceTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.fake = Fake()
        self.svc = Service({"fx": self.fake}, Path(self.tmp.name))

    def tearDown(self):
        self.svc.live_stop()
        self.svc.live.wait(5)
        self.tmp.cleanup()

    def test_systems_describe(self):
        (s,) = self.svc.systems()
        self.assertEqual(s["releases"], ["passthrough", "v1"])
        self.assertEqual(s["live_params"]["v1"][1]["hi"], 128)
        self.assertEqual(s["live_params"]["passthrough"][1]["hi"], 2048)

    def test_offline_writes_wavs(self):
        r = self.svc.offline("fx", "tone", ["v1"])
        self.assertEqual([t["key"] for t in r["tracks"]], ["in", "v1"])
        for t in r["tracks"]:
            self.assertTrue(self.svc.output_file(t["file"]))
            self.assertEqual(t["seconds"], 0.1)
            self.assertEqual(len(t["envelope_db"]), 5)

    def test_offline_validation(self):
        for args in (("nope", "tone", ["v1"]), ("fx", "tone", []), ("fx", "tone", ["v9"]),
                     ("fx", "x", ["v1"]), ("fx", "tone", ["v1", "v1"]), ("fx", "tone", "v1")):
            with self.assertRaises(ValueError, msg=args):
                self.svc.offline(*args)

    def test_output_file_rejects_traversal(self):
        for name in ("../x.wav", "a/b.wav", "x.f32", "", ".."):
            self.assertIsNone(self.svc.output_file(name))

    def test_live_params(self):
        for bad in ({"frames": 129}, {"frames": 1.5}, {"seconds": 0}, {"bogus": 1}, {"frames": "x"}):
            with self.assertRaises(ValueError, msg=bad):
                self.svc.live_start("fx", "v1", bad)
        self.svc.live_start("fx", "passthrough", {"frames": 2000})
        self.assertEqual(self.fake.last_values, {"seconds": 5, "frames": 2000})  # default filled in

    def test_live_lifecycle(self):
        s = self.svc.live_start("fx", "v1", {})
        self.assertTrue(s["running"])
        with self.assertRaises(RuntimeError):
            self.svc.live_start("fx", "v1", {})
        deadline = time.time() + 5
        while not self.svc.live_status()["stats"] and time.time() < deadline:
            time.sleep(0.05)
        st = self.svc.live_status()["stats"]
        self.assertGreaterEqual(st["callbacks"], 1)
        self.assertEqual(st["fallback_pct"], 25.0)
        self.svc.live_stop()
        self.svc.live.wait(5)
        s = self.svc.live_status()
        self.assertFalse(s["running"])
        self.assertEqual(s["exit_code"], 0)
        self.assertIn("opening device", s["log"])


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.svc = Service({"fx": Fake()}, Path(cls.tmp.name))
        cls.server = serve(cls.svc, 0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.svc.live_stop()
        cls.svc.live.wait(5)
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    def req(self, method, path, body=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if body is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(body)
        h.update(headers or {})
        c.request(method, path, body, h)
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, dict(r.getheaders()), data

    def test_get_endpoints(self):
        for path in ("/api/v1/info", "/api/v1/systems", "/api/v1/devices", "/api/v1/live"):
            code, _, data = self.req("GET", path)
            self.assertEqual(code, 200, path)
            json.loads(data)

    def test_static_and_headers(self):
        for path in ("/", "/app.js", "/app.css", "/icon.svg"):
            code, h, _ = self.req("GET", path)
            self.assertEqual(code, 200, path)
            self.assertIn("frame-ancestors 'none'", h["Content-Security-Policy"])
            self.assertEqual(h["X-Content-Type-Options"], "nosniff")
            self.assertEqual(h["Server"], "Quencher")

    def test_offline_and_file(self):
        code, _, data = self.req("POST", "/api/v1/offline", {"system": "fx", "source": "tone", "releases": ["v1"]})
        self.assertEqual(code, 200)
        url = json.loads(data)["tracks"][1]["url"]
        code, h, wav = self.req("GET", url)
        self.assertEqual((code, h["Content-Type"], wav[:4]), (200, "audio/wav", b"RIFF"))

    def test_refusals(self):
        cases = [
            ("GET", "/api/v1/info", None, {"Host": "evil.example:80"}, 421),         # DNS rebinding
            ("POST", "/api/v1/live/stop", {}, {"Origin": "http://evil.example"}, 403),  # cross-site
            ("POST", "/api/v1/live/stop", None, {"Content-Type": "text/plain"}, 415),
            ("POST", "/api/v1/offline", {"system": "fx", "extra": 1}, {}, 400),
            ("POST", "/api/v1/offline", {"system": "fx", "source": "tone", "releases": ["../x"]}, {}, 400),
            ("GET", "/files/..%2F..%2Fetc%2Fpasswd", None, {}, 404),
            ("GET", "/files/../../index.html", None, {}, 404),
            ("GET", "/web/app.js", None, {}, 404),
            ("POST", "/", {}, {}, 404),
        ]
        for method, path, body, headers, want in cases:
            code, _, data = self.req(method, path, body, headers)
            self.assertEqual(code, want, (method, path, headers))
            self.assertIn("error", json.loads(data))

    def test_body_limit(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.putrequest("POST", "/api/v1/offline")
        c.putheader("Content-Type", "application/json")
        c.putheader("Content-Length", str(10 ** 7))
        c.endheaders()
        r = c.getresponse()
        self.assertEqual(r.status, 413)
        c.close()


class CliTest(unittest.TestCase):
    def test_parser_has_union_of_live_flags(self):
        a = cli.build_parser({"fx": Fake()}).parse_args(["live", "fx", "v1", "--frames", "64", "--seconds", "2"])
        self.assertEqual((a.frames, a.seconds), (64, 2.0))

    def test_systems_json(self):
        a = cli.build_parser({"fx": Fake()}).parse_args(["systems", "--json"])
        buf = io.StringIO()
        with redirect_stdout(buf):
            a.fn(Service({"fx": Fake()}, Path(tempfile.gettempdir())), a)
        self.assertEqual(json.loads(buf.getvalue())[0]["id"], "fx")


if __name__ == "__main__":
    unittest.main()
