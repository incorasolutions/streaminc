"""Secure connection: only devices with a certificate from the bridge's own CA get through the TLS gate
(a device without one may only join with an invite code)."""
import asyncio
import base64
import ssl

import httpx
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

from app import main
from app import tls
from app import users as users_mod


def device_key(tmp_path, name="dev"):
    key = ec.generate_private_key(ec.SECP256R1())
    pub = base64.b64encode(key.public_key().public_bytes(serialization.Encoding.DER,
                                                        serialization.PublicFormat.SubjectPublicKeyInfo)).decode()
    kp = tmp_path / f"{name}.key"
    kp.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()))
    return pub, kp


def client_ctx(ca_pem: str, cert_path=None, key_path=None) -> ssl.SSLContext:
    ctx = ssl.create_default_context(cadata=ca_pem)   # trust only the bridge's CA (pinning)
    if cert_path:
        ctx.load_cert_chain(cert_path, key_path)
    return ctx


async def upstream():
    async def handle(r, w):
        await r.read(1024)
        w.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
        await w.drain()
        w.close()
    srv = await asyncio.start_server(handle, "127.0.0.1", 0)
    return srv, srv.sockets[0].getsockname()[1]


async def talk(port, ctx) -> bytes:
    r, w = await asyncio.open_connection("127.0.0.1", port, ssl=ctx, server_hostname="streaminc-bridge")
    w.write(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
    await w.drain()
    data = await asyncio.wait_for(r.read(), 5)
    w.close()
    return data


async def test_gate_lets_only_paired_devices_in(tmp_path):
    a = tls.Authority(str(tmp_path / "tls"))
    pub, keyfile = device_key(tmp_path)
    rec = a.issue(pub, "Living room TV")
    certfile = tmp_path / "dev.pem"
    certfile.write_text(rec["cert"])
    up, up_port = await upstream()
    gate = tls.Gate(a, 0, up_port, host="127.0.0.1")
    await gate.start()
    try:
        port = gate.bound_port
        assert (await talk(port, client_ctx(rec["ca"], certfile, keyfile))).endswith(b"ok")
        # no device certificate: only joining with an invite code; anything else is refused (never reaches the bridge)
        data = await talk(port, client_ctx(rec["ca"]))
        assert data.startswith(b"HTTP/1.1 403") and b"isn't paired" in data
        # a certificate from another CA: refused
        other = tls.Authority(str(tmp_path / "other"))
        pub2, key2 = device_key(tmp_path, "stranger")
        stranger = other.issue(pub2, "Stranger")
        (tmp_path / "stranger.pem").write_text(stranger["cert"])
        with pytest.raises((ssl.SSLError, ConnectionError, asyncio.IncompleteReadError)):
            data = await talk(port, client_ctx(rec["ca"], tmp_path / "stranger.pem", key2))
            assert not data
            raise ConnectionError("closed")
        # the app pins the CA: a bridge with another CA is not trusted
        with pytest.raises(ssl.SSLError):
            await talk(port, client_ctx(stranger["ca"], certfile, keyfile))
        # revoked: refused at once; restored: works again (nothing deleted)
        a.set_revoked(rec["serial"], True)
        await gate.restart()
        port = gate.bound_port
        with pytest.raises((ssl.SSLError, ConnectionError, asyncio.IncompleteReadError)):
            data = await talk(port, client_ctx(rec["ca"], certfile, keyfile))
            assert not data
            raise ConnectionError("closed")
        a.set_revoked(rec["serial"], False)
        await gate.restart()
        assert (await talk(gate.bound_port, client_ctx(rec["ca"], certfile, keyfile))).endswith(b"ok")
        assert len(a.devices()) == 1
    finally:
        await gate.stop()
        up.close()


def test_authority_survives_restart(tmp_path):
    a = tls.Authority(str(tmp_path / "tls"))
    b = tls.Authority(str(tmp_path / "tls"))   # same folder: same CA, not a new one
    assert a.ca_fingerprint() == b.ca_fingerprint()
    assert oct((tmp_path / "tls" / "ca.key").stat().st_mode)[-3:] == "600"
    with pytest.raises(ValueError):
        a.issue(base64.b64encode(b"nonsense").decode())


async def test_enroll_endpoint_and_user_revoke(monkeypatch, tmp_path):
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "owner-key")
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    monkeypatch.setattr(main, "_gate", None)
    monkeypatch.setattr(main, "_join_fails", {})
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://t") as c:
        pub, _ = device_key(tmp_path)
        assert (await c.post("/api/devices/enroll", json={"publicKey": pub})).status_code == 401  # key needed
        r = (await c.post("/api/devices/enroll", headers={"X-Api-Key": "owner-key"},
                          json={"publicKey": pub, "name": "Living room TV"})).json()
        cert = x509.load_pem_x509_certificate(r["cert"].encode())
        ca = x509.load_pem_x509_certificate(r["ca"].encode())
        cert.verify_directly_issued_by(ca)
        assert r["port"] == main.TLS_PORT and r["caFingerprint"].count(":") == 31
        # an invited user's device belongs to that user: revoking the user revokes the device too
        inv = (await c.post("/api/invites", headers={"X-Api-Key": "owner-key"}, json={})).json()
        j = (await c.post("/api/join", json={"code": inv["code"]})).json()
        pub2, _ = device_key(tmp_path, "ana")
        await c.post("/api/devices/enroll", headers={"X-Api-Key": j["key"]}, json={"publicKey": pub2, "name": "Ana's phone"})
        devs = (await c.get("/api/devices", headers={"X-Api-Key": "owner-key"})).json()
        assert [d["ownerName"] for d in devs["devices"]] == ["Owner", "Guest 1"]
        assert (await c.get("/api/devices", headers={"X-Api-Key": j["key"]})).status_code == 403  # owner only
        uid = (await c.get("/api/users", headers={"X-Api-Key": "owner-key"})).json()["users"][0]["id"]
        await c.put(f"/api/users/{uid}", headers={"X-Api-Key": "owner-key"}, json={"revoked": True})
        devs = (await c.get("/api/devices", headers={"X-Api-Key": "owner-key"})).json()["devices"]
        assert [d["revoked"] for d in devs] == [False, True]



