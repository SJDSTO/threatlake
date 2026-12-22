package de.threatlake.api.notify;

import java.time.OffsetDateTime;
import java.util.List;

public final class NotificationDtos {

    private NotificationDtos() { }

    /** Eingabe der Weboberfläche. Ein leeres Passwort lässt das gespeicherte unverändert. */
    public record Update(boolean enabled, boolean allVendors, List<String> vendors, String emailTo,
                         String smtpHost, Integer smtpPort, String smtpUser, String smtpPassword) {

        @Override
        public String toString() {
            return "Update[enabled=" + enabled + "]";   // Passwort und Adressen gehören in kein Log
        }
    }

    /** Gespeicherte Einstellungen. Das Passwort selbst kommt nie zurück, nur ob eines hinterlegt ist. */
    public record Settings(boolean enabled, boolean allVendors, List<String> vendors, String emailTo,
                           String smtpHost, int smtpPort, String smtpUser, boolean passwordSet) { }

    public record VendorOption(String name, long kev) { }

    /** serviceRunning: Der Dienst hat sich in den letzten Minuten gemeldet. */
    public record Status(boolean serviceRunning, String lastError, OffsetDateTime lastMailAt,
                         OffsetDateTime testRequestedAt, OffsetDateTime testFinishedAt, String testError) { }

    /** settings ist null, solange noch nichts eingerichtet ist. */
    public record Notifications(Settings settings, Status status, List<VendorOption> availableVendors) { }
}
