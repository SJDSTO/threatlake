package de.threatlake.api.config;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;

class SessionTokensTest {

    private static final Instant NOW = Instant.parse("2026-12-22T12:00:00Z");

    private static SessionTokens at(String key, Instant time) {
        return new SessionTokens(key, Clock.fixed(time, ZoneOffset.UTC));
    }

    @Test
    void tokenIsValidForOneHourOnly() {
        String token = at("key", NOW).issue().token();
        assertThat(at("key", NOW.plus(Duration.ofMinutes(59))).isValid(token)).isTrue();
        assertThat(at("key", NOW.plus(Duration.ofMinutes(60))).isValid(token)).isFalse();
    }

    @Test
    void extendedOrForeignTokensAreRejected() {
        String token = at("key", NOW).issue().token();
        String signature = token.substring(token.indexOf('.'));
        assertThat(at("key", NOW).isValid(NOW.plus(Duration.ofDays(9)).getEpochSecond() + signature)).isFalse();
        assertThat(at("other", NOW).isValid(token)).isFalse();
    }

    @Test
    void garbageAndMissingKeyAreRejected() {
        for (String token : new String[] {null, "", ".", "abc", "1.", "x.y"}) {
            assertThat(at("key", NOW).isValid(token)).isFalse();
        }
        assertThat(at("", NOW).isValid(at("key", NOW).issue().token())).isFalse();
    }
}
