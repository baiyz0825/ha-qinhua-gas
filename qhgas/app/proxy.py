"""Temporary, LAN-only, transparent HTTP proxy used solely to capture an openid query parameter."""
from __future__ import annotations

import asyncio
import ipaddress
import re
from collections.abc import Awaitable, Callable
from urllib.parse import parse_qs, urlsplit

OPENID_RE = re.compile(r"^[A-Za-z0-9_-]{28}$")


def lan_source(address: str) -> bool:
    ip = ipaddress.ip_address(address)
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
    def __init__(self, on_openid: Callable[[str], Awaitable[bool]], *, port: int = 8899, timeout: int = 600) -> None:
        self.on_openid = on_openid
        self.port = port
        self.timeout = timeout
        self.server: asyncio.AbstractServer | None = None
        self.done = asyncio.Event()

    async def start(self) -> None:
        self.server = await asyncio.start_server(self._client, "0.0.0.0", self.port)
        asyncio.create_task(self._timeout())

    async def _timeout(self) -> None:
        try:
            await asyncio.wait_for(self.done.wait(), self.timeout)
        except TimeoutError:
            await self.close()

    async def close(self) -> None:
        self.done.set()
        if self.server:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    async def _client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        peer = writer.get_extra_info("peername")
        if not peer or not lan_source(peer[0]):
            writer.close(); await writer.wait_closed(); return
        try:
            head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 15)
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
                    writer.write("HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n授权已保存，请关闭 iPhone Wi-Fi 代理。".encode())
                    await self.close()
                else:
                    # Other HTTP traffic is transparently relayed and never logged.
                    parsed = urlsplit(target)
                    upstream_host, upstream_port = parsed.hostname or target_host, parsed.port or 80
                    upstream_reader, upstream_writer = await asyncio.open_connection(upstream_host, upstream_port)
                    origin = (parsed.path or "/") + (("?" + parsed.query) if parsed.query else "")
                    outgoing = (f"{method} {origin} HTTP/1.1\r\n" + "\r\n".join(headers) + "\r\n\r\n").encode("iso-8859-1")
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
