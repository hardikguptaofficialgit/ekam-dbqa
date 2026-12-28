"""Dependency-free HTTP front end: python3 -m app.server

Every plausible path an organisers' harness might POST to is routed to the same
handler, so an unknown contract is a nuisance rather than a rewrite.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import api, config, contract, ui

POST_PATHS = {"/", "/ask", "/answer", "/chat", "/query", "/message", "/api", "/api/ask", "/api/answer",
              "/api/chat", "/api/query", "/api/v1/ask", "/api/v1/chat", "/v1/ask", "/v1/chat",
              "/v1/chat/completions", "/bot", "/support", "/connect"}
GET_PATHS = {"/", "/health", "/healthz", "/status"}


class Handler(BaseHTTPRequestHandler):
    server_version = "ekam-dbqa/1.0"
    protocol_version = "HTTP/1.1"

    def do_OPTIONS(self):  # noqa: N802 - CORS preflight for a browser-based demo page
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")

    def do_GET(self):  # noqa: N802 - http.server API
        path = self.path.split("?")[0].rstrip("/") or "/"
        wants_html = "text/html" in (self.headers.get("Accept") or "")
        if path in ("/demo.mp4", "/demo-video", "/media/ekam-demo.mp4"):
            self._send_video(config.DEMO_VIDEO_PATH)
            return
        if path in ("/", "/demo", "/app") and wants_html:
            self._send_html(200, ui.PAGE)
            return
        if path in GET_PATHS:
            self._send(200, api.health())
        else:
            self._send(404, {"error": "not found", "path": path})

    def do_POST(self):  # noqa: N802
        path = self.path.split("?")[0].rstrip("/") or "/"
        if path not in POST_PATHS:
            self._send(404, {"error": "not found", "path": path,
                             "hint": "POST /ask or / with a JSON body containing question and db_url"})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError) as exc:
            self._send(400, {"error": "invalid JSON body: %s" % exc})
            return
        try:
            # The organisers' published contract: POST /connect, then POST /chat with source_id.
            if path == "/connect":
                status, result = contract.connect(payload)
                self._send(status, result)
                return
            if path == "/chat" and isinstance(payload, dict) and payload.get("source_id"):
                status, result = contract.chat(payload)
                self._send(status, result)
                return
            result = api.handle(payload)
        except Exception as exc:  # noqa: BLE001 - never drop a request without an answer
            result = {"answer": "Internal error: %s" % exc, "response": "Internal error: %s" % exc,
                      "error": str(exc)}
        status = 400 if result.get("status") == "bad_request" else 200
        self._send(status, result)

    def _send_video(self, path):
        """Serve the demo video inline, with the byte ranges a browser player asks for."""
        import os
        if not os.path.exists(path):
            self._send(404, {"error": "no demo video in this build"})
            return
        size = os.path.getsize(path)
        start, end = 0, size - 1
        header = self.headers.get("Range") or ""
        partial = False
        if header.startswith("bytes="):
            piece = header.split("=", 1)[1].split(",")[0]
            first, _, last = piece.partition("-")
            try:
                if first:
                    start = int(first)
                    end = int(last) if last else size - 1
                elif last:
                    start = max(0, size - int(last))
                partial = True
            except ValueError:
                start, end = 0, size - 1
        end = min(end, size - 1)
        length = max(0, end - start + 1)
        self.send_response(206 if partial else 200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if partial:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (start, end, size))
        self._cors()
        self.end_headers()
        with open(path, "rb") as handle:
            handle.seek(start)
            remaining = length
            while remaining > 0:
                chunk = handle.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _send_html(self, status, html):
        body = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send(self, status, payload):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args):
        if config.LOG_LEVEL != "quiet":
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))


def serve(host=None, port=None):
    host = host or config.HOST
    port = port or config.PORT
    httpd = ThreadingHTTPServer((host, port), Handler)
    print("ekam-dbqa listening on http://%s:%d  (POST /ask)" % (host, port), flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    serve()
