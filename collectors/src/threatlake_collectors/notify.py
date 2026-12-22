"""E-Mail bei neuen aktiv ausgenutzten Schwachstellen (CISA KEV) der eigenen Hersteller.

Hersteller und Postfach stellt man in der Weboberfläche ein; sie stehen in ``notify_settings``.
"""

import base64
import hashlib
import hmac
import smtplib
import ssl
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import psycopg
import structlog
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.rows import dict_row

from .epss import EPSS_URL, EpssCollector, EpssRecord
from .http import get_json, make_client
from .kev import KevCollector
from .nvd import NVD_URL, NvdCollector, parse_cve
from .settings import Settings

log = structlog.get_logger()
TEST_MAX_AGE = timedelta(minutes=10)


class NotifyError(Exception):
    """Fehler mit einer Meldung, die sich direkt an den Benutzer richtet (steht in der Weboberfläche)."""


# --- Einstellungen aus der Weboberfläche ----------------------------------------------------------


@dataclass(frozen=True)
class Mailbox:
    vendors: tuple[str, ...]
    all_vendors: bool
    to: str
    host: str
    port: int
    user: str
    password: str

    def wants(self, vendor: str) -> bool:
        return self.all_vendors or vendor.lower() in {v.lower() for v in self.vendors}


def decrypt(secret: str, value: str, host: str, port: int, user: str) -> str:
    """Gegenstück zu ``PasswordCipher`` in der API: Base64 aus 12 Byte Nonce und AES-256-GCM.

    Server und Benutzer sind mitgesichert: Wer nur die Datenbank ändern kann, lenkt das Passwort
    nicht auf einen fremden Server um.
    """
    key = hmac.digest(secret.encode(), b"threatlake:smtp-password:v1", hashlib.sha256)
    raw = base64.b64decode(value)
    return AESGCM(key).decrypt(raw[:12], raw[12:], f"{host}|{port}|{user}".encode()).decode()


def load_mailbox(
    conn: psycopg.Connection, settings: Settings, *, even_if_off: bool = False
) -> Mailbox | None:
    """Eingerichtetes Postfach oder None, wenn Benachrichtigungen aus oder nicht eingerichtet sind."""
    with conn.cursor(row_factory=dict_row) as cur:
        row = cur.execute("SELECT * FROM notify_settings").fetchone()
    if row is None or not (row["enabled"] or even_if_off):
        return None
    if not (row["smtp_password_enc"] and row["smtp_host"] and row["smtp_user"] and row["email_to"]):
        raise NotifyError("Das Postfach ist noch nicht vollständig eingetragen.")
    host, port, user = row["smtp_host"], row["smtp_port"], row["smtp_user"]
    try:
        password = decrypt(settings.admin_api_key or "", row["smtp_password_enc"], host, port, user)
    except (InvalidTag, ValueError) as e:
        raise NotifyError(
            "Das gespeicherte Mail-Passwort ist nicht mehr lesbar, vermutlich wurde ADMIN_API_KEY geändert. "
            "Bitte trage es neu ein."
        ) from e
    return Mailbox(tuple(row["vendors"]), row["all_vendors"], row["email_to"], host, port, user, password)


# --- E-Mail ---------------------------------------------------------------------------------------


