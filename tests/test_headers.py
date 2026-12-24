from __future__ import annotations

import base64
import sys

sys.path.insert(0, "qhgas")

from app.protocol import AuthSession, request_headers
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa


def test_request_headers_include_authentication_material() -> None:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    der = private.public_key().public_bytes(
        serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    )
    session = AuthSession("mockopenid012345678901234567", "x" * 64, base64.b64encode(der).decode())
    headers = request_headers(session, "/rs/WX/userCard", b"a" * 32)
    assert headers["Authorization"] == "Bearer " + "x" * 64
    assert headers["token"] == session.openid
    assert len(base64.b64decode(headers["ukey"])) == 256