async def raw(port, ctx, method, path, body=b"", headers=()):
    r, w = await asyncio.open_connection("127.0.0.1", port, ssl=ctx, server_hostname="streaminc-bridge")
    head = [f"{method} {path} HTTP/1.1", "Host: x", f"Content-Length: {len(body)}", "Content-Type: application/json", *headers]
    w.write(("\r\n".join(head) + "\r\n\r\n").encode() + body)
    await w.drain()
    data = await asyncio.wait_for(r.read(), 10)
    w.close()
    status = int(data.split(b" ", 2)[1])
    import json as _j
    payload = data.split(b"\r\n\r\n", 1)[1]
    try:
        return status, _j.loads(payload)
    except ValueError:
        return status, payload


async def test_join_from_outside_with_invite_code(monkeypatch, tmp_path):
    """From outside (secure port, no certificate yet): redeem an invite code and pair this device; nothing else."""
    import json as _j
    import uvicorn
    monkeypatch.setattr(main.cfg, "CONFIG_FILE", str(tmp_path / "settings.json"))
    monkeypatch.setattr(main.settings, "api_key", "owner-key")
    monkeypatch.setattr(main, "users_store", users_mod.Users(str(tmp_path / "users.json")))
    monkeypatch.setattr(main, "_join_fails", {})
    a = main.authority()
    server = uvicorn.Server(uvicorn.Config(main.app, host="127.0.0.1", port=0, log_level="warning", lifespan="off"))
    task = asyncio.create_task(server.serve())
    while not server.started:
        await asyncio.sleep(0.05)
    up_port = server.servers[0].sockets[0].getsockname()[1]
    gate = tls.Gate(a, 0, up_port, host="127.0.0.1")
    await gate.start()
    try:
        port, ca = gate.bound_port, a.ca_pem()
        plain = client_ctx(ca)
        inv = main.users_store.create_invite("Ana", "standard", True, False, False, 7, 1, 0)
        # anything but joining: refused
        assert (await raw(port, plain, "GET", "/api/library"))[0] == 403
        assert (await raw(port, plain, "GET", "/api/health", headers=["X-Api-Key: owner-key"]))[0] == 403
        # a client can't pretend to be paired or fake its address
        st, _ = await raw(port, plain, "GET", "/api/library", headers=["X-Streaminc-Unpaired: 0"])
        assert st == 403
        # the owner key can't pair a device from outside
        pub0, _ = device_key(tmp_path, "intruder")
        st, d = await raw(port, plain, "POST", "/api/devices/enroll", _j.dumps({"publicKey": pub0}).encode(), ["X-Api-Key: owner-key"])
        assert st == 403 and "at home" in d["detail"]
        # Control: "everyone" lets your own key pair from outside; "nobody" closes joining too
        main.settings.pair_outside = "everyone"
        st, _ = await raw(port, plain, "POST", "/api/devices/enroll", _j.dumps({"publicKey": pub0, "name": "Away PC"}).encode(), ["X-Api-Key: owner-key"])
        assert st == 200
        a.set_revoked(a.devices()[0]["serial"], True)
        main.settings.pair_outside = "nobody"
        st, d = await raw(port, plain, "POST", "/api/join", _j.dumps({"code": inv["code"]}).encode())
        assert st == 403 and "at home" in d["detail"]
        main.settings.pair_outside = "invited"
        # wrong code: refused (and counted for that address)
        assert (await raw(port, plain, "POST", "/api/join", b'{"code":"AAAA-BBBB"}'))[0] == 404
        # the invite: redeem, then pair this PC with the key it gave
        st, j = await raw(port, plain, "POST", "/api/join", _j.dumps({"code": inv["code"], "device": "Zorin PC"}).encode())
        assert st == 200 and j["key"]
        pub, keyfile = device_key(tmp_path, "zorin")
        st, e = await raw(port, plain, "POST", "/api/devices/enroll", _j.dumps({"publicKey": pub, "name": "Zorin PC"}).encode(),
                          [f"X-Api-Key: {j['key']}"])
        assert st == 200 and e["cert"]
        # used up: the same code doesn't work twice
        assert (await raw(port, plain, "POST", "/api/join", _j.dumps({"code": inv["code"]}).encode()))[0] == 404
        # now paired: the full bridge, with the device certificate
        (tmp_path / "zorin.pem").write_text(e["cert"])
        paired = client_ctx(ca, tmp_path / "zorin.pem", keyfile)
        st, h = await raw(port, paired, "GET", "/api/health", headers=[f"X-Api-Key: {j['key']}"])
        assert st == 200
        devs = a.devices()
        assert [d["name"] for d in devs if not d["revoked"]] == ["Zorin PC"]
    finally:
        await gate.stop()
        server.should_exit = True
        await task


