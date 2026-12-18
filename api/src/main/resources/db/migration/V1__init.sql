-- Stammdaten: CVEs aus der NVD
CREATE TABLE cve (
    cve_id        TEXT PRIMARY KEY,
    published     TIMESTAMPTZ NOT NULL,
    last_modified TIMESTAMPTZ NOT NULL,
    vuln_status   TEXT,
    description   TEXT,
    cvss_score    NUMERIC(3,1),
    cvss_severity TEXT,
    cvss_vector   TEXT,
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()   -- wann ThreatLake die Zeile zuletzt geschrieben hat
);
CREATE INDEX cve_published_idx ON cve (published DESC);
CREATE INDEX cve_severity_idx  ON cve (cvss_severity);
CREATE INDEX cve_updated_idx   ON cve (updated_at);

-- Betroffene Produkte aus den CPE-Konfigurationen
CREATE TABLE cve_product (
    cve_id  TEXT NOT NULL REFERENCES cve (cve_id) ON DELETE CASCADE,
    vendor  TEXT NOT NULL,
    product TEXT NOT NULL,
    cpe     TEXT NOT NULL,
    PRIMARY KEY (cve_id, cpe)
);
CREATE INDEX cve_product_vendor_idx ON cve_product (lower(vendor));

-- KEV ohne Fremdschlüssel: ein KEV-Eintrag kann vor der CVE ankommen
CREATE TABLE kev (
    cve_id         TEXT PRIMARY KEY,
    vendor         TEXT NOT NULL,
    product        TEXT NOT NULL,
    vulnerability_name TEXT,
    date_added     DATE NOT NULL,
    due_date       DATE,
    ransomware_use TEXT
);
CREATE INDEX kev_vendor_idx ON kev (lower(vendor));

-- EPSS mit Verlauf: eine Zeile je CVE und Tag
CREATE TABLE epss (
    cve_id     TEXT NOT NULL,
    score_date DATE NOT NULL,
    score      NUMERIC(6,5) NOT NULL,
    percentile NUMERIC(6,5) NOT NULL,
    PRIMARY KEY (cve_id, score_date)
);
CREATE INDEX epss_date_idx ON epss (score_date);

CREATE VIEW epss_latest AS
    SELECT DISTINCT ON (cve_id) cve_id, score, percentile, score_date
    FROM epss
    ORDER BY cve_id, score_date DESC;

-- Indikatoren (IOCs); Werte sind feindliche Daten und werden nur als Text gespeichert
CREATE TABLE ioc (
    source         TEXT NOT NULL,
    source_id      BIGINT NOT NULL,
    type           TEXT NOT NULL,
    value          TEXT NOT NULL,
    threat_type    TEXT,
    malware_family TEXT,
    confidence     SMALLINT,
    first_seen     TIMESTAMPTZ NOT NULL,
    last_seen      TIMESTAMPTZ,
    tags           TEXT[] NOT NULL DEFAULT '{}',
    reference      TEXT,
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (source, source_id)
);
CREATE INDEX ioc_value_idx ON ioc (lower(value));
CREATE INDEX ioc_updated_idx ON ioc (updated_at);

-- Lauf-Protokoll aller Collector
CREATE TABLE ingest_run (
    id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source      TEXT NOT NULL,
    started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at TIMESTAMPTZ,
    status      TEXT NOT NULL CHECK (status IN ('running', 'ok', 'failed')),
    records     INTEGER,
    error       TEXT
);
CREATE INDEX ingest_run_source_idx ON ingest_run (source, started_at DESC);
