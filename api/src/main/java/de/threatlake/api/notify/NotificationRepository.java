package de.threatlake.api.notify;

import de.threatlake.api.notify.NotificationDtos.Settings;
import de.threatlake.api.notify.NotificationDtos.Status;
import de.threatlake.api.notify.NotificationDtos.VendorOption;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

@Repository
public class NotificationRepository {

    private final JdbcClient jdbc;

    public NotificationRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public Optional<Settings> settings() {
        return jdbc.sql("""
                SELECT enabled, all_vendors, vendors, email_to, smtp_host, smtp_port, smtp_user,
                       smtp_password_enc IS NOT NULL AS password_set
                FROM notify_settings""")
            .query((rs, i) -> new Settings(rs.getBoolean("enabled"), rs.getBoolean("all_vendors"),
                List.of((String[]) rs.getArray("vendors").getArray()), rs.getString("email_to"),
                rs.getString("smtp_host"), rs.getInt("smtp_port"), rs.getString("smtp_user"),
                rs.getBoolean("password_set")))
            .optional();
    }

    /** encryptedPassword null = gespeichertes Passwort behalten. */
    public void save(Settings s, String encryptedPassword) {
        jdbc.sql("""
                INSERT INTO notify_settings (enabled, all_vendors, vendors, email_to, smtp_host, smtp_port,
                                             smtp_user, smtp_password_enc)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT (id) DO UPDATE SET
                    enabled = EXCLUDED.enabled, all_vendors = EXCLUDED.all_vendors, vendors = EXCLUDED.vendors,
                    email_to = EXCLUDED.email_to, smtp_host = EXCLUDED.smtp_host, smtp_port = EXCLUDED.smtp_port,
                    smtp_user = EXCLUDED.smtp_user,
                    smtp_password_enc = coalesce(EXCLUDED.smtp_password_enc, notify_settings.smtp_password_enc),
                    updated_at = now()""")
            .param(s.enabled()).param(s.allVendors()).param(s.vendors().toArray(String[]::new)).param(s.emailTo())
            .param(s.smtpHost()).param(s.smtpPort()).param(s.smtpUser()).param(encryptedPassword)
            .update();
    }

    public void delete() {
        jdbc.sql("DELETE FROM notify_settings").update();
    }

    public void requestTest() {
        jdbc.sql("UPDATE notify_state SET test_requested_at = now()").update();
    }

    public Status status() {
        return jdbc.sql("""
                SELECT coalesce(heartbeat_at > now() - interval '5 minutes', false) AS running, last_error,
                       (SELECT max(handled_at) FROM kev_notified WHERE emailed) AS last_mail,
                       test_requested_at, test_finished_at, test_error
                FROM notify_state""")
            .query((rs, i) -> new Status(rs.getBoolean("running"), rs.getString("last_error"),
                rs.getObject("last_mail", OffsetDateTime.class),
                rs.getObject("test_requested_at", OffsetDateTime.class),
                rs.getObject("test_finished_at", OffsetDateTime.class), rs.getString("test_error")))
            .single();
    }

    public List<VendorOption> vendors() {
        return jdbc.sql("SELECT vendor, count(*) FROM kev GROUP BY vendor ORDER BY lower(vendor)")
            .query((rs, i) -> new VendorOption(rs.getString(1), rs.getLong(2)))
            .list();
    }
}
