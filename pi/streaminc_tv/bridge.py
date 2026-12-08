"""The Streaminc bridge, from the box: pairing (its own key + a certificate from the bridge), the secure port at home
or through the public name when away, joining with an invite code (also from outside), profiles, Watched / Continue
watching (shared with the TV, phone, tablet and PCs through the bridge)."""
from __future__ import annotations

import base64
import socket
import ssl
import time
from urllib.parse import urlsplit

import httpx
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from .store import Store


class BridgeError(Exception):
    def __init__(self, message: str, code: int = 0):
        super().__init__(message)
        self.code = code


def _detail(r: httpx.Response) -> str:
    try:
        d = r.json().get("detail")
        if isinstance(d, str):
            return d
    except ValueError:
        pass
    return f"HTTP {r.status_code}"


def parse_secure_address(address: str) -> tuple[str, int] | None:
    """'https://host:8788', 'host:8788', 'https://host' → (host, port); a plain home address → None."""
    a = (address or "").strip().rstrip("/")
    if not a:
        return None
    https = a.lower().startswith("https://")
    u = urlsplit(a if "://" in a else "http://" + a)
    if not u.hostname:
        return None
    port = u.port or (8788 if https else None)
    if port is None:
        return None
    return (u.hostname, port) if https or port == 8788 else None


def home_url(address: str) -> str:
    """'192.168.1.10' → 'http://192.168.1.10:8787' (the bridge's home port unless one is given)."""
    url = (address or "").strip().rstrip("/")
    if "://" not in url:
        url = "http://" + url
    if urlsplit(url).port is None:
        url += ":8787"
    return url


