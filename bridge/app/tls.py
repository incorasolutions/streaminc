"""Secure connection: the bridge's own certificate authority, a certificate per device, and a TLS gate.

- On first start the bridge creates its own small certificate authority (CA) and a server certificate, in
  /config/tls/. Nothing is bought or registered anywhere; only Streaminc apps trust this CA.
- When an app pairs (with the bridge key or an invite), it sends the public half of a key it made itself and gets
  back a device certificate signed by the CA. The private key never leaves the device.
- The TLS gate (port 8788) accepts only connections that show a valid, non-revoked device certificate, and it
  checks nothing else: behind it the requests reach the bridge exactly as on port 8787 (the user key still applies).
  So even if someone finds the port, without a device certificate the connection is refused before any HTTP.
- Apps pin the CA: they talk to the bridge only if its certificate comes from this CA.
- Revoking a device puts its certificate on the revocation list; the gate is restarted with the new list.
Nothing is ever deleted: revoked devices stay listed and can be restored.
"""
from __future__ import annotations

import asyncio
import re
import base64
import datetime as dt
import hashlib
import ipaddress
import json
import os
import secrets
import ssl
import threading
import time

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

YEARS = 20


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def fingerprint(cert: x509.Certificate) -> str:
    """SHA-256 of the certificate, shown as AB:CD:… (first 8 bytes are enough for people to compare)."""
    h = cert.fingerprint(hashes.SHA256())
    return ":".join(f"{b:02X}" for b in h)