def send(box: Mailbox, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = " ".join(subject.split())  # Feed-Daten: keine Zeilenumbrüche in Kopfzeilen
    message["From"] = box.user
    message["To"] = box.to
    message.set_content(body)
    password = box.password
    if box.host == "smtp.gmail.com":
        password = "".join(password.split())  # Google zeigt App-Passwörter in Vierergruppen an
    context = ssl.create_default_context()
    try:
        if box.port == 465:
            smtp = smtplib.SMTP_SSL(box.host, box.port, timeout=30, context=context)
        else:
            smtp = smtplib.SMTP(box.host, box.port, timeout=30)
        with smtp:
            if box.port != 465:
                smtp.starttls(context=context)  # scheitert ohne TLS, das Passwort geht nie im Klartext raus
            smtp.login(box.user, password)
            smtp.send_message(message)
    except smtplib.SMTPAuthenticationError as e:
        raise NotifyError(
            f"{box.host} lehnt die Anmeldung ab. Stimmen Adresse und Passwort? "
            "Viele Anbieter verlangen ein App-Passwort statt des normalen Passworts."
        ) from e
    except smtplib.SMTPRecipientsRefused as e:
        raise NotifyError(f"{box.host} nimmt keine E-Mail an {box.to} an.") from e
    except (OSError, smtplib.SMTPException, UnicodeError) as e:
        raise NotifyError(f"Versand über {box.host}:{box.port} fehlgeschlagen: {e}") from e


def _entry(row: dict) -> str:
    severity = "noch keine Bewertung"
    if row["cvss_score"] is not None:
        severity = f"{row['cvss_severity'] or '?'} (CVSS {row['cvss_score']})"
    epss = "noch kein Wert"
    if row["epss"] is not None:
        epss = f"{row['epss'] * 100:.1f} %".replace(".", ",") + " in den nächsten 30 Tagen (EPSS)"
    lines = [
        f"{row['cve_id']}: {row['vendor']} {row['product']}",
        f"  {row['vulnerability_name'] or 'ohne Beschreibung'}",
        f"  Schweregrad:          {severity}",
        f"  Wahrscheinlichkeit:   {epss}",
        f"  Ransomware:           {'ja, bekannt' if row['ransomware_use'] == 'Known' else 'nicht bekannt'}",
        f"  Im KEV-Katalog seit:  {row['date_added']:%d.%m.%Y}",
        f"  https://nvd.nist.gov/vuln/detail/{row['cve_id']}",
    ]
    return "\n".join(lines)


def compose(rows: list[dict]) -> tuple[str, str]:
    """Betreff und Text für eine oder mehrere neue Lücken."""
    names = ", ".join(sorted({r["vendor"] for r in rows}))
    if len(rows) == 1:
        subject = f"ThreatLake: {rows[0]['cve_id']} wird ausgenutzt ({names})"
        intro = "Eine Lücke deiner Hersteller wird nachweislich ausgenutzt:"
    else:
        subject = f"ThreatLake: {len(rows)} neue ausgenutzte Lücken ({names})"
        intro = f"{len(rows)} Lücken deiner Hersteller werden nachweislich ausgenutzt:"
    footer = "Quelle: CISA KEV. Hersteller ändern oder abschalten: make settings"
    return subject, "\n\n".join([intro, *map(_entry, rows), "-- \n" + footer]) + "\n"


# --- Neue Einträge finden und melden --------------------------------------------------------------


def unhandled(conn: psycopg.Connection) -> list[tuple[str, str]]:
    """Noch nicht behandelte KEV-Einträge als (CVE, Hersteller)."""
    return conn.execute(
        "SELECT cve_id, vendor FROM kev k "
        "WHERE NOT EXISTS (SELECT FROM kev_notified n WHERE n.cve_id = k.cve_id) ORDER BY 1"
    ).fetchall()


def is_first_run(conn: psycopg.Connection) -> bool:
    return conn.execute("SELECT NOT EXISTS (SELECT FROM kev_notified)").fetchone()[0]


def _mark(conn: psycopg.Connection, ids: list[str], emailed: set[str]) -> None:
    with conn.transaction(), conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO kev_notified (cve_id, emailed) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            [(i, i in emailed) for i in ids],
        )


def enrich(conn: psycopg.Connection, settings: Settings, ids: list[str]) -> None:
    """Schweregrad und EPSS-Wert der neuen Lücken nachladen, falls sie noch fehlen.

    Nur Beiwerk: Scheitert eine Quelle, geht die Meldung trotzdem raus.
    """

    def without(table: str) -> list[str]:
        query = f"SELECT i FROM unnest(%s::text[]) i WHERE i NOT IN (SELECT cve_id FROM {table})"  # noqa: S608
        return [r[0] for r in conn.execute(query, (ids,))]

    try:
        nvd = NvdCollector(settings, conn)
        for cve_id in without("cve"):
            nvd.limiter.wait()
            data = get_json(nvd.client, NVD_URL, params={"cveId": cve_id})
            if found := data.get("vulnerabilities"):
                nvd.store([parse_cve(found[0]["cve"])])
    except Exception as e:
        log.warning("notify_enrich_failed", source="nvd", error=str(e))
    try:
        if missing := without("epss"):
            with make_client() as client:
                data = get_json(client, EPSS_URL, params={"cve": ",".join(missing[:100])})
            EpssCollector(settings, conn).store([EpssRecord.model_validate(i) for i in data.get("data", [])])
    except Exception as e:
        log.warning("notify_enrich_failed", source="epss", error=str(e))


def details(conn: psycopg.Connection, ids: list[str]) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """
            SELECT k.cve_id, k.vendor, k.product, k.vulnerability_name, k.date_added, k.ransomware_use,
                   c.cvss_score, c.cvss_severity, e.score AS epss
            FROM kev k LEFT JOIN cve c USING (cve_id) LEFT JOIN epss_latest e USING (cve_id)
            WHERE k.cve_id = ANY(%s) ORDER BY e.score DESC NULLS LAST, k.cve_id
            """,
            (ids,),
        )
        return cur.fetchall()


def notify(conn: psycopg.Connection, settings: Settings) -> int:
    """Meldet neue Einträge in einer E-Mail und gibt ihre Anzahl zurück."""
    box = load_mailbox(conn, settings)
    new = unhandled(conn)
    if not new:
        return 0
    everything = [cve_id for cve_id, _ in new]
    # Bestand beim ersten Lauf und alles, was ohne eingeschaltete Benachrichtigung dazukommt, gilt als
    # bekannt: Wer sie einschaltet, bekommt keine Flut alter Meldungen.
    if box is None or is_first_run(conn):
        _mark(conn, everything, set())
        log.info("notify_skipped", entries=len(everything), enabled=box is not None)
        return 0
    mine = [cve_id for cve_id, vendor in new if box.wants(vendor)]
    if mine:
        enrich(conn, settings, mine)
        # Erst senden, dann merken: Bricht der Versand ab, versucht es der nächste Durchgang erneut
        send(box, *compose(details(conn, mine)))
        log.info("notify_sent", cves=mine)
    _mark(conn, everything, set(mine))
    return len(mine)


