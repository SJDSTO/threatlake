package de.threatlake.api.config;

import java.time.Clock;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.http.HttpMethod;
import org.springframework.http.HttpStatus;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.security.web.authentication.HttpStatusEntryPoint;
import org.springframework.security.web.authentication.UsernamePasswordAuthenticationFilter;

@Configuration
public class SecurityConfig {

    // Die Weboberfläche kommt ohne fremde Quellen und ohne Skripte im HTML aus. Das schützt den Zugang zu den
    // Einstellungen zusätzlich, falls doch einmal fremder Text aus einem Feed ungefiltert angezeigt würde.
    private static final String CSP = "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        + "img-src 'self' data:; object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'";

    @Bean
    SessionTokens sessionTokens(ThreatlakeProperties props) {
        return new SessionTokens(props.apiKey(), Clock.systemUTC());
    }

    @Bean
    SecurityFilterChain api(HttpSecurity http, ThreatlakeProperties props, SessionTokens sessions) throws Exception {
        return http
            .csrf(csrf -> csrf.disable())                        // zustandslose API ohne Cookies
            .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
            .headers(h -> h.contentSecurityPolicy(c -> c.policyDirectives(CSP)))
            .httpBasic(b -> b.disable())
            .formLogin(f -> f.disable())
            .exceptionHandling(e -> e.authenticationEntryPoint(new HttpStatusEntryPoint(HttpStatus.FORBIDDEN)))
            .authorizeHttpRequests(a -> a
                .requestMatchers("/api/v1/admin/session").hasRole("KEY")   // zuerst die strengeren Regeln
                .requestMatchers("/api/v1/admin/**").hasRole("ADMIN")
                .requestMatchers(HttpMethod.GET, "/api/v1/**").permitAll()
                .requestMatchers("/actuator/health/**", "/actuator/health", "/actuator/info",
                                 "/actuator/prometheus", "/v3/api-docs/**", "/swagger-ui/**",
                                 "/swagger-ui.html", "/error", "/").permitAll()
                // Weboberfläche: statische Dateien aus resources/static
                .requestMatchers(HttpMethod.GET, "/index.html", "/assets/**", "/favicon.svg").permitAll()
                .anyRequest().denyAll())
            .addFilterBefore(new ApiKeyFilter(props.apiKey(), sessions), UsernamePasswordAuthenticationFilter.class)
            .build();
    }
}
