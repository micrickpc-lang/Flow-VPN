import asyncio, logging, uuid
from datetime import datetime, timedelta, timezone
import aiohttp

log = logging.getLogger(__name__)


def utcnow():
    return datetime.now(timezone.utc)


def parse_dt(value):
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


class Remnawave:
    def __init__(self, url, token, squad):
        self.url, self.token, self.squad = url, token, squad

    @property
    def ready(self):
        return bool(self.url and self.token and self.squad)

    async def request(self, method, path, json=None):
        if not self.ready:
            raise RuntimeError("Remnawave credentials are not configured")
        headers = {
            "Authorization": f"Bearer {self.token}",
            "Content-Type": "application/json",
        }
        async with aiohttp.ClientSession(headers=headers) as s:
            async with s.request(
                method, f"{self.url}/api{path}", json=json, timeout=30
            ) as r:
                data = await r.json(content_type=None)
                if r.status >= 400:
                    raise RuntimeError(f"Remnawave HTTP {r.status}: {data}")
                return data.get("response", data)

    async def provision(
        self, telegram_id: int, days=0, hours=0, known_uuid=None, known_expiry=None
    ):
        delta = timedelta(days=days, hours=hours)
        remote = None
        if known_uuid:
            try:
                remote = await self.request("GET", f"/users/{known_uuid}")
            except Exception:
                log.warning(
                    "Stored Remnawave user was not found; resolving by Telegram ID"
                )
        if not remote:
            try:
                remote = await self.request(
                    "GET", f"/users/by-telegram-id/{telegram_id}"
                )
            except Exception:
                remote = None
        remote_expiry = parse_dt((remote or {}).get("expireAt"))
        base = max([d for d in (utcnow(), remote_expiry, parse_dt(known_expiry)) if d])
        expiry = base + delta
        common = {
            "expireAt": expiry.isoformat().replace("+00:00", "Z"),
            "activeInternalSquads": [self.squad],
            "telegramId": telegram_id,
        }
        if remote:
            payload = {"uuid": remote["uuid"], **common}
            user = await self.request("PATCH", "/users", payload)
            try:
                await self.request("POST", f"/users/{remote['uuid']}/actions/enable")
            except Exception:
                pass
        else:
            payload = {"username": f"tg_{telegram_id}", **common}
            user = await self.request("POST", "/users", payload)
        return (
            user["uuid"],
            user.get("subscriptionUrl") or user.get("subscriptionUri"),
            expiry,
        )


class YooKassa:
    API = "https://api.yookassa.ru/v3"

    def __init__(self, shop_id, secret, return_url):
        self.shop_id, self.secret, self.return_url = shop_id, secret, return_url

    @property
    def ready(self):
        return bool(self.shop_id and self.secret)

    async def create(self, amount_rub, description, metadata):
        if not self.ready:
            raise RuntimeError("YooKassa credentials are not configured")
        body = {
            "amount": {"value": f"{amount_rub:.2f}", "currency": "RUB"},
            "capture": True,
            "confirmation": {"type": "redirect", "return_url": self.return_url},
            "description": description,
            "metadata": metadata,
        }
        headers = {"Idempotence-Key": str(uuid.uuid4())}
        async with aiohttp.ClientSession(
            auth=aiohttp.BasicAuth(self.shop_id, self.secret)
        ) as s:
            async with s.post(
                f"{self.API}/payments", json=body, headers=headers, timeout=30
            ) as r:
                data = await r.json()
                if r.status >= 400:
                    raise RuntimeError(f"YooKassa HTTP {r.status}: {data}")
                return data

    async def get(self, payment_id):
        async with aiohttp.ClientSession(
            auth=aiohttp.BasicAuth(self.shop_id, self.secret)
        ) as s:
            async with s.get(f"{self.API}/payments/{payment_id}", timeout=20) as r:
                return await r.json()
