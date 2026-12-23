"""Bound the local elapsed time of readiness reply validation. No target traffic."""

import json
import statistics
import time
from io import BytesIO
from unittest.mock import patch

from testence.config import Settings
from testence.readiness import _http_get

URL = "http://127.0.0.1:8000/cart?item=2"
BODY = b'{"ok":true,"cart":[{"id":2}]}'
SETTINGS = Settings(base_url="http://127.0.0.1:8000")


class Response(BytesIO):
    status = 200
    url = URL


def bench(check):
    seen = 0

    def send(request, **kwargs):
        nonlocal seen
        seen += 1
        return Response(BODY)

    with patch("urllib.request.urlopen", send):
        samples = []
        for i in range(12):
            start = time.perf_counter_ns()
            for _ in range(2000):
                result = _http_get(check, SETTINGS, URL, {200}, 5000)
                assert result == (True, "GET http://127.0.0.1:8000/cart returned 200")
            if i >= 2:
                samples.append(round((time.perf_counter_ns() - start) / 2_000_000, 3))
        assert seen == 24000
    print(
        json.dumps(
            {"json": bool(check), "ms_per_1k": statistics.median(samples), "samples": samples}
        )
    )


if __name__ == "__main__":
    bench({})
    bench({"json_pointer": "/cart/0/id", "equals": 2})
