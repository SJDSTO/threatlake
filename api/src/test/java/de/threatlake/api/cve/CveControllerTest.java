package de.threatlake.api.cve;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import de.threatlake.api.config.SecurityConfig;
import de.threatlake.api.config.ThreatlakeProperties;
import de.threatlake.api.cve.CveDtos.Paged;
import de.threatlake.api.error.ApiErrors;
import de.threatlake.api.search.SearchService;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.TestPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(CveController.class)
@Import({SecurityConfig.class, ApiErrors.class})
@EnableConfigurationProperties(ThreatlakeProperties.class)
@TestPropertySource(properties = "threatlake.api-key=test-key")
class CveControllerTest {

    @Autowired MockMvc mvc;
    @MockitoBean CveRepository repository;
    @MockitoBean SearchService search;

    @Test
    void unknownCveGives404WithProblemDetail() throws Exception {
        when(repository.findById("CVE-2099-0001")).thenReturn(Optional.empty());
        mvc.perform(get("/api/v1/cves/CVE-2099-0001"))
           .andExpect(status().isNotFound())
           .andExpect(jsonPath("$.title").value("CVE nicht gefunden"));
    }

    @Test
    void malformedCveIdGives400() throws Exception {
        mvc.perform(get("/api/v1/cves/not-a-cve"))
           .andExpect(status().isBadRequest())
           .andExpect(jsonPath("$.title").value("Ungültige Anfrage"));
    }

    @Test
    void epssOutOfRangeGives400() throws Exception {
        mvc.perform(get("/api/v1/cves").param("minEpss", "1.5")).andExpect(status().isBadRequest());
    }

    @Test
    void unknownSeverityGives400() throws Exception {
        mvc.perform(get("/api/v1/cves").param("severity", "EXTREME")).andExpect(status().isBadRequest());
    }

    @Test
    void exploitedByVendorFiltersKevAndSortsByEpss() throws Exception {
        when(repository.search(any())).thenReturn(Paged.of(List.of(), 0, 50, 0));
        mvc.perform(get("/api/v1/vendors/Microsoft/exploited"))
           .andExpect(status().isOk())
           .andExpect(jsonPath("$.page.totalElements").value(0));
        ArgumentCaptor<CveQuery> captor = ArgumentCaptor.forClass(CveQuery.class);
        verify(repository).search(captor.capture());
        CveQuery q = captor.getValue();
        org.assertj.core.api.Assertions.assertThat(q.kevOnly()).isTrue();
        org.assertj.core.api.Assertions.assertThat(q.sort()).isEqualTo(CveSort.EPSS);
        org.assertj.core.api.Assertions.assertThat(q.vendor()).isEqualTo("Microsoft");
    }

    @Test
    void writesAreDenied() throws Exception {
        mvc.perform(post("/api/v1/cves")).andExpect(status().isForbidden());
    }

    @Test
    void adminEndpointWithoutKeyIsForbidden() throws Exception {
        mvc.perform(get("/api/v1/admin/ingest-runs")).andExpect(status().isForbidden());
        mvc.perform(get("/api/v1/admin/ingest-runs").header("X-API-Key", "wrong")).andExpect(status().isForbidden());
    }
}
