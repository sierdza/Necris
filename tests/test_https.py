"""HTTPS between the client and a real server process (stage 8).

On a VPS, Caddy holds the certificate; here the server itself speaks HTTPS with a certificate
from a throw-away test authority (trustme), so the client's TLS code is exercised for real: a
conversation works when the certificate is trusted, and a server whose certificate is not
trusted (self-signed, or someone pretending to be the server) is refused before anything is sent.
"""

import secrets

import httpx
import pytest
import trustme

from client.core.api import ServerApi, UntrustedCertificate
from client.core.messenger import Messenger
from client.core.storage import FAST_KDF_FOR_TESTS, LocalStore, MessageStatus
from common.identity import Identity
from common.protocol import PUSH_NEW_PACKET
from tests.helpers import CLIENT_ADDRESS, TlsFiles, running_server

PASSWORD = secrets.token_urlsafe(16)


@pytest.fixture(scope="module")
def authority():
    return trustme.CA()


def _tls(tmp_path, authority, name="localhost") -> TlsFiles:
    certificate = authority.issue_cert(name)
    certfile, keyfile = tmp_path / "cert.pem", tmp_path / "key.pem"
    certificate.cert_chain_pems[0].write_to_path(str(certfile))
    for extra in certificate.cert_chain_pems[1:]:
        with certfile.open("ab") as file:
            file.write(extra.bytes())
    certificate.private_key_pem.write_to_path(str(keyfile))
    context = httpx.create_ssl_context()
    authority.configure_trust(context)
    if name != "localhost":
        # Only for the test's own "is the server up?" check, which connects to "localhost".
        context.check_hostname = False
    return TlsFiles(certfile, keyfile, context)


def _user(path, base_url, verify) -> Messenger:
    store = LocalStore.create(path, PASSWORD, Identity.generate(), base_url, kdf=FAST_KDF_FOR_TESTS)
    http = httpx.Client(base_url=base_url, verify=verify, trust_env=False, timeout=30)
    return Messenger(store, ServerApi(store.identity(), http=http, tls=verify))


def test_conversation_works_over_https(tmp_path, authority):
    tls = _tls(tmp_path, authority)
    with running_server(tmp_path, tls) as (base_url, log_path):
        assert base_url.startswith("https://")
        alice = _user(tmp_path / "alice.db", base_url, tls.client_context)
        bob = _user(tmp_path / "bob.db", base_url, tls.client_context)
        alice.add_contact(bob.share_code())
        alice.send_text(bob.my_id, "Cześć przez HTTPS!")
        bob.sync()
        bob.accept_request(alice.my_id)
        alice.sync()
        assert bob.messages(alice.my_id)[0].text == "Cześć przez HTTPS!"
        assert alice.messages(bob.my_id)[0].status == MessageStatus.DELIVERED
        # The push channel works over TLS too (wss://).
        with bob.open_push() as push:
            alice.send_text(bob.my_id, "Druga")
            assert push.recv(timeout=5) == PUSH_NEW_PACKET
        alice_id = alice.my_id
        alice.close()
        bob.close()
    output = log_path.read_text(encoding="utf-8", errors="replace")
    for secret in [CLIENT_ADDRESS, alice_id, "Cześć"]:
        assert secret not in output


def test_certificate_from_an_unknown_authority_is_refused(tmp_path, authority):
    """Like a self-signed certificate, or an attacker in the middle with their own certificate.

    The client is built exactly as the app builds it (only public authorities are trusted).
    """
    tls = _tls(tmp_path, authority)
    with running_server(tmp_path, tls) as (base_url, _log):
        store = LocalStore.create(
            tmp_path / "a.db", PASSWORD, Identity.generate(), base_url, kdf=FAST_KDF_FOR_TESTS
        )
        alice = Messenger(store, ServerApi(store.identity(), base_url=store.server_url()))
        with pytest.raises(UntrustedCertificate):
            alice.share_code()
        with pytest.raises(UntrustedCertificate):
            alice.open_push()  # the push channel checks the certificate the same way
        assert alice.sync().offline  # sync reports "no connection" instead of crashing
        alice.close()


def test_certificate_for_another_name_is_refused(tmp_path, authority):
    """A certificate from a trusted authority, but for a different server name, is refused."""
    tls = _tls(tmp_path, authority, name="inny-serwer.example.com")
    with running_server(tmp_path, tls) as (base_url, _log):
        strict = httpx.create_ssl_context()
        authority.configure_trust(strict)
        alice = _user(tmp_path / "alice.db", base_url, strict)
        with pytest.raises(UntrustedCertificate):
            alice.share_code()
        with pytest.raises(UntrustedCertificate):
            alice.open_push()
        alice.close()
