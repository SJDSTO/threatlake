package de.threatlake.api.config;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.fasterxml.jackson.databind.json.JsonMapper;
import java.net.URI;
import javax.net.ssl.SSLContext;
import org.apache.hc.client5.http.auth.AuthScope;
import org.apache.hc.client5.http.auth.UsernamePasswordCredentials;
import org.apache.hc.client5.http.impl.auth.BasicCredentialsProvider;
import org.apache.hc.client5.http.impl.nio.PoolingAsyncClientConnectionManagerBuilder;
import org.apache.hc.client5.http.ssl.ClientTlsStrategyBuilder;
import org.apache.hc.client5.http.ssl.HostnameVerificationPolicy;
import org.apache.hc.client5.http.ssl.NoopHostnameVerifier;
import org.apache.hc.core5.http.HttpHost;
import org.apache.hc.core5.ssl.SSLContextBuilder;
import org.opensearch.client.json.jackson.JacksonJsonpMapper;
import org.opensearch.client.opensearch.OpenSearchClient;
import org.opensearch.client.transport.httpclient5.ApacheHttpClient5TransportBuilder;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;

@Configuration
public class OpenSearchConfig {

    @Bean
    OpenSearchClient openSearchClient(ThreatlakeProperties props) throws Exception {
        var os = props.opensearch();
        URI uri = URI.create(os.url());
        HttpHost host = new HttpHost(uri.getScheme(), uri.getHost(), uri.getPort());
        ObjectMapper mapper = JsonMapper.builder().findAndAddModules().build();

        var builder = ApacheHttpClient5TransportBuilder.builder(host)
            .setMapper(new JacksonJsonpMapper(mapper));
        builder.setHttpClientConfigCallback(http -> {
            if (os.password() != null && !os.password().isBlank()) {
                var creds = new BasicCredentialsProvider();
                creds.setCredentials(new AuthScope(host),
                    new UsernamePasswordCredentials(os.user(), os.password().toCharArray()));
                http.setDefaultCredentialsProvider(creds);
            }
            var tls = ClientTlsStrategyBuilder.create();
            if (!os.verifyCerts()) {
                // Nur lokal: OpenSearch nutzt ein selbstsigniertes Demo-Zertifikat
                tls.setSslContext(trustAll())
                   .setHostVerificationPolicy(HostnameVerificationPolicy.CLIENT)
                   .setHostnameVerifier(NoopHostnameVerifier.INSTANCE);
            }
            return http.setConnectionManager(PoolingAsyncClientConnectionManagerBuilder.create()
                .setTlsStrategy(tls.buildAsync()).build());
        });
        return new OpenSearchClient(builder.build());
    }

    private static SSLContext trustAll() {
        try {
            return SSLContextBuilder.create().loadTrustMaterial(null, (chain, authType) -> true).build();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}
