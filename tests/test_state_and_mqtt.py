from __future__ import annotations

import sys

sys.path.insert(0, "qhgas")

from app.mqtt import discovery_payloads
from app.state import AddonState, SessionState


def test_session_expiry_and_recovery() -> None:
    state = AddonState()
    state.expired()
    assert not state.available and state.session is SessionState.EXPIRED
    state.recovered()
    assert state.available and state.session is SessionState.RECOVERED


def test_discovery_contains_required_entities() -> None:
    payloads = discovery_payloads("mock0001", "尾号 0001")
    all_payloads = list(payloads.values())
    assert any(x.get("device_class") == "monetary" for x in all_payloads)
    assert any(x.get("state_class") == "total_increasing" for x in all_payloads)
    assert any("binary_sensor" in topic for topic in payloads)
    assert any("button" in topic for topic in payloads)
