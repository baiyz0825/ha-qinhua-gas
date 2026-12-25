from __future__ import annotations

import sys

sys.path.insert(0, "qhgas")

from app.protocol import decrypt_json, encrypt_json, token_s


def test_aes_gcm_round_trip() -> None:
    source = {"data": {"cardId": "mock-card-001"}, "tokenS": "mock"}
    encrypted, key = encrypt_json(source, b"k" * 32, b"i" * 12)
    assert decrypt_json(encrypted, key) == source


def test_tokens_calculated_from_compact_wrapper() -> None:
    assert token_s({"cardId": "mock-card-001"}) == "0befd757254ccaf6b592cedb2732d287"
