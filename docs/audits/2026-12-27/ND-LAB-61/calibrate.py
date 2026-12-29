"""Exercise DOM serialization and an unexpected local subresource outside the HTTP verdict."""

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[4]))
from bench import loopback_integrity as lab  # noqa: E402


def sample(browser, size):
    source = lab.document(size)
    traffic = lab.Traffic()
    with lab.serve(source, traffic) as port:
        url = f"http://127.0.0.1:{port}/probe"
        context = browser.new_context(java_script_enabled=False, service_workers="block")
        try:
            context.route("**/*", lambda route: lab.guard(route, url, traffic))
            page = context.new_page()
            page.set_content(source.decode())
            assert page.content().encode() == source and page.locator("button").count() == size
            assert not page.locator("script").count() and traffic == lab.Traffic()
            page.set_content(source.decode().replace("Item 1", "Item X"))
            assert page.content().encode() != source and page.locator("button").count() == size
            altered = source.decode().replace("</main>", f'<img src="{url}/extra"></main>')
            page.set_content(altered)
            assert page.locator("button").count() == size
        finally:
            context.close()
    assert traffic == lab.Traffic(blocked=1)
    print(json.dumps(dict(size=size, serialization=True, mutation=True, blocked=traffic.blocked)))


if __name__ == "__main__":
    if not __debug__ or os.environ.get("TESTENCE_DEBUG_PORT") != "0":
        raise RuntimeError("Enable assertions and isolated ports")
    with sync_playwright() as pw:
        for channel in lab.CHANNELS:
            instance = pw.chromium.launch(
                channel=channel, headless=True, args=["--remote-debugging-port=0"]
            )
            try:
                print(channel, instance.version)
                for n in lab.SIZES:
                    sample(instance, n)
            finally:
                instance.close()
