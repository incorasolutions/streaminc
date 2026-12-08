"""The box right after a restart: its clock may be far behind (no clock battery), the network may be late."""
import datetime as dt
import http.server
import os
import socket
import ssl
import sys
import threading

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from streaminc_tv.bridge import Bridge, BridgeError  # noqa: E402
from streaminc_tv.store import Store  # noqa: E402


def pem(obj):
    if isinstance(obj, x509.Certificate):
        return obj.public_bytes(serialization.Encoding.PEM).decode()
    return obj.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                             serialization.NoEncryption()).decode()


def cert(name, key, issuer_name, issuer_key, start, ca=False):
    b = (x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)]))
         .issuer_name(issuer_name).public_key(key.public_key()).serial_number(x509.random_serial_number())
         .not_valid_before(start).not_valid_after(start + dt.timedelta(days=3650))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
         .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
         .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(issuer_key.public_key()), critical=False))
    if ca:
        b = b.add_extension(x509.KeyUsage(digital_signature=True, key_cert_sign=True, crl_sign=True, content_commitment=False,
                                          key_encipherment=False, data_encipherment=False, key_agreement=False,
                                          encipher_only=False, decipher_only=False), critical=True)
    else:
        b = b.add_extension(x509.SubjectAlternativeName([x509.IPAddress(__import__("ipaddress").ip_address("127.0.0.1"))]),
                            critical=False)
    return b.sign(issuer_key, hashes.SHA256())


@pytest.fixture(autouse=True)
def no_proxy(monkeypatch):
    for k in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "https_proxy", "http_proxy", "all_proxy"):
        monkeypatch.delenv(k, raising=False)


@pytest.fixture()
def future_bridge(tmp_path):
    """A secure bridge whose certificates only start being valid in 200 days: what a box with its clock 200 days
    behind sees after a restart."""
    later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=200)
    ca_key = ec.generate_private_key(ec.SECP256R1())
    ca_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "streaminc test CA")])
    ca = cert("streaminc test CA", ca_key, ca_name, ca_key, later, ca=True)
    srv_key, dev_key = ec.generate_private_key(ec.SECP256R1()), ec.generate_private_key(ec.SECP256R1())
    srv = cert("bridge", srv_key, ca_name, ca_key, later)
    dev = cert("box", dev_key, ca_name, ca_key, dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1))
    for n, v in (("srv.pem", pem(srv)), ("srv.key", pem(srv_key)), ("ca.pem", pem(ca))):
        (tmp_path / n).write_text(v)

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = b'{"ok": true, "secure": {"running": true}}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(str(tmp_path / "srv.pem"), str(tmp_path / "srv.key"))
    ctx.load_verify_locations(str(tmp_path / "ca.pem"))
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags |= 0x200000
    httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    store = Store(str(tmp_path / "settings.json"))
    store.set(bridgeUrl="http://127.0.0.1:1", apiKey="k", deviceCert=pem(dev), deviceKey=pem(dev_key), bridgeCa=pem(ca),
              securePort=httpd.server_address[1], lastRoute="home")
    yield store, httpd.server_address[1]
    httpd.shutdown()


def test_connects_although_the_box_clock_is_behind(future_bridge):
    store, port = future_bridge
    b = Bridge(store)
    h = b.connect("Test box")
    assert h["ok"] and b.route == "home" and b.address == f"https://127.0.0.1:{port}"


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_a_failed_connect_names_the_secure_address_and_keeps_the_pairing(future_bridge):
    store, _ = future_bridge
    port = free_port()                      # the network isn't there yet: nothing answers
    store.set(securePort=port)
    cert_before = store.get("deviceCert")
    b = Bridge(store)
    with pytest.raises(BridgeError) as e:
        b.connect("Test box")
    assert f"127.0.0.1:{port}" in str(e.value) and "secure address" in str(e.value)
    assert Store(store.path).get("apiKey") == "k" and Store(store.path).get("deviceCert") == cert_before   # nothing forgotten
