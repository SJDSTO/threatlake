"""Benachrichtigungen: richtige Hersteller, jede Lücke einmal, kein Verlust bei Fehlern."""

import smtplib
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest
import respx

from threatlake_collectors import notify as n
from threatlake_collectors.epss import EPSS_URL
from threatlake_collectors.nvd import NVD_URL

from .conftest import load


@pytest.fixture
def mail(settings):
    return settings.model_copy(
        update={
            "notify_vendors": "microsoft, Check Point",
            "notify_email_to": "an@example.com",
            "smtp_user": "von@example.com",
            "smtp_password": "abcd efgh",
        }
    )


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(n, "send", lambda settings, subject, body: sent.append((subject, body)))
    return sent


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


def test_settings_must_be_complete(settings, mail):
    assert n.missing_settings(settings) == ["NOTIFY_VENDORS", "NOTIFY_EMAIL_TO", "SMTP_USER", "SMTP_PASSWORD"]
    assert n.missing_settings(mail) == []
    assert n.vendors(mail) == ["microsoft", "Check Point"]


def test_send_uses_tls_before_login(mail, monkeypatch):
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
    n.send(mail, "Lücke\r\nBcc: x@example.com", "Text")
    assert calls[:3] == [("smtp.gmail.com", 587), "tls", ("von@example.com", "abcdefgh")]
    assert calls[3]["Subject"] == "Lücke Bcc: x@example.com" and calls[3]["Bcc"] is None


def add_kev(conn, cve_id, vendor):
    conn.execute(
        "INSERT INTO kev (cve_id, vendor, product, date_added) VALUES (%s, %s, 'Produkt', '2026-12-22')",
        (cve_id, vendor),
    )


@pytest.mark.integration
def test_every_new_entry_is_mailed_once(mail, conn, outbox, monkeypatch):
    monkeypatch.setattr(n, "enrich", lambda *a: None)
    add_kev(conn, "CVE-2020-1", "Microsoft")
    assert n.notify(conn, mail) == 0 and outbox == []  # Bestand löst nichts aus

    add_kev(conn, "CVE-2026-1", "Microsoft")
    add_kev(conn, "CVE-2026-2", "Check Point")
    add_kev(conn, "CVE-2026-3", "Cisco")

    def broken(*args):
        raise smtplib.SMTPServerDisconnected("weg")

    with monkeypatch.context() as m:
        m.setattr(n, "send", broken)
        with pytest.raises(smtplib.SMTPServerDisconnected):
            n.notify(conn, mail)
    assert "Neue Lücken gefunden, aber noch nicht per E-Mail gemeldet" in n.problems(
        conn, mail, datetime.now(UTC)
    )

    assert n.notify(conn, mail) == 2  # nach dem Fehler nachgeholt
    assert n.notify(conn, mail) == 0
    assert len(outbox) == 1 and "CVE-2026-1" in outbox[0][1] and "CVE-2026-3" not in outbox[0][1]

    more = mail.model_copy(update={"notify_vendors": "Cisco"})
    assert n.notify(conn, more) == 0  # später ergänzter Hersteller: alte Einträge bleiben still
    add_kev(conn, "CVE-2026-4", "Cisco")
    assert n.notify(conn, more) == 1
    assert n.unknown_vendors(conn, mail.model_copy(update={"notify_vendors": "Mircosoft,cisco,*"})) == [
        "Mircosoft"
    ]


@pytest.mark.integration
def test_cycle_collects_only_when_due_and_enriches(mail, conn, outbox):
    conn.execute("TRUNCATE kev, kev_notified, ingest_run")
    conn.execute("INSERT INTO kev_notified (cve_id, emailed) VALUES ('CVE-2024-21413', false)")
    nvd = load("nvd_page.json")
    item = next(v for v in nvd["vulnerabilities"] if v["cve"]["id"] == "CVE-2024-21412")
    with respx.mock:
        kev = respx.get(mail.kev_url).mock(return_value=httpx.Response(200, json=load("kev.json")))
        respx.get(NVD_URL).mock(return_value=httpx.Response(200, json={"vulnerabilities": [item]}))
        respx.get(EPSS_URL).mock(return_value=httpx.Response(200, json=load("epss.json")))
        assert n.cycle(conn, mail)
        assert n.cycle(conn, mail)
        assert kev.call_count == 1
    assert len(outbox) == 1
    assert "CVE-2024-21412" in outbox[0][1] and "CVSS" in outbox[0][1] and "%" in outbox[0][1]
    assert n.problems(conn, mail, datetime.now(UTC)) == []
    assert n.problems(conn, mail, datetime.now(UTC) + timedelta(hours=4)) == ["KEV-Abruf überfällig"]


@pytest.mark.integration
def test_enrich_failure_does_not_block_mail(mail, conn, outbox, monkeypatch):
    add_kev(conn, "CVE-2026-9", "Microsoft")

    def down(*args, **kwargs):
        raise httpx.ConnectError("weg")

    monkeypatch.setattr(n, "get_json", down)
    assert n.notify(conn, mail) == 1
    assert "noch keine Bewertung" in outbox[0][1]