async def test_gate_restarts_never_collide_and_retry_a_busy_port(tmp_path):
    """Several restarts at once (devices pairing / revoked together) never leave the port 'already in use';
    a port that is busy at start is taken as soon as it frees up."""
    import socket
    a = tls.Authority(str(tmp_path / "tls"))
    up, up_port = await upstream()
    blocker = socket.socket(); blocker.bind(("127.0.0.1", 0)); blocker.listen()
    port = blocker.getsockname()[1]
    gate = tls.Gate(a, port, up_port, host="127.0.0.1")
    try:
        await gate.start()                       # busy: an error, and it keeps trying
        assert not gate.running and "uses port" in gate.error
        blocker.close()
        await gate.restart()
        assert gate.running and gate.error is None
        await asyncio.gather(*(gate.restart() for _ in range(5)))   # five restarts at the same time
        assert gate.running and gate.error is None
    finally:
        await gate.stop()
        up.close()


def test_certificate_and_revocation_list_renew_themselves(tmp_path, monkeypatch):
    """They last 10 years; with less than a year left the bridge makes new ones by itself, keeping its names
    and the removed devices. Paired devices notice nothing (they trust the CA)."""
    import datetime as dt
    a = tls.Authority(str(tmp_path))
    a.make_server_cert(["incora.example.org"])
    ca_before = a.ca_pem()
    assert a.renew_if_due() == []
    later = tls._now() + dt.timedelta(days=365 * 9 + 200)
    monkeypatch.setattr(tls, "_now", lambda: later)
    assert a.renew_if_due() == ["server certificate", "revocation list"]
    cert = x509.load_pem_x509_certificates(open(tmp_path / "server.pem", "rb").read())[0]
    names = [str(n.value) for n in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value]
    assert "incora.example.org" in names and "streaminc-bridge" in names
    assert cert.not_valid_after_utc > later + dt.timedelta(days=365 * 9)
    assert a.ca_pem() == ca_before
    assert a.renew_if_due() == []
    assert tls.Authority(str(tmp_path)).ca_pem() == ca_before
    assert a.server_context().verify_flags & 0x200000      # OpenSSL X509_V_FLAG_NO_CHECK_TIME


