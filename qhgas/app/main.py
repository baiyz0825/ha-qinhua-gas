from __future__ import annotations

import asyncio
import json
import logging
import os
import random
from pathlib import Path
from typing import Any

import aiohttp
from aiohttp import web

from .api import AuthenticationError, QhgasClient, with_backoff
from .mqtt import MqttPublisher
from .proxy import OPENID_RE, CaptureProxy
from .redact import mask_openid, redact
from .state import AddonState

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("qhgas")
DATA = Path("/data")
CONFIG = DATA / "config.json"

HTML = """<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>秦华燃气</title><style>body{font:16px system-ui;margin:auto;max-width:760px;background:#f4f7fb;color:#182237;padding:24px}.card{background:white;border-radius:16px;padding:20px;margin:14px 0;box-shadow:0 3px 14px #15244612}button{background:#1666d8;color:#fff;border:0;border-radius:9px;padding:10px 14px;margin:4px}input,select{padding:10px;border:1px solid #ced7e5;border-radius:8px;width:95%}.muted{color:#64748b}.ok{color:#16803c}.warn{color:#b45309}code{background:#eef3fa;padding:2px 4px}</style><h1>⛽ 秦华燃气</h1><p class=muted>仅限本人账号的只读查询；不会控制阀门、写表或缴费。</p><div class=card><h2>状态总览</h2><div id=status>正在读取…</div><button onclick='refreshNow()'>立即刷新</button></div><div class=card><h2>授权向导</h2><p>推荐在 iPhone 上设置 Wi‑Fi 代理为 <code id=proxy>HA 主机:8899</code>，随后微信打开「西安秦华燃气」公众号的微网厅。</p><button onclick='capture()'>开始抓取（10 分钟）</button><p id=capture class=muted>代理仅解析 qhgas.com 的明文 HTTP <code>/index.html?openid=…</code>；HTTPS 不解密也不记录。成功后请在 iPhone 手动关闭 Wi‑Fi 代理。</p><hr><p>或粘贴微网厅链接 / openid：</p><input id=openid placeholder='仅保存在 add-on 私有 /data'><button onclick='save()'>保存并验证</button></div><div class=card><h2>轮询与诊断</h2><label>轮询间隔（分钟，最低 30）</label><input id=poll type=number min=30 value=60><button onclick='poll()'>保存间隔</button><button onclick='logs()'>查看脱敏日志</button><button onclick='diagnostics()'>导出脱敏诊断</button><pre id=out></pre></div><script>async function api(p,o={}){let r=await fetch('./api/'+p,{headers:{'content-type':'application/json'},...o});return r.json()}async function load(){let x=await api('status');status.innerHTML=`<b class=${x.authorized?'ok':'warn'}>${x.authorized?'已授权':'尚未授权'}</b><br>账户：${x.openid||'—'}<br>MQTT：${x.mqtt?'可用':'未发现（请安装并启动 MQTT）'}<br>会话：${x.session}`;poll.value=x.poll_minutes;proxy.textContent=x.proxy}async function capture(){capture.textContent=(await api('capture',{method:'POST'})).message}async function save(){out.textContent=(await api('openid',{method:'POST',body:JSON.stringify({openid:openid.value})})).message;load()}async function poll(){out.textContent=(await api('settings',{method:'POST',body:JSON.stringify({poll_minutes:+poll.value})})).message}async function refreshNow(){out.textContent=(await api('refresh',{method:'POST'})).message}async function logs(){out.textContent=JSON.stringify(await api('logs'),null,2)}async function diagnostics(){out.textContent=JSON.stringify(await api('diagnostics'),null,2)}load()</script>"""


