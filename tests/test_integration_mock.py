from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

sys.path.insert(0, "qhgas")

from app.api import AuthenticationError, QhgasClient
from app.main import Service, make_app
from app.protocol import UA, compact, token_s
from app.proxy import CaptureProxy

from tests.fixtures import (
    MOCK_BALANCE,
    MOCK_CARDS,
    MOCK_METER,
    MOCK_OPENID,
    MOCK_PAYMENTS,
    MOCK_USAGE,
)


class MockQinhuaServer:
    def __init__(self) -> None:
        self.private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        self.public_b64 = base64.b64encode(
            self.private_key.public_key().public_bytes(
                serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
            )
        ).decode()
        self.jwt = "m" * 64
        self.auth_calls = 0
        self.force_401_once = False
        self.force_401_always = False
        self.fail_auth = False

    def make_app(self) -> web.Application:
        app = web.Application()
        app.router.add_post("/rs/auth", self._auth)
        app.router.add_post("/rs/WX/{endpoint}", self._wx)
        return app

    async def _auth(self, request: web.Request) -> web.Response:
        self.auth_calls += 1
        body = await request.json()
        if self.fail_auth or body.get("openid") != MOCK_OPENID:
            return web.json_response({"code": 401, "success": False}, status=200)
        return web.json_response(
            {
                "code": 200,
                "success": True,
                "openid": MOCK_OPENID,
                "token": self.jwt,
                "session": {"encryptedSession": "mock", "publicKey": self.public_b64},
            }
        )

    async def _wx(self, request: web.Request) -> web.Response:
        if self.force_401_always:
            return web.Response(status=401, text="unauthorized")
        if self.force_401_once:
            self.force_401_once = False
            return web.Response(status=401, text="expired")

        if request.headers.get("Authorization") != f"Bearer {self.jwt}":
            return web.Response(status=401, text="bad jwt")
        if request.headers.get("token") != MOCK_OPENID:
            return web.Response(status=400, text="bad token")

        ukey_raw = self.private_key.decrypt(
            base64.b64decode(request.headers["ukey"]),
            padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None),
        ).decode()
        key_hex, _ts, nonce_hex, sig = ukey_raw.split("|")
        assert len(nonce_hex) == 32
        expected_sig = hashlib.sha256(f"POST\n{request.path}\n{UA}\n{self.jwt}".encode()).hexdigest()
        assert sig == expected_sig

        key = bytes.fromhex(key_hex)
        body = await request.json()
        iv_b64, sealed_b64 = body["encrypted"].split(":", 1)
        plain = json.loads(AESGCM(key).decrypt(base64.b64decode(iv_b64), base64.b64decode(sealed_b64), None))
        assert plain["tokenS"] == token_s(plain["data"])

        ep = request.match_info["endpoint"]
        payload = plain["data"]
        if ep == "userCard":
            resp_data: Any = MOCK_CARDS
        elif ep == "getLastBalance":
            resp_data = MOCK_BALANCE[payload["cardId"]]
        elif ep == "meterRead":
            assert isinstance(payload["nowPrice"], (str, int, float))
            resp_data = MOCK_METER[payload["cardId"]]
        elif ep == "getFulseAnalysis":
            resp_data = MOCK_USAGE[(payload["f_card_id"], payload["dateType"])]
        elif ep == "searchSellgas":
            resp_data = MOCK_PAYMENTS[payload["cardId"]]
        else:
            return web.Response(status=404)

        iv = b"123456789012"
        sealed = AESGCM(key).encrypt(iv, compact(resp_data).encode(), None)
        return web.Response(text=f"{base64.b64encode(iv).decode()}:{base64.b64encode(sealed).decode()}")