def _csr(cn, sans=(), key=None):
    from cryptography.hazmat.primitives import hashes
    from cryptography.x509.oid import NameOID
    key = key or ec.generate_private_key(ec.SECP256R1())
    b = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]))
    if sans:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(s) for s in sans]), critical=False)
    return key, b.sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.PEM).decode()


async def test_owner_signs_a_csr_and_it_works_at_the_gate(tmp_path):
    """Certificates made locally from your own request: a client one passes the gate, revoking it stops it."""
    a = tls.Authority(str(tmp_path / "tls"))
    key, csr = _csr("my-laptop")
    rec = a.sign_csr(csr, "client", days=30)
    assert rec["kind"] == "client" and rec["fromCsr"] and rec["name"] == "my-laptop"
    assert [d["serial"] for d in a.devices()] == [rec["serial"]]
    (tmp_path / "c.pem").write_text(rec["cert"])
    (tmp_path / "c.key").write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                       serialization.NoEncryption()))
    up, up_port = await upstream()
    gate = tls.Gate(a, 0, up_port, host="127.0.0.1")
    await gate.start()
    try:
        assert (await talk(gate.bound_port, client_ctx(rec["ca"], tmp_path / "c.pem", tmp_path / "c.key"))).endswith(b"ok")
        a.set_revoked(rec["serial"], True)
        await gate.restart()
        with pytest.raises((ssl.SSLError, ConnectionError, asyncio.IncompleteReadError)):
            data = await talk(gate.bound_port, client_ctx(rec["ca"], tmp_path / "c.pem", tmp_path / "c.key"))
            assert not data
            raise ConnectionError("closed")
    finally:
        await gate.stop()
        up.close()


def test_server_csr_and_bad_requests(tmp_path):
    from cryptography.x509.oid import ExtendedKeyUsageOID
    a = tls.Authority(str(tmp_path))
    _, csr = _csr("nas.home", ["nas.home"])
    rec = a.sign_csr(csr, "server", days=99999, hosts=["192.168.1.5"])
    cert = x509.load_pem_x509_certificate(rec["cert"].encode())
    assert rec["names"] == ["nas.home", "192.168.1.5"]
    assert ExtendedKeyUsageOID.SERVER_AUTH in cert.extensions.get_extension_for_class(x509.ExtendedKeyUsage).value
    assert (cert.not_valid_after_utc - cert.not_valid_before_utc).days <= 3651
    for bad in ("hello", csr.replace("MI", "MA", 1)):
        with pytest.raises(ValueError):
            a.sign_csr(bad, "client")
    with pytest.raises(ValueError):
        a.sign_csr(csr, "ca")
