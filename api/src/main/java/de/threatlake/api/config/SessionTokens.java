package de.threatlake.api.config;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Base64;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/**
 * Kurzlebige Zugänge für die Weboberfläche: Ablaufzeit plus HMAC mit dem Admin-Schlüssel. So bekommt der
 * Browser den Schlüssel selbst nie zu sehen, und ein Link im Verlauf ist nach einer Stunde wertlos.
 */
public class SessionTokens {

    public static final Duration LIFETIME = Duration.ofHours(1);

    public record Session(String token, Instant expiresAt) { }

    private final String apiKey;
    private final Clock clock;

    public SessionTokens(String apiKey, Clock clock) {
        this.apiKey = apiKey == null ? "" : apiKey;
        this.clock = clock;
    }

    public Session issue() {
        long expires = clock.instant().plus(LIFETIME).getEpochSecond();
        return new Session(expires + "." + sign(expires), Instant.ofEpochSecond(expires));
    }

    public boolean isValid(String token) {
        if (apiKey.isEmpty() || token == null) {
            return false;
        }
        int dot = token.indexOf('.');
        try {
            long expires = Long.parseLong(token.substring(0, Math.max(dot, 0)));
            return MessageDigest.isEqual(sign(expires).getBytes(StandardCharsets.UTF_8),
                       token.substring(dot + 1).getBytes(StandardCharsets.UTF_8))
                && clock.instant().getEpochSecond() < expires;
        } catch (NumberFormatException e) {
            return false;
        }
    }

    private String sign(long expires) {
        return Base64.getUrlEncoder().withoutPadding().encodeToString(hmac(apiKey, "threatlake:session:v1:" + expires));
    }

    /** HMAC-SHA256; leitet aus dem Admin-Schlüssel je Zweck einen eigenen Wert ab. */
    public static byte[] hmac(String key, String purpose) {
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(key.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            return mac.doFinal(purpose.getBytes(StandardCharsets.UTF_8));
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
    }
}
