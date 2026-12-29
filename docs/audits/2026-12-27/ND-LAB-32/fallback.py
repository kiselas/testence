import re

from testence.engine import Target
from testence.engine.playwright_cdp import PlaywrightCdpEngine
from testence.engine.rendered_text import rendered_text

engine = PlaywrightCdpEngine(headed=False, debug_port=0)
try:
    engine.start()
    p = engine.native_page()
    p.set_content('<div id="state"><span>Sa</span><span>ve</span>d</div>')
    p.evaluate(
        """()=>document.querySelector("#state").attachShadow({mode:"open"}).innerHTML='<slot>Pending</slot>'"""
    )
    host = p.locator("#state")
    for value in ("Saved", "SavedPending"):
        print(
            value,
            "native",
            host.filter(has_text=re.compile(f"^{value}$")).count(),
            "rendered",
            host.locator(rendered_text(value, True)).count(),
        )
    engine.expect_text(Target("css", "#state"), "Saved", timeout_ms=500)
finally:
    engine.stop()
