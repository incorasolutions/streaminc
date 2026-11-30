"""Remote access (optional): reach your Streaminc from outside your home, only through the secure port.

You choose a public name for your home (a free DuckDNS name, your router's DDNS, or your own domain) and forward
one port on your router to the bridge's secure port 8788. Only paired devices get through it (device
certificates, see tls.py); the plain port 8787 must stay inside your home.
"""
from __future__ import annotations

import asyncio
import socket
import ssl
import time

import httpx

DUCKDNS_EVERY = 300  # seconds


class DuckDns:
    """Keeps yourname.duckdns.org pointing at your home's public address (when a token is set)."""

    def __init__(self):
        self.last: dict = {}

    @staticmethod
    def name(domain: str) -> str:
        d = (domain or "").strip().lower().removesuffix(".duckdns.org")
        return d.split("://")[-1].strip("/")

    async def update(self, domain: str, token: str, transport: httpx.AsyncBaseTransport | None = None) -> dict:
        sub = self.name(domain)
        if not (sub and token):
            self.last = {}
            return self.last
        try:
            async with httpx.AsyncClient(timeout=15, transport=transport) as c:
                r = await c.get("https://www.duckdns.org/update", params={"domains": sub, "token": token, "ip": ""})
            ok = r.text.strip().startswith("OK")
            self.last = {"ok": ok, "at": int(time.time()), "name": f"{sub}.duckdns.org",
                         "message": "Updated" if ok else "DuckDNS refused the name or token (KO)"}
        except httpx.HTTPError as e:
            self.last = {"ok": False, "at": int(time.time()), "name": f"{sub}.duckdns.org",
                         "message": f"DuckDNS unreachable: {type(e).__name__}"}
        return self.last


class CustomDdns:
    """Your own DDNS provider: calls its update link (with {ip} filled in) so your name keeps pointing at home.
    Works with the common "dyndns2" style links (No-IP, Dynu, FreeDNS/afraid.org, Strato, many routers' providers)
    and any link that updates by being opened. Credentials in the link stay on the bridge."""

    BAD = ("badauth", "nohost", "notfqdn", "abuse", "badagent", "!donator", "911", "ko", "error", "fail", "invalid")

    def __init__(self):
        self.last: dict = {}

    @staticmethod
    def _provider(url: str) -> str:
        return httpx.URL(url).host or "your DDNS provider"

    async def update(self, url: str, transport: httpx.AsyncBaseTransport | None = None) -> dict:
        url = (url or "").strip()
        if not url:
            self.last = {}
            return self.last
        try:
            if "{ip}" in url:
                ip = await public_ip(transport)
                if not ip:
                    self.last = {"ok": False, "at": int(time.time()), "name": self._provider(url),
                                 "message": "Couldn't find your public address to send"}
                    return self.last
                url = url.replace("{ip}", ip)
            u = httpx.URL(url)
            auth = (u.username, u.password) if u.username else None
            async with httpx.AsyncClient(timeout=15, transport=transport, follow_redirects=True,
                                         headers={"User-Agent": "Streaminc-bridge/1.0"}) as c:
                r = await c.get(u.copy_with(username=None, password=None), auth=auth)
            body = r.text.strip()[:120]
            ok = r.status_code < 400 and not body.lower().startswith(self.BAD)
            self.last = {"ok": ok, "at": int(time.time()), "name": self._provider(url),
                         "message": ("Updated" + (f" ({body})" if body else "")) if ok
                         else f"Refused: HTTP {r.status_code} {body}".strip()}
        except (httpx.HTTPError, ValueError) as e:
            self.last = {"ok": False, "at": int(time.time()), "name": self._provider(url) if url else "",
                         "message": f"Unreachable: {type(e).__name__}"}
        return self.last


async def public_ip(transport: httpx.AsyncBaseTransport | None = None) -> str | None:
    """Your home's public address, as the internet sees it (asked only when you press the check)."""
    try:
        async with httpx.AsyncClient(timeout=8, transport=transport) as c:
            return (await c.get("https://api.ipify.org")).text.strip() or None
    except httpx.HTTPError:
        return None


async def resolve(host: str) -> list[str]:
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM)
        return sorted({i[4][0] for i in infos})
    except OSError:
        return []


async def reach(host: str, port: int, ca_pem: str, timeout: float = 8) -> tuple[bool, str]:
    """Open the secure port by its public name and check that *our* bridge answers (its certificate comes from
    our CA). No device certificate is sent, so the bridge then refuses: that's expected."""
    ctx = ssl.create_default_context(cadata=ca_pem)
    ctx.check_hostname = False
    try:
        r, w = await asyncio.wait_for(asyncio.open_connection(host, port, ssl=ctx), timeout)
        w.close()
        return True, "Your bridge answered on the public name (its certificate is yours)."
    except ssl.SSLCertVerificationError:
        return False, "Something answered, but it isn't your bridge (different certificate). Check the port forward."
    except ssl.SSLError:
        return True, "Your bridge answered on the public name."
    except (OSError, asyncio.TimeoutError) as e:
        return False, f"No answer from {host}:{port} ({type(e).__name__})."


async def check(host: str, port: int, ca_pem: str, transport: httpx.AsyncBaseTransport | None = None) -> dict:
    """Everything needed to tell whether remote access works, with plain-language hints."""
    if not host:
        return {"ok": False, "steps": [], "hint": "Enter your public name first (e.g. myhome.duckdns.org)."}
    ips, mine = await asyncio.gather(resolve(host), public_ip(transport))
    steps = []
    steps.append({"ok": bool(ips), "what": f"{host} → {', '.join(ips) or 'not found'}",
                  "fix": "" if ips else "The name doesn't exist (yet). Check the spelling or the DuckDNS/DDNS settings."})
    if ips and mine:
        same = mine in ips
        steps.append({"ok": same, "what": f"Your home's public address is {mine}",
                      "fix": "" if same else "The name points somewhere else. Update the DDNS (DuckDNS updates every 5 min)."})
    ok, msg = await reach(host, port, ca_pem) if ips else (False, "Skipped: the name doesn't resolve.")
    steps.append({"ok": ok, "what": f"Secure port {port}: {msg}",
                  "fix": "" if ok else (f"On your router, forward port {port} (TCP) to this server's port 8788. "
                                        "Some routers can't reach their own public address from inside: if the "
                                        "rest is green, test from a phone on mobile data.")})
    return {"ok": all(s["ok"] for s in steps), "steps": steps, "publicIp": mine}
