"""Service, REST API and CLI against a fake system: no rt-audio, no audio devices needed.

    python3 -m unittest discover -s tests
"""

import http.client
import io
import json
import math
import socket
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

# A live "engine": prints a stats line and a level line every 50 ms, final stats + exit 0 on SIGINT.
FAKE_ENGINE = r"""
import signal, sys, time
n = 0
def stop(*_):
    print(f"callbacks={n} fallback_frames=1 processed_frames=3", flush=True); sys.exit(0)
signal.signal(signal.SIGINT, stop)
print("opening device", flush=True)
while True:
    n += 1; print(f"callbacks={n} fallback_frames=1 processed_frames=3", flush=True)
    print(f"level -{n}.5 -40.0", flush=True); time.sleep(0.05)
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

    def test_param_coerce_rejects_non_finite_and_bool(self):  # Q-3
        f, i = Param("seconds", "s", "float", 1, 10), Param("frames", "f", "int", 1, 128)
        for p in (f, i):
            for bad in (math.nan, math.inf, -math.inf, "nan", "inf", True, 1e400):
                with self.assertRaises(ValueError, msg=(p.key, bad)):
                    p.coerce(bad)
        self.assertEqual((f.coerce("2.5"), i.coerce(64), i.coerce(64.0)), (2.5, 64, 64))
        with self.assertRaises(ValueError):
            i.coerce(1.5)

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
        lv = self.svc.live_status()["levels"]
        self.assertEqual(lv["window_ms"], 20)
        self.assertGreaterEqual(lv["count"], 1)
        self.assertEqual(lv["input"][0], -1.5)
        self.assertEqual(len(lv["input"]), len(lv["output"]))
        self.assertTrue(all(v == -40.0 for v in lv["output"]))
        self.assertFalse(any(x.startswith("level ") for x in self.svc.live_status()["log"]))
        self.svc.live_stop()
        self.svc.live.wait(5)
        s = self.svc.live_status()
        self.assertFalse(s["running"])
        self.assertEqual(s["exit_code"], 0)
        self.assertIn("opening device", s["log"])


# Engine that prints non-finite and oversized numbers, as a diverging processor (or a
# corrupted line) could: "inf" from 20*log10(inf), digits past float range, NaN.
WILD_ENGINE = r"""
import signal, sys, time
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
print("level inf nan", flush=True)
print("level -inf 1e999", flush=True)
print("level -12.5 -30.0", flush=True)
print("callbacks=1 fallback_frames=" + "9" * 400 + ".5 processed_frames=" + "9" * 5000, flush=True)
print("callbacks=2 fallback_frames=nan processed_frames=3", flush=True)
print("still alive", flush=True)
while True:
    time.sleep(0.05)
"""


class WildFake(Fake):
    def live_command(self, release, values):
        return [sys.executable, "-c", WILD_ENGINE]


def strict_json(data):
    """json.loads that refuses NaN/Infinity, as browsers' JSON.parse does."""
    def bad(c):
        raise ValueError(f"non-standard JSON constant {c}")
    return json.loads(data, parse_constant=bad)


