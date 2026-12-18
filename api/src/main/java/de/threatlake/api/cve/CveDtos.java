package de.threatlake.api.cve;

import java.math.BigDecimal;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.List;

public final class CveDtos {

    private CveDtos() { }

    /** Eintrag der CVE-Liste. */
    public record CveSummary(String cveId, OffsetDateTime published, BigDecimal cvssScore, String severity,
                             String description, boolean kev, String kevVendor, String kevProduct,
                             LocalDate kevDateAdded, String ransomwareUse, BigDecimal epss,
                             BigDecimal epssPercentile) { }

    public record KevInfo(String vendor, String product, String vulnerabilityName, LocalDate dateAdded,
                          LocalDate dueDate, String ransomwareUse) { }

    public record EpssInfo(BigDecimal score, BigDecimal percentile, LocalDate date) { }

    public record Product(String vendor, String product, String cpe) { }

    /** Eine CVE mit KEV-Status, aktuellem EPSS und betroffenen Produkten. */
    public record CveDetail(String cveId, OffsetDateTime published, OffsetDateTime lastModified, String status,
                            String description, BigDecimal cvssScore, String severity, String cvssVector,
                            KevInfo kev, EpssInfo epss, List<Product> products) { }

    public record EpssPoint(LocalDate date, BigDecimal score, BigDecimal percentile) { }

    public record PageMeta(int size, int number, long totalElements, int totalPages) { }

    /** Seitenweise Antwort im selben Format wie Spring Datas {@code PagedModel}. */
    public record Paged<T>(List<T> content, PageMeta page) {

        public static <T> Paged<T> of(List<T> content, int page, int size, long total) {
            return new Paged<>(content, new PageMeta(size, page, total, (int) Math.ceil(total / (double) size)));
        }
    }
}
