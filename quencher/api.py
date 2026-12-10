"""REST API v1 and static web UI over Service. Python standard library only.

Binds to loopback only: the API spawns audio processes, so it must never be reachable
from the network. Requests are also refused when Host is not loopback (DNS rebinding)
or, for POST, when Origin is foreign or the body is not JSON (cross-site requests).
See docs/API.md for the endpoints.
"""

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .service import Service

WEB = Path(__file__).resolve().parents[1] / "web"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"),
          "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8"),
          "/icon.svg": ("icon.svg", "image/svg+xml")}
MAX_BODY = 64 * 1024
REQUEST_TIMEOUT = 30  # seconds a client may stay silent mid-request before the socket is closed
LOOPBACK = ("127.0.0.1", "localhost", "[::1]")
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                               "media-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
                               "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cache-Control": "no-store",
}


class HttpError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _no_constants(name):
    raise HttpError(400, f"{name} is not allowed in JSON")  # NaN/Infinity slip past range checks


def make_handler(service: Service, timeout=REQUEST_TIMEOUT):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):  # socket timeout (StreamRequestHandler): a silent client cannot pin a thread
            self.timeout = timeout
            super().setup()

        def version_string(self):  # no Python/BaseHTTP version disclosure
            return "Quencher"

        # --- plumbing ---------------------------------------------------------------
        def _send(self, code, body, ctype="application/json; charset=utf-8"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for k, v in SECURITY_HEADERS.items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def _error(self, code, message):
            self._send(code, {"error": {"code": code, "message": message}})

        def _allowed_hosts(self):
            port = self.server.server_address[1]
            return {f"{h}:{port}" for h in LOOPBACK}

        def _check_host(self):
            if (self.headers.get("Host") or "") not in self._allowed_hosts():
                raise HttpError(421, "host not allowed")

        def _json_body(self):
            origin = self.headers.get("Origin")
            if origin is not None and urlsplit(origin).netloc not in self._allowed_hosts():
                raise HttpError(403, "cross-origin request refused")
            if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
                raise HttpError(415, "Content-Type must be application/json")
            n = self._content_length()
            if n > MAX_BODY:
                raise HttpError(413, "body too large")
            data = self.rfile.read(n)
            self._body_read = True
            try:
                body = json.loads(data or b"{}", parse_constant=_no_constants)
            except (json.JSONDecodeError, UnicodeDecodeError, RecursionError):
                raise HttpError(400, "invalid JSON")
            if not isinstance(body, dict):
                raise HttpError(400, "body must be a JSON object")
            return body

        def _content_length(self):
            raw = self.headers.get("Content-Length") or "0"
            if not raw.isdigit():  # also refuses "-1": rfile.read(-1) would read to EOF, past MAX_BODY
                raise HttpError(400, "bad Content-Length")
            return int(raw)

        def _dispatch(self, routes):
            self._body_read = False
            try:
                # Chunked bodies are not parsed by http.server; left in the socket they would be
                # read as the next request on this keep-alive connection (request desync).
                if self.headers.get("Transfer-Encoding"):
                    raise HttpError(400, "Transfer-Encoding is not supported; send Content-Length")
                self._check_host()
                path = urlsplit(self.path).path
                fn = routes.get(path)
                if fn is None:
                    return self._static(path)
                self._send(200, fn())
            except HttpError as e:
                self.close_connection = True  # the request body may be unread
                self._error(e.code, str(e))
            except (ValueError, TypeError) as e:
                self._error(400, str(e))
            except Exception as e:  # engine/bridge failures: report to the caller
                self._error(500, str(e))
            finally:
                # A body this route did not read must not be parsed as the next request.
                if not self._body_read and self.headers.get("Content-Length", "0") not in ("", "0"):
                    self.close_connection = True

        def _static(self, path):
            if self.command not in ("GET", "HEAD"):
                raise HttpError(404, "not found")
            if path in STATIC:
                name, ctype = STATIC[path]
                return self._send(200, (WEB / name).read_bytes(), ctype)
            m = re.fullmatch(r"/files/([^/]+)", path)
            f = service.output_file(m[1]) if m else None
            if f is None:
                raise HttpError(404, "not found")
            self._send(200, f.read_bytes(), "audio/wav")

        # --- routes -----------------------------------------------------------------
        def do_GET(self):
            self._dispatch({
                "/api/v1/info": service.info,
                "/api/v1/systems": service.systems,
                "/api/v1/devices": service.devices,
                "/api/v1/live": service.live_status,
            })

        do_HEAD = do_GET

        def do_POST(self):
            def body_call(fn):
                return lambda: fn(**self._json_body())

            self._dispatch({
                "/api/v1/offline": body_call(lambda system=None, source=None, releases=None:
                                             service.offline(system, source, releases)),
                "/api/v1/live/start": body_call(lambda system=None, release=None, params=None:
                                                service.live_start(system, release, params)),
                "/api/v1/live/stop": lambda: (self._json_body(), service.live_stop())[1],
            })

        def log_message(self, fmt, *args):
            pass

    return Handler


def serve(service: Service, port=8765, host="127.0.0.1", timeout=REQUEST_TIMEOUT):
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise ValueError("Quencher only binds to loopback")
    server = ThreadingHTTPServer((host, port), make_handler(service, timeout))
    server.daemon_threads = True
    return server
