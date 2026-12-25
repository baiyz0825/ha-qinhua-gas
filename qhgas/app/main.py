from __future__ import annotations

import asyncio
import json
import logging
import os
import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web

from .api import AuthenticationError, QhgasClient, with_backoff
from .mqtt import MqttPublisher
from .proxy import OPENID_RE, CaptureProxy
from .redact import mask_card, mask_openid, redact
from .state import AddonState, SessionState
from .ui import HTML

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("qhgas")
DATA = Path("/data")
TZ_CN = timezone(timedelta(hours=8))
ADDON_VERSION = "0.1.0"


def normalize_openid(raw: str) -> str:
    text = raw.strip()
    if "openid=" in text:
        text = text.rsplit("openid=", 1)[-1].split("&", 1)[0].split("#", 1)[0].strip()
    return text


def parse_cn_timestamp(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    text = raw.strip()
    if text.endswith(".0"):
        text = text[:-2]
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=TZ_CN).isoformat()
        except ValueError:
            continue
    return None


class Service:
    def __init__(
        self,
        *,
        data_dir: Path = DATA,
        base_url: str | None = None,
        supervisor_url: str = "http://supervisor",
        mqtt_config: dict[str, Any] | None = None,
        client_factory: Callable[[str], QhgasClient] | None = None,
        proxy_port: int = 8899,
        proxy_timeout: int = 600,
    ) -> None:
        self.data_dir = data_dir
        self.config_path = data_dir / "config.json"
        self.options_path = data_dir / "options.json"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.base_url = base_url
        self.supervisor_url = supervisor_url.rstrip("/")
        self._explicit_mqtt_config = mqtt_config
        self._client_factory = client_factory
        self.proxy_port = proxy_port
        self.proxy_timeout = proxy_timeout

        self.config = self._load()
        self._sync_addon_options()
        self.state = AddonState()
        self.proxy: CaptureProxy | None = None
        self.proxy_state = "idle"
        self.last_log: list[str] = []
        self.last_refresh: str | None = None
        self.lan_host: str | None = None
        self.card_summaries: dict[str, dict[str, Any]] = {}
        self.refresh_lock = asyncio.Lock()
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        self.mqtt = MqttPublisher(self._local_mqtt_config(), on_refresh=self.refresh, loop=loop)

    def _load(self) -> dict[str, Any]:
        default: dict[str, Any] = {
            "openid": "",
            "poll_minutes": 60,
            "selected_card": "",
            "only_selected_card": False,
            "cards": [],
        }
        try:
            loaded = json.loads(self.config_path.read_text())
            if isinstance(loaded, dict):
                default.update(loaded)
        except (OSError, json.JSONDecodeError):
            pass
        return default

    def _save(self) -> None:
        self.config_path.write_text(json.dumps(self.config, ensure_ascii=False))
        os.chmod(self.config_path, 0o600)

    def _sync_addon_options(self) -> None:
        try:
            opts = json.loads(self.options_path.read_text())
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(opts, dict):
            return
        changed = False
        raw_openid = str(opts.get("openid") or "").strip()
        if raw_openid and raw_openid != self.config.get("_synced_option_openid"):
            candidate = normalize_openid(raw_openid)
            if OPENID_RE.fullmatch(candidate):
                self.config["openid"] = candidate
                self.config["_synced_option_openid"] = raw_openid
                changed = True
        if "poll_minutes" in opts and not self.config.get("_poll_overridden"):
            try:
                self.config["poll_minutes"] = max(30, min(1440, int(opts["poll_minutes"])))
                changed = True
            except (TypeError, ValueError):
                pass
        if changed:
            self._save()

    def _local_mqtt_config(self) -> dict[str, Any]:
        if self._explicit_mqtt_config is not None:
            return self._explicit_mqtt_config
        for candidate in (Path("/run/services/mqtt/config.json"),):
            try:
                data = json.loads(candidate.read_text())
                if isinstance(data, dict) and data.get("host"):
                    return data
            except (OSError, json.JSONDecodeError):
                continue
        if os.getenv("MQTT_HOST"):
            return {
                "host": os.getenv("MQTT_HOST"),
                "port": int(os.getenv("MQTT_PORT", "1883")),
                "username": os.getenv("MQTT_USERNAME", ""),
                "password": os.getenv("MQTT_PASSWORD", ""),
            }
        return {}

    async def init_supervisor(self) -> None:
        try:
            self.mqtt.loop = asyncio.get_running_loop()
        except RuntimeError:
            pass
        token = os.getenv("SUPERVISOR_TOKEN")
        if token:
            headers = {"Authorization": f"Bearer {token}"}
            try:
                async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
                    if not self.mqtt.available():
                        async with http.get(f"{self.supervisor_url}/services/mqtt", headers=headers) as resp:
                            if resp.status == 200:
                                payload = await resp.json(content_type=None)
                                data = payload.get("data") if isinstance(payload, dict) else None
                                if isinstance(data, dict) and data.get("host"):
                                    self.mqtt.configure(data)
                    async with http.get(f"{self.supervisor_url}/network/info", headers=headers) as resp:
                        if resp.status == 200:
                            net = await resp.json(content_type=None)
                            ifaces = ((net.get("data") or {}).get("interfaces") or []) if isinstance(net, dict) else []
                            for iface in ifaces:
                                addrs = ((iface.get("ipv4") or {}).get("address") or []) if isinstance(iface, dict) else []
                                if iface.get("primary") and addrs:
                                    self.lan_host = str(addrs[0]).split("/", 1)[0]
                                    break
            except Exception as exc:
                self._log(f"Supervisor 服务探测失败：{redact(exc)}")
        self.mqtt.start()

    def _log(self, message: str) -> None:
        ts = datetime.now(TZ_CN).strftime("%H:%M:%S")
        self.last_log.append(f"[{ts}] {redact(message)}")
        self.last_log = self.last_log[-50:]
        LOG.info("%s", redact(message))

    def _make_client(self, openid: str) -> QhgasClient:
        if self._client_factory:
            return self._client_factory(openid)
        if self.base_url:
            return QhgasClient(openid, base_url=self.base_url)
        return QhgasClient(openid)

    async def notification(self, expired: bool) -> None:
        token = os.getenv("SUPERVISOR_TOKEN")
        if not token:
            return
        service = "persistent_notification/create" if expired else "persistent_notification/dismiss"
        data: dict[str, Any] = {"notification_id": "qhgas_session_expired"}
        if expired:
            data |= {"title": "秦华燃气授权已过期", "message": "请在 Qinhua Gas 加载项页面重新授权。"}
        headers = {"Authorization": f"Bearer {token}"}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as http:
                await http.post(f"{self.supervisor_url}/core/api/services/{service}", json=data, headers=headers)
                if expired:
                    await http.post(f"{self.supervisor_url}/core/api/events/qhgas_session_expired", json={"source": "qhgas_addon"}, headers=headers)
        except Exception as exc:
            self._log(f"通知 HA Core 失败：{redact(exc)}")

    async def set_openid(self, openid: str) -> bool:
        candidate = normalize_openid(openid)
        if not OPENID_RE.fullmatch(candidate):
            return False
        try:
            async with self._make_client(candidate) as client:
                await client.authenticate()
        except Exception as exc:
            self._log(f"openid 验证失败：{redact(exc)}")
            return False
        self.config["openid"] = candidate
        self._save()
        self._log(f"已保存并验证 openid（{mask_openid(candidate)}）")
        asyncio.create_task(self.refresh())
        return True

    async def reauth(self) -> tuple[bool, str]:
        openid = str(self.config.get("openid") or "")
        if not OPENID_RE.fullmatch(openid):
            return False, "尚未保存有效 openid，请先抓取或手动输入。"
        try:
            async with self._make_client(openid) as client:
                await client.authenticate()
        except AuthenticationError:
            self.state.expired("reauth failed")
            for item in self.config.get("cards", []):
                if isinstance(item, dict) and item.get("id"):
                    self.mqtt.publish_expired(str(item["id"]))
            await self.notification(True)
            self._log("重新授权失败：openid 可能已失效")
            return False, "重新授权失败：请使用手机代理向导或粘贴新微网厅链接重新授权。"
        except Exception as exc:
            self._log(f"重新授权遇到临时错误：{redact(exc)}")
            return False, f"重新授权请求异常：{redact(exc)}"
        await self.refresh()
        return True, "重新授权并刷新成功。"

    async def refresh(self) -> None:
        openid = str(self.config.get("openid") or "")
        if not openid:
            return
        async with self.refresh_lock:
            try:
                async with self._make_client(openid) as client:
                    cards = await with_backoff(client.snapshot)
                discovered: list[dict[str, str]] = []
                only_sel = bool(self.config.get("only_selected_card"))
                selected = str(self.config.get("selected_card") or "")
                for entry in cards:
                    card, balance = entry["card"], entry["balance"]
                    raw_card = str(card.get("cardId", "unknown"))
                    ident = raw_card[-8:]
                    label = mask_card(raw_card)
                    entity_state = self._entity_state(
                        balance,
                        entry.get("meter"),
                        entry.get("this_month"),
                        entry.get("last_month"),
                        entry.get("payments"),
                    )
                    discovered.append({"id": ident, "label": label})
                    self.card_summaries[ident] = entity_state
                    if not only_sel or not selected or ident == selected:
                        self.mqtt.publish_discovery(ident, label)
                        self.mqtt.publish_state(ident, entity_state)
                    else:
                        self.mqtt.publish_offline(ident)
                if discovered:
                    self.config["cards"] = discovered
                    if not selected or not any(c["id"] == selected for c in discovered):
                        self.config["selected_card"] = discovered[0]["id"]
                    self._save()
                was_expired = self.state.session is SessionState.EXPIRED
                self.state.recovered()
                if was_expired:
                    await self.notification(False)
                self.last_refresh = datetime.now(TZ_CN).strftime("%Y-%m-%d %H:%M:%S")
                self._log(f"刷新成功（{len(discovered)} 张卡）")
            except AuthenticationError:
                self.state.expired()
                for item in self.config.get("cards", []):
                    if isinstance(item, dict) and item.get("id"):
                        self.mqtt.publish_expired(str(item["id"]))
                await self.notification(True)
                self._log("认证失败：需要重新授权")
            except Exception as exc:
                self._log(f"刷新失败：{redact(exc)}")

    @staticmethod
    def _gas_total(rows: object) -> float | None:
        if not isinstance(rows, list):
            return None
        values = []
        for row in rows:
            if isinstance(row, dict):
                try:
                    values.append(float(row.get("f_gas", 0)))
                except (TypeError, ValueError):
                    continue
        return round(sum(values), 3)

    def _entity_state(
        self, balance: dict[str, Any], meter: object, this_month: object, last_month: object, payments: object
    ) -> dict[str, Any]:
        item: dict[str, Any] = {**balance, "session_expired": False}
        meter_rows = [r for r in meter if isinstance(r, dict)] if isinstance(meter, list) else []
        if meter_rows:
            meter_rows.sort(key=lambda r: str(r.get("f_hand_date", "")), reverse=True)
            latest = meter_rows[0]
            base = latest.get("f_meter_base")
            item["total_gas"] = base if base is not None else latest.get("f_tablebase")
        item["monthly_gas"] = self._gas_total(this_month)
        item["last_month_gas"] = self._gas_total(last_month)
        pay_rows = [r for r in payments if isinstance(r, dict)] if isinstance(payments, list) else []
        if pay_rows:
            pay_rows.sort(key=lambda r: str(r.get("orderDate", "")), reverse=True)
            item["last_payment"] = pay_rows[0].get("orderMoney")
            item["last_payment_time"] = parse_cn_timestamp(pay_rows[0].get("orderDate"))
        item["updated"] = datetime.now(UTC).isoformat()
        return item

    def _on_proxy_closed(self, reason: str) -> None:
        self.proxy = None
        self.proxy_state = reason
        self._log(f"临时代理已关闭（原因：{reason}）")

    def _proxy_host(self, request: web.Request) -> str:
        if self.lan_host:
            return f"{self.lan_host}:{self.proxy_port}"
        fwd = request.headers.get("X-Forwarded-Host") or request.host or ""
        host_only = fwd.split(",", 1)[0].strip().split(":", 1)[0]
        if host_only and host_only not in {"127.0.0.1", "localhost"}:
            return f"{host_only}:{self.proxy_port}"
        return f"{os.getenv('HOSTNAME', 'HA 主机')}:{self.proxy_port}"

    async def scheduled(self) -> None:
        while True:
            await self.refresh()
            minutes = max(30, int(self.config.get("poll_minutes", 60)))
            await asyncio.sleep(minutes * 60 + random.randint(0, 300))


