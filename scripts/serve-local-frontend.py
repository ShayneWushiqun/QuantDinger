#!/usr/bin/env python3
"""Serve frontend/dist locally and proxy /api to the local backend."""

from __future__ import annotations

import http.client
import http.server
import os
import socketserver
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"
BACKEND_HOST = os.getenv("QD_BACKEND_HOST", "127.0.0.1")
BACKEND_PORT = int(os.getenv("QD_BACKEND_PORT", "5001"))
FRONTEND_PORT = int(os.getenv("QD_FRONTEND_PORT", "8888"))


class LocalFrontendHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST), **kwargs)

    def do_GET(self):
        if self.path.startswith("/api/") or self.path == "/api":
            self._proxy()
            return
        target = DIST / urlsplit(self.path).path.lstrip("/")
        if target.exists() and target.is_file():
            super().do_GET()
            return
        self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        self._proxy()

    def do_PUT(self):
        self._proxy()

    def do_DELETE(self):
        self._proxy()

    def _proxy(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", "0") or 0))
        headers = {k: v for k, v in self.headers.items() if k.lower() != "host"}
        conn = http.client.HTTPConnection(BACKEND_HOST, BACKEND_PORT, timeout=300)
        try:
            conn.request(self.command, self.path, body=body, headers=headers)
            resp = conn.getresponse()
            data = resp.read()
            self.send_response(resp.status, resp.reason)
            for k, v in resp.getheaders():
                if k.lower() not in {"transfer-encoding", "connection"}:
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)
        finally:
            conn.close()


if __name__ == "__main__":
    with socketserver.ThreadingTCPServer(("127.0.0.1", FRONTEND_PORT), LocalFrontendHandler) as httpd:
        print(f"Frontend: http://127.0.0.1:{FRONTEND_PORT}")
        print(f"Proxying /api -> http://{BACKEND_HOST}:{BACKEND_PORT}")
        httpd.serve_forever()
