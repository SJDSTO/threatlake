-- Aktiv ausgenutzte Schwachstellen (CISA KEV)
CREATE TABLE IF NOT EXISTS lake.silver.kev (
    cve_id             varchar,
    vendor             varchar,
    product            varchar,
    vulnerability_name varchar,
    date_added         date,
    due_date           date,
    ransomware_use     varchar,
    ingested_at        timestamp(6) with time zone
);

MERGE INTO lake.silver.kev AS t
USING (
    SELECT * FROM (
        SELECT
            json_extract_scalar(payload, '$.cveID') AS cve_id,
            json_extract_scalar(payload, '$.vendorProject') AS vendor,
            json_extract_scalar(payload, '$.product') AS product,
            json_extract_scalar(payload, '$.vulnerabilityName') AS vulnerability_name,
            CAST(json_extract_scalar(payload, '$.dateAdded') AS date) AS date_added,
            TRY_CAST(json_extract_scalar(payload, '$.dueDate') AS date) AS due_date,
            json_extract_scalar(payload, '$.knownRansomwareCampaignUse') AS ransomware_use,
            ingested_at,
            row_number() OVER (PARTITION BY json_extract_scalar(payload, '$.cveID')
                               ORDER BY ingested_at DESC) AS rn
        FROM lake.bronze.raw_records
        WHERE source = 'kev'
          AND ingested_at > (SELECT coalesce(max(ingested_at), TIMESTAMP '1970-01-01 00:00:00 UTC')
                             FROM lake.silver.kev)
    )
    WHERE rn = 1
) AS s
ON t.cve_id = s.cve_id
WHEN MATCHED AND (t.due_date IS DISTINCT FROM s.due_date
                  OR t.ransomware_use IS DISTINCT FROM s.ransomware_use) THEN UPDATE SET
    due_date = s.due_date, ransomware_use = s.ransomware_use, ingested_at = s.ingested_at
WHEN NOT MATCHED THEN INSERT
    (cve_id, vendor, product, vulnerability_name, date_added, due_date, ransomware_use, ingested_at)
    VALUES (s.cve_id, s.vendor, s.product, s.vulnerability_name, s.date_added, s.due_date,
            s.ransomware_use, s.ingested_at);