def make_app(service: Service) -> web.Application:
    app = web.Application()

    async def response(data: dict[str, Any], status_code: int = 200) -> web.Response:
        return web.json_response(data, status=status_code)

    async def status(request: web.Request) -> web.Response:
        only_sel = bool(service.config.get("only_selected_card"))
        selected = str(service.config.get("selected_card") or "")
        cards_out: list[dict[str, Any]] = []
        for item in service.config.get("cards", []):
            if not isinstance(item, dict) or not item.get("id"):
                continue
            cid = str(item["id"])
            cards_out.append(
                {
                    "id": cid,
                    "label": str(item.get("label") or mask_card(cid)),
                    "enabled": (not only_sel) or (not selected) or cid == selected,
                    "summary": service.card_summaries.get(cid),
                }
            )
        mqtt_target = (
            f"{service.mqtt.config.get('host')}:{service.mqtt.config.get('port', 1883)}"
            if service.mqtt.available()
            else ""
        )
        return await response(
            {
                "authorized": bool(service.config.get("openid")),
                "openid": mask_openid(str(service.config.get("openid") or "")),
                "poll_minutes": service.config.get("poll_minutes", 60),
                "mqtt": service.mqtt.available(),
                "mqtt_connected": service.mqtt.connected,
                "mqtt_target": mqtt_target,
                "session": service.state.session.value,
                "last_refresh": service.last_refresh,
                "proxy": service._proxy_host(request),
                "proxy_active": bool(service.proxy and service.proxy.active),
                "proxy_remaining": service.proxy.remaining_seconds if service.proxy else 0,
                "proxy_state": service.proxy_state,
                "selected_card": selected,
                "only_selected_card": only_sel,
                "cards": cards_out,
            }
        )

    async def capture(_: web.Request) -> web.Response:
        if service.proxy and service.proxy.active:
            return await response({"message": "抓取已在进行中；请继续手机操作。"})

        async def found(value: str) -> bool:
            return await service.set_openid(value)

        service.proxy_state = "listening"
        service.proxy = CaptureProxy(
            found,
            port=service.proxy_port,
            timeout=service.proxy_timeout,
            on_close=service._on_proxy_closed,
        )
        await service.proxy.start()
        return await response({"message": "临时代理已启动；请在 iPhone 完成微信微网厅访问。成功或 10 分钟后会自动关闭。"})

    async def capture_stop(_: web.Request) -> web.Response:
        if not service.proxy:
            return await response({"message": "临时代理未在运行。"})
        await service.proxy.close("stopped")
        return await response({"message": "临时代理已手动关闭。"})

    async def openid(request: web.Request) -> web.Response:
        body = await request.json()
        okay = await service.set_openid(str(body.get("openid", "")))
        return await response({"ok": okay, "message": "已保存并验证。" if okay else "验证失败：请检查链接/openid 或网络。"})

    async def reauth(_: web.Request) -> web.Response:
        okay, message = await service.reauth()
        return await response({"ok": okay, "message": message})

    async def settings(request: web.Request) -> web.Response:
        body = await request.json()
        if "poll_minutes" in body:
            value = max(30, min(1440, int(body.get("poll_minutes", 60))))
            service.config["poll_minutes"] = value
            service.config["_poll_overridden"] = True
        if "selected_card" in body:
            service.config["selected_card"] = str(body.get("selected_card") or "")
        if "only_selected_card" in body:
            service.config["only_selected_card"] = bool(body.get("only_selected_card"))
        service._save()
        if "only_selected_card" in body or "selected_card" in body:
            asyncio.create_task(service.refresh())
        return await response({"message": "设置已保存。"})

    async def refresh(_: web.Request) -> web.Response:
        asyncio.create_task(service.refresh())
        return await response({"message": "刷新已开始。"})

    async def logs(_: web.Request) -> web.Response:
        return await response({"logs": [redact(x) for x in service.last_log]})

    async def diagnostics(_: web.Request) -> web.Response:
        safe_cards = [
            {"id": str(c.get("id", ""))[-4:], "label": str(c.get("label", ""))}
            for c in service.config.get("cards", [])
            if isinstance(c, dict)
        ]
        return await response(
            {
                "version": ADDON_VERSION,
                "authorized": bool(service.config.get("openid")),
                "openid": mask_openid(str(service.config.get("openid") or "")),
                "session": service.state.session.value,
                "last_error": redact(service.state.last_error) if service.state.last_error else None,
                "mqtt": service.mqtt.available(),
                "mqtt_connected": service.mqtt.connected,
                "poll_minutes": service.config.get("poll_minutes", 60),
                "only_selected_card": bool(service.config.get("only_selected_card")),
                "cards": safe_cards,
                "last_refresh": service.last_refresh,
                "logs": [redact(x) for x in service.last_log],
            }
        )

    async def index(_: web.Request) -> web.Response:
        return web.Response(text=HTML, content_type="text/html")

    app.router.add_get("/", index)
    app.router.add_get("/api/status", status)
    app.router.add_post("/api/capture", capture)
    app.router.add_post("/api/capture/stop", capture_stop)
    app.router.add_post("/api/openid", openid)
    app.router.add_post("/api/reauth", reauth)
    app.router.add_post("/api/settings", settings)
    app.router.add_post("/api/refresh", refresh)
    app.router.add_get("/api/logs", logs)
    app.router.add_get("/api/diagnostics", diagnostics)
    return app


async def run() -> None:
    service = Service()
    await service.init_supervisor()
    asyncio.create_task(service.scheduled())
    runner = web.AppRunner(make_app(service))
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", 8099)
    await site.start()
    try:
        await asyncio.Event().wait()
    finally:
        service.mqtt.stop()
        if service.proxy:
            await service.proxy.close("shutdown")
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run())