def send_test(conn: psycopg.Connection, settings: Settings) -> None:
    """Testmail mit der jüngsten bekannten Lücke der eigenen Hersteller."""
    box = load_mailbox(conn, settings, even_if_off=True)
    if box is None:
        raise NotifyError("Es ist noch kein Postfach eingetragen.")
    watched = "alle Hersteller" if box.all_vendors else ", ".join(box.vendors) or "noch keinen Hersteller"
    body = f"Der Versand funktioniert. ThreatLake beobachtet: {watched}\n"
    row = conn.execute(
        "SELECT cve_id FROM kev WHERE %s OR lower(vendor) = ANY(%s) ORDER BY date_added DESC, cve_id LIMIT 1",
        (box.all_vendors, [v.lower() for v in box.vendors]),
    ).fetchone()
    if row:
        body += "\nSo sieht eine Meldung aus, hier mit der jüngsten bekannten Lücke:\n\n"
        body += compose(details(conn, [row[0]]))[1]
    send(box, "ThreatLake: Testmail", body)


# --- Dienst ---------------------------------------------------------------------------------------


def kev_age(conn: psycopg.Connection, now: datetime) -> timedelta | None:
    row = conn.execute(
        "SELECT max(started_at) FROM ingest_run WHERE source = 'kev' AND status = 'ok'"
    ).fetchone()
    return now - row[0] if row and row[0] else None


def cycle(conn: psycopg.Connection, settings: Settings) -> bool:
    """Ein Durchgang: KEV abrufen, falls fällig, dann melden. False, wenn etwas schiefging."""
    ok = True
    age = kev_age(conn, datetime.now(UTC))
    if age is None or age >= timedelta(hours=settings.kev_every_hours):
        try:
            # Ohne Lake: Der Katalog kommt immer komplett, stündliche Kopien würden Bronze nur aufblähen.
            # In den Lake gelangt er wie bisher mit "make ingest".
            KevCollector(settings, conn).run()
        except Exception as e:
            log.error("notify_kev_failed", error=str(e))
            ok = False
    error = None
    try:
        notify(conn, settings)
    except NotifyError as e:
        error = str(e)
    except psycopg.Error:
        raise
    except Exception as e:
        error = f"Unerwarteter Fehler: {e}"
    if error:
        log.error("notify_failed", error=error)
    conn.execute(
        "UPDATE notify_state SET last_error = %s WHERE last_error IS DISTINCT FROM %s", (error, error)
    )
    return ok and error is None


def handle_test(conn: psycopg.Connection, settings: Settings) -> None:
    """Verschickt eine Testmail, wenn die Weboberfläche eine angefordert hat."""
    row = conn.execute(
        "SELECT now() - test_requested_at FROM notify_state "
        "WHERE test_requested_at > coalesce(test_finished_at, '-infinity')"
    ).fetchone()
    if row is None:
        return
    error = None
    if row[0] > TEST_MAX_AGE:
        error = "Der Dienst lief nicht, als du die Testmail angefordert hast. Bitte versuche es noch einmal."
    else:
        try:
            send_test(conn, settings)
        except NotifyError as e:
            error = str(e)
    log.info("notify_test", error=error)
    conn.execute("UPDATE notify_state SET test_finished_at = now(), test_error = %s", (error,))


def serve(settings: Settings, poll: float = 300, retry: float = 1800, tick: float = 3) -> None:
    """Dauerlauf: alle paar Minuten ein Durchgang, sofort bei geänderten Einstellungen oder einer Testmail."""
    while True:
        try:
            with psycopg.connect(settings.database_url, autocommit=True) as conn:
                _loop(conn, settings, poll, retry, tick)
        except psycopg.Error as e:
            log.error("notify_database_failed", error=str(e))
        time.sleep(30)


def _loop(conn: psycopg.Connection, settings: Settings, poll: float, retry: float, tick: float) -> None:
    due, beat, seen = 0.0, 0.0, None
    while True:
        now = time.time()  # Uhrzeit statt Laufzeit: Ein aufgeklapptes Notebook holt Verpasstes gleich nach
        if now >= beat:
            conn.execute("UPDATE notify_state SET heartbeat_at = now()")
            beat = now + 30
        handle_test(conn, settings)
        changed = conn.execute("SELECT max(updated_at) FROM notify_settings").fetchone()
        if now >= due or changed != seen:
            seen = changed
            due = now + (poll if cycle(conn, settings) else retry)
        time.sleep(tick)


def problems(conn: psycopg.Connection, settings: Settings, now: datetime) -> list[str]:
    """Für den Healthcheck: Was hindert den Dienst daran, rechtzeitig zu melden?"""
    found = []
    age = kev_age(conn, now)
    if age is None or age > timedelta(hours=3 * settings.kev_every_hours):
        found.append("KEV-Abruf überfällig")
    if (row := conn.execute("SELECT last_error FROM notify_state").fetchone()) and row[0]:
        found.append(row[0])
    return found