def new_key() -> tuple[str, str]:
    """This box's own key (P-256): the private half stays here; the public half (base64 DER) goes to the bridge."""
    k = ec.generate_private_key(ec.SECP256R1())
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()).decode()
    pub = base64.b64encode(k.public_key().public_bytes(serialization.Encoding.DER,
                                                       serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    return priv, pub


class Bridge:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()
        self._client: httpx.Client | None = None
        self._client_key = None
        self.route = ""            # "home" / "away" / "plain"
        self.secure_error: str | None = None

    # ------------------------------------------------------------------ settings

    @property
    def url(self) -> str:
        return self.store.get("bridgeUrl", "")

    @property
    def key(self) -> str:
        return self.store.get("apiKey", "")

    @property
    def paired(self) -> bool:
        return bool(self.store.get("deviceCert"))

    @property
    def profile(self) -> str:
        return self.store.get("profileId", "")

    def _files(self) -> tuple[str, str, str]:
        s = self.store
        return (s.file("device.pem", s.get("deviceCert")), s.file("device.key", s.get("deviceKey")),
                s.file("bridge-ca.pem", s.get("bridgeCa")))

    def _tls(self) -> ssl.SSLContext:
        """This box's certificate, and only the bridge's own CA is trusted (pinned): the name doesn't matter."""
        cert, key, ca = self._files()
        ctx = ssl.create_default_context(cafile=ca)
        ctx.check_hostname = False
        # The box's clock can be wrong right after it starts (a Pi has no clock battery; the protected system forgets
        # the last time it saw): until the network time arrives, the bridge's certificate would look "not yet valid"
        # and the box couldn't connect. Only the bridge's own CA is trusted here, so its dates aren't needed.
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_NO_CHECK_TIME", 0x200000)
        ctx.load_cert_chain(cert, key)
        return ctx

    def base(self) -> str:
        """Where requests go now: the secure port (home or away) once paired, else the plain home address."""
        if self.paired and self.route in ("home", "away"):
            host, port = self.store.get("activeHost"), self.store.get("activePort")
            return f"https://{host}:{port}"
        return self.url.rstrip("/")

    def http(self) -> httpx.Client:
        want = (self.base(), self.paired and self.route in ("home", "away"))
        if self._client is None or self._client_key != want:
            if self._client is not None:
                self._client.close()
            verify = self._tls() if want[1] else True
            self._client = httpx.Client(verify=verify, timeout=httpx.Timeout(30, connect=8))
            self._client_key = want
        return self._client

    def headers(self) -> dict:
        # pictures from the bridge's metadata folder (Emby-style), not the internet (older bridges ignore it)
        h = {"X-Api-Key": self.key, "X-Streaminc-Images": "bridge"}
        name = getattr(self, "device_name", "")
        if name:                       # who it is, in the bridge's activity log
            h["X-Streaminc-Device"] = name.encode("ascii", "ignore").decode()[:60]
        if self.profile:
            h["X-Streaminc-Profile"] = self.profile
        return h

    # ------------------------------------------------------------------ calls

    def call(self, method: str, path: str, json=None, params=None, timeout: float | None = None):
        try:
            r = self.http().request(method, self.base() + path, json=json, params=params, headers=self.headers(),
                                    timeout=timeout or 30)
        except httpx.HTTPError as e:
            raise BridgeError(f"The bridge didn't answer ({e.__class__.__name__}).") from e
        if r.status_code >= 400:
            raise BridgeError(_detail(r), r.status_code)
        return r.json() if r.content else {}

    cache = None                      # cache.Cache, set at start (pictures and information kept on the box)

    def asset(self, path: str | None) -> str:
        """Pictures: from the box when it has them (instant); else through the local relay, which keeps a copy.
        Without the box's cache: internet addresses as they are, the bridge's own paths through the relay."""
        if not path:
            return ""
        if self.cache is not None:
            if self.cache.has_img(path):
                return "file://" + self.cache.img_file(path)
            self.cache.busy()                                   # the screens are loading: background work waits
            if path.startswith("http"):                         # the screen fetches it itself (fast); a copy follows
                self.cache.keep_later(path, self.fetch_image)
                return path
            from urllib.parse import quote
            return self.relay_url("/_img?u=" + quote(path, safe=""))
        return path if path.startswith("http") else self.relay_url(path)

    _web_client = None

    def _web(self):
        """One client for internet pictures: its connections stay open (much faster than one per picture)."""
        if Bridge._web_client is None:
            Bridge._web_client = httpx.Client(follow_redirects=True, limits=httpx.Limits(max_connections=8))
        return Bridge._web_client

    def fetch_image(self, key: str) -> bytes:
        """A picture's bytes: an internet address directly, a bridge path with this box's key and certificate."""
        if key.startswith("http"):
            r = self._web().get(key, timeout=20)
        else:
            r = self.http().get(self.base() + key, headers=self.headers(), timeout=20)
        r.raise_for_status()
        if not r.headers.get("content-type", "image/").startswith("image/"):
            raise ValueError("not a picture")
        return r.content

    relay_url = staticmethod(lambda path: path)   # replaced by the relay once it runs (see relay.py)

    # ------------------------------------------------------------------ connecting

    def connect(self, device_name: str, _again: bool = True) -> dict:
        """Pair once (at home), then the secure port at home or away; returns the bridge's health (features…)."""
        if not self.paired:
            self.route = "plain"
            h = self.call("GET", "/api/health")
            sec = h.get("secure") or {}
            if not sec.get("running"):
                self.secure_error = "The bridge's secure port isn't running: plain connection at home."
                self._learn(h)
                return h
            priv, pub = new_key()
            e = self.call("POST", "/api/devices/enroll", json={"publicKey": pub, "name": device_name})
            self._learn(h)            # (before the pairing is stored: the port that came with the pairing wins)
            self.store.set(deviceKey=priv, deviceCert=e["cert"], bridgeCa=e["ca"], securePort=e.get("port", 8788))
        home_host = urlsplit(self.url).hostname
        routes = [("home", home_host, self.store.get("securePort", 8788))] if home_host else []
        if self.store.get("remoteHost"):
            routes.append(("away", self.store.get("remoteHost"), self.store.get("remotePort") or self.store.get("securePort", 8788)))
        routes.sort(key=lambda r: 0 if r[0] == self.store.get("lastRoute") else 1)
        last = None
        for name, host, port in routes:
            self.store.set(activeHost=host, activePort=port)
            self.route = name
            try:
                h = self.call("GET", "/api/health", timeout=8)
                self.store.set(lastRoute=name)
                self.secure_error = None
                self._learn(h)
                return h
            except BridgeError as e:
                why = e.__cause__.__class__.__name__ if e.__cause__ is not None else str(e)
                last = f"{host}:{port}, {why}"
        self.route = "plain"
        self.secure_error = f"Secure connection not reachable ({last}). Plain connection at home."
        try:
            h = self.call("GET", "/api/health", timeout=8)
        except BridgeError as e:
            if routes:  # the plain home port is only a fallback: say what really failed
                raise BridgeError(f"The bridge didn't answer on its secure address ({last}).") from e
            raise
        if self._learn(h) and _again:   # the bridge's secure port changed (its Control): straight onto the new one
            return self.connect(device_name, _again=False)
        return h

    @property
    def address(self) -> str:
        """The address shown on the box: the secure one once paired, else the plain home one."""
        if self.paired and self.store.get("activeHost"):
            return f"https://{self.store.get('activeHost')}:{self.store.get('activePort')}"
        return self.url

    def _learn(self, h: dict) -> bool:
        """Remember what the bridge says about itself; True when its secure port at home changed."""
        sec = h.get("secure") or {}
        port, moved = int(sec.get("port") or 0), False
        if self.paired and port and port != self.store.get("securePort", 8788):
            self.store.set(securePort=port)
            moved = True
        r = sec.get("remote") or {}
        prof = h.get("profile") or {}
        self.store.set(remoteHost=r.get("host", ""), remotePort=int(r.get("port") or 0),
                       householdAudio=(h.get("features") or {}).get("audioLanguage", ""),
                       profileName=prof.get("name", self.store.get("profileName", "")), profileKids=bool(prof.get("kids")))
        return moved

    def join(self, address: str, code: str, device_name: str) -> dict:
        """An invite code: at home (plain address) or from outside (the secure port, e.g. https://myhome.example.com:8788)."""
        remote = parse_secure_address(address)
        if remote is None:
            url = home_url(address)
            self.store.set(bridgeUrl=url, apiKey="")
            self.route = "plain"
            j = self.call("POST", "/api/join", json={"code": code.strip(), "device": device_name})
            self.store.set(apiKey=j["key"])
            return j
        host, port = remote
        base = f"https://{host}:{port}"
        # First contact: the bridge's CA isn't known yet; it comes with the pairing and is checked against the
        # certificate the bridge showed (then pinned like on every paired device).
        with httpx.Client(verify=False, timeout=30) as c:
            r = c.post(base + "/api/join", json={"code": code.strip(), "device": device_name})
            if r.status_code >= 400:
                raise BridgeError(_detail(r), r.status_code)
            j = r.json()
            priv, pub = new_key()
            r = c.post(base + "/api/devices/enroll", json={"publicKey": pub, "name": device_name}, headers={"X-Api-Key": j["key"]})
            if r.status_code >= 400:
                raise BridgeError(_detail(r), r.status_code)
            e = r.json()
        shown = _server_cert(host, port)
        ca = x509.load_pem_x509_certificate(e["ca"].encode())
        try:
            shown.verify_directly_issued_by(ca)
        except Exception as ex:  # noqa: BLE001
            raise BridgeError("That address isn't your bridge (its certificate doesn't match). Check the address.") from ex
        self.store.set(bridgeUrl=f"http://{host}:8787", apiKey=j["key"], deviceKey=priv, deviceCert=e["cert"],
                       bridgeCa=e["ca"], securePort=port, remoteHost=host, remotePort=port, lastRoute="away")
        return j

    # ------------------------------------------------------------------ profiles

    def switch_profile(self, p: dict) -> None:
        self.store.set(profileId="" if p.get("id") == "main" else p.get("id", ""), profileName=p.get("name", ""),
                       profileKids=bool(p.get("kids")))

    # ------------------------------------------------------------------ Watched / Continue watching

    def watch(self) -> dict:
        return self.call("GET", "/api/watch")

    def save_progress(self, target: dict, position_ms: int, duration_ms: int) -> None:
        """Where you stopped, shared with your other devices; near the end = watched."""
        now = int(time.time() * 1000)
        key = f"{target['kind']}:{target['id']}"
        done = duration_ms > 0 and (position_ms >= duration_ms * 0.92 or duration_ms - position_ms < 120_000)
        if done:
            doc = {"marks": {key: {"w": True, "at": now}}, "progress": {key: {"p": None, "at": now}}}
        else:
            doc = {"progress": {key: {"at": now, "p": {"target": target, "positionMs": int(position_ms),
                                                         "durationMs": int(duration_ms), "updatedAt": now}}}}
        self.call("PUT", "/api/watch", json=doc)


def _server_cert(host: str, port: int) -> x509.Certificate:
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((host, port), timeout=10) as s, ctx.wrap_socket(s, server_hostname=host) as t:
        der = t.getpeercert(binary_form=True)
    return x509.load_der_x509_certificate(der)