class Service:
    def __init__(self) -> None:
        DATA.mkdir(parents=True, exist_ok=True)
        self.config = self._load()
        self.state, self.proxy, self.last_log = AddonState(), None, []
        self.mqtt = MqttPublisher(self._mqtt_config())
        self.refresh_lock = asyncio.Lock()

    def _load(self) -> dict[str, Any]:
        try: return json.loads(CONFIG.read_text())
        except (OSError, json.JSONDecodeError): return {"openid": "", "poll_minutes": 60}

    def _save(self) -> None:
        CONFIG.write_text(json.dumps(self.config)); os.chmod(CONFIG, 0o600)

    def _mqtt_config(self) -> dict[str, Any]:
        try: return json.loads(Path("/run/services/mqtt/config.json").read_text())
        except (OSError, json.JSONDecodeError): return {}

    async def notification(self, expired: bool) -> None:
        token = os.getenv("SUPERVISOR_TOKEN")
        if not token: return
        service = "persistent_notification.create" if expired else "persistent_notification.dismiss"
        data = {"notification_id": "qhgas_session_expired"}
        if expired: data |= {"title": "秦华燃气授权已过期", "message": "请在 Qinhua Gas add-on 中重新授权。"}
        headers = {"Authorization": f"Bearer {token}"}
        async with aiohttp.ClientSession() as http:
            await http.post(f"http://supervisor/core/api/services/{service}", json=data, headers=headers)
            if expired: await http.post("http://supervisor/core/api/events/qhgas_session_expired", json={"source": "qhgas_addon"}, headers=headers)

    async def set_openid(self, openid: str) -> bool:
        openid = openid.rsplit("openid=", 1)[-1].split("&", 1)[0]
        if not OPENID_RE.fullmatch(openid): return False
        self.config["openid"] = openid; self._save()
        try:
            async with QhgasClient(openid) as client: await client.authenticate()
        except Exception:
            self.config["openid"] = ""; self._save(); return False
        asyncio.create_task(self.refresh())
        return True

    async def refresh(self) -> None:
        if not self.config.get("openid"): return
        async with self.refresh_lock:
            try:
                async with QhgasClient(self.config["openid"]) as client:
                    cards = await with_backoff(client.snapshot)
                for entry in cards:
                    card, balance = entry["card"], entry["balance"]
                    ident = str(card.get("cardId", "unknown"))[-8:]
                    self.mqtt.publish_discovery(ident, f"尾号 {ident}")
                    self.mqtt.publish_state(
                        ident, self._entity_state(balance, entry.get("meter"), entry.get("this_month"),
                                                  entry.get("last_month"), entry.get("payments"))
                    )
                if self.state.session.value == "expired": await self.notification(False)
                self.state.recovered(); self.last_log.append("刷新成功")
            except AuthenticationError:
                self.state.expired(); self.last_log.append("认证失败：需要重新授权")
                await self.notification(True)
            except Exception as exc:
                self.last_log.append(f"刷新失败：{redact(exc)}")
            self.last_log = self.last_log[-30:]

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
        return round(sum(values), 3) if values else None

    def _entity_state(
        self, balance: dict[str, Any], meter: object, this_month: object, last_month: object, payments: object
    ) -> dict[str, Any]:
        item: dict[str, Any] = {**balance, "session_expired": False}
        if isinstance(meter, list) and meter and isinstance(meter[0], dict):
            item["total_gas"] = meter[0].get("f_meter_base") or meter[0].get("f_tablebase")
        item["monthly_gas"] = self._gas_total(this_month)
        item["last_month_gas"] = self._gas_total(last_month)
        if isinstance(payments, list) and payments and isinstance(payments[0], dict):
            item["last_payment"] = payments[0].get("orderMoney")
            item["last_payment_time"] = payments[0].get("orderDate")
        item["updated"] = __import__("datetime").datetime.now(__import__("datetime").UTC).isoformat()
        return item

    async def scheduled(self) -> None:
        while True:
            await self.refresh()
            minutes = max(30, int(self.config.get("poll_minutes", 60)))
            await asyncio.sleep(minutes * 60 + random.randint(0, 300))


def make_app(service: Service) -> web.Application:
    app = web.Application()
    async def response(data: dict[str, Any]) -> web.Response: return web.json_response(data)
    async def status(_: web.Request) -> web.Response:
        return await response({"authorized": bool(service.config.get("openid")), "openid": mask_openid(service.config.get("openid", "")), "poll_minutes": service.config.get("poll_minutes", 60), "mqtt": service.mqtt.available(), "session": service.state.session.value, "proxy": os.getenv("HOSTNAME", "HA 主机") + ":8899"})
    async def capture(_: web.Request) -> web.Response:
        if service.proxy: return await response({"message": "抓取已在进行中；请继续手机操作。"})
        async def found(value: str) -> bool:
            okay = await service.set_openid(value)
            return okay
        service.proxy = CaptureProxy(found); await service.proxy.start()
        return await response({"message": "临时代理已启动；请在 iPhone 完成微信微网厅访问。成功或 10 分钟后会自动关闭。"})
    async def openid(request: web.Request) -> web.Response:
        body = await request.json(); okay = await service.set_openid(str(body.get("openid", "")))
        return await response({"message": "已保存并验证。" if okay else "验证失败：请检查链接/openid 或网络。"})
    async def settings(request: web.Request) -> web.Response:
        value = max(30, int((await request.json()).get("poll_minutes", 60))); service.config["poll_minutes"] = value; service._save()
        return await response({"message": "轮询间隔已保存。"})
    async def refresh(_: web.Request) -> web.Response: asyncio.create_task(service.refresh()); return await response({"message": "刷新已开始。"})
    async def logs(_: web.Request) -> web.Response: return await response({"logs": [redact(x) for x in service.last_log]})
    async def diagnostics(_: web.Request) -> web.Response: return await response({"authorized": bool(service.config.get("openid")), "session": service.state.session.value, "mqtt": service.mqtt.available(), "logs": [redact(x) for x in service.last_log]})
    app.router.add_get("/", lambda _: web.Response(text=HTML, content_type="text/html"))
    app.router.add_get("/api/status", status); app.router.add_post("/api/capture", capture); app.router.add_post("/api/openid", openid); app.router.add_post("/api/settings", settings); app.router.add_post("/api/refresh", refresh); app.router.add_get("/api/logs", logs); app.router.add_get("/api/diagnostics", diagnostics)
    return app


async def run() -> None:
    service = Service()
    service.mqtt.start()
    asyncio.create_task(service.scheduled())
    runner = web.AppRunner(make_app(service)); await runner.setup(); site = web.TCPSite(runner, "0.0.0.0", 8099); await site.start()
    await asyncio.Event().wait()

if __name__ == "__main__": asyncio.run(run())
