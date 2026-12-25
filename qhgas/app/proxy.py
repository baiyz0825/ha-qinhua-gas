"""Temporary, LAN-only, transparent HTTP proxy used solely to capture an openid query parameter."""
from __future__ import annotations

import asyncio
import ipaddress
import re
import time
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

OPENID_RE = re.compile(r"^[A-Za-z0-9_-]{28}$")
CAPTURED_HTML = (
    "<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
    "<title>秦华燃气授权成功</title><body style='font:16px system-ui;padding:24px;line-height:1.6'>"
    "<h2>授权已保存，临时代理已关闭</h2>"
    "<p>请在 iPhone「设置 → Wi-Fi → 当前网络 → 配置代理」中将代理改回 <b>关闭</b>，否则手机将无法正常上网。</p>"
    "</body>"
).encode()


def lan_source(address: str) -> bool:
    ip = ipaddress.ip_address(address.split("%", 1)[0])
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    return ip.is_loopback or ip.is_private


def qhgas_host(host: str) -> bool:
    name = host.split(":", 1)[0].lower().rstrip(".")
    return name == "qhgas.com" or name.endswith(".qhgas.com")


def extract_openid(target: str) -> str | None:
    parsed = urlsplit(target)
    if parsed.path != "/index.html":
        return None
    candidate = parse_qs(parsed.query).get("openid", [""])[0]
    return candidate if OPENID_RE.fullmatch(candidate) else None


class CaptureProxy:
    def __init__(
        self,
        on_openid: Callable[[str], Awaitable[bool]],
        *,
        host: str = "0.0.0.0",
        port: int = 8899,
        timeout: int = 600,
        on_close: Callable[[str], None] | None = None,
    ) -> None:
        self.on_openid = on_openid
        self.host = host
        self.port = port
        self.timeout = timeout
        self.on_close = on_close
        self.server: asyncio.AbstractServer | None = None
        self.done = asyncio.Event()
        self.deadline = 0.0
        self.close_reason = "idle"
        self._timeout_task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._client, self.host, self.port)
        sockets = self.server.sockets or []
        if sockets:
            self.port = int(sockets[0].getsockname()[1])
        self.deadline = time.monotonic() + self.timeout
        self._timeout_task = asyncio.create_task(self._timeout())

    @property
    def active(self) -> bool:
        return self.server is not None and not self.done.is_set()

    @property
    def remaining_seconds(self) -> int:
        return max(0, int(self.deadline - time.monotonic())) if self.active else 0

    async def _timeout(self) -> None:
        try:
            await asyncio.wait_for(self.done.wait(), self.timeout)
        except TimeoutError:
            await self.close("timeout")

    async def close(self, reason: str = "stopped") -> None:
        if self.done.is_set() and self.server is None:
            return
        self.close_reason = reason
        self.done.set()
        current = asyncio.current_task()
        if self._timeout_task and self._timeout_task is not current and not self._timeout_task.done():
            self._timeout_task.cancel()
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None
        if self.on_close:
            cb, self.on_close = self.on_close, None
            cb(reason)

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if not peer or not lan_source(peer[0]):
            writer.close(); await writer.wait_closed(); return
        try:
            raw_head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 15)
            head = raw_head[:-4]
            first, *headers = head.decode("iso-8859-1").split("\r\n")
            method, target, _ = first.split(" ", 2)
            host = next((h.split(":", 1)[1].strip() for h in headers if h.lower().startswith("host:") and ":" in h), "")
            if method.upper() == "CONNECT":
                # HTTPS stays a blind tunnel; no decryption and no logging.
                tunnel_host, _, tunnel_port = target.partition(":")
                upstream_reader, upstream_writer = await asyncio.open_connection(tunnel_host, int(tunnel_port or 443))
                writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                await writer.drain()
                await self._pipe(reader, writer, upstream_reader, upstream_writer)
            else:
                candidate = extract_openid(target)
                target_host = urlsplit(target).hostname or host
                if candidate and qhgas_host(target_host) and await self.on_openid(candidate):
                    resp_head = (
                        f"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n"
                        f"Content-Length: {len(CAPTURED_HTML)}\r\nConnection: close\r\n\r\n"
                    ).encode("ascii")
                    writer.write(resp_head + CAPTURED_HTML)
                    await writer.drain()
                    asyncio.create_task(self.close("captured"))
                else:
                    # Other HTTP traffic is transparently relayed and never logged.
                    parsed = urlsplit(target)
                    raw_host, _, raw_port = target_host.partition(":")
                    upstream_host = parsed.hostname or raw_host
                    upstream_port = parsed.port or (int(raw_port) if raw_port.isdigit() else 80)
                    upstream_reader, upstream_writer = await asyncio.open_connection(upstream_host, upstream_port)
                    origin = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
                    filtered = [h for h in headers if not h.lower().startswith("proxy-connection:")]
                    filtered.append("Connection: close")
                    outgoing = (f"{method} {origin} HTTP/1.1\r\n" + "\r\n".join(filtered) + "\r\n\r\n").encode("iso-8859-1")
                    upstream_writer.write(outgoing); await upstream_writer.drain()
                    await self._pipe(reader, writer, upstream_reader, upstream_writer)
        except Exception:
            pass
        finally:
            writer.close()
            try: await writer.wait_closed()
            except Exception: pass

    async def _pipe(self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter, upstream_reader: asyncio.StreamReader, upstream_writer: asyncio.StreamWriter) -> None:
        async def copy(source: asyncio.StreamReader, destination: asyncio.StreamWriter) -> None:
            try:
                while chunk := await source.read(65536):
                    destination.write(chunk); await destination.drain()
            finally:
                destination.close()
        await asyncio.gather(copy(client_reader, upstream_writer), copy(upstream_reader, client_writer), return_exceptions=True)
