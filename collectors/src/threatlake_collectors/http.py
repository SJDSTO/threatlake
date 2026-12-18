import time
from collections import deque
from typing import Any

import httpx
from tenacity import retry, retry_if_exception, stop_after_attempt, wait_exponential

from . import __version__

USER_AGENT = f"threatlake/{__version__} (+https://github.com/SJDSTO/threatlake)"


class RateLimiter:
    """Höchstens max_calls Aufrufe je period Sekunden (gleitendes Fenster)."""

    def __init__(self, max_calls: int, period: float) -> None:
        self.max_calls, self.period = max_calls, period
        self.calls: deque[float] = deque()

    def wait(self) -> None:
        while True:
            now = time.monotonic()
            while self.calls and now - self.calls[0] >= self.period:
                self.calls.popleft()
            if len(self.calls) < self.max_calls:
                self.calls.append(now)
                return
            time.sleep(self.period - (now - self.calls[0]) + 0.05)


def _retryable(exc: BaseException) -> bool:
    if isinstance(exc, httpx.HTTPStatusError):
        code = exc.response.status_code
        if code == 403 and "abuse.ch" in str(exc.request.url.host):
            return False  # abuse.ch meldet mit 403 einen ungültigen Key; Wiederholen hilft nicht
        return code in (403, 429) or code >= 500  # die NVD drosselt teils mit 403
    return isinstance(exc, httpx.TransportError)


RETRY: dict[str, Any] = dict(
    retry=retry_if_exception(_retryable),
    stop=stop_after_attempt(6),
    wait=wait_exponential(multiplier=2, min=2, max=60),
    reraise=True,
)


def make_client(headers: dict[str, str] | None = None) -> httpx.Client:
    base = {"User-Agent": USER_AGENT}
    return httpx.Client(
        timeout=httpx.Timeout(60, connect=10),
        headers={**base, **(headers or {})},
        follow_redirects=True,
    )


@retry(**RETRY)
def get_json(client: httpx.Client, url: str, **kwargs: Any) -> dict:
    response = client.get(url, **kwargs)
    response.raise_for_status()
    return response.json()


@retry(**RETRY)
def post_json(client: httpx.Client, url: str, **kwargs: Any) -> dict:
    response = client.post(url, **kwargs)
    response.raise_for_status()
    return response.json()
