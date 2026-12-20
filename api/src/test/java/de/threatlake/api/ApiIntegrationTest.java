package de.threatlake.api;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Ende zu Ende gegen eine echte PostgreSQL: Flyway migriert beim Start, die API liest. */
@SpringBootTest
@AutoConfigureMockMvc
@Testcontainers(disabledWithoutDocker = true)
@TestPropertySource(properties = {
    "threatlake.api-key=test-key",
    // Lake und Suche absichtlich unerreichbar: die API muss sauber mit 503 antworten
    "threatlake.trino.url=jdbc:trino://127.0.0.1:1/lake",
    "threatlake.opensearch.url=https://127.0.0.1:1"
})
class ApiIntegrationTest {

    @Container
    @ServiceConnection
    static PostgreSQLContainer postgres = new PostgreSQLContainer("postgres:17");

    @Autowired MockMvc mvc;
    @Autowired JdbcTemplate jdbc;

    @BeforeEach
    void seed() {
        jdbc.execute("TRUNCATE cve, kev, epss, ioc, ingest_run CASCADE");
        jdbc.update("""
            INSERT INTO cve (cve_id, published, last_modified, description, cvss_score, cvss_severity) VALUES
              ('CVE-2024-21413', '2024-02-13T18:15:58Z', now(), 'Outlook RCE', 9.8, 'CRITICAL'),
              ('CVE-2024-21412', '2024-02-13T18:15:58Z', now(), 'Shortcut bypass', 8.1, 'HIGH'),
              ('CVE-2024-3400',  '2024-04-12T08:15:06Z', now(), 'PAN-OS injection', 10.0, 'CRITICAL')""");
        jdbc.update("INSERT INTO cve_product VALUES ('CVE-2024-3400', 'paloaltonetworks', 'pan-os', 'cpe:2.3:o:paloaltonetworks:pan-os:10.2.0:*:*:*:*:*:*:*')");
        jdbc.update("""
            INSERT INTO kev (cve_id, vendor, product, date_added) VALUES
              ('CVE-2024-21413', 'Microsoft', 'Outlook', '2025-02-06'),
              ('CVE-2024-21412', 'Microsoft', 'Windows', '2024-02-13'),
              ('CVE-2024-3400', 'Palo Alto Networks', 'PAN-OS', '2024-04-12'),
              ('CVE-2002-0367', 'Microsoft', 'Windows', '2022-03-03')""");
        jdbc.update("""
            INSERT INTO epss (cve_id, score_date, score, percentile) VALUES
              ('CVE-2024-21413', '2026-12-17', 0.5, 0.9),
              ('CVE-2024-21413', '2026-12-18', 0.91731, 0.9965),
              ('CVE-2024-21412', '2026-12-18', 0.08612, 0.9421)""");
        jdbc.update("""
            INSERT INTO ioc (source, source_id, type, value, malware_family, confidence, first_seen, tags) VALUES
              ('threatfox', 1, 'ip:port', '203.0.113.45:443', 'Cobalt Strike', 100, now(), '{c2}'),
              ('threatfox', 2, 'url', 'http://evil.example/gate.php', 'LockBit', 75, now(), '{}')""");
    }

