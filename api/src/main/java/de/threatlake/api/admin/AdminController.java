package de.threatlake.api.admin;

import de.threatlake.api.config.SessionTokens;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.time.OffsetDateTime;
import java.util.List;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/admin")
@Tag(name = "Admin", description = "Betrieb; nur mit Header X-API-Key")
@SecurityRequirement(name = "apiKey")
public class AdminController {

    public record IngestRun(long id, String source, OffsetDateTime startedAt, OffsetDateTime finishedAt,
                            String status, Integer records, String error) { }

    private final JdbcClient jdbc;

    private final SessionTokens sessions;

    public AdminController(JdbcClient jdbc, SessionTokens sessions) {
        this.jdbc = jdbc;
        this.sessions = sessions;
    }

    @PostMapping("/session")
    @Operation(summary = "Zugang für die Weboberfläche ausstellen, gültig eine Stunde (Header X-Session)")
    public SessionTokens.Session session() {
        return sessions.issue();
    }

    @GetMapping("/ingest-runs")
    @Operation(summary = "Die letzten Collector-Läufe mit Status")
    public List<IngestRun> ingestRuns() {
        return jdbc.sql("""
                SELECT id, source, started_at, finished_at, status, records, error
                FROM ingest_run ORDER BY id DESC LIMIT 100""")
            .query((rs, i) -> new IngestRun(rs.getLong("id"), rs.getString("source"),
                rs.getObject("started_at", OffsetDateTime.class), rs.getObject("finished_at", OffsetDateTime.class),
                rs.getString("status"), (Integer) rs.getObject("records", Integer.class), rs.getString("error")))
            .list();
    }
}
