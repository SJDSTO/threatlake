package de.threatlake.api.stats;

import de.threatlake.api.config.TrinoClient;
import de.threatlake.api.error.BackendUnavailableException;
import de.threatlake.api.error.BadRequestException;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.List;
import org.springframework.cache.annotation.Cacheable;
import org.springframework.dao.DataAccessException;
import org.springframework.stereotype.Repository;

/** Analytische Abfragen auf dem Iceberg-Lake über Trino. */
@Repository
public class StatsRepository {

    public record MonthStat(LocalDate month, String cvssSeverity, long cves) { }

    /** {@code snapshotId} als Text: 64-Bit-IDs verlieren in JavaScript sonst Stellen. */
    public record Snapshot(String snapshotId, OffsetDateTime committedAt, String operation) { }

    private static final DateTimeFormatter TS = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm:ss.SSS");

    private final TrinoClient trino;

    public StatsRepository(TrinoClient trino) {
        this.trino = trino;
    }

    /** Aktueller Stand aus der Gold-Tabelle. */
    @Cacheable("cves-per-month")
    public List<MonthStat> cvesPerMonth(LocalDate from, LocalDate to, String severity) {
        return query("""
                SELECT month, cvss_severity, cves
                FROM lake.gold.cves_per_month
                WHERE month BETWEEN ? AND ? AND (? IS NULL OR cvss_severity = ?)
                ORDER BY month, cvss_severity""", from, to, severity);
    }

    /**
     * Datenstand zu einem früheren Zeitpunkt: Iceberg Time Travel auf {@code silver.cve}.
     * Der Zeitpunkt ist ein geprüfter {@link OffsetDateTime}, nie ein Nutzer-String.
     */
    @Cacheable("cves-per-month")
    public List<MonthStat> cvesPerMonthAsOf(LocalDate from, LocalDate to, String severity, OffsetDateTime asOf) {
        String ts = asOf.withOffsetSameInstant(ZoneOffset.UTC).format(TS);
        try {
            return query("""
                    SELECT CAST(date_trunc('month', published) AS date) AS month,
                           coalesce(cvss_severity, 'UNRATED') AS cvss_severity, count(*) AS cves
                    FROM lake.silver.cve FOR TIMESTAMP AS OF TIMESTAMP '%s UTC'
                    WHERE CAST(date_trunc('month', published) AS date) BETWEEN ? AND ?
                    GROUP BY 1, 2
                    HAVING (? IS NULL OR coalesce(cvss_severity, 'UNRATED') = ?)
                    ORDER BY 1, 2""".formatted(ts), from, to, severity);
        } catch (BackendUnavailableException e) {
            String msg = String.valueOf(e.getCause());
            if (msg.contains("No version history") || msg.contains("snapshot")) {
                throw new BadRequestException("Für " + asOf + " gibt es keinen Datenstand im Lake. "
                    + "Frühere Stände siehe GET /api/v1/stats/lake-snapshots.");
            }
            throw e;
        }
    }

    @Cacheable("lake-snapshots")
    public List<Snapshot> snapshots() {
        try {
            return trino.jdbc().sql("""
                    SELECT snapshot_id, committed_at, operation
                    FROM lake.silver."cve$snapshots" ORDER BY committed_at DESC LIMIT 100""")
                .query((rs, i) -> new Snapshot(Long.toString(rs.getLong(1)),
                    rs.getObject(2, java.time.ZonedDateTime.class).toOffsetDateTime(), rs.getString(3)))
                .list();
        } catch (DataAccessException e) {
            throw unavailable(e);
        }
    }

    private List<MonthStat> query(String sql, LocalDate from, LocalDate to, String severity) {
        try {
            return trino.jdbc().sql(sql)
                .params(from, to, severity, severity)
                .query((rs, i) -> new MonthStat(rs.getObject(1, LocalDate.class), rs.getString(2), rs.getLong(3)))
                .list();
        } catch (DataAccessException e) {
            throw unavailable(e);
        }
    }

    private static BackendUnavailableException unavailable(Exception e) {
        return new BackendUnavailableException("Data Lake",
            "Der Lake ist gerade nicht abfragbar. Läuft Trino, und wurden Silver/Gold schon gebaut "
                + "(threatlake lake transform)?", e);
    }
}
