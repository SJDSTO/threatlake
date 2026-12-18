-- Welche Datenstände (Snapshots) gibt es?
SELECT snapshot_id, committed_at, operation
FROM lake.silver."cve$snapshots"
ORDER BY committed_at DESC;

-- Datenstand vor 30 Tagen: kritische CVEs pro Monat, wie ThreatLake sie damals kannte
SELECT CAST(date_trunc('month', published) AS date) AS month, count(*) AS cves
FROM lake.silver.cve FOR TIMESTAMP AS OF current_timestamp - INTERVAL '30' DAY
WHERE cvss_severity = 'CRITICAL'
GROUP BY 1 ORDER BY 1 DESC;

-- Schema-Evolution: neue Spalte, ohne Daten neu zu schreiben
-- ALTER TABLE lake.silver.cve ADD COLUMN cwe varchar;
-- DESCRIBE lake.silver.cve;
