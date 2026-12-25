from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .protocol import UA, AuthSession, decrypt_json, encrypt_json, request_headers, token_s

BASE_URL = "http://wkf.qhgas.com"
READ_ONLY_PATHS = {
    "user_card": "/rs/WX/userCard",
    "balance": "/rs/WX/getLastBalance",
    "meter": "/rs/WX/meterRead",
    "usage": "/rs/WX/getFulseAnalysis",
    "payments": "/rs/WX/searchSellgas",
}


class AuthenticationError(RuntimeError):
    pass


class QhgasClient:
    def __init__(self, openid: str, *, base_url: str = BASE_URL, session: aiohttp.ClientSession | None = None) -> None:
        self.openid, self.base_url, self._http, self._own_http = openid, base_url.rstrip("/"), session, session is None
        self.auth_session: AuthSession | None = None

    async def __aenter__(self) -> QhgasClient:
        self._http = self._http or aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=45))
        return self

    async def __aexit__(self, *_: object) -> None:
        if self._own_http and self._http:
            await self._http.close()

    @property
    def http(self) -> aiohttp.ClientSession:
        if not self._http:
            raise RuntimeError("client is not started")
        return self._http

    async def authenticate(self) -> AuthSession:
        body = {"openid": self.openid, "timestamp": int(time.time() * 1000)}
        headers = {"User-Agent": UA, "Origin": self.base_url, "Referer": f"{self.base_url}/index.html", "X-Requested-With": "XMLHttpRequest", "Content-Type": "application/json"}
        async with self.http.post(f"{self.base_url}/rs/auth", json=body, headers=headers) as response:
            if response.status in (401, 403):
                raise AuthenticationError(f"authorization failed: HTTP {response.status}")
            if response.status >= 400:
                raise RuntimeError(f"auth request failed: HTTP {response.status}")
            try:
                data = await response.json(content_type=None)
            except (aiohttp.ContentTypeError, ValueError) as exc:
                raise RuntimeError("invalid auth response payload") from exc
        session = data.get("session", {}) if isinstance(data, dict) else {}
        if not isinstance(data, dict) or not data.get("success") or not data.get("token") or not isinstance(session, dict) or not session.get("publicKey"):
            raise AuthenticationError("authorization failed")
        self.auth_session = AuthSession(self.openid, str(data["token"]), str(session["publicKey"]))
        return self.auth_session

    async def call(self, endpoint: str, payload: dict[str, Any]) -> Any:
        if endpoint not in READ_ONLY_PATHS:
            raise ValueError("write and unknown endpoints are intentionally unavailable")
        for attempt in range(2):
            if not self.auth_session:
                await self.authenticate()
            path = READ_ONLY_PATHS[endpoint]
            wrapped = {"data": payload, "tokenS": token_s(payload)}
            encrypted, key = encrypt_json(wrapped)
            try:
                async with self.http.post(f"{self.base_url}{path}", json={"encrypted": encrypted}, headers=request_headers(self.auth_session, path, key)) as response:
                    raw = await response.text()
                    if response.status in (401, 403):
                        raise AuthenticationError("service returned 401")
                    if response.status >= 400:
                        raise RuntimeError(f"read request failed: HTTP {response.status}")
                return decrypt_json(raw, key)
            except AuthenticationError:
                self.auth_session = None
                if attempt:
                    raise
        raise AuthenticationError("authorization failed after retry")

    async def snapshot(self) -> list[dict[str, Any]]:
        cards = await self.call("user_card", {"userId": self.openid})
        if not isinstance(cards, list):
            return []
        result: list[dict[str, Any]] = []
        for card in cards:
            if not isinstance(card, dict) or not card.get("cardId"):
                continue
            balance = await self.call("balance", {"cardId": card["cardId"]})
            values = balance if isinstance(balance, dict) else {}
            price = values.get("nowPrice", "")
            if isinstance(price, float) and price.is_integer():
                price = int(price)
            meter = await self.call(
                "meter",
                {
                    "cardId": card["cardId"],
                    "userName": card.get("userName", ""),
                    "nowPrice": price,
                },
            )
            this_month = await self.call(
                "usage", {"f_card_id": card["cardId"], "dateType": "本月", "groupname": "day"}
            )
            last_month = await self.call(
                "usage", {"f_card_id": card["cardId"], "dateType": "上月", "groupname": "day"}
            )
            payments = await self.call("payments", {"userId": self.openid, "cardId": card["cardId"]})
            result.append(
                {"card": card, "balance": values, "meter": meter, "this_month": this_month,
                 "last_month": last_month, "payments": payments}
            )
        return result


async def with_backoff(action: Callable[[], Awaitable[Any]], attempts: int = 3) -> Any:
    delay = 1
    for index in range(attempts):
        try:
            return await action()
        except AuthenticationError:
            raise
        except Exception:
            if index == attempts - 1:
                raise
            await asyncio.sleep(delay)
            delay *= 2
