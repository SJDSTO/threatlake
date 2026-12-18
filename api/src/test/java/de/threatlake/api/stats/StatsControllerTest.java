package de.threatlake.api.stats;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import de.threatlake.api.error.BadRequestException;
import java.time.OffsetDateTime;
import org.junit.jupiter.api.Test;

class StatsControllerTest {

    @Test
    void dayMeansEndOfThatDayInUtc() {
        assertThat(StatsController.parseAsOf("2026-11-18"))
            .isEqualTo(OffsetDateTime.parse("2026-11-18T23:59:59.999Z"));
    }

    @Test
    void acceptsTimestamps() {
        assertThat(StatsController.parseAsOf("2026-11-18T12:00:00+01:00"))
            .isEqualTo(OffsetDateTime.parse("2026-11-18T12:00:00+01:00"));
    }

    @Test
    void rejectsGarbageWithoutTouchingSql() {
        assertThatThrownBy(() -> StatsController.parseAsOf("2026-11-18' OR 1=1 --"))
            .isInstanceOf(BadRequestException.class);
    }
}
