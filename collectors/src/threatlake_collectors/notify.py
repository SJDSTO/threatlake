"""E-Mail bei neuen aktiv ausgenutzten Schwachstellen (CISA KEV) der eigenen Hersteller."""

import smtplib
import ssl
import time
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import psycopg
import structlog
from psycopg.rows import dict_row

from .epss import EPSS_URL, EpssCollector, EpssRecord
from .http import get_json, make_client
from .kev import KevCollector
from .nvd import NVD_URL, NvdCollector, parse_cve
from .settings import Settings

log = structlog.get_logger()
ALL_VENDORS = "*"


class NotifyError(Exception):
    """Fehler mit einer Meldung, die sich direkt an den Benutzer richtet."""


def vendors(settings: Settings) -> list[str]:
    return [v.strip() for v in settings.notify_vendors.split(",") if v.strip()]


def missing_settings(settings: Settings) -> list[str]:
    """Namen der fehlenden Einträge in der .env; leer = Benachrichtigungen sind eingerichtet."""
    values = {
        "NOTIFY_VENDORS": vendors(settings),
        "NOTIFY_EMAIL_TO": settings.notify_email_to,
        "SMTP_USER": settings.smtp_user,
        "SMTP_PASSWORD": settings.smtp_password,
    }
    return [name for name, value in values.items() if not value]


def unknown_vendors(conn: psycopg.Connection, settings: Settings) -> list[str]:
    """Hersteller, die im KEV-Katalog (noch) nicht vorkommen, meist Tippfehler."""
    known = {row[0] for row in conn.execute("SELECT DISTINCT lower(vendor) FROM kev")}
    return [v for v in vendors(settings) if v != ALL_VENDORS and v.lower() not in known]


# --- E-Mail ------------------------------------------------------------------------------------


def send(settings: Settings, subject: str, body: str) -> None:
    message = EmailMessage()
    message["Subject"] = " ".join(subject.split())  # Feed-Daten: keine Zeilenumbrüche in Kopfzeilen
    message["From"] = settings.smtp_user
    message["To"] = settings.notify_email_to
    message.set_content(body)
    password = settings.smtp_password or ""
    if settings.smtp_host == "smtp.gmail.com":
        password = "".join(password.split())  # Google zeigt App-Passwörter in Vierergruppen an
    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        smtp = smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30, context=context)
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30)
    with smtp:
        if settings.smtp_port != 465:
            smtp.starttls(context=context)  # scheitert ohne TLS, das Passwort geht nie im Klartext raus
        smtp.login(settings.smtp_user or "", password)
        smtp.send_message(message)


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
    footer = "Quelle: CISA KEV. Hersteller ändern: NOTIFY_VENDORS in der .env, danach make notify-on."
    return subject, "\n\n".join([intro, *map(_entry, rows), "-- \n" + footer]) + "\n"


# --- Neue Einträge finden und melden --------------------------------------------------------------


def unhandled(conn: psycopg.Connection, settings: Settings) -> tuple[list[str], list[str]]:
    """Noch nicht behandelte KEV-Einträge: (alle, davon die der eigenen Hersteller)."""
    wanted = {v.lower() for v in vendors(settings)}
    rows = conn.execute(
        "SELECT cve_id, lower(vendor) FROM kev k "
        "WHERE NOT EXISTS (SELECT FROM kev_notified n WHERE n.cve_id = k.cve_id) ORDER BY 1"
    ).fetchall()
    return [r[0] for r in rows], [r[0] for r in rows if ALL_VENDORS in wanted or r[1] in wanted]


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
    if missing_settings(settings):
        return 0
    everything, mine = unhandled(conn, settings)
    if not everything:
        return 0
    if is_first_run(conn):
        _mark(conn, everything, set())
        log.info("notify_baseline", known_entries=len(everything))
        return 0
    if mine:
        enrich(conn, settings, mine)
        # Erst senden, dann merken: Bricht der Versand ab, versucht es der nächste Durchgang erneut
        send(settings, *compose(details(conn, mine)))
        log.info("notify_sent", cves=mine)
    _mark(conn, everything, set(mine))
    return len(mine)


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
    try:
        notify(conn, settings)
    except Exception as e:
        log.error("notify_failed", error=str(e))
        ok = False
    return ok


def serve(settings: Settings, poll: float = 300, retry: float = 1800) -> None:
    """Schaut alle paar Minuten nach der Uhrzeit, statt lange zu schlafen: So holt ein aufgeklapptes
    Notebook einen verpassten Abruf gleich nach."""
    if missing := missing_settings(settings):
        log.warning("notify_disabled", missing=missing, hint="siehe docs/benachrichtigungen.md")
    while True:
        try:
            with psycopg.connect(settings.database_url, autocommit=True) as conn:
                ok = cycle(conn, settings)
        except psycopg.Error as e:
            log.error("notify_database_failed", error=str(e))
            ok = False
        time.sleep(poll if ok else retry)


def problems(conn: psycopg.Connection, settings: Settings, now: datetime) -> list[str]:
    """Für den Healthcheck: Was hindert den Dienst daran, rechtzeitig zu melden?"""
    found = []
    age = kev_age(conn, now)
    if age is None or age > timedelta(hours=3 * settings.kev_every_hours):
        found.append("KEV-Abruf überfällig")
    if not missing_settings(settings) and not is_first_run(conn) and unhandled(conn, settings)[1]:
        found.append("Neue Lücken gefunden, aber noch nicht per E-Mail gemeldet")
    return found


def send_test(conn: psycopg.Connection, settings: Settings) -> str:
    """Testmail mit der jüngsten bekannten Lücke der eigenen Hersteller; gibt einen Hinweistext zurück."""
    if missing := missing_settings(settings):
        raise NotifyError(f"In der .env fehlt: {', '.join(missing)} (siehe docs/benachrichtigungen.md)")
    wanted = [v.lower() for v in vendors(settings)]
    row = conn.execute(
        "SELECT cve_id FROM kev WHERE %s OR lower(vendor) = ANY(%s) ORDER BY date_added DESC, cve_id LIMIT 1",
        (ALL_VENDORS in wanted, wanted),
    ).fetchone()
    body = f"Der Versand funktioniert. ThreatLake beobachtet: {', '.join(vendors(settings))}\n"
    if row:
        body += "\nSo sieht eine Meldung aus, hier mit der jüngsten bekannten Lücke:\n\n"
        body += compose(details(conn, [row[0]]))[1]
    try:
        send(settings, "ThreatLake: Testmail", body)
    except smtplib.SMTPAuthenticationError as e:
        raise NotifyError(
            "Der Mailserver lehnt die Anmeldung ab. SMTP_USER und SMTP_PASSWORD prüfen; "
            "Gmail verlangt ein App-Passwort statt des normalen Passworts."
        ) from e
    except (OSError, smtplib.SMTPException) as e:
        raise NotifyError(
            f"Versand über {settings.smtp_host}:{settings.smtp_port} fehlgeschlagen: {e}"
        ) from e
    hint = f"Testmail an {settings.notify_email_to} gesendet"
    if unknown := unknown_vendors(conn, settings):
        hint += f"\nACHTUNG, im KEV-Katalog unbekannt (Schreibweise prüfen): {', '.join(unknown)}"
    return hint
