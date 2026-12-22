package de.threatlake.api.notify;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.jayway.jsonpath.JsonPath;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.testcontainers.service.connection.ServiceConnection;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;
import org.testcontainers.junit.jupiter.Container;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;

/** Einstellungen der Benachrichtigungen: Zugriffsschutz, Prüfung der Eingaben, Umgang mit dem Passwort. */
@SpringBootTest
@AutoConfigureMockMvc
@Testcontainers(disabledWithoutDocker = true)
@TestPropertySource(properties = "threatlake.api-key=test-key")
class NotificationIntegrationTest {

    private static final String URL = "/api/v1/admin/notifications";
    private static final String VALID = """
        {"enabled": true, "allVendors": false, "vendors": ["Microsoft", " Cisco ", "Microsoft"], "emailTo": "",
         "smtpHost": "SMTP.gmail.com", "smtpPort": 587, "smtpUser": "ich@gmail.com", "smtpPassword": "geheim-123"}""";

    @Container
    @ServiceConnection
    static PostgreSQLContainer postgres = new PostgreSQLContainer("postgres:17");

    @Autowired MockMvc mvc;
    @Autowired JdbcTemplate jdbc;
    String session;

    @BeforeEach
    void setUp() throws Exception {
        jdbc.execute("TRUNCATE notify_settings, kev");
        String body = mvc.perform(post("/api/v1/admin/session").header("X-API-Key", "test-key"))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        session = JsonPath.read(body, "$.token");
    }

    private ResultActions save(String json) throws Exception {
        return mvc.perform(put(URL).header("X-Session", session).contentType(MediaType.APPLICATION_JSON).content(json));
    }

    private String storedPassword() {
        return jdbc.queryForObject("SELECT smtp_password_enc FROM notify_settings", String.class);
    }

    @Test
    void nothingWorksWithoutAccess() throws Exception {
        mvc.perform(get(URL)).andExpect(status().isForbidden());
        mvc.perform(get(URL).header("X-Session", "9999999999.falsch")).andExpect(status().isForbidden());
        mvc.perform(put(URL).contentType(MediaType.APPLICATION_JSON).content(VALID)).andExpect(status().isForbidden());
        mvc.perform(delete(URL)).andExpect(status().isForbidden());
        mvc.perform(post(URL + "/test")).andExpect(status().isForbidden());
    }

    @Test
    void aSessionCannotRenewItself() throws Exception {
        mvc.perform(post("/api/v1/admin/session").header("X-Session", session)).andExpect(status().isForbidden());
    }

    @Test
    void savesSettingsAndNeverReturnsThePassword() throws Exception {
        jdbc.update("INSERT INTO kev (cve_id, vendor, product, date_added) VALUES ('CVE-1', 'Cisco', 'IOS', now())");
        mvc.perform(get(URL).header("X-Session", session)).andExpect(jsonPath("$.settings").isEmpty())
            .andExpect(jsonPath("$.availableVendors[0].name").value("Cisco"));
        save(VALID).andExpect(status().isOk())
            .andExpect(jsonPath("$.settings.vendors.length()").value(2))
            .andExpect(jsonPath("$.settings.vendors[1]").value("Cisco"))
            .andExpect(jsonPath("$.settings.emailTo").value("ich@gmail.com"))
            .andExpect(jsonPath("$.settings.smtpHost").value("smtp.gmail.com"))
            .andExpect(jsonPath("$.settings.passwordSet").value(true))
            .andExpect(content().string(not(containsString("geheim-123"))));
        assertThat(storedPassword()).isNotBlank().doesNotContain("geheim-123");
    }

    @Test
    void emptyPasswordKeepsTheStoredOneButOnlyForTheSameMailbox() throws Exception {
        save(VALID).andExpect(status().isOk());
        String before = storedPassword();
        String withoutPassword = VALID.replace("geheim-123", "");
        save(withoutPassword.replace("true", "false")).andExpect(status().isOk())
            .andExpect(jsonPath("$.settings.enabled").value(false));
        assertThat(storedPassword()).isEqualTo(before);
        // Sonst ließe sich das gespeicherte Passwort an einen fremden Server schicken
        save(withoutPassword.replace("SMTP.gmail.com", "smtp.evil.example")).andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.detail").value(containsString("Passwort")));
    }

    @Test
    void rejectsIncompleteOrInvalidInput() throws Exception {
        save(VALID.replace("geheim-123", " ")).andExpect(status().isBadRequest());
        save(VALID.replaceAll("\\[.*?]", "[]")).andExpect(status().isBadRequest())
            .andExpect(jsonPath("$.detail").value("Bitte mindestens einen Hersteller auswählen."));
        save(VALID.replace("ich@gmail.com", "ich")).andExpect(status().isBadRequest());
        save(VALID.replace("\"emailTo\": \"\"", "\"emailTo\": \"a@b.de\\nBcc: x@y.de\"")).andExpect(status().isBadRequest());
        save(VALID.replace("SMTP.gmail.com", "http://x/")).andExpect(status().isBadRequest());
        save("{").andExpect(status().isBadRequest());
        assertThat(jdbc.queryForObject("SELECT count(*) FROM notify_settings", Integer.class)).isZero();
    }

    @Test
    void testMailNeedsAMailboxAndIsHandedToTheService() throws Exception {
        mvc.perform(post(URL + "/test").header("X-Session", session)).andExpect(status().isBadRequest());
        save(VALID).andExpect(status().isOk());
        mvc.perform(post(URL + "/test").header("X-Session", session)).andExpect(status().isAccepted())
            .andExpect(jsonPath("$.testRequestedAt").isNotEmpty());
        mvc.perform(delete(URL).header("X-Session", session)).andExpect(status().isNoContent());
        mvc.perform(get(URL).header("X-Session", session)).andExpect(jsonPath("$.settings").isEmpty());
    }

    @Test
    void readOnlyRoleCannotSeeTheMailbox() {
        assertThat(jdbc.queryForObject(
            "SELECT has_table_privilege('tl_read', 'notify_settings', 'SELECT')", Boolean.class)).isFalse();
    }

    @Test
    void webUiForbidsForeignScripts() throws Exception {
        mvc.perform(get("/index.html"))
            .andExpect(header().string("Content-Security-Policy", containsString("script-src 'self'")));
    }
}
