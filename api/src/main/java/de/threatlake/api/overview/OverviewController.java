package de.threatlake.api.overview;

import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.OffsetDateTime;
import java.util.List;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Kennzahlen für die Startseite der Weboberfläche, direkt aus PostgreSQL. */
@RestController
@RequestMapping("/api/v1/overview")
@Tag(name = "Überblick", description = "Kennzahlen und Datenstand für die Weboberfläche")
public class OverviewController {

    public record Totals(long cves, long criticalCves, long kev, long kevRansomware, long iocs,
                         long malwareFamilies) { }

    /** Letzter Lauf je Quelle, ohne Fehlertext (der bleibt im Admin-Endpunkt). */
    public record SourceStatus(String source, OffsetDateTime lastRun, String status, Integer records) { }

    public record VendorCount(String vendor, long kev, long ransomware) { }

    public record FamilyCount(String family, long iocs) { }

    public record Overview(Totals totals, List<SourceStatus> sources, List<VendorCount> topKevVendors,
                           List<FamilyCount> topMalwareFamilies) { }

    private final JdbcClient jdbc;

    public OverviewController(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    @GetMapping
    @Operation(summary = "Kennzahlen: Anzahl CVEs, KEV-Einträge, Indikatoren, letzte Collector-Läufe und Top-Listen")
    public Overview overview() {
        Totals totals = jdbc.sql("""
                SELECT (SELECT count(*) FROM cve)                                   AS cves,
                       (SELECT count(*) FROM cve WHERE cvss_severity = 'CRITICAL')  AS critical,
                       (SELECT count(*) FROM kev)                                   AS kev,
                       (SELECT count(*) FROM kev WHERE ransomware_use = 'Known')    AS kev_ransomware,
                       (SELECT count(*) FROM ioc)                                   AS iocs,
                       (SELECT count(DISTINCT malware_family) FROM ioc)             AS families""")
            .query((rs, i) -> new Totals(rs.getLong(1), rs.getLong(2), rs.getLong(3), rs.getLong(4),
                rs.getLong(5), rs.getLong(6)))
            .single();

        List<SourceStatus> sources = jdbc.sql("""
                SELECT DISTINCT ON (source) source, coalesce(finished_at, started_at), status, records
                FROM ingest_run ORDER BY source, started_at DESC""")
            .query((rs, i) -> new SourceStatus(rs.getString(1), rs.getObject(2, OffsetDateTime.class),
                rs.getString(3), (Integer) rs.getObject(4, Integer.class)))
            .list();

        List<VendorCount> vendors = jdbc.sql("""
                SELECT vendor, count(*), count(*) FILTER (WHERE ransomware_use = 'Known')
                FROM kev GROUP BY vendor ORDER BY 2 DESC, 1 LIMIT 8""")
            .query((rs, i) -> new VendorCount(rs.getString(1), rs.getLong(2), rs.getLong(3)))
            .list();

        List<FamilyCount> families = jdbc.sql("""
                SELECT malware_family, count(*) FROM ioc WHERE malware_family IS NOT NULL
                GROUP BY malware_family ORDER BY 2 DESC, 1 LIMIT 8""")
            .query((rs, i) -> new FamilyCount(rs.getString(1), rs.getLong(2)))
            .list();

        return new Overview(totals, sources, vendors, families);
    }
}
