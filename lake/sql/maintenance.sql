-- Wöchentliche Wartung. expire_snapshots begrenzt zugleich, wie weit Time Travel zurückreicht:
-- Bronze 7 Tage, Silver 90 Tage (damit "Datenstand vor 30 Tagen" sicher abfragbar bleibt).
ALTER TABLE lake.bronze.raw_records EXECUTE optimize;
ALTER TABLE lake.bronze.raw_records EXECUTE expire_snapshots(retention_threshold => '7d');
ALTER TABLE lake.bronze.raw_records EXECUTE remove_orphan_files(retention_threshold => '7d');
ALTER TABLE lake.silver.cve EXECUTE optimize;
ALTER TABLE lake.silver.cve EXECUTE expire_snapshots(retention_threshold => '90d');
ALTER TABLE lake.silver.kev EXECUTE expire_snapshots(retention_threshold => '90d');
ALTER TABLE lake.silver.epss EXECUTE optimize;
ALTER TABLE lake.silver.ioc EXECUTE optimize;