class Authority:
    """CA, server certificate, issued device certificates and the revocation list, all in one folder."""

    def __init__(self, folder: str, cert_days: int = 365 * 10, renew_days: int = 365):
        self.folder = folder
        self.cert_days, self.renew_days = cert_days, renew_days
        self._lock = threading.Lock()
        os.makedirs(folder, exist_ok=True)
        self._load_or_create()

    # ----------------------------------------------------------------- files

    def _p(self, name: str) -> str:
        return os.path.join(self.folder, name)

    def _write(self, name: str, data: bytes, private: bool = False) -> None:
        tmp = self._p(name + ".tmp")
        with open(tmp, "wb") as f:
            f.write(data)
        if private:
            os.chmod(tmp, 0o600)
        os.replace(tmp, self._p(name))

    def _load_or_create(self) -> None:
        if os.path.isfile(self._p("ca.pem")) and os.path.isfile(self._p("ca.key")):
            with open(self._p("ca.key"), "rb") as f:
                self.ca_key = serialization.load_pem_private_key(f.read(), None)
            with open(self._p("ca.pem"), "rb") as f:
                self.ca = x509.load_pem_x509_certificate(f.read())
        else:
            self.ca_key = ec.generate_private_key(ec.SECP256R1())
            name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Streaminc bridge CA " + secrets.token_hex(3))])
            self.ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                       .public_key(self.ca_key.public_key()).serial_number(x509.random_serial_number())
                       .not_valid_before(_now() - dt.timedelta(days=1))
                       .not_valid_after(_now() + dt.timedelta(days=365 * YEARS))
                       .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
                       .add_extension(x509.SubjectKeyIdentifier.from_public_key(self.ca_key.public_key()), critical=False)
                       .add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True,
                                                    content_commitment=False, key_encipherment=False,
                                                    data_encipherment=False, key_agreement=False,
                                                    encipher_only=False, decipher_only=False), critical=True)
                       .sign(self.ca_key, hashes.SHA256()))
            self._write("ca.key", self.ca_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                           serialization.NoEncryption()), private=True)
            self._write("ca.pem", self.ca.public_bytes(serialization.Encoding.PEM))
        if not (os.path.isfile(self._p("server.pem")) and os.path.isfile(self._p("server.key"))):
            self.make_server_cert([])
        if not os.path.isfile(self._p("crl.pem")):
            self._write_crl()
        self.renew_if_due()

    cert_days = 365 * 10      # new certificates (Control → Certificate lifetime)
    renew_days = 365          # renew the bridge's own certificate and revocation list this long before their end
    DEFAULT_NAMES = {"streaminc-bridge", "localhost", "127.0.0.1"}

    def _renew_before(self) -> dt.timedelta:
        return dt.timedelta(days=min(self.renew_days, self.cert_days // 2))

    def renew_if_due(self) -> list[str]:
        """Renew the bridge's own certificate and the revocation list by themselves when less than a year is left
        (they last 10 years). Paired devices notice nothing: they trust the CA, not a particular certificate.
        Returns what was renewed."""
        done = []
        try:
            with open(self._p("server.pem"), "rb") as f:
                cert = x509.load_pem_x509_certificates(f.read())[0]
            if cert.not_valid_after_utc - _now() < self._renew_before():
                try:
                    san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
                    hosts = [str(n.value) for n in san if str(n.value) not in self.DEFAULT_NAMES]
                except x509.ExtensionNotFound:
                    hosts = []
                self.make_server_cert(hosts)
                done.append("server certificate")
        except (OSError, ValueError, IndexError):
            self.make_server_cert([])
            done.append("server certificate")
        try:
            with open(self._p("crl.pem"), "rb") as f:
                crl = x509.load_pem_x509_crl(f.read())
            due = crl.next_update_utc is None or crl.next_update_utc - _now() < self._renew_before()
        except (OSError, ValueError):
            due = True
        if due:
            self._write_crl()
            done.append("revocation list")
        return done

    def make_server_cert(self, hosts: list[str]) -> None:
        """The bridge's own certificate (apps check it comes from the CA; names are informational)."""
        key = ec.generate_private_key(ec.SECP256R1())
        names: list[x509.GeneralName] = [x509.DNSName("streaminc-bridge"), x509.DNSName("localhost"),
                                         x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
        for h in hosts:
            h = h.strip()
            if not h:
                continue
            try:
                names.append(x509.IPAddress(ipaddress.ip_address(h)))
            except ValueError:
                names.append(x509.DNSName(h))
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "streaminc-bridge")]))
                .issuer_name(self.ca.subject).public_key(key.public_key())
                .serial_number(x509.random_serial_number())
                .not_valid_before(_now() - dt.timedelta(days=1))
                .not_valid_after(_now() + dt.timedelta(days=self.cert_days))
                .add_extension(x509.SubjectAlternativeName(names), critical=False)
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(self._aki(), critical=False)
                .sign(self.ca_key, hashes.SHA256()))
        self._write("server.key", key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                    serialization.NoEncryption()), private=True)
        self._write("server.pem", cert.public_bytes(serialization.Encoding.PEM) + self.ca_pem().encode())

    def _aki(self) -> x509.AuthorityKeyIdentifier:
        return x509.AuthorityKeyIdentifier.from_issuer_public_key(self.ca_key.public_key())

    def ca_pem(self) -> str:
        return self.ca.public_bytes(serialization.Encoding.PEM).decode()

    def ca_fingerprint(self) -> str:
        return fingerprint(self.ca)

    # ----------------------------------------------------------------- devices

    def _devices(self) -> list[dict]:
        try:
            with open(self._p("devices.json"), encoding="utf-8") as f:
                d = json.load(f)
            return d if isinstance(d, list) else []
        except (OSError, ValueError):
            return []

    def _save_devices(self, devices: list[dict]) -> None:
        self._write("devices.json", json.dumps(devices, indent=1).encode())

    def devices(self) -> list[dict]:
        return self._devices()

    def issue(self, public_key_b64: str, name: str = "", owner: str = "owner") -> dict:
        """Sign a device certificate for a public key the device made (SubjectPublicKeyInfo, DER, base64)."""
        try:
            pub = serialization.load_der_public_key(base64.b64decode(public_key_b64))
        except (ValueError, TypeError) as e:
            raise ValueError("That isn't a public key") from e
        from cryptography.hazmat.primitives.asymmetric import rsa
        if isinstance(pub, rsa.RSAPublicKey):
            if pub.key_size < 2048:
                raise ValueError("Key too small")
        elif not isinstance(pub, ec.EllipticCurvePublicKey):
            raise ValueError("Use an EC or RSA key")
        label = (name or "Device").strip()[:60]
        serial = x509.random_serial_number()
        cert = (x509.CertificateBuilder()
                .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label),
                                         x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, owner[:60])]))
                .issuer_name(self.ca.subject).public_key(pub).serial_number(serial)
                .not_valid_before(_now() - dt.timedelta(days=1))
                .not_valid_after(_now() + dt.timedelta(days=self.cert_days))
                .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(self._aki(), critical=False)
                .sign(self.ca_key, hashes.SHA256()))
        rec = {"serial": format(serial, "x"), "name": label, "owner": owner, "issued": int(time.time()),
               "fingerprint": fingerprint(cert), "revoked": False}
        with self._lock:
            devices = self._devices()
            devices.append(rec)
            self._save_devices(devices)
        return {**rec, "cert": cert.public_bytes(serialization.Encoding.PEM).decode(), "ca": self.ca_pem(),
                "caFingerprint": self.ca_fingerprint()}

    def sign_csr(self, csr_pem: str, kind: str = "client", name: str = "", days: int = 365 * 10,
                 hosts: list[str] | None = None) -> dict:
        """Sign a certificate request (CSR, PEM) made by you elsewhere, with this bridge's own CA.
        kind "client": a certificate that passes the secure port's gate (the bridge key or a user's key is still
        needed behind it). kind "server": for one of your own services (names from the CSR plus `hosts`).
        It is listed with the devices and can be revoked/restored the same way."""
        try:
            csr = x509.load_pem_x509_csr(csr_pem.strip().encode())
        except ValueError as e:
            raise ValueError("That isn't a certificate request (PEM, -----BEGIN CERTIFICATE REQUEST-----)") from e
        if not csr.is_signature_valid:
            raise ValueError("The request's signature doesn't match its key")
        if kind not in ("client", "server"):
            raise ValueError("Choose client or server")
        pub = csr.public_key()
        from cryptography.hazmat.primitives.asymmetric import rsa
        if isinstance(pub, rsa.RSAPublicKey):
            if pub.key_size < 2048:
                raise ValueError("Key too small (RSA needs 2048 bits or more)")
        elif not isinstance(pub, ec.EllipticCurvePublicKey):
            raise ValueError("Use an EC or RSA key")
        days = max(1, min(int(days or 0), self.cert_days))
        cns = csr.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        label = (name or (str(cns[0].value) if cns else "") or "Certificate").strip()[:60]
        names: list[x509.GeneralName] = []
        try:
            names += list(csr.extensions.get_extension_for_class(x509.SubjectAlternativeName).value)
        except x509.ExtensionNotFound:
            pass
        for h in hosts or []:
            h = h.strip()
            if h:
                try:
                    names.append(x509.IPAddress(ipaddress.ip_address(h)))
                except ValueError:
                    names.append(x509.DNSName(h))
        if kind == "server" and not names and cns:
            names.append(x509.DNSName(str(cns[0].value)))
        serial = x509.random_serial_number()
        b = (x509.CertificateBuilder()
             .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, label),
                                      x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "owner")]))
             .issuer_name(self.ca.subject).public_key(pub).serial_number(serial)
             .not_valid_before(_now() - dt.timedelta(days=1))
             .not_valid_after(_now() + dt.timedelta(days=days))
             .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH if kind == "server"
                                                   else ExtendedKeyUsageOID.CLIENT_AUTH]), critical=False)
             .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
             .add_extension(x509.SubjectKeyIdentifier.from_public_key(pub), critical=False)
             .add_extension(self._aki(), critical=False))
        if names:
            b = b.add_extension(x509.SubjectAlternativeName(names), critical=False)
        cert = b.sign(self.ca_key, hashes.SHA256())
        rec = {"serial": format(serial, "x"), "name": label, "owner": "owner", "issued": int(time.time()),
               "fingerprint": fingerprint(cert), "revoked": False, "kind": kind, "fromCsr": True,
               "expires": int(cert.not_valid_after_utc.timestamp()),
               "names": [str(n.value) for n in names]}
        with self._lock:
            devices = self._devices()
            devices.append(rec)
            self._save_devices(devices)
        pem = cert.public_bytes(serialization.Encoding.PEM).decode()
        return {**rec, "cert": pem, "chain": pem + self.ca_pem(), "ca": self.ca_pem()}

    def set_revoked(self, serial: str, revoked: bool) -> dict:
        with self._lock:
            devices = self._devices()
            d = next((x for x in devices if x["serial"] == serial), None)
            if d is None:
                raise KeyError(serial)
            d["revoked"] = bool(revoked)
            self._save_devices(devices)
            self._write_crl(devices)
            return d

    def move_owner(self, old: str, new: str) -> int:
        """Merged users: the devices now belong to the user that stays (shown under their name)."""
        with self._lock:
            devices = self._devices()
            n = 0
            for d in devices:
                if d.get("owner") == old:
                    d["owner"] = new
                    d.setdefault("formerOwner", old)
                    n += 1
            if n:
                self._save_devices(devices)
            return n

    def revoke_owner(self, owner: str, revoked: bool = True) -> int:
        """All devices of one invited user (when the user is revoked or restored)."""
        with self._lock:
            devices = self._devices()
            n = 0
            for d in devices:
                if d.get("owner") == owner and d.get("revoked") != revoked:
                    d["revoked"] = revoked
                    n += 1
            if n:
                self._save_devices(devices)
                self._write_crl(devices)
            return n

    def _write_crl(self, devices: list[dict] | None = None) -> None:
        devices = self._devices() if devices is None else devices
        b = (x509.CertificateRevocationListBuilder().issuer_name(self.ca.subject)
             .last_update(_now() - dt.timedelta(minutes=5)).next_update(_now() + dt.timedelta(days=self.cert_days))
             .add_extension(self._aki(), critical=False).add_extension(x509.CRLNumber(int(time.time())), critical=False))
        for d in devices:
            if d.get("revoked"):
                b = b.add_revoked_certificate(x509.RevokedCertificateBuilder()
                                              .serial_number(int(d["serial"], 16)).revocation_date(_now()).build())
        crl = b.sign(self.ca_key, hashes.SHA256())
        self._write("crl.pem", crl.public_bytes(serialization.Encoding.PEM))

    # ----------------------------------------------------------------- TLS

    def server_context(self) -> ssl.SSLContext:
        """TLS for the gate: our server certificate, and a device certificate from our CA is required."""
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self._p("server.pem"), self._p("server.key"))
        ctx.load_verify_locations(cafile=self._p("ca.pem"))
        ctx.load_verify_locations(cafile=self._p("crl.pem"))
        ctx.verify_flags |= ssl.VERIFY_CRL_CHECK_LEAF
        # A paired device stays paired until you remove it (the revocation list): its certificate's end date (10
        # years) doesn't lock it out, and neither does a device whose own clock is wrong.
        ctx.verify_flags |= getattr(ssl, "VERIFY_X509_NO_CHECK_TIME", 0x200000)
        # Paired devices show their certificate (checked against our CA and the revocation list). A device without one
        # may only join with an invite code (Gate._invite_only): redeem the code and pair itself, nothing else.
        ctx.verify_mode = ssl.CERT_OPTIONAL
        return ctx


