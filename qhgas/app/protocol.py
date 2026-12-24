"""Documented read-only wire protocol; no card writes or payment operations exist here."""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from typing import Any

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

UA = "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.50(0x1800322d) NetType/WIFI Language/zh_CN"


def compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def token_s(payload: dict[str, Any]) -> str:
    return hashlib.md5((compact({"data": payload}) + "qhgas").encode()).hexdigest()


def encrypt_json(value: dict[str, Any], key: bytes | None = None, iv: bytes | None = None) -> tuple[str, bytes]:
    key, iv = key or os.urandom(32), iv or os.urandom(12)
    sealed = AESGCM(key).encrypt(iv, compact(value).encode(), None)
    return f"{base64.b64encode(iv).decode()}:{base64.b64encode(sealed).decode()}", key


def decrypt_json(value: str, key: bytes) -> dict[str, Any]:
    iv64, sealed64 = value.split(":", 1)
    plain = AESGCM(key).decrypt(base64.b64decode(iv64), base64.b64decode(sealed64), None)
    parsed = json.loads(plain)
    if not isinstance(parsed, dict):
        raise ValueError("protocol response is not an object")
    return parsed


def make_ukey(public_key_der_b64: str, path: str, jwt: str, *, now_ms: int | None = None, key: bytes | None = None, nonce: bytes | None = None) -> str:
    now_ms = now_ms or int(time.time() * 1000)
    key, nonce = key or os.urandom(32), nonce or os.urandom(16)
    signature = hashlib.sha256(f"POST\\n{path}\\n{UA}\\n{jwt}".encode()).hexdigest()
    clear = f"{key.hex()}|{now_ms}|{nonce.hex()}|{signature}".encode()
    public = serialization.load_der_public_key(base64.b64decode(public_key_der_b64))
    encrypted = public.encrypt(clear, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))
    return base64.b64encode(encrypted).decode()


@dataclass(frozen=True)
class AuthSession:
    openid: str
    jwt: str
    public_key: str


def request_headers(session: AuthSession, path: str, key: bytes) -> dict[str, str]:
    # Build ukey with this request's exact AES key, as required by the service.
    now_ms = int(time.time() * 1000)
    signature = hashlib.sha256(f"POST\\n{path}\\n{UA}\\n{session.jwt}".encode()).hexdigest()
    clear = f"{key.hex()}|{now_ms}|{os.urandom(16).hex()}|{signature}".encode()
    public = serialization.load_der_public_key(base64.b64decode(session.public_key))
    ukey = base64.b64encode(public.encrypt(clear, padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None))).decode()
    return {"Authorization": f"Bearer {session.jwt}", "token": session.openid, "ukey": ukey, "User-Agent": UA, "Origin": "http://wkf.qhgas.com", "Referer": "http://wkf.qhgas.com/index.html", "X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json"}
