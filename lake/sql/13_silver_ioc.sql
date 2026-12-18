-- Indikatoren (ThreatFox). Der Live-Feed vergisst nach 7 Tagen; der Lake nicht.
CREATE TABLE IF NOT EXISTS lake.silver.ioc (
    source         varchar,
    source_id      bigint,
    type           varchar,
    value          varchar,
    threat_type    varchar,
    malware_family varchar,
    confidence     integer,
    first_seen     timestamp(6) with time zone,
    last_seen      timestamp(6) with time zone,
    tags           array(varchar),
    ingested_at    timestamp(6) with time zone
) WITH (partitioning = ARRAY['month(first_seen)']);

MERGE INTO lake.silver.ioc AS t
USING (
    SELECT * FROM (
        SELECT
            source,
            CAST(json_extract_scalar(payload, '$.id') AS bigint) AS source_id,
            json_extract_scalar(payload, '$.ioc_type') AS type,
            json_extract_scalar(payload, '$.ioc') AS value,
            json_extract_scalar(payload, '$.threat_type') AS threat_type,
            json_extract_scalar(payload, '$.malware_printable') AS malware_family,
            CAST(json_extract_scalar(payload, '$.confidence_level') AS integer) AS confidence,
            parse_datetime(json_extract_scalar(payload, '$.first_seen'), 'yyyy-MM-dd HH:mm:ss ''UTC''')
                AT TIME ZONE 'UTC' AS first_seen,
            TRY(parse_datetime(json_extract_scalar(payload, '$.last_seen'), 'yyyy-MM-dd HH:mm:ss ''UTC''')
                AT TIME ZONE 'UTC') AS last_seen,
            coalesce(TRY_CAST(json_extract(payload, '$.tags') AS array(varchar)), ARRAY[]) AS tags,
            ingested_at,
            row_number() OVER (PARTITION BY source, record_id ORDER BY ingested_at DESC) AS rn
        FROM lake.bronze.raw_records
        WHERE source = 'threatfox'
          AND ingested_at > (SELECT coalesce(max(ingested_at), TIMESTAMP '1970-01-01 00:00:00 UTC')
                             FROM lake.silver.ioc)
    )
    WHERE rn = 1
) AS s
ON t.source = s.source AND t.source_id = s.source_id
WHEN MATCHED THEN UPDATE SET
    last_seen = s.last_seen, confidence = s.confidence, tags = s.tags, ingested_at = s.ingested_at
WHEN NOT MATCHED THEN INSERT
    (source, source_id, type, value, threat_type, malware_family, confidence, first_seen, last_seen, tags,
     ingested_at)
    VALUES (s.source, s.source_id, s.type, s.value, s.threat_type, s.malware_family, s.confidence,
            s.first_seen, s.last_seen, s.tags, s.ingested_at);
