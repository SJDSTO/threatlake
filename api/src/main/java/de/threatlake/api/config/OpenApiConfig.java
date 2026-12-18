package de.threatlake.api.config;

import io.swagger.v3.oas.models.Components;
import io.swagger.v3.oas.models.OpenAPI;
import io.swagger.v3.oas.models.info.Info;
import io.swagger.v3.oas.models.info.License;
import io.swagger.v3.oas.models.security.SecurityScheme;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class OpenApiConfig {

    @Bean
    OpenAPI threatlakeOpenApi() {
        return new OpenAPI()
            .info(new Info()
                .title("ThreatLake API")
                .version("v1")
                .description("""
                    CVEs, aktiv ausgenutzte Schwachstellen (CISA KEV), Ausnutzungswahrscheinlichkeit (EPSS) \
                    und Indikatoren (abuse.ch ThreatFox) an einem Ort. Schnelle Einzelabfragen kommen aus \
                    PostgreSQL, die Volltextsuche aus OpenSearch, Statistiken und frühere Datenstände aus dem \
                    Iceberg-Lake über Trino. Indikatoren werden entschärft ausgegeben (hxxp, [.]).""")
                .license(new License().name("Apache-2.0").url("https://www.apache.org/licenses/LICENSE-2.0")))
            .components(new Components().addSecuritySchemes("apiKey", new SecurityScheme()
                .type(SecurityScheme.Type.APIKEY).in(SecurityScheme.In.HEADER).name(ApiKeyFilter.HEADER)));
    }
}
