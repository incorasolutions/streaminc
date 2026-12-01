"""A private relay on this box (127.0.0.1 only, behind a random secret path): mpv and the pictures load from it, and
it fetches from the bridge with this box's key and certificate. Seeking (Range) passes through."""
from __future__ import annotations

import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from .bridge import Bridge

_PASS = ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges", "Content-Disposition")


class Relay:
    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self.token = secrets.token_hex(16)
        relay = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):  # quiet
                pass

            def _go(self, head: bool) -> None:
                prefix = "/" + relay.token
                if not self.path.startswith(prefix + "/"):
                    self.send_error(404)
                    return
                path = self.path[len(prefix):]
                if path.startswith("/_img?u="):          # a picture: fetched once, kept on the box
                    self._picture(path, head)
                    return
                headers = relay.bridge.headers()
                if self.headers.get("Range"):
                    headers["Range"] = self.headers["Range"]
                try:
                    with relay.bridge.http().stream("HEAD" if head else "GET", relay.bridge.base() + path,
                                                   headers=headers, timeout=httpx.Timeout(600, connect=10)) as r:
                        self.send_response(r.status_code)
                        for h in _PASS:
                            if h in r.headers:
                                self.send_header(h, r.headers[h])
                        self.send_header("Connection", "close")
                        self.end_headers()
                        if not head:
                            for chunk in r.iter_bytes(256 * 1024):
                                self.wfile.write(chunk)
                except (httpx.HTTPError, BrokenPipeError, ConnectionResetError):
                    pass
                self.close_connection = True

            def _picture(self, path: str, head: bool) -> None:
                from urllib.parse import unquote
                key = unquote(path[len("/_img?u="):])
                cache = relay.bridge.cache
                try:
                    if cache is not None and cache.has_img(key):
                        with open(cache.img_file(key), "rb") as fh:
                            data = fh.read()
                    else:
                        data = relay.bridge.fetch_image(key)
                        if cache is not None:
                            cache.save_img(key, data)
                except Exception:  # noqa: BLE001
                    self.send_error(404)
                    self.close_connection = True
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg" if not data.startswith(b"\x89PNG") else "image/png")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Connection", "close")
                self.end_headers()
                if not head:
                    try:
                        self.wfile.write(data)
                    except (BrokenPipeError, ConnectionResetError):
                        pass
                self.close_connection = True

            def do_GET(self):
                self._go(False)

            def do_HEAD(self):
                self._go(True)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        bridge.relay_url = self.url

    @property
    def port(self) -> int:
        return self.server.server_address[1]

    def url(self, path: str) -> str:
        return f"http://127.0.0.1:{self.port}/{self.token}{path}"

    def stop(self) -> None:
        self.server.shutdown()
