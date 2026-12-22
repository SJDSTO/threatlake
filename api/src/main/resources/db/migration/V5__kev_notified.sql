-- Welche KEV-Einträge der Dienst "notify" schon behandelt hat: per E-Mail gemeldet oder bewusst übergangen
-- (Bestand beim ersten Lauf, andere Hersteller). So kommt jede Lücke höchstens einmal, und ein später
-- ergänzter Hersteller löst keine Meldungen über alte Einträge aus.
CREATE TABLE kev_notified (
    cve_id     TEXT PRIMARY KEY,
    emailed    BOOLEAN NOT NULL,
    handled_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
GRANT SELECT ON kev_notified TO tl_read;
GRANT SELECT, INSERT, UPDATE, DELETE ON kev_notified TO tl_write;
