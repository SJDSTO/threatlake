-- Benachrichtigungen per E-Mail. Die Einstellungen schreibt die Weboberfläche (über die API), der
-- Dienst "notify" liest sie. Beide Tabellen haben höchstens eine Zeile.
CREATE TABLE notify_settings (
    id                BOOLEAN PRIMARY KEY DEFAULT true CHECK (id),
    enabled           BOOLEAN NOT NULL,
    all_vendors       BOOLEAN NOT NULL,
    vendors           TEXT[]  NOT NULL,
    email_to          TEXT    NOT NULL,
    smtp_host         TEXT    NOT NULL,
    smtp_port         INTEGER NOT NULL,
    smtp_user         TEXT    NOT NULL,
    smtp_password_enc TEXT,   -- AES-256-GCM, der Schlüssel liegt nur in der Umgebung (ADMIN_API_KEY)
    updated_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE notify_state (
    id                BOOLEAN PRIMARY KEY DEFAULT true CHECK (id),
    heartbeat_at      TIMESTAMPTZ,
    last_error        TEXT,
    test_requested_at TIMESTAMPTZ,
    test_finished_at  TIMESTAMPTZ,
    test_error        TEXT
);
INSERT INTO notify_state DEFAULT VALUES;

-- Welche KEV-Einträge schon behandelt sind: per E-Mail gemeldet oder bewusst übergangen (Bestand beim
-- ersten Lauf, andere Hersteller). So kommt jede Lücke höchstens einmal, und ein später ergänzter
-- Hersteller löst keine Meldungen über alte Einträge aus.
CREATE TABLE kev_notified (
    cve_id     TEXT PRIMARY KEY,
    emailed    BOOLEAN NOT NULL,
    handled_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

GRANT SELECT, INSERT, UPDATE, DELETE ON notify_settings, notify_state, kev_notified TO tl_write;
GRANT SELECT ON notify_state, kev_notified TO tl_read;
REVOKE ALL ON notify_settings FROM tl_read;   -- V2 erlaubt tl_read sonst jede neue Tabelle