class FakeMqtt:
    def __init__(self) -> None:
        self.started = False
        self.discovered: list[tuple[str, str]] = []
        self.states: dict[str, dict[str, Any]] = {}
        self.expired: list[str] = []
        self.offline: list[str] = []
        self.config: dict[str, Any] = {}
        self.connected = False
        self.loop = None

    def available(self) -> bool:
        return bool(self.config.get("host"))

    def configure(self, config: dict[str, Any]) -> None:
        self.config = config

    def start(self) -> None:
        if self.available():
            self.started = True
            self.connected = True

    def stop(self) -> None:
        self.connected = False

    def publish_discovery(self, device_id: str, label: str) -> None:
        self.discovered.append((device_id, label))

    def publish_state(self, device_id: str, state: dict[str, Any]) -> None:
        self.states[device_id] = state

    def publish_expired(self, device_id: str) -> None:
        self.expired.append(device_id)

    def publish_offline(self, device_id: str) -> None:
        self.offline.append(device_id)


async def test_client_snapshot_and_401_retry_and_expiry() -> None:
    mock = MockQinhuaServer()
    server = TestServer(mock.make_app())
    await server.start_server()
    try:
        base = str(server.make_url("")).rstrip("/")
        async with QhgasClient(MOCK_OPENID, base_url=base) as client:
            mock.force_401_once = True
            snap = await client.snapshot()
            assert len(snap) == 2
            assert mock.auth_calls == 2

            mock.force_401_always = True
            try:
                await client.snapshot()
                raise AssertionError("expected AuthenticationError")
            except AuthenticationError:
                pass
            assert mock.auth_calls == 3
    finally:
        await server.close()


async def test_service_supervisor_expiry_recovery_and_ingress_api(tmp_path: Path, monkeypatch: Any) -> None:
    mock = MockQinhuaServer()
    qinhua_srv = TestServer(mock.make_app())
    await qinhua_srv.start_server()

    sup_calls: list[tuple[str, Any]] = []
    sup_app = web.Application()

    async def sup_mqtt(_: web.Request) -> web.Response:
        return web.json_response({"result": "ok", "data": {"host": "core-mosquitto", "port": 1883}})

    async def sup_net(_: web.Request) -> web.Response:
        return web.json_response({"result": "ok", "data": {"interfaces": [{"primary": True, "ipv4": {"address": ["192.0.2.10/24"]}}]}})

    sup_app.router.add_get("/services/mqtt", sup_mqtt)
    sup_app.router.add_get("/network/info", sup_net)

    async def core_post(req: web.Request) -> web.Response:
        sup_calls.append((req.path, await req.json()))
        return web.json_response({"result": "ok"})

    sup_app.router.add_post("/core/api/services/persistent_notification/create", core_post)
    sup_app.router.add_post("/core/api/services/persistent_notification/dismiss", core_post)
    sup_app.router.add_post("/core/api/events/qhgas_session_expired", core_post)

    sup_srv = TestServer(sup_app)
    await sup_srv.start_server()
    monkeypatch.setenv("SUPERVISOR_TOKEN", "mock-supervisor-token")

    (tmp_path / "options.json").write_text(json.dumps({"openid": MOCK_OPENID, "poll_minutes": 45}))
    service = Service(
        data_dir=tmp_path,
        base_url=str(qinhua_srv.make_url("")).rstrip("/"),
        supervisor_url=str(sup_srv.make_url("")).rstrip("/"),
    )
    fake_mqtt = FakeMqtt()
    service.mqtt = fake_mqtt  # type: ignore[assignment]

    client = TestClient(TestServer(make_app(service)))
    await client.start_server()
    try:
        await service.init_supervisor()
        assert fake_mqtt.started and service.lan_host == "192.0.2.10"
        assert service.config["poll_minutes"] == 45

        await service.refresh()
        assert len(fake_mqtt.states) == 2
        assert fake_mqtt.states["00000001"]["total_gas"] == 512.4
        assert fake_mqtt.states["00000001"]["monthly_gas"] == 3.75
        assert fake_mqtt.states["00000001"]["last_payment"] == 200
        assert fake_mqtt.states["00000001"]["last_payment_time"] == "2026-12-10T14:20:30+08:00"

        # Card selection filters published card
        resp = await client.post("/api/settings", json={"selected_card": "00000002", "only_selected_card": True})
        assert resp.status == 200
        await asyncio.sleep(0.1)
        assert "00000001" in fake_mqtt.offline

        # Persistent 401 -> expired state + notification + event
        mock.force_401_always = True
        await service.refresh()
        assert service.state.session.value == "expired"
        assert "00000001" in fake_mqtt.expired
        assert any(p.endswith("persistent_notification/create") for p, _ in sup_calls)
        assert any(p.endswith("events/qhgas_session_expired") for p, _ in sup_calls)

        # Recovery -> dismisses notification
        mock.force_401_always = False
        resp = await client.post("/api/reauth")
        assert resp.status == 200 and (await resp.json())["ok"] is True
        assert service.state.session.value == "recovered"
        assert any(p.endswith("persistent_notification/dismiss") for p, _ in sup_calls)

        # Ingress UI & sanitized diagnostics
        html_resp = await client.get("/")
        assert html_resp.status == 200
        assert "秦华燃气" in await html_resp.text()

        status_data = await (await client.get("/api/status")).json()
        assert status_data["proxy"] == "192.0.2.10:8899"
        assert MOCK_OPENID not in json.dumps(status_data)

        diag_data = await (await client.get("/api/diagnostics")).json()
        assert MOCK_OPENID not in json.dumps(diag_data)
        assert "0000000001" not in json.dumps(diag_data)
    finally:
        await client.close()
        await qinhua_srv.close()
        await sup_srv.close()


