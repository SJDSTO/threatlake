package de.threatlake.api.stats;

import de.threatlake.api.cve.Severity;
import de.threatlake.api.error.BadRequestException;
import de.threatlake.api.stats.StatsRepository.MonthStat;
import de.threatlake.api.stats.StatsRepository.Snapshot;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.DateTimeException;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.List;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/stats")
@Tag(name = "Statistik", description = "Auswertungen und frühere Datenstände aus dem Iceberg-Lake (Trino)")
public class StatsController {

    private final StatsRepository stats;

    public StatsController(StatsRepository stats) {
        this.stats = stats;
    }

    @GetMapping("/cves-per-month")
    @Operation(summary = "CVEs pro Monat und Schweregrad, wahlweise mit dem Datenstand eines früheren Tages",
               description = "Beantwortet: Wie hat sich die Zahl kritischer CVEs pro Monat entwickelt, und wie sah "
                   + "der Datenstand vor 30 Tagen aus? (asOf nutzt Iceberg Time Travel)")
    public List<MonthStat> cvesPerMonth(
            @Parameter(description = "Erster Monat, Standard: vor 24 Monaten", example = "2025-01-01")
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate from,
            @Parameter(description = "Letzter Monat, Standard: heute")
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE) LocalDate to,
            @RequestParam(required = false) Severity severity,
            @Parameter(description = "Datenstand zu diesem Zeitpunkt (Tag oder Zeitpunkt in UTC)",
                       example = "2026-11-18")
            @RequestParam(required = false) String asOf) {
        LocalDate end = to != null ? to : LocalDate.now(ZoneOffset.UTC);
        LocalDate start = (from != null ? from : end.minusMonths(24)).withDayOfMonth(1);
        if (start.isAfter(end)) {
            throw new BadRequestException("from muss vor to liegen.");
        }
        String sev = severity == null ? null : severity.name();
        if (asOf == null || asOf.isBlank()) {
            return stats.cvesPerMonth(start, end, sev);
        }
        return stats.cvesPerMonthAsOf(start, end, sev, parseAsOf(asOf, OffsetDateTime.now(ZoneOffset.UTC)));
    }

    @GetMapping("/lake-snapshots")
    @Operation(summary = "Datenstände (Iceberg-Snapshots) der CVE-Tabelle im Lake")
    public List<Snapshot> snapshots() {
        return stats.snapshots();
    }

    /**
     * Ein Tag meint den Stand am Ende dieses Tages, für den laufenden Tag den Stand von jetzt:
     * Trino lehnt Zeitpunkte ab, die nicht in der Vergangenheit liegen.
     */
    static OffsetDateTime parseAsOf(String value, OffsetDateTime now) {
        OffsetDateTime latest = now.minusSeconds(1);
        OffsetDateTime asOf;
        try {
            if (value.length() == 10) {
                LocalDate day = LocalDate.parse(value);
                // Östlich von UTC beginnt der Tag früher: dort ist "heute" in UTC manchmal noch morgen
                LocalDate newest = now.withOffsetSameInstant(ZoneOffset.UTC).toLocalDate().plusDays(1);
                asOf = day.plusDays(1).atStartOfDay().atOffset(ZoneOffset.UTC).minusNanos(1_000_000);
                if (!day.isAfter(newest) && asOf.isAfter(latest)) {
                    return latest;
                }
            } else {
                asOf = OffsetDateTime.parse(value);
            }
        } catch (DateTimeException e) {
            throw new BadRequestException("asOf erwartet einen Tag wie 2026-11-18 oder einen Zeitpunkt wie "
                + "2026-11-18T12:00:00Z.");
        }
        if (asOf.isAfter(now)) {
            throw new BadRequestException("asOf liegt in der Zukunft. Möglich sind Datenstände bis heute.");
        }
        return asOf.isAfter(latest) ? latest : asOf;
    }
}
