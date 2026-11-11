from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from bilimgr.playback.proxy import StreamProxy


class _UpstreamHandler(BaseHTTPRequestHandler):
    seen_referer: str | None = None
    body = b"0123456789"

    def do_GET(self) -> None:  # noqa: N802
        _UpstreamHandler.seen_referer = self.headers.get("Referer")
        range_header = self.headers.get("Range") or ""
        if range_header.startswith("bytes="):
            start, _, end = range_header[len("bytes=") :].partition("-")
            first = int(start)
            last = int(end) if end else len(self.body) - 1
            payload = self.body[first : last + 1]
            self.send_response(206)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Content-Range", f"bytes {first}-{last}/{len(self.body)}")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Length", str(len(self.body)))
        self.end_headers()
        self.wfile.write(self.body)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


def test_proxy_forwards_referer_and_range() -> None:
    upstream = ThreadingHTTPServer(("127.0.0.1", 0), _UpstreamHandler)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    host, port = upstream.server_address[:2]

    proxy = StreamProxy(
        f"http://{host}:{port}/video.mp4",
        {"Referer": "https://www.bilibili.com/", "User-Agent": "test-agent"},
    )
    local_url = proxy.start()
    try:
        response = httpx.get(local_url, headers={"Range": "bytes=2-5"}, timeout=5)
        assert response.status_code == 206
        assert response.content == b"2345"
        assert _UpstreamHandler.seen_referer == "https://www.bilibili.com/"
    finally:
        proxy.stop()
        upstream.shutdown()
        upstream.server_close()
        thread.join(timeout=2)