    @Test
    void exploitedVulnerabilitiesOfAVendorSortedByEpss() throws Exception {
        mvc.perform(get("/api/v1/vendors/microsoft/exploited"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.page.totalElements").value(3))
           .andExpect(jsonPath("$.content[0].cveId").value("CVE-2024-21413"))
           .andExpect(jsonPath("$.content[0].epss").value(0.91731))
           .andExpect(jsonPath("$.content[1].cveId").value("CVE-2024-21412"))
           .andExpect(jsonPath("$.content[2].cveId").value("CVE-2002-0367"));  // KEV ohne NVD-Daten
    }

    @Test
    void vendorMatchesCpeVendorWithoutPunctuation() throws Exception {
        mvc.perform(get("/api/v1/cves").param("vendor", "Palo Alto Networks"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.content[0].cveId").value("CVE-2024-3400"));
    }

    @Test
    void filtersBySeverityAndMinEpss() throws Exception {
        mvc.perform(get("/api/v1/cves").param("severity", "CRITICAL").param("minEpss", "0.5"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.page.totalElements").value(1))
           .andExpect(jsonPath("$.content[0].cveId").value("CVE-2024-21413"));
    }

    @Test
    void detailContainsKevEpssAndProducts() throws Exception {
        mvc.perform(get("/api/v1/cves/CVE-2024-3400"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.kev.vendor").value("Palo Alto Networks"))
           .andExpect(jsonPath("$.products[0].product").value("pan-os"));
        mvc.perform(get("/api/v1/cves/CVE-2024-21413/epss-history"))
           .andExpect(jsonPath("$.length()").value(2))
           .andExpect(jsonPath("$[1].score").value(0.91731));
    }

    @Test
    void ipLookupFindsIpPortIndicatorAndDefangsIt() throws Exception {
        mvc.perform(get("/api/v1/iocs/lookup").param("value", "203.0.113.45"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.known").value(true))
           .andExpect(jsonPath("$.malwareFamilies[0]").value("Cobalt Strike"))
           .andExpect(jsonPath("$.matches[0].value").value("203[.]0[.]113[.]45:443"));
    }

    @Test
    void domainLookupFindsUrlsOnThatDomain() throws Exception {
        mvc.perform(get("/api/v1/iocs/lookup").param("value", "evil[.]example"))
           .andExpect(jsonPath("$.known").value(true))
           .andExpect(jsonPath("$.matches[0].value").value("hxxp://evil[.]example/gate[.]php"));
        mvc.perform(get("/api/v1/iocs/lookup").param("value", "example"))
           .andExpect(jsonPath("$.known").value(false));
    }

    @Test
    void lakeDownGives503NotStacktrace() throws Exception {
        mvc.perform(get("/api/v1/stats/cves-per-month"))
           .andExpect(status().isServiceUnavailable())
           .andExpect(jsonPath("$.title").value("Data Lake nicht verfügbar"));
    }

    @Test
    void searchDownGives503() throws Exception {
        mvc.perform(get("/api/v1/iocs/search").param("q", "paypal"))
           .andExpect(status().isServiceUnavailable())
           .andExpect(jsonPath("$.title").value("OpenSearch nicht verfügbar"));
    }

    @Test
    void adminWithKeySeesIngestRuns() throws Exception {
        mvc.perform(get("/api/v1/admin/ingest-runs").header("X-API-Key", "test-key"))
           .andExpect(status().isOk());
    }

    @Test
    void overviewCountsWhatIsInTheDatabase() throws Exception {
        jdbc.update("INSERT INTO ingest_run (source, status, records) VALUES ('kev', 'ok', 4)");
        mvc.perform(get("/api/v1/overview"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.totals.cves").value(3))
           .andExpect(jsonPath("$.totals.criticalCves").value(2))
           .andExpect(jsonPath("$.totals.kev").value(4))
           .andExpect(jsonPath("$.totals.iocs").value(2))
           .andExpect(jsonPath("$.topKevVendors[0].vendor").value("Microsoft"))
           .andExpect(jsonPath("$.topKevVendors[0].kev").value(3))
           .andExpect(jsonPath("$.sources[0].source").value("kev"))
           .andExpect(jsonPath("$.sources[0].error").doesNotExist());
    }

    @Test
    void webUiIsServedWithoutLogin() throws Exception {
        mvc.perform(get("/index.html")).andExpect(status().isOk());
        mvc.perform(get("/assets/app.js")).andExpect(status().isOk());
        mvc.perform(get("/assets/app.css")).andExpect(status().isOk());
    }

    @Test
    void healthIsUp() throws Exception {
        mvc.perform(get("/actuator/health")).andExpect(status().isOk());
    }
}
