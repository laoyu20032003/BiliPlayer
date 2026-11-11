"""极简本地流代理：给 B 站 CDN 请求补 Referer/UA，供 QMediaPlayer 播放。

QMediaPlayer 不能自定义请求头，而 B 站 MP4 地址不带 Referer 会 403。
这里在本机随机端口起一个只读代理，转发 Range 请求。
"""

from __future__ import annotations

import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CHUNK_SIZE = 64 * 1024


class _ProxyHandler(BaseHTTPRequestHandler):
    server: "_ProxyServer"

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._forward(body=True)

    def do_HEAD(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._forward(body=False)

    def _forward(self, *, body: bool) -> None:
        proxy = self.server.proxy
        headers = dict(proxy.headers)
        range_header = self.headers.get("Range")
        if range_header:
            headers["Range"] = range_header

        request = urllib.request.Request(proxy.target_url, headers=headers)
        try:
            upstream = urllib.request.urlopen(request, timeout=30)
        except urllib.error.HTTPError as exc:
            self.send_error(exc.code, exc.reason)
            return
        except OSError:
            self.send_error(502, "upstream unavailable")
            return

        try:
            self.send_response(upstream.status)
            for name in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                value = upstream.headers.get(name)
                if value:
                    self.send_header(name, value)
            self.send_header("Accept-Ranges", "bytes")
            self.end_headers()
            if not body:
                return
            while True:
                chunk = upstream.read(CHUNK_SIZE)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            upstream.close()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


class _ProxyServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, proxy: "StreamProxy") -> None:
        self.proxy = proxy
        super().__init__(("127.0.0.1", 0), _ProxyHandler)


class StreamProxy:
    def __init__(self, target_url: str, headers: dict[str, str]) -> None:
        self.target_url = target_url
        self.headers = dict(headers)
        self._server: _ProxyServer | None = None
        self._thread: threading.Thread | None = None

    def start(self) -> str:
        self.stop()
        self._server = _ProxyServer(self)
        self._thread = threading.Thread(
            target=self._server.serve_forever,
            name="bili-stream-proxy",
            daemon=True,
        )
        self._thread.start()
        host, port = self._server.server_address[:2]
        return f"http://{host}:{port}/stream.mp4"

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread is not None:
            self._thread.join(timeout=2)
            self._thread = None