def short(fp: str) -> str:
    """First 8 bytes of a fingerprint, for people to compare (e.g. on the TV and the setup page)."""
    return ":".join(fp.split(":")[:8])


def public_key_id(public_key_b64: str) -> str:
    return hashlib.sha256(base64.b64decode(public_key_b64)).hexdigest()[:16]


# --------------------------------------------------------------------------- the gate

class Gate:
    """Accepts TLS connections that show a device certificate, and passes the bytes on to the plain bridge port."""

    def __init__(self, authority: Authority, port: int, upstream_port: int, host: str = "0.0.0.0"):
        self.authority, self.port, self.upstream_port, self.host = authority, port, upstream_port, host
        self._server: asyncio.base_events.Server | None = None
        self.error: str | None = None
        self._lock = asyncio.Lock()          # start / stop / restart one at a time (two restarts can't collide)
        self._retry: asyncio.Task | None = None
        self._stopped = False

    async def _bind(self) -> None:
        """Listen on the port; a port that is busy for a moment (an old bridge still stopping) is tried again."""
        last: OSError | None = None
        for attempt in range(6):
            try:
                self._server = await asyncio.start_server(self._handle, self.host, self.port, reuse_address=True,
                                                          ssl=self.authority.server_context(), ssl_handshake_timeout=15)
                self.error = None
                return
            except OSError as e:
                last = e
                if e.errno != 98 and getattr(e, "winerror", None) != 10048:   # only "address already in use" waits
                    break
                await asyncio.sleep(min(0.5 * (attempt + 1), 2))
        self._server = None
        self.error = (f"Secure port {self.port} unavailable: {last}. Another program (or an older Streaminc bridge "
                      f"still running) uses port {self.port}; the bridge keeps trying every 30 seconds.")

    async def _keep_trying(self) -> None:
        while not self._stopped and self._server is None:
            await asyncio.sleep(30)
            async with self._lock:
                if not self._stopped and self._server is None:
                    await self._bind()

    async def start(self) -> None:
        async with self._lock:
            self._stopped = False
            if self._server is None:
                await self._bind()
            if self._server is None and (self._retry is None or self._retry.done()):
                self._retry = asyncio.create_task(self._keep_trying())

    async def _close(self) -> None:
        if self._server is not None:
            self._server.close()
            try:
                await asyncio.wait_for(self._server.wait_closed(), 2)
            except asyncio.TimeoutError:
                pass
            self._server = None

    async def stop(self) -> None:
        async with self._lock:
            self._stopped = True
            if self._retry is not None:
                self._retry.cancel()
            await self._close()

    async def restart(self) -> None:
        """New revocation list or certificate: new connections use it at once."""
        async with self._lock:
            await self._close()
            await self._bind()
        if self._server is None and (self._retry is None or self._retry.done()):
            self._retry = asyncio.create_task(self._keep_trying())

    @property
    def bound_port(self) -> int:
        return self._server.sockets[0].getsockname()[1] if self._server else self.port

    @property
    def running(self) -> bool:
        return self._server is not None

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if not writer.get_extra_info("peercert"):
            try:
                await _invite_only(self.upstream_port, reader, writer)
            finally:
                try:
                    writer.close()
                except Exception:  # noqa: BLE001
                    pass
            return
        try:
            up_r, up_w = await asyncio.open_connection("127.0.0.1", self.upstream_port)
        except OSError:
            writer.close()
            return

        async def pump(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
            try:
                while data := await src.read(64 * 1024):
                    dst.write(data)
                    await dst.drain()
            except (ConnectionError, asyncio.IncompleteReadError, ssl.SSLError, OSError):
                pass
            finally:
                try:
                    dst.close()
                except Exception:  # noqa: BLE001
                    pass

        await asyncio.gather(pump(reader, up_w), pump(up_r, writer))


# A device without a certificate (not paired yet) may make exactly one of these requests per connection:
# redeem an invite code, or pair itself with the key that code gave it. Everything else needs a paired device.
INVITE_ONLY = re.compile(rb"^POST /api/(join|devices/enroll) HTTP/1\.[01]$")
UNPAIRED_HEADER = b"X-Streaminc-Unpaired"
_MAX_HEAD, _MAX_BODY = 8 * 1024, 16 * 1024


def _refuse(text: str) -> bytes:
    body = json.dumps({"detail": text}).encode()
    return (f"HTTP/1.1 403 Forbidden\r\nContent-Type: application/json\r\nContent-Length: {len(body)}\r\n"
            f"Connection: close\r\n\r\n").encode() + body


async def _invite_only(upstream_port: int, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        head = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), 15)
    except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, asyncio.TimeoutError, ConnectionError, ssl.SSLError, OSError):
        return
    if len(head) > _MAX_HEAD:
        return
    lines = head[:-4].split(b"\r\n")
    if not INVITE_ONLY.match(lines[0]):
        writer.write(_refuse("This device isn't paired with the bridge. Join with an invite code in the streaminc app, "
                             "or pair it once at home."))
        await writer.drain()
        return
    length, kept = 0, [lines[0]]
    for ln in lines[1:]:
        name = ln.split(b":", 1)[0].strip().lower()
        if name in (b"connection", b"keep-alive", b"transfer-encoding", b"x-forwarded-for", UNPAIRED_HEADER.lower()):
            continue   # set by the gate below (a client can't claim to be paired or fake its address)
        if name == b"content-length":
            try:
                length = int(ln.split(b":", 1)[1].strip())
            except ValueError:
                return
        kept.append(ln)
    if length > _MAX_BODY:
        return
    peer = writer.get_extra_info("peername")
    kept += [b"Connection: close", b"X-Forwarded-For: " + str(peer[0] if peer else "?").encode(), UNPAIRED_HEADER + b": 1"]
    try:
        body = await asyncio.wait_for(reader.readexactly(length), 15) if length else b""
        up_r, up_w = await asyncio.open_connection("127.0.0.1", upstream_port)
    except (asyncio.IncompleteReadError, asyncio.TimeoutError, ConnectionError, OSError):
        return
    try:
        up_w.write(b"\r\n".join(kept) + b"\r\n\r\n" + body)
        await up_w.drain()
        while data := await up_r.read(64 * 1024):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, ssl.SSLError, OSError):
        pass
    finally:
        try:
            up_w.close()
        except Exception:  # noqa: BLE001
            pass
