-- Beispielabfragen für die Trino-CLI:  make trino  (oder docker compose exec trino trino)

-- 1) Aktiv ausgenutzte Schwachstellen eines Herstellers, sortiert nach Ausnutzungswahrscheinlichkeit
SELECT cve_id, product, vulnerability_name, epss, cvss_score, ransomware_use
FROM lake.gold.exploited_cves
WHERE lower(vendor) = 'microsoft'
ORDER BY epss DESC NULLS LAST
LIMIT 20;

-- 2) Ist dieser Indikator bekannt, und zu welcher Malware-Familie gehört er?
SELECT type, value, malware_family, threat_type, confidence, first_seen, last_seen
FROM lake.silver.ioc
WHERE value = '1.2.3.4:443' OR value LIKE '1.2.3.4:%';

-- 3) Kritische CVEs pro Monat, letzte 24 Monate
SELECT month, cves FROM lake.gold.cves_per_month
WHERE cvss_severity = 'CRITICAL'
ORDER BY month DESC LIMIT 24;

-- 4) Hersteller mit den meisten aktiv ausgenutzten Schwachstellen
SELECT vendor, kev_count, ransomware_count
FROM lake.gold.kev_by_vendor
ORDER BY kev_count DESC LIMIT 15;

-- 5) EPSS-Verlauf einer CVE
SELECT score_date, score
FROM lake.silver.epss
WHERE cve_id = 'CVE-2024-3400'
ORDER BY score_date;
