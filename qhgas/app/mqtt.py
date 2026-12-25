from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any

from .redact import redact

DISCOVERY = "homeassistant"


def discovery_payloads(device_id: str, card_label: str) -> dict[str, dict[str, Any]]:
    device = {
        "identifiers": [f"qhgas_{device_id}"],
        "name": f"秦华燃气 {card_label}",
        "manufacturer": "Xi'an Qinhua Gas",
        "model": "Read-only cloud meter",
    }
    service_avail = {"topic": "qhgas/status", "payload_available": "online", "payload_not_available": "offline"}
    card_avail = {"topic": f"qhgas/{device_id}/availability", "payload_available": "online", "payload_not_available": "offline"}
    data_base = {
        "device": device,
        "availability": [service_avail, card_avail],
        "availability_mode": "all",
        "state_topic": f"qhgas/{device_id}/state",
    }
    specs = {
        "balance": {"name": "余额", "unit_of_measurement": "元", "device_class": "monetary", "icon": "mdi:cash", "value_template": "{{ value_json.balance }}"},
        "price": {"name": "当前气价", "unit_of_measurement": "元/m³", "icon": "mdi:currency-cny", "value_template": "{{ value_json.nowPrice }}"},
        "battery": {"name": "电池电压", "unit_of_measurement": "V", "device_class": "voltage", "state_class": "measurement", "value_template": "{{ value_json.battery_level }}"},
        "signal": {"name": "信号", "icon": "mdi:signal", "state_class": "measurement", "value_template": "{{ value_json.signal }}"},
        "valve": {"name": "阀门状态", "icon": "mdi:valve", "value_template": "{{ value_json.valveState }}"},
        "total_gas": {"name": "表底累计用气量", "unit_of_measurement": "m³", "device_class": "gas", "state_class": "total_increasing", "value_template": "{{ value_json.total_gas }}"},
        "monthly_gas": {"name": "本月用气", "unit_of_measurement": "m³", "device_class": "gas", "value_template": "{{ value_json.monthly_gas }}"},
        "last_month_gas": {"name": "上月用气", "unit_of_measurement": "m³", "device_class": "gas", "value_template": "{{ value_json.last_month_gas }}"},
        "last_payment": {"name": "最近缴费金额", "unit_of_measurement": "元", "device_class": "monetary", "icon": "mdi:cash-check", "value_template": "{{ value_json.last_payment }}"},
        "last_payment_time": {"name": "最近缴费时间", "device_class": "timestamp", "value_template": "{{ value_json.last_payment_time }}"},
        "updated": {"name": "最后更新时间", "device_class": "timestamp", "value_template": "{{ value_json.updated }}"},
    }
    result: dict[str, dict[str, Any]] = {}
    for key, extra in specs.items():
        result[f"{DISCOVERY}/sensor/qhgas_{device_id}/{key}/config"] = data_base | {"unique_id": f"qhgas_{device_id}_{key}"} | extra
    result[f"{DISCOVERY}/binary_sensor/qhgas_{device_id}/session/config"] = {
        "name": "会话状态",
        "unique_id": f"qhgas_{device_id}_session",
        "device_class": "problem",
        "state_topic": f"qhgas/{device_id}/session",
        "value_template": "{{ 'true' if value_json.session_expired else 'false' }}",
        "payload_on": "true",
        "payload_off": "false",
        "availability_topic": "qhgas/status",
        "payload_available": "online",
        "payload_not_available": "offline",
        "device": device,
    }
    result[f"{DISCOVERY}/button/qhgas_{device_id}/refresh/config"] = {
        "name": "立即刷新",
        "unique_id": f"qhgas_{device_id}_refresh",
        "command_topic": f"qhgas/{device_id}/refresh",
        "payload_press": "PRESS",
        "availability_topic": "qhgas/status",
        "payload_available": "online",
        "payload_not_available": "offline",
        "device": device,
    }
    result[f"{DISCOVERY}/event/qhgas_{device_id}/session_expired/config"] = {
        "name": "授权过期事件",
        "unique_id": f"qhgas_{device_id}_session_expired",
        "state_topic": f"qhgas/{device_id}/event",
        "event_types": ["session_expired"],
        "availability_topic": "qhgas/status",
        "payload_available": "online",
        "payload_not_available": "offline",
        "device": device,
    }
    return result


