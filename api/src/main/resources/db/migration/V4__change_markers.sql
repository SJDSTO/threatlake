-- Änderungszeit je KEV-Eintrag und EPSS-Wert. Bisher galt das Fachdatum (Mitternacht) als Marke für den
-- Suchindex; lag dessen letzter Lauf später am Tag, wurden neue Werte nie übertragen.
-- Vorhandene Zeilen bekommen den Zeitpunkt der Migration: der nächste Indexlauf holt Verpasstes nach.
ALTER TABLE kev  ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT now();
ALTER TABLE epss ADD COLUMN updated_at TIMESTAMPTZ NOT NULL DEFAULT now();

CREATE OR REPLACE VIEW epss_latest AS
    SELECT DISTINCT ON (cve_id) cve_id, score, percentile, score_date, updated_at
    FROM epss
    ORDER BY cve_id, score_date DESC;

-- true = der Lauf hat bewusst nur einen Ausschnitt geholt (z. B. --since) und schließt keine älteren Lücken.
-- Der nächste reguläre Lauf setzt deshalb nicht bei ihm an.
ALTER TABLE ingest_run ADD COLUMN partial BOOLEAN NOT NULL DEFAULT false;
