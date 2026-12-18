package de.threatlake.api.ioc;

import de.threatlake.api.ioc.IocDtos.Ioc;
import java.sql.Array;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.time.OffsetDateTime;
import java.util.Arrays;
import java.util.List;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/** Exakter Abgleich von IPs, Domains, URLs und Hashes gegen PostgreSQL. */
@Repository
public class IocRepository {

    private final JdbcClient jdbc;

    public IocRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    /**
     * Treffer sind: derselbe Wert (ohne Groß/klein), eine IP mit beliebigem Port ({@code 1.2.3.4} trifft
     * {@code 1.2.3.4:443}) und URLs, deren Host der gesuchte Wert ist.
     */
    public List<Ioc> lookup(String value) {
        String v = value.toLowerCase();
        String like = v.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_");
        return jdbc.sql("""
                SELECT source, source_id, type, value, threat_type, malware_family, confidence,
                       first_seen, last_seen, tags
                FROM ioc
                WHERE lower(value) = :v
                   OR (type = 'ip:port' AND lower(value) LIKE :like || ':%')
                   OR (type = 'url' AND (lower(value) LIKE '%://' || :like || '/%'
                                      OR lower(value) LIKE '%://' || :like
                                      OR lower(value) LIKE '%://' || :like || ':%'))
                ORDER BY coalesce(last_seen, first_seen) DESC
                LIMIT 100
                """)
            .param("v", v)
            .param("like", like)
            .query((rs, i) -> map(rs))
            .list();
    }

    static Ioc map(ResultSet rs) throws SQLException {
        Array tags = rs.getArray("tags");
        String type = rs.getString("type");
        return new Ioc(rs.getString("source"), rs.getLong("source_id"), type,
            Defang.defang(type, rs.getString("value")), rs.getString("threat_type"), rs.getString("malware_family"),
            (Integer) rs.getObject("confidence", Integer.class), rs.getObject("first_seen", OffsetDateTime.class),
            rs.getObject("last_seen", OffsetDateTime.class),
            tags == null ? List.of() : Arrays.asList((String[]) tags.getArray()));
    }
}
