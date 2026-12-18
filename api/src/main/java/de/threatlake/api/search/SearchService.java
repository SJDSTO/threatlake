package de.threatlake.api.search;

import de.threatlake.api.error.BackendUnavailableException;
import de.threatlake.api.ioc.Defang;
import de.threatlake.api.ioc.IocDtos.Ioc;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import org.opensearch.client.opensearch.OpenSearchClient;
import org.opensearch.client.opensearch._types.query_dsl.Operator;
import org.opensearch.client.opensearch._types.query_dsl.Query;
import org.opensearch.client.opensearch._types.query_dsl.TextQueryType;
import org.opensearch.client.opensearch.core.SearchResponse;
import org.opensearch.client.opensearch.core.search.Hit;
import org.springframework.stereotype.Service;

/** Volltextsuche über die OpenSearch-Aliase {@code iocs} und {@code cves}. */
@Service
public class SearchService {

    public record CveHit(String cveId, OffsetDateTime published, Double cvssScore, String severity, Boolean kev,
                         Double epss, List<String> vendors, String description, double score) { }

    private static final Pattern CVE_ID = Pattern.compile("(?i)CVE-\\d{4}-\\d{4,}");

    private final OpenSearchClient client;

    public SearchService(OpenSearchClient client) {
        this.client = client;
    }

    /** Nutzer-Wildcards entfernen: ein führender Stern ist teuer und die Suche setzt ihn selbst. */
    static String sanitize(String term) {
        return term.replace("*", "").replace("?", "").strip();
    }

    public List<Ioc> searchIocs(String term, int size) {
        String safe = sanitize(term).toLowerCase();
        Query wildcard = Query.of(q -> q.wildcard(w -> w.field("value").value("*" + safe + "*").caseInsensitive(true)));
        Query fuzzyFamily = Query.of(q -> q.match(m -> m.field("malware_family.text").query(v -> v.stringValue(safe))
            .fuzziness("AUTO")));
        Query tag = Query.of(q -> q.term(t -> t.field("tags").value(v -> v.stringValue(term.strip()))));
        try {
            SearchResponse<Map> res = client.search(s -> s.index("iocs").size(size)
                .query(q -> q.bool(b -> b.should(wildcard, fuzzyFamily, tag).minimumShouldMatch("1"))), Map.class);
            return res.hits().hits().stream().map(Hit::source).map(SearchService::toIoc).toList();
        } catch (Exception e) {
            throw new BackendUnavailableException("OpenSearch",
                "Die Suche ist gerade nicht erreichbar. Läuft OpenSearch, und hat der Indexer schon Daten übertragen "
                    + "(threatlake index)?", e);
        }
    }

    public List<CveHit> searchCves(String term, boolean kevOnly, int size) {
        String safe = sanitize(term);
        try {
            SearchResponse<Map> res = client.search(s -> s.index("cves").size(size)
                .query(q -> q.bool(b -> {
                    if (CVE_ID.matcher(safe).matches()) {
                        // Direkte Suche nach einer Kennung: die ID steht selten in der Beschreibung
                        b.must(m -> m.term(t -> t.field("cve_id").value(v -> v.stringValue(safe.toUpperCase()))));
                    } else {
                        // cross_fields: die Wörter dürfen sich auf Beschreibung, Hersteller und Produkt verteilen,
                        // drei Viertel davon müssen vorkommen. best_fields mit Fuzziness ließ ein einzelnes Wort
                        // in einem kurzen Produktnamen ("remote_phy") alle Treffer gleich hoch bewerten.
                        b.must(m -> m.multiMatch(mm -> mm.query(safe)
                            .fields("description", "vendors.text^2", "products.text^2")
                            .type(TextQueryType.CrossFields).operator(Operator.Or).minimumShouldMatch("75%")));
                        b.should(sh -> sh.matchPhrase(mp -> mp.field("description").query(safe).slop(3).boost(2f)));
                    }
                    if (kevOnly) {
                        b.filter(f -> f.term(t -> t.field("kev").value(v -> v.booleanValue(true))));
                    }
                    return b;
                })), Map.class);
            return res.hits().hits().stream().map(h -> toCve(h.source(), h.score() == null ? 0 : h.score())).toList();
        } catch (Exception e) {
            throw new BackendUnavailableException("OpenSearch",
                "Die Suche ist gerade nicht erreichbar. Läuft OpenSearch, und hat der Indexer schon Daten übertragen "
                    + "(threatlake index)?", e);
        }
    }

    @SuppressWarnings("unchecked")
    static Ioc toIoc(Map<String, Object> s) {
        String type = (String) s.get("type");
        return new Ioc((String) s.get("source"), ((Number) s.get("source_id")).longValue(), type,
            Defang.defang(type, (String) s.get("value")), (String) s.get("threat_type"),
            (String) s.get("malware_family"), s.get("confidence") == null ? null : ((Number) s.get("confidence")).intValue(),
            time(s.get("first_seen")), time(s.get("last_seen")),
            s.get("tags") == null ? List.of() : (List<String>) s.get("tags"));
    }

    @SuppressWarnings("unchecked")
    static CveHit toCve(Map<String, Object> s, double score) {
        String desc = (String) s.get("description");
        return new CveHit((String) s.get("cve_id"), time(s.get("published")), num(s.get("cvss_score")),
            (String) s.get("cvss_severity"), (Boolean) s.get("kev"), num(s.get("epss")),
            s.get("vendors") == null ? List.of() : (List<String>) s.get("vendors"),
            desc != null && desc.length() > 300 ? desc.substring(0, 300) + "…" : desc, score);
    }

    private static OffsetDateTime time(Object v) {
        return v == null ? null : OffsetDateTime.parse(v.toString());
    }

    private static Double num(Object v) {
        return v == null ? null : ((Number) v).doubleValue();
    }
}
