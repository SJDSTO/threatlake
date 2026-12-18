package de.threatlake.api.cve;

import de.threatlake.api.cve.CveDtos.CveDetail;
import de.threatlake.api.cve.CveDtos.CveSummary;
import de.threatlake.api.cve.CveDtos.EpssInfo;
import de.threatlake.api.cve.CveDtos.EpssPoint;
import de.threatlake.api.cve.CveDtos.KevInfo;
import de.threatlake.api.cve.CveDtos.Paged;
import de.threatlake.api.cve.CveDtos.Product;
import java.math.BigDecimal;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Schnelle Einzel- und Filterabfragen auf PostgreSQL. */
@Repository
public class CveRepository {

    /** Hersteller vergleichen ohne Groß/klein und Satzzeichen: "Palo Alto Networks" = "paloaltonetworks". */
    static String normalizeVendor(String vendor) {
        return vendor == null ? null : vendor.toLowerCase().replaceAll("[^a-z0-9]", "");
    }

    private static final String NORM = "regexp_replace(lower(%s), '[^a-z0-9]', '', 'g')";

    private final JdbcClient jdbc;

    public CveRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public Paged<CveSummary> search(CveQuery q) {
        // Bei "nur KEV" ist KEV die Basis: ein KEV-Eintrag kann vor der CVE aus der NVD ankommen.
        String from = q.kevOnly()
            ? "FROM kev k LEFT JOIN cve c ON c.cve_id = k.cve_id"
            : "FROM cve c LEFT JOIN kev k ON k.cve_id = c.cve_id";
        StringBuilder where = new StringBuilder(" LEFT JOIN epss_latest e ON e.cve_id = coalesce(c.cve_id, k.cve_id) WHERE true");
        Map<String, Object> params = new HashMap<>();
        if (q.severity() != null) {
            where.append(" AND c.cvss_severity = :severity");
            params.put("severity", q.severity().name());
        }
        if (q.minEpss() != null) {
            where.append(" AND e.score >= :minEpss");
            params.put("minEpss", BigDecimal.valueOf(q.minEpss()));
        }
        if (q.vendor() != null && !q.vendor().isBlank()) {
            where.append(" AND (").append(NORM.formatted("k.vendor")).append(" = :vendor OR EXISTS (")
                 .append("SELECT 1 FROM cve_product p WHERE p.cve_id = coalesce(c.cve_id, k.cve_id) AND ")
                 .append(NORM.formatted("p.vendor")).append(" = :vendor))");
            params.put("vendor", normalizeVendor(q.vendor()));
        }
        String base = from + where;

        long total = jdbc.sql("SELECT count(*) " + base).params(params).query(Long.class).single();
        String select = """
            SELECT coalesce(c.cve_id, k.cve_id) AS cve_id, c.published, c.cvss_score, c.cvss_severity,
                   left(c.description, 300) AS description, k.cve_id IS NOT NULL AS kev, k.vendor AS kev_vendor,
                   k.product AS kev_product, k.date_added, k.ransomware_use, e.score, e.percentile
            """;
        List<CveSummary> rows = jdbc.sql(select + base + " ORDER BY " + q.sort().orderBy()
                + ", coalesce(c.cve_id, k.cve_id) LIMIT :limit OFFSET :offset")
            .params(params)
            .param("limit", q.size())
            .param("offset", (long) q.page() * q.size())
            .query((rs, i) -> new CveSummary(rs.getString("cve_id"), odt(rs, "published"),
                rs.getBigDecimal("cvss_score"), rs.getString("cvss_severity"), rs.getString("description"),
                rs.getBoolean("kev"), rs.getString("kev_vendor"), rs.getString("kev_product"),
                date(rs, "date_added"), rs.getString("ransomware_use"), rs.getBigDecimal("score"),
                rs.getBigDecimal("percentile")))
            .list();
        return Paged.of(rows, q.page(), q.size(), total);
    }

    public Optional<CveDetail> findById(String id) {
        Optional<CveDetail> detail = jdbc.sql("""
                SELECT ids.cve_id, c.published, c.last_modified, c.vuln_status, c.description, c.cvss_score,
                       c.cvss_severity, c.cvss_vector,
                       k.cve_id AS kev_id, k.vendor, k.product, k.vulnerability_name, k.date_added, k.due_date,
                       k.ransomware_use, e.score, e.percentile, e.score_date
                FROM (SELECT CAST(:id AS text) AS cve_id) ids
                LEFT JOIN cve c ON c.cve_id = ids.cve_id
                LEFT JOIN kev k ON k.cve_id = ids.cve_id
                LEFT JOIN epss_latest e ON e.cve_id = ids.cve_id
                WHERE c.cve_id IS NOT NULL OR k.cve_id IS NOT NULL
                """)
            .param("id", id)
            .query((rs, i) -> new CveDetail(rs.getString("cve_id"), odt(rs, "published"), odt(rs, "last_modified"),
                rs.getString("vuln_status"), rs.getString("description"), rs.getBigDecimal("cvss_score"),
                rs.getString("cvss_severity"), rs.getString("cvss_vector"),
                rs.getString("kev_id") == null ? null : new KevInfo(rs.getString("vendor"), rs.getString("product"),
                    rs.getString("vulnerability_name"), date(rs, "date_added"), date(rs, "due_date"),
                    rs.getString("ransomware_use")),
                rs.getBigDecimal("score") == null ? null
                    : new EpssInfo(rs.getBigDecimal("score"), rs.getBigDecimal("percentile"), date(rs, "score_date")),
                List.of()))
            .optional();
        return detail.map(d -> new CveDetail(d.cveId(), d.published(), d.lastModified(), d.status(), d.description(),
            d.cvssScore(), d.severity(), d.cvssVector(), d.kev(), d.epss(), products(id)));
    }

    private List<Product> products(String id) {
        return jdbc.sql("SELECT vendor, product, cpe FROM cve_product WHERE cve_id = :id ORDER BY vendor, product, cpe")
            .param("id", id)
            .query((rs, i) -> new Product(rs.getString(1), rs.getString(2), rs.getString(3)))
            .list();
    }

    public List<EpssPoint> epssHistory(String id) {
        return jdbc.sql("SELECT score_date, score, percentile FROM epss WHERE cve_id = :id ORDER BY score_date")
            .param("id", id)
            .query((rs, i) -> new EpssPoint(date(rs, "score_date"), rs.getBigDecimal("score"),
                rs.getBigDecimal("percentile")))
            .list();
    }

    private static OffsetDateTime odt(ResultSet rs, String col) throws SQLException {
        return rs.getObject(col, OffsetDateTime.class);
    }

    private static LocalDate date(ResultSet rs, String col) throws SQLException {
        return rs.getObject(col, LocalDate.class);
    }
}