class EngineOutputTest(unittest.TestCase):  # Q-6: engine stdout is parsed into API JSON
    def test_parse_level_and_stats_reject_non_finite(self):
        f = Fake()
        for line in ("level inf -3", "level -3 nan", "level -inf 0", "level 1e999 0", "level x y", "level 1"):
            self.assertIsNone(f.parse_level(line), line)
        self.assertEqual(f.parse_level("level -12.5 -30.0"), (-12.5, -30.0))
        self.assertEqual(f.parse_level("level 400 -900"), (100.0, -100.0))  # clamped to the meter range
        self.assertIsNone(f.parse_stats("callbacks=1 x=" + "9" * 400 + ".5"))
        self.assertIsNone(f.parse_stats("callbacks=" + "9" * 5000))  # int() digit limit: no exception
        self.assertEqual(f.parse_stats("callbacks=3 x=-1.5"), {"callbacks": 3, "x": -1.5})

    def test_live_status_stays_strict_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            svc = Service({"fx": WildFake()}, Path(tmp))
            server = serve(svc, 0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                svc.live_start("fx", "v1", {})
                deadline = time.time() + 5
                while "still alive" not in svc.live_status()["log"] and time.time() < deadline:
                    time.sleep(0.05)
                c = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=10)
                c.request("GET", "/api/v1/live", headers={"Host": f"127.0.0.1:{server.server_address[1]}"})
                r = c.getresponse()
                s = strict_json(r.read())
                c.close()
                self.assertEqual(r.status, 200)
                self.assertTrue(s["running"])
                self.assertIn("still alive", s["log"])  # the reader thread survived the bad lines
                self.assertEqual((s["levels"]["input"], s["levels"]["output"]), ([-12.5], [-30.0]))
                self.assertEqual(s["levels"]["count"], 1)
            finally:
                svc.live_stop()
                svc.live.wait(5)
                server.shutdown()
                server.server_close()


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

    # --- security regressions (docs/reports/SECURITY_SCAN.md, Q-1 .. Q-4) ----------------
    def raw(self, data, timeout=5):
        """Send raw bytes, return everything the server sends until it closes or times out."""
        s = socket.create_connection(("127.0.0.1", self.port), timeout=timeout)
        s.sendall(data)
        out = b""
        try:
            while chunk := s.recv(65536):
                out += chunk
        except socket.timeout:
            out += b"<timeout>"
        s.close()
        return out

    def head(self, method, path, extra=b""):
        return f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n".encode() + extra

    def test_negative_content_length_refused(self):  # Q-1: read(-1) would bypass MAX_BODY
        out = self.raw(self.head("POST", "/api/v1/offline", b"Content-Type: application/json\r\n"
                                 b"Content-Length: -1\r\n\r\n{}"))
        self.assertTrue(out.startswith(b"HTTP/1.1 400"), out[:80])
        self.assertNotIn(b"<timeout>", out)

    def test_chunked_body_refused(self):  # Q-2: unparsed chunked body would be read as a new request
        smuggled = b"GET /api/v1/info HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % self.port
        body = b"%x\r\n%s\r\n0\r\n\r\n" % (len(smuggled), smuggled)
        out = self.raw(self.head("POST", "/api/v1/live/stop", b"Content-Type: application/json\r\n"
                                 b"Transfer-Encoding: chunked\r\n\r\n") + body)
        self.assertTrue(out.startswith(b"HTTP/1.1 400"), out[:80])
        self.assertEqual(out.count(b"HTTP/1.1 "), 1, out)

    def test_unread_body_closes_connection(self):  # Q-2: a GET body must not become a second request
        smuggled = b"GET /api/v1/live HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % self.port
        out = self.raw(self.head("GET", "/api/v1/info", b"Content-Length: %d\r\n\r\n" % len(smuggled)) + smuggled)
        self.assertTrue(out.startswith(b"HTTP/1.1 200"), out[:80])
        self.assertEqual(out.count(b"HTTP/1.1 "), 1, out)

    def test_non_finite_numbers_refused(self):  # Q-3: NaN passes every range check
        for literal in (b"NaN", b"Infinity", b"-Infinity"):
            body = b'{"system": "fx", "release": "v1", "params": {"seconds": %s}}' % literal
            out = self.raw(self.head("POST", "/api/v1/live/start", b"Content-Type: application/json\r\n"
                                     b"Content-Length: %d\r\n\r\n" % len(body)) + body)
            self.assertTrue(out.startswith(b"HTTP/1.1 400"), (literal, out[:120]))
        self.assertFalse(self.svc.live_status()["running"])

    def test_deep_json_is_400(self):
        body = b"[" * 30000 + b"]" * 30000
        out = self.raw(self.head("POST", "/api/v1/live/stop", b"Content-Type: application/json\r\n"
                                 b"Content-Length: %d\r\n\r\n" % len(body)) + body)
        code = int(out[9:12])
        self.assertIn(code, (400, 413))


class IdleTimeoutTest(unittest.TestCase):  # Q-4: a silent client must not hold a thread forever
    def test_idle_connection_is_closed(self):
        svc = Service({"fx": Fake()}, Path(tempfile.mkdtemp()))
        server = serve(svc, 0, timeout=0.5)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            s = socket.create_connection(("127.0.0.1", server.server_address[1]), timeout=5)
            s.sendall(b"GET /api/v1/info HTTP/1.1\r\n")  # never finishes the headers
            t = time.monotonic()
            self.assertEqual(s.recv(100), b"")
            self.assertLess(time.monotonic() - t, 4)
            s.close()
        finally:
            server.shutdown()
            server.server_close()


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
