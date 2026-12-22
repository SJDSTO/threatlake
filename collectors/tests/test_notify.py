"""Benachrichtigungen: richtige Hersteller, jede Lücke einmal, kein Verlust bei Fehlern."""

import base64
import hmac
import smtplib
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
import respx
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from threatlake_collectors import notify as n
from threatlake_collectors.epss import EPSS_URL
from threatlake_collectors.nvd import NVD_URL

from .conftest import load

BOX = n.Mailbox(
    ("microsoft", "Check Point"), False, "an@example.com", "smtp.example.com", 587, "von@example.com", "abc"
)


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(n, "send", lambda box, subject, body: sent.append((subject, body)))
    return sent


@pytest.fixture
def mail(settings):
    return settings.model_copy(update={"admin_api_key": "test-key"})


def row(**kw):
    base = {
        "cve_id": "CVE-2026-1", "vendor": "Microsoft", "product": "Windows", "vulnerability_name": "Test",
        "date_added": date(2026, 12, 22), "ransomware_use": "Known", "cvss_score": None,
        "cvss_severity": None, "epss": None,
    }  # fmt: skip
    return base | kw


def test_compose_handles_missing_and_present_scores():
    subject, body = n.compose([row()])
    assert subject == "ThreatLake: CVE-2026-1 wird ausgenutzt (Microsoft)"
    assert "noch keine Bewertung" in body and "noch kein Wert" in body and "ja, bekannt" in body
    subject, body = n.compose(
        [row(cvss_score=9.8, cvss_severity="CRITICAL", epss=0.943), row(vendor="Cisco")]
    )
    assert subject == "ThreatLake: 2 neue ausgenutzte Lücken (Cisco, Microsoft)"
    assert "CRITICAL (CVSS 9.8)" in body and "94,3 %" in body


def test_decrypts_what_the_api_encrypted():
    """Wert stammt aus PasswordCipher.java; bricht der Test, passen Dienst und API nicht mehr zusammen."""
    value = "bxDCMtc0UREM8s5zHiHACbp1AMahYopnYiiyk9bbIWwtF/YD8NMlfuc="
    args = (value, "smtp.example.com", 587, "von@example.com")
    assert n.decrypt("test-key", *args) == "geheim-äöü"
    with pytest.raises(InvalidTag):
        n.decrypt("anderer-key", *args)
    with pytest.raises(InvalidTag):
        n.decrypt("test-key", value, "smtp.evil.example", 587, "von@example.com")


def test_send_uses_tls_before_login(monkeypatch):
    calls = []

    class FakeSmtp:
        def __init__(self, host, port, timeout):
            calls.append((host, port))

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            pass

        def starttls(self, context):
            calls.append("tls")

        def login(self, user, password):
            calls.append((user, password))

        def send_message(self, message):
            calls.append(message)

    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    gmail = replace(BOX, host="smtp.gmail.com", password="abcd efgh")
    n.send(gmail, "Lücke\r\nBcc: x@example.com", "Text")
    assert calls[:3] == [("smtp.gmail.com", 587), "tls", ("von@example.com", "abcdefgh")]
    assert calls[3]["Subject"] == "Lücke Bcc: x@example.com" and calls[3]["Bcc"] is None


def test_send_explains_a_refused_login(monkeypatch):
    def refuse(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"nein")

    monkeypatch.setattr(smtplib, "SMTP", refuse)
    with pytest.raises(n.NotifyError, match="App-Passwort"):
        n.send(BOX, "x", "x")


def save(conn, *, vendors=("microsoft", "Check Point"), all_vendors=False, enabled=True):
    """Einstellungen speichern wie die API; das Passwort ist hier mit demselben Verfahren verschlüsselt."""
    nonce = b"0" * 12
    key = hmac.digest(b"test-key", b"threatlake:smtp-password:v1", "sha256")
    aad = b"smtp.example.com|587|von@example.com"
    secret = base64.b64encode(nonce + AESGCM(key).encrypt(nonce, b"abc", aad)).decode()
    conn.execute("DELETE FROM notify_settings")
    conn.execute(
        "INSERT INTO notify_settings (enabled, all_vendors, vendors, email_to, smtp_host, smtp_port, "
        "smtp_user, smtp_password_enc) "
        "VALUES (%s, %s, %s, 'an@example.com', 'smtp.example.com', 587, 'von@example.com', %s)",
        (enabled, all_vendors, list(vendors), secret),
    )


def add_kev(conn, cve_id, vendor):
    conn.execute(
        "INSERT INTO kev (cve_id, vendor, product, date_added) VALUES (%s, %s, 'Produkt', '2026-12-22')",
        (cve_id, vendor),
    )


@pytest.fixture
def db(conn):
    conn.execute("TRUNCATE cve, kev, epss, kev_notified, ingest_run, notify_settings CASCADE")
    conn.execute(
        "UPDATE notify_state SET last_error = NULL, test_requested_at = NULL, test_finished_at = NULL, "
        "test_error = NULL"
    )
    return conn


@pytest.fixture
def no_enrich(monkeypatch):
    monkeypatch.setattr(n, "enrich", lambda *a: None)


