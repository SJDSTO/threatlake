-- Anzahl CVEs je Monat und Schweregrad
CREATE OR REPLACE TABLE lake.gold.cves_per_month AS
SELECT CAST(date_trunc('month', published) AS date) AS month,
       coalesce(cvss_severity, 'UNRATED') AS cvss_severity,
       count(*) AS cves
FROM lake.silver.cve
GROUP BY 1, 2;