async def test_capture_proxy_capture_relay_and_tunnel() -> None:
    upstream_app = web.Application()

    async def hello(_: web.Request) -> web.Response:
        return web.Response(text="plain-ok")

    upstream_app.router.add_get("/hello", hello)
    upstream_srv = TestServer(upstream_app)
    await upstream_srv.start_server()

    captured: list[str] = []
    closed_reasons: list[str] = []

    async def on_openid(value: str) -> bool:
        captured.append(value)
        return True

    proxy = CaptureProxy(
        on_openid,
        host="127.0.0.1",
        port=0,
        timeout=30,
        on_close=closed_reasons.append,
    )
    await proxy.start()
    try:
        proxy_url = f"http://127.0.0.1:{proxy.port}"
        # 1. Non-qhgas HTTP traffic is transparently relayed without closing proxy
        async with aiohttp.ClientSession() as sess:
            async with sess.get(f"http://127.0.0.1:{upstream_srv.port}/hello", proxy=proxy_url) as r:
                assert r.status == 200
                assert await r.text() == "plain-ok"
        assert proxy.active and not captured

        # 2. CONNECT blind tunnel relays TCP bytes without decryption
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
        writer.write(f"CONNECT 127.0.0.1:{upstream_srv.port} HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".encode())
        await writer.drain()
        line = await reader.readline()
        assert b"200" in line
        await reader.readline()
        writer.write(b"GET /hello HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
        await writer.drain()
        tunneled = await reader.read()
        assert b"plain-ok" in tunneled
        writer.close()
        await writer.wait_closed()
        assert proxy.active

        # 3. Target qhgas.com GET /index.html?openid=... captures openid and closes proxy
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy.port)
        writer.write(
            f"GET http://wkf.qhgas.com/index.html?openid={MOCK_OPENID} HTTP/1.1\r\n"
            "Host: wkf.qhgas.com\r\n\r\n".encode()
        )
        await writer.drain()
        reply = await reader.read()
        assert b"200 OK" in reply and "关闭".encode() in reply
        writer.close()
        await writer.wait_closed()
        await asyncio.sleep(0.05)
        assert captured == [MOCK_OPENID]
        assert not proxy.active
        assert closed_reasons == ["captured"]
    finally:
        await proxy.close("cleanup")
        await upstream_srv.close()


async def test_capture_proxy_timeout_auto_closes() -> None:
    closed: list[str] = []

    async def noop(_: str) -> bool:
        return False

    proxy = CaptureProxy(noop, host="127.0.0.1", port=0, timeout=0.05, on_close=closed.append)
    await proxy.start()
    await asyncio.sleep(0.15)
    assert not proxy.active
    assert closed == ["timeout"]
