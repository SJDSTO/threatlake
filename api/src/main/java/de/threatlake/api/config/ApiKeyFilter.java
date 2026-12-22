package de.threatlake.api.config;

import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import org.springframework.security.authentication.UsernamePasswordAuthenticationToken;
import org.springframework.security.core.authority.AuthorityUtils;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Meldet Anfragen mit gültigem Header {@code X-API-Key} oder {@code X-Session} als Admin an. Nur der
 * Schlüssel selbst (Rolle KEY) darf neue Sitzungen ausstellen, eine Sitzung verlängert sich nicht selbst.
 * Beides sind eigene Header und keine Cookies: Eine fremde Webseite kann sie nicht mitschicken (CSRF).
 * Bewusst kein {@code @Component}: sonst registriert Spring den Filter ein zweites Mal.
 */
public class ApiKeyFilter extends OncePerRequestFilter {

    public static final String HEADER = "X-API-Key";
    public static final String SESSION_HEADER = "X-Session";

    private final byte[] expected;
    private final SessionTokens sessions;

    public ApiKeyFilter(String apiKey, SessionTokens sessions) {
        this.expected = apiKey == null ? new byte[0] : apiKey.getBytes(StandardCharsets.UTF_8);
        this.sessions = sessions;
    }

    @Override
    protected void doFilterInternal(HttpServletRequest req, HttpServletResponse res, FilterChain chain)
            throws ServletException, IOException {
        String given = req.getHeader(HEADER);
        // Ohne konfigurierten Schlüssel gibt es keinen Admin-Zugang.
        // Vergleich in konstanter Zeit, damit die Laufzeit nichts verrät.
        if (expected.length > 0 && given != null
                && MessageDigest.isEqual(expected, given.getBytes(StandardCharsets.UTF_8))) {
            login("ROLE_ADMIN", "ROLE_KEY");
        } else if (sessions.isValid(req.getHeader(SESSION_HEADER))) {
            login("ROLE_ADMIN");
        }
        chain.doFilter(req, res);
    }

    private static void login(String... roles) {
        var auth = new UsernamePasswordAuthenticationToken("admin", null, AuthorityUtils.createAuthorityList(roles));
        SecurityContextHolder.getContext().setAuthentication(auth);
    }
}
