package de.threatlake.api.cve;

import de.threatlake.api.cve.CveDtos.CveDetail;
import de.threatlake.api.cve.CveDtos.CveSummary;
import de.threatlake.api.cve.CveDtos.EpssPoint;
import de.threatlake.api.cve.CveDtos.Paged;
import de.threatlake.api.error.NotFoundException;
import de.threatlake.api.search.SearchService;
import de.threatlake.api.search.SearchService.CveHit;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.List;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1")
@Tag(name = "CVEs", description = "Schwachstellen mit KEV-Status und EPSS")
public class CveController {

    static final String CVE_ID = "CVE-\\d{4}-\\d{4,}";

    private final CveRepository repository;
    private final SearchService search;

    public CveController(CveRepository repository, SearchService search) {
        this.repository = repository;
        this.search = search;
    }

    @GetMapping("/cves")
    @Operation(summary = "CVEs filtern und seitenweise abrufen (PostgreSQL)")
    public Paged<CveSummary> list(
            @Parameter(description = "Hersteller, z. B. Microsoft oder paloaltonetworks", example = "Microsoft")
            @RequestParam(required = false) @Size(max = 100) String vendor,
            @RequestParam(required = false) Severity severity,
            @Parameter(description = "Nur aktiv ausgenutzte Schwachstellen (CISA KEV)")
            @RequestParam(defaultValue = "false") boolean kev,
            @Parameter(description = "Mindest-EPSS zwischen 0 und 1", example = "0.5")
            @RequestParam(required = false) @DecimalMin("0.0") @DecimalMax("1.0") Double minEpss,
            @RequestParam(defaultValue = "PUBLISHED") CveSort sort,
            @RequestParam(defaultValue = "0") @Min(0) @Max(10_000) int page,
            @RequestParam(defaultValue = "50") @Min(1) @Max(200) int size) {
        return repository.search(new CveQuery(vendor, severity, kev, minEpss, sort, page, size));
    }

    @GetMapping("/vendors/{vendor}/exploited")
    @Operation(summary = "Aktiv ausgenutzte Schwachstellen eines Herstellers, sortiert nach EPSS",
               description = "Beantwortet: Welche aktiv ausgenutzten Schwachstellen betreffen Hersteller X, "
                   + "sortiert nach Ausnutzungswahrscheinlichkeit?")
    public Paged<CveSummary> exploitedByVendor(
            @Parameter(example = "Microsoft") @PathVariable @Size(min = 2, max = 100) String vendor,
            @RequestParam(defaultValue = "0") @Min(0) @Max(10_000) int page,
            @RequestParam(defaultValue = "50") @Min(1) @Max(200) int size) {
        return repository.search(new CveQuery(vendor, null, true, null, CveSort.EPSS, page, size));
    }

    @GetMapping("/cves/{id}")
    @Operation(summary = "Eine CVE mit KEV-Status, aktuellem EPSS und betroffenen Produkten")
    public CveDetail get(@Parameter(example = "CVE-2024-3400") @PathVariable @Pattern(regexp = CVE_ID) String id) {
        return repository.findById(id).orElseThrow(() -> new NotFoundException("CVE nicht gefunden",
            "Die CVE " + id + " ist in ThreatLake nicht bekannt."));
    }

    @GetMapping("/cves/{id}/epss-history")
    @Operation(summary = "EPSS-Verlauf einer CVE")
    public List<EpssPoint> epssHistory(
            @Parameter(example = "CVE-2024-3400") @PathVariable @Pattern(regexp = CVE_ID) String id) {
        return repository.epssHistory(id);
    }

    @GetMapping("/cves/search")
    @Operation(summary = "Volltextsuche über CVE-Beschreibungen, Hersteller und Produkte (OpenSearch)")
    public List<CveHit> searchCves(
            @Parameter(example = "remote code execution outlook") @RequestParam @NotBlank @Size(max = 200) String q,
            @RequestParam(defaultValue = "false") boolean kev,
            @RequestParam(defaultValue = "25") @Min(1) @Max(100) int size) {
        return search.searchCves(q, kev, size);
    }
}
