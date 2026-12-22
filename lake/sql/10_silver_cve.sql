-- Bereinigte CVEs: je CVE der neueste Stand aus Bronze.
-- Inkrementell: verarbeitet nur Bronze-Zeilen, die neuer sind als der letzte übernommene Lauf.
-- Speicher: Nach einem NVD-Volllauf sind das rund 450.000 CVEs auf einmal. Deshalb wird der neueste
-- Stand nur über record_id und ingested_at bestimmt; das Roh-JSON fließt durch den Join, ohne dass
-- Trino es für alle CVEs sammeln muss. Die Zeilennummer fängt gleiche CVEs mit gleichem Zeitstempel ab.
CREATE TABLE IF NOT EXISTS lake.silver.cve (
    cve_id        varchar,
    published     timestamp(6) with time zone,
    last_modified timestamp(6) with time zone,
    vuln_status   varchar,
    cvss_score    double,
    cvss_severity varchar,
    cvss_vector   varchar,
    description   varchar,
    ingested_at   timestamp(6) with time zone
) WITH (partitioning = ARRAY['year(published)']);

MERGE INTO lake.silver.cve AS t
USING (
    SELECT cve_id, published, last_modified, vuln_status, cvss_score, cvss_severity, cvss_vector,
           description, ingested_at
    FROM (
        SELECT
            record_id AS cve_id,
            from_iso8601_timestamp(json_extract_scalar(payload, '$.published') || 'Z') AS published,
            from_iso8601_timestamp(json_extract_scalar(payload, '$.lastModified') || 'Z') AS last_modified,
            json_extract_scalar(payload, '$.vulnStatus') AS vuln_status,
            CAST(json_extract_scalar(metric, '$.cvssData.baseScore') AS double) AS cvss_score,
            json_extract_scalar(metric, '$.cvssData.baseSeverity') AS cvss_severity,
            json_extract_scalar(metric, '$.cvssData.vectorString') AS cvss_vector,
            element_at(filter(
                CAST(json_extract(payload, '$.descriptions') AS array(row(lang varchar, value varchar))),
                d -> d.lang = 'en'), 1).value AS description,
            ingested_at,
            row_number() OVER (PARTITION BY record_id) AS rn
        FROM (
            SELECT b.record_id, b.payload, b.ingested_at,
                -- Dieselbe Regel wie _best_metric() in nvd.py: CVSS 4.0 vor 3.1 vor 3.0,
                -- je Version zuerst die Bewertung vom Typ "Primary", sonst die erste
                coalesce(
                    element_at(filter(CAST(json_extract(payload, '$.metrics.cvssMetricV40') AS array(json)),
                                      m -> json_extract_scalar(m, '$.type') = 'Primary'), 1),
                    element_at(CAST(json_extract(payload, '$.metrics.cvssMetricV40') AS array(json)), 1),
                    element_at(filter(CAST(json_extract(payload, '$.metrics.cvssMetricV31') AS array(json)),
                                      m -> json_extract_scalar(m, '$.type') = 'Primary'), 1),
                    element_at(CAST(json_extract(payload, '$.metrics.cvssMetricV31') AS array(json)), 1),
                    element_at(filter(CAST(json_extract(payload, '$.metrics.cvssMetricV30') AS array(json)),
                                      m -> json_extract_scalar(m, '$.type') = 'Primary'), 1),
                    element_at(CAST(json_extract(payload, '$.metrics.cvssMetricV30') AS array(json)), 1)) AS metric
            FROM lake.bronze.raw_records AS b
            JOIN (
                SELECT record_id, max(ingested_at) AS ingested_at
                FROM lake.bronze.raw_records
                WHERE source = 'nvd'
                  AND ingested_at > (SELECT coalesce(max(ingested_at), TIMESTAMP '1970-01-01 00:00:00 UTC')
                                     FROM lake.silver.cve)
                GROUP BY record_id
            ) AS latest ON latest.record_id = b.record_id AND latest.ingested_at = b.ingested_at
            WHERE b.source = 'nvd'
        )
    )
    WHERE rn = 1
) AS s
ON t.cve_id = s.cve_id
WHEN MATCHED AND (s.last_modified > t.last_modified
                  OR (s.last_modified = t.last_modified
                      AND (s.cvss_score IS DISTINCT FROM t.cvss_score
                           OR s.cvss_severity IS DISTINCT FROM t.cvss_severity))) THEN UPDATE SET
    last_modified = s.last_modified, vuln_status = s.vuln_status, cvss_score = s.cvss_score,
    cvss_severity = s.cvss_severity, cvss_vector = s.cvss_vector, description = s.description,
    ingested_at = s.ingested_at
WHEN NOT MATCHED THEN INSERT
    (cve_id, published, last_modified, vuln_status, cvss_score, cvss_severity, cvss_vector, description, ingested_at)
    VALUES (s.cve_id, s.published, s.last_modified, s.vuln_status, s.cvss_score, s.cvss_severity,
            s.cvss_vector, s.description, s.ingested_at);
