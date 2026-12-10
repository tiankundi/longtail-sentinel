"""Minimal stdlib HTTP client with retry/backoff for rate-limited APIs.

No third-party dependencies: the agent runs anywhere Python 3.11+ exists.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request


class HttpError(RuntimeError):
    def __init__(self, status: int, url: str):
        super().__init__(f"HTTP {status} for {url}")
        self.status = status
        self.url = url


class RateLimiter:
    """Enforces a minimum interval between outgoing requests."""

    def __init__(self, min_interval: float):
        self.min_interval = min_interval
        self._last = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        delta = now - self._last
        if delta < self.min_interval:
            time.sleep(self.min_interval - delta)
        self._last = time.monotonic()


def get_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 20.0,
    retries: int = 3,
    limiter: RateLimiter | None = None,
) -> dict:
    """GET a JSON document. Retries on 429/5xx with exponential backoff."""
    hdrs = {"Accept": "application/json", "User-Agent": "longtail-sentinel/0.1"}
    if headers:
        hdrs.update(headers)
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        if limiter is not None:
            limiter.wait()
        req = urllib.request.Request(url, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_exc = HttpError(exc.code, url)
            if exc.code == 429 or 500 <= exc.code < 600:
                time.sleep(2.0 * (2**attempt))
                continue
            raise last_exc from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_exc = exc
            time.sleep(1.5 * (2**attempt))
    assert last_exc is not None
    raise last_exc
