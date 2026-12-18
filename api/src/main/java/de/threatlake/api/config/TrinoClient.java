package de.threatlake.api.config;

import java.util.Properties;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.stereotype.Component;

/**
 * Zugang zum Lake über Trino. Bewusst kein eigenes DataSource- oder JdbcClient-Bean,
 * damit die automatisch konfigurierte PostgreSQL-Verbindung unberührt bleibt.
 */
@Component
public class TrinoClient {

    private final JdbcClient jdbc;

    public TrinoClient(ThreatlakeProperties props) {
        var ds = new DriverManagerDataSource(props.trino().url());
        Properties p = new Properties();
        p.setProperty("user", props.trino().user());
        ds.setConnectionProperties(p);
        this.jdbc = JdbcClient.create(ds);
    }

    public JdbcClient jdbc() {
        return jdbc;
    }
}
