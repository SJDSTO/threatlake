-- EPSS-Verlauf: eine Zeile je CVE und Tag, nichts wird überschrieben
CREATE TABLE IF NOT EXISTS lake.silver.epss (
    cve_id      varchar,
    score_date  date,
    score       double,
    percentile  double,
    ingested_at timestamp(6) with time zone
) WITH (partitioning = ARRAY['month(score_date)']);

MERGE INTO lake.silver.epss AS t
USING (
    SELECT DISTINCT
        json_extract_scalar(payload, '$.cve') AS cve_id,
        CAST(json_extract_scalar(payload, '$.date') AS date) AS score_date,
        CAST(json_extract_scalar(payload, '$.epss') AS double) AS score,
        CAST(json_extract_scalar(payload, '$.percentile') AS double) AS percentile,
        max(ingested_at) OVER (PARTITION BY record_id) AS ingested_at
    FROM lake.bronze.raw_records
    WHERE source = 'epss'
      AND ingested_at > (SELECT coalesce(max(ingested_at), TIMESTAMP '1970-01-01 00:00:00 UTC')
                         FROM lake.silver.epss)
) AS s
ON t.cve_id = s.cve_id AND t.score_date = s.score_date
WHEN NOT MATCHED THEN INSERT (cve_id, score_date, score, percentile, ingested_at)
    VALUES (s.cve_id, s.score_date, s.score, s.percentile, s.ingested_at);
