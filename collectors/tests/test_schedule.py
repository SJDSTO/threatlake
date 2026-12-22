"""Ab wann holt der nächste Lauf Daten? Lücken nach Pausen oder Teil-Läufen müssen sich schließen."""

from datetime import UTC, datetime, timedelta

import pytest

from threatlake_collectors.cli import last_success, make_collector, threatfox_days

NOW = datetime(2026, 12, 21, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    ("last", "days"),
    [
        (None, 7),  # erster Lauf: alles, was die Quelle hergibt
        (NOW - timedelta(hours=1), 1),
        (NOW - timedelta(hours=23, minutes=30), 2),
        (NOW - timedelta(days=3), 4),
        (NOW - timedelta(days=30), 7),
    ],
)
def test_threatfox_covers_the_time_since_the_last_run(last, days):
    assert threatfox_days(last, NOW) == days


@pytest.fixture
def runs(conn):
    conn.execute("TRUNCATE ingest_run")

    def add(source, age, partial=False):
        started = datetime.now(UTC) - age
        conn.execute(
            "INSERT INTO ingest_run (source, started_at, status, partial) VALUES (%s, %s, 'ok', %s)",
            (source, started, partial),
        )
        return started

    return add


@pytest.mark.integration
def test_partial_runs_do_not_hide_older_gaps(settings, conn, runs):
    regular = runs("nvd", timedelta(days=10))
    runs("nvd", timedelta(hours=1), partial=True)
    assert last_success(conn, "nvd") == regular
    collector = make_collector("nvd", settings, conn)
    assert collector.since == regular and not collector.partial


@pytest.mark.integration
def test_since_is_utc_and_partial_only_if_it_leaves_a_gap(settings, conn, runs):
    last = runs("nvd", timedelta(days=10))
    recent = make_collector("nvd", settings, conn, since=datetime.now(UTC).replace(tzinfo=None))
    assert recent.since.tzinfo is UTC and recent.partial
    assert not make_collector("nvd", settings, conn, since=last - timedelta(days=1)).partial
    full = make_collector("nvd", settings, conn, full=True)
    assert full.since is None and not full.partial


@pytest.mark.integration
def test_partial_flag_is_stored(settings, conn, runs):
    collector = make_collector("nvd", settings, conn, since=datetime.now(UTC))
    collector.fetch = lambda: iter(())
    collector.run()
    assert conn.execute("SELECT status, partial FROM ingest_run").fetchall() == [("ok", True)]
    assert last_success(conn, "nvd") is None


@pytest.mark.integration
def test_threatfox_catches_up_after_a_pause(settings, conn, runs):
    runs("threatfox", timedelta(days=3))
    assert make_collector("threatfox", settings, conn).days == 4
    short = make_collector("threatfox", settings, conn, days=1)
    assert short.days == 1 and short.partial