@pytest.mark.integration
def test_every_new_entry_is_mailed_once(mail, db, outbox, no_enrich, monkeypatch):
    save(db)
    assert n.load_mailbox(db, mail) == BOX
    add_kev(db, "CVE-2020-1", "Microsoft")
    assert n.notify(db, mail) == 0 and outbox == []  # Bestand löst nichts aus

    add_kev(db, "CVE-2026-1", "Microsoft")
    add_kev(db, "CVE-2026-2", "Check Point")
    add_kev(db, "CVE-2026-3", "Cisco")

    def broken(*args):
        raise n.NotifyError("Server weg")

    db.execute("INSERT INTO ingest_run (source, status) VALUES ('kev', 'ok')")
    with monkeypatch.context() as m:
        m.setattr(n, "send", broken)
        assert not n.cycle(db, mail)
    assert n.problems(db, mail, datetime.now(UTC)) == ["Server weg"]

    assert n.cycle(db, mail)  # nach dem Fehler nachgeholt
    assert n.notify(db, mail) == 0
    assert len(outbox) == 1 and "CVE-2026-1" in outbox[0][1] and "CVE-2026-3" not in outbox[0][1]
    assert n.problems(db, mail, datetime.now(UTC)) == []

    save(db, vendors=["Cisco"])
    assert n.notify(db, mail) == 0  # später ergänzter Hersteller: alte Einträge bleiben still
    add_kev(db, "CVE-2026-4", "Cisco")
    assert n.notify(db, mail) == 1
    save(db, vendors=[], all_vendors=True)
    add_kev(db, "CVE-2026-5", "Irgendwer")
    assert n.notify(db, mail) == 1


@pytest.mark.integration
def test_entries_found_while_off_are_not_mailed_later(mail, db, outbox, no_enrich):
    add_kev(db, "CVE-2026-1", "Microsoft")
    assert n.notify(db, mail) == 0  # nichts eingerichtet
    save(db, enabled=False)
    add_kev(db, "CVE-2026-2", "Microsoft")
    assert n.notify(db, mail) == 0
    save(db)
    assert n.notify(db, mail) == 0 and outbox == []
    add_kev(db, "CVE-2026-3", "Microsoft")
    assert n.notify(db, mail) == 1


@pytest.mark.integration
def test_changed_admin_key_is_reported_and_loses_nothing(mail, db, outbox, no_enrich):
    save(db)
    db.execute("INSERT INTO kev_notified VALUES ('CVE-1999-1', false)")
    db.execute("INSERT INTO ingest_run (source, status) VALUES ('kev', 'ok')")
    add_kev(db, "CVE-2026-1", "Microsoft")
    assert not n.cycle(db, mail.model_copy(update={"admin_api_key": "neu"}))
    assert "nicht mehr lesbar" in n.problems(db, mail, datetime.now(UTC))[0]
    assert n.cycle(db, mail) and len(outbox) == 1


@pytest.mark.integration
def test_test_mail_on_request(mail, db, outbox):
    def request():
        db.execute("UPDATE notify_state SET test_requested_at = now()")
        n.handle_test(db, mail)
        n.handle_test(db, mail)  # wird nur einmal bearbeitet
        return db.execute("SELECT test_error FROM notify_state").fetchone()[0]

    n.handle_test(db, mail)
    assert outbox == []
    assert "noch kein Postfach" in request()
    add_kev(db, "CVE-2026-1", "Microsoft")
    save(db, enabled=False)
    assert request() is None
    assert len(outbox) == 1 and "CVE-2026-1" in outbox[0][1]


@pytest.mark.integration
def test_outdated_test_request_is_not_mailed(mail, db, outbox):
    save(db)
    db.execute("UPDATE notify_state SET test_requested_at = now() - interval '1 hour'")
    n.handle_test(db, mail)
    assert outbox == [] and "lief nicht" in db.execute("SELECT test_error FROM notify_state").fetchone()[0]


@pytest.mark.integration
def test_cycle_collects_only_when_due_and_enriches(mail, db, outbox):
    save(db)
    db.execute("INSERT INTO kev_notified (cve_id, emailed) VALUES ('CVE-2024-21413', false)")
    nvd = load("nvd_page.json")
    item = next(v for v in nvd["vulnerabilities"] if v["cve"]["id"] == "CVE-2024-21412")
    with respx.mock:
        kev = respx.get(mail.kev_url).mock(return_value=httpx.Response(200, json=load("kev.json")))
        respx.get(NVD_URL).mock(return_value=httpx.Response(200, json={"vulnerabilities": [item]}))
        respx.get(EPSS_URL).mock(return_value=httpx.Response(200, json=load("epss.json")))
        assert n.cycle(db, mail)
        assert n.cycle(db, mail)
        assert kev.call_count == 1
    assert len(outbox) == 1
    assert "CVE-2024-21412" in outbox[0][1] and "CVSS" in outbox[0][1] and "%" in outbox[0][1]
    assert n.problems(db, mail, datetime.now(UTC)) == []
    assert n.problems(db, mail, datetime.now(UTC) + timedelta(hours=4)) == ["KEV-Abruf überfällig"]


@pytest.mark.integration
def test_enrich_failure_does_not_block_mail(mail, db, outbox, monkeypatch):
    save(db)
    db.execute("INSERT INTO kev_notified VALUES ('CVE-1999-1', false)")
    add_kev(db, "CVE-2026-9", "Microsoft")

    def down(*args, **kwargs):
        raise httpx.ConnectError("weg")

    monkeypatch.setattr(n, "get_json", down)
    assert n.notify(db, mail) == 1
    assert "noch keine Bewertung" in outbox[0][1]
