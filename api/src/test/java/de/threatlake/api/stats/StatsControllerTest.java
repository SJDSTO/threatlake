package de.threatlake.api.stats;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import de.threatlake.api.error.BadRequestException;
import java.time.OffsetDateTime;
import org.junit.jupiter.api.Test;

class StatsControllerTest {

    private static final OffsetDateTime NOW = OffsetDateTime.parse("2026-12-21T22:30:00Z");

    @Test
    void dayMeansEndOfThatDayInUtc() {
        assertThat(StatsController.parseAsOf("2026-11-18", NOW))
            .isEqualTo(OffsetDateTime.parse("2026-11-18T23:59:59.999Z"));
    }

    @Test
    void acceptsTimestamps() {
        assertThat(StatsController.parseAsOf("2026-11-18T12:00:00+01:00", NOW))
            .isEqualTo(OffsetDateTime.parse("2026-11-18T12:00:00+01:00"));
    }

    @Test
    void rejectsGarbageWithoutTouchingSql() {
        assertThatThrownBy(() -> StatsController.parseAsOf("2026-11-18' OR 1=1 --", NOW))
            .isInstanceOf(BadRequestException.class);
    }

    @Test
    void todayMeansNowBecauseTrinoRejectsTheFuture() {
        assertThat(StatsController.parseAsOf("2026-12-21", NOW)).isEqualTo(NOW.minusSeconds(1));
        // 23:30 Uhr in Berlin ist der 21., 0:30 Uhr schon der 22., in UTC aber noch der 21.
        assertThat(StatsController.parseAsOf("2026-12-22", NOW)).isEqualTo(NOW.minusSeconds(1));
    }

    @Test
    void rejectsTheFuture() {
        for (String future : new String[] {"2026-12-23", "2026-12-21T22:30:01Z"}) {
            assertThatThrownBy(() -> StatsController.parseAsOf(future, NOW))
                .isInstanceOf(BadRequestException.class).hasMessageContaining("Zukunft");
        }
    }
}
