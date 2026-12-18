package de.threatlake.api.config;

import org.springframework.boot.context.properties.ConfigurationProperties;

@ConfigurationProperties(prefix = "threatlake")
public record ThreatlakeProperties(String apiKey, Trino trino, OpenSearch opensearch) {

    public record Trino(String url, String user) { }

    public record OpenSearch(String url, String user, String password, boolean verifyCerts) { }
}
