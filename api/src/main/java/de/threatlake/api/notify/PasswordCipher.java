package de.threatlake.api.notify;

import de.threatlake.api.config.SessionTokens;
import de.threatlake.api.config.ThreatlakeProperties;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.SecureRandom;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.spec.GCMParameterSpec;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.stereotype.Component;

/**
 * Verschlüsselt das Mail-Passwort für die Datenbank (AES-256-GCM). Entschlüsseln kann es nur der Dienst
 * "notify" ({@code decrypt} in {@code notify.py}); die API gibt es nie wieder heraus.
 */
@Component
public class PasswordCipher {

    private static final int NONCE_BYTES = 12;

    private final SecretKeySpec key;
    private final SecureRandom random = new SecureRandom();

    public PasswordCipher(ThreatlakeProperties props) {
        // Ohne ADMIN_API_KEY gibt es keinen Admin-Zugang, also auch nichts zu verschlüsseln
        String secret = props.apiKey() == null || props.apiKey().isEmpty() ? "-" : props.apiKey();
        this.key = new SecretKeySpec(SessionTokens.hmac(secret, "threatlake:smtp-password:v1"), "AES");
    }

    /** Server und Benutzer sind mitgesichert: In der Datenbank geändert, wird das Passwort unlesbar. */
    public String encrypt(String password, String host, int port, String user) {
        byte[] nonce = new byte[NONCE_BYTES];
        random.nextBytes(nonce);
        try {
            Cipher cipher = Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, nonce));
            cipher.updateAAD((host + "|" + port + "|" + user).getBytes(StandardCharsets.UTF_8));
            byte[] encrypted = cipher.doFinal(password.getBytes(StandardCharsets.UTF_8));
            return Base64.getEncoder().encodeToString(
                ByteBuffer.allocate(nonce.length + encrypted.length).put(nonce).put(encrypted).array());
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException("Mail-Passwort nicht verschlüsselbar", e);
        }
    }
}
