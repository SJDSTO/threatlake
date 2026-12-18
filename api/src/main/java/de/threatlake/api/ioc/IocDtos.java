package de.threatlake.api.ioc;

import java.time.OffsetDateTime;
import java.util.List;

public final class IocDtos {

    private IocDtos() { }

    /** Ein Indikator; {@code value} ist entschärft. */
    public record Ioc(String source, long sourceId, String type, String value, String threatType,
                      String malwareFamily, Integer confidence, OffsetDateTime firstSeen, OffsetDateTime lastSeen,
                      List<String> tags) { }

    /** Antwort auf: Ist dieser Wert als Indikator bekannt, und zu welcher Malware-Familie gehört er? */
    public record IocLookup(String query, boolean known, List<String> malwareFamilies, List<Ioc> matches) { }
}
