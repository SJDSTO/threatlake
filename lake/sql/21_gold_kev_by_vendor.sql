-- Hersteller mit den meisten aktiv ausgenutzten Schwachstellen
CREATE OR REPLACE TABLE lake.gold.kev_by_vendor AS
SELECT vendor,
       count(*) AS kev_count,
       count_if(ransomware_use = 'Known') AS ransomware_count,
       max(date_added) AS last_added
FROM lake.silver.kev
GROUP BY vendor;
