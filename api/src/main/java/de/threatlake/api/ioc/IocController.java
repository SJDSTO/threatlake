package de.threatlake.api.ioc;

import de.threatlake.api.ioc.IocDtos.Ioc;
import de.threatlake.api.ioc.IocDtos.IocLookup;
import de.threatlake.api.search.SearchService;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.Parameter;
import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import java.util.List;
import java.util.Objects;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/v1/iocs")
@Tag(name = "Indikatoren", description = "IPs, Domains, URLs und Datei-Hashes aus abuse.ch ThreatFox")
public class IocController {

    private final IocRepository repository;
    private final SearchService search;

    public IocController(IocRepository repository, SearchService search) {
        this.repository = repository;
        this.search = search;
    }

    @GetMapping("/lookup")
    @Operation(summary = "Ist diese IP, Domain, URL oder dieser Hash als Indikator bekannt? (PostgreSQL)",
               description = "Exakter Abgleich. Eine IP trifft auch IP:Port-Einträge, eine Domain auch URLs auf "
                   + "dieser Domain. Entschärfte Eingaben (hxxp, [.]) sind erlaubt.")
    public IocLookup lookup(
            @Parameter(example = "203.0.113.45") @RequestParam @NotBlank @Size(max = 2048) String value) {
        String query = Defang.refang(value);
        List<Ioc> matches = repository.lookup(query);
        List<String> families = matches.stream().map(Ioc::malwareFamily).filter(Objects::nonNull)
            .distinct().toList();
        return new IocLookup(Defang.defang("query", query), !matches.isEmpty(), families, matches);
    }

    @GetMapping("/search")
    @Operation(summary = "Unscharfe Volltextsuche über Indikatoren und Malware-Familien (OpenSearch)",
               description = "Findet Teilstrings (paypal trifft login-paypal-secure.example) und verträgt "
                   + "Tippfehler bei Malware-Familien (lokbit trifft LockBit).")
    public List<Ioc> search(
            @Parameter(example = "paypal") @RequestParam @NotBlank @Size(min = 2, max = 200) String q,
            @RequestParam(defaultValue = "25") @Min(1) @Max(100) int size) {
        return search.searchIocs(Defang.refang(q), size);
    }
}
