package de.threatlake.api.notify;

import de.threatlake.api.error.BadRequestException;
import de.threatlake.api.notify.NotificationDtos.Notifications;
import de.threatlake.api.notify.NotificationDtos.Settings;
import de.threatlake.api.notify.NotificationDtos.Status;
import de.threatlake.api.notify.NotificationDtos.Update;
import io.swagger.v3.oas.annotations.Operation;
import io.swagger.v3.oas.annotations.security.SecurityRequirement;
import io.swagger.v3.oas.annotations.tags.Tag;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.regex.Pattern;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.ResponseStatus;
import org.springframework.web.bind.annotation.RestController;

/** Einstellungen für die E-Mail bei neuen ausgenutzten Lücken. Den Versand übernimmt der Dienst "notify". */
@RestController
@RequestMapping("/api/v1/admin/notifications")
@Tag(name = "Benachrichtigungen", description = "E-Mail bei neuen ausgenutzten Lücken; nur mit Zugang")
@SecurityRequirement(name = "apiKey")
public class NotificationController {

    private static final Pattern EMAIL = Pattern.compile("[^\\s@<>,;\"]{1,64}@[A-Za-z0-9.-]{1,190}\\.[A-Za-z]{2,60}");
    private static final Pattern HOST = Pattern.compile("[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?");
    private static final int MAX_VENDORS = 500;

    private final NotificationRepository repository;
    private final PasswordCipher cipher;

    public NotificationController(NotificationRepository repository, PasswordCipher cipher) {
        this.repository = repository;
        this.cipher = cipher;
    }

    @GetMapping
    @Operation(summary = "Einstellungen, Zustand des Dienstes und wählbare Hersteller")
    public Notifications get() {
        return new Notifications(repository.settings().orElse(null), repository.status(), repository.vendors());
    }

    @GetMapping("/status")
    @Operation(summary = "Zustand des Dienstes und Ergebnis der letzten Testmail")
    public Status status() {
        return repository.status();
    }

    @PutMapping
    @Operation(summary = "Einstellungen speichern; ein leeres Passwort lässt das gespeicherte unverändert")
    public Notifications save(@RequestBody Update in) {
        Optional<Settings> old = repository.settings();
        Settings s = validate(in, old);
        String password = in.smtpPassword() == null ? "" : in.smtpPassword().strip();
        repository.save(s, password.isEmpty() ? null
            : cipher.encrypt(password, s.smtpHost(), s.smtpPort(), s.smtpUser()));
        return get();
    }

    @DeleteMapping
    @ResponseStatus(HttpStatus.NO_CONTENT)
    @Operation(summary = "Postfach samt Passwort und Herstellerauswahl löschen")
    public void delete() {
        repository.delete();
    }

    @PostMapping("/test")
    @ResponseStatus(HttpStatus.ACCEPTED)
    @Operation(summary = "Testmail anfordern; das Ergebnis steht kurz darauf im Status")
    public Status test() {
        if (repository.settings().isEmpty()) {
            throw new BadRequestException("Bitte zuerst ein Postfach speichern.");
        }
        repository.requestTest();
        return repository.status();
    }

    private static Settings validate(Update in, Optional<Settings> old) {
        List<String> vendors = in.vendors() == null ? List.of()
            : in.vendors().stream().filter(v -> v != null && !v.isBlank()).map(String::strip).distinct().toList();
        if (vendors.size() > MAX_VENDORS || vendors.stream().anyMatch(v -> v.length() > 200)) {
            throw new BadRequestException("Zu viele oder zu lange Herstellernamen.");
        }
        if (in.enabled() && !in.allVendors() && vendors.isEmpty()) {
            throw new BadRequestException("Bitte mindestens einen Hersteller auswählen.");
        }
        String user = text(in.smtpUser());
        if (!EMAIL.matcher(user).matches()) {
            throw new BadRequestException("Bitte die E-Mail-Adresse des Postfachs eintragen, z. B. name@gmail.com.");
        }
        String to = text(in.emailTo()).isEmpty() ? user : text(in.emailTo());
        if (!EMAIL.matcher(to).matches()) {
            throw new BadRequestException("Die Empfänger-Adresse ist keine gültige E-Mail-Adresse.");
        }
        String host = text(in.smtpHost()).toLowerCase(Locale.ROOT);
        int port = in.smtpPort() == null ? 587 : in.smtpPort();
        if (!HOST.matcher(host).matches() || port < 1 || port > 65535) {
            throw new BadRequestException("Bitte einen gültigen Mailserver angeben, z. B. smtp.example.com und Port 587.");
        }
        // Das gespeicherte Passwort gehört zu genau einem Postfach und geht nie an einen anderen Server
        boolean passwordGiven = !text(in.smtpPassword()).isEmpty();
        boolean sameMailbox = old.filter(o -> o.passwordSet() && o.smtpHost().equals(host)
            && o.smtpPort() == port && o.smtpUser().equals(user)).isPresent();
        if (!passwordGiven && !sameMailbox) {
            throw new BadRequestException(old.isPresent()
                ? "Das Postfach hat sich geändert. Bitte das Passwort dafür eintragen."
                : "Bitte das Passwort des Postfachs eintragen.");
        }
        return new Settings(in.enabled(), in.allVendors(), vendors, to, host, port, user, true);
    }

    private static String text(String value) {
        return value == null ? "" : value.strip();
    }
}