class MqttPublisher:
    """Tiny paho wrapper. It does nothing until Supervisor provides mqtt service credentials."""

    def __init__(
        self,
        config: dict[str, Any] | None = None,
        *,
        on_refresh: Callable[[], Awaitable[None]] | None = None,
        loop: asyncio.AbstractEventLoop | None = None,
    ) -> None:
        self.config = config or {}
        self.client: Any = None
        self.on_refresh = on_refresh
        self.loop = loop
        self.connected = False

    def available(self) -> bool:
        return bool(self.config.get("host"))

    def configure(self, config: dict[str, Any]) -> None:
        self.config = config or {}

    def start(self) -> None:
        """Connect using Supervisor's service credentials and install LWT."""
        if not self.available() or self.client:
            return
        import paho.mqtt.client as mqtt

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if self.config.get("username"):
            client.username_pw_set(self.config["username"], self.config.get("password"))
        if self.config.get("ssl"):
            client.tls_set()
        client.will_set("qhgas/status", "offline", retain=True)

        def on_connect(cli: Any, _userdata: Any, _flags: Any, reason_code: Any, _properties: Any = None) -> None:
            if reason_code == 0 or getattr(reason_code, "is_failure", False) is False:
                self.connected = True
                cli.publish("qhgas/status", "online", retain=True)
                cli.subscribe("qhgas/+/refresh")

        def on_disconnect(_cli: Any, _userdata: Any, _flags: Any, _reason_code: Any, _properties: Any = None) -> None:
            self.connected = False

        def on_message(_cli: Any, _userdata: Any, msg: Any) -> None:
            if msg.payload.decode(errors="ignore").strip() == "PRESS" and self.on_refresh and self.loop:
                self.loop.call_soon_threadsafe(lambda: asyncio.create_task(self.on_refresh()))

        client.on_connect = on_connect
        client.on_disconnect = on_disconnect
        client.on_message = on_message
        client.connect_async(self.config["host"], int(self.config.get("port", 1883)))
        client.loop_start()
        self.client = client

    def stop(self) -> None:
        if not self.client:
            return
        try:
            self.client.publish("qhgas/status", "offline", retain=True)
            self.client.disconnect()
            self.client.loop_stop()
        finally:
            self.client = None
            self.connected = False

    def publish_discovery(self, device_id: str, label: str) -> None:
        if not self.client:
            return
        for topic, data in discovery_payloads(device_id, label).items():
            self.client.publish(topic, json.dumps(data, ensure_ascii=False), retain=True)

    def publish_state(self, device_id: str, state: dict[str, Any]) -> None:
        if not self.client:
            return
        self.client.publish(f"qhgas/{device_id}/availability", "online", retain=True)
        self.client.publish(f"qhgas/{device_id}/session", json.dumps({"session_expired": False}), retain=True)
        self.client.publish(f"qhgas/{device_id}/state", json.dumps(state, ensure_ascii=False, default=redact), retain=True)

    def publish_expired(self, device_id: str) -> None:
        if not self.client:
            return
        self.client.publish(f"qhgas/{device_id}/availability", "offline", retain=True)
        self.client.publish(f"qhgas/{device_id}/session", json.dumps({"session_expired": True}), retain=True)
        self.client.publish(f"qhgas/{device_id}/event", json.dumps({"event_type": "session_expired", "source": "qhgas_addon"}), retain=False)

    def publish_offline(self, device_id: str) -> None:
        if not self.client:
            return
        self.client.publish(f"qhgas/{device_id}/availability", "offline", retain=True)
