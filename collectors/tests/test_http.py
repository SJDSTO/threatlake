import httpx
import pytest
import respx
from tenacity import wait_none

from threatlake_collectors import http
from threatlake_collectors.http import RateLimiter, get_json, make_client


def test_rate_limiter_blocks_when_window_is_full(monkeypatch):
    clock = {"now": 0.0}
    slept: list[float] = []
    monkeypatch.setattr(http.time, "monotonic", lambda: clock["now"])

    def fake_sleep(seconds):
        slept.append(seconds)
        clock["now"] += seconds

    monkeypatch.setattr(http.time, "sleep", fake_sleep)
    limiter = RateLimiter(2, 30)
    limiter.wait()
    limiter.wait()
    limiter.wait()  # dritter Aufruf muss warten, bis das Fenster frei ist
    assert slept and slept[0] == pytest.approx(30.05)


@respx.mock
def test_get_json_retries_on_throttling(monkeypatch):
    monkeypatch.setattr(get_json.retry, "wait", wait_none())
    url = "https://example.test/data"
    route = respx.get(url).mock(
        side_effect=[httpx.Response(429), httpx.Response(503), httpx.Response(200, json={"ok": True})]
    )
    assert get_json(make_client(), url) == {"ok": True}
    assert route.call_count == 3


@respx.mock
def test_get_json_does_not_retry_client_errors(monkeypatch):
    monkeypatch.setattr(get_json.retry, "wait", wait_none())
    url = "https://example.test/missing"
    route = respx.get(url).mock(return_value=httpx.Response(404))
    with pytest.raises(httpx.HTTPStatusError):
        get_json(make_client(), url)
    assert route.call_count == 1
