"""CORE-295. Compare Chromium captures with fresh synthetic, device-density QR pixels."""

import argparse
import base64
import io
import json
import math
import statistics
import sys
import time
from collections import Counter
from typing import Any
from uuid import uuid4

from loyalty_guard import png, qr_matches
from PIL import Image
from playwright.sync_api import Locator, Page, sync_playwright

BOUNDS = """el=>{
    const {x,y,width,height}=el.getBoundingClientRect()
    if (!el.isConnected || !el.complete || !el.naturalWidth || !el.checkVisibility({
        visibilityProperty:true,opacityProperty:true}) || x<0 || y<0 || x+width>innerWidth ||
        y+height>innerHeight || !width || !height) return null
    if (window!==top || visualViewport.scale!==1 || visualViewport.offsetLeft ||
        visualViewport.offsetTop) return null
    return {x,y,width,height,scrollX,scrollY,dpr:devicePixelRatio}
}"""
WATCH = """el=>{
    let dirty = false
    const observer = new MutationObserver(()=>{dirty=true})
    observer.observe(el.ownerDocument, {
        subtree:true, attributes:true, childList:true, characterData:true
    })
    return ()=>{
        dirty ||= observer.takeRecords().length>0
        observer.disconnect()
        return dirty
    }
}"""
DISPLACE = """el=>{
    const clone = el.cloneNode()
    clone.removeAttribute('id')
    el.before(clone)
    el.style.top = '250px'
    el.src = window.other
    return el.decode()
}"""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise ValueError(message)


def uri(public: str) -> str:
    data = png(f"nextdish-loyalty:{public}:1")
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


def install(page: Page, row: dict, *, left: float, top: int = 28) -> Locator:
    page.set_content(f"""<style>
        body {{ margin: 0; background:#302b27; }}
        img {{position:absolute; left:{left}px; top:{top}px; width:134px; height:134px}}
        #cover {{position:absolute; left:{left}px; top:{top}px; width:134px; height:134px;
            background:#fff; display:none; z-index:2}}
        </style>
        <img id="identity" alt="guest" src="{uri(row["id"])}"><div id="cover"></div>""")
    page.evaluate("s=>{window.first=null;window.other=s;scrollTo(0,0)}", uri(str(uuid4())))
    target = page.locator("#identity")
    target.evaluate("el=>el.decode()")
    return target


def rect(box: dict, align: bool) -> dict:
    clip = {k: box[k] for k in ("x", "y", "width", "height")}
    if align:
        # Match the installed driver's outward rounding in document coordinates.
        for axis, extent, offset in (("x", "width", "scrollX"), ("y", "height", "scrollY")):
            start = box[axis] + box[offset]
            lower = math.floor(start + 0.001)
            clip[axis] = lower - box[offset]
            clip[extent] = math.ceil(start + box[extent] - 0.001) - lower
    return clip


def crop(
    page: Page,
    target: Locator,
    *,
    move: bool = False,
    align: bool = True,
    restore: bool = False,
    watch: bool = False,
) -> tuple[bytes, bool]:
    handle = target.element_handle()
    monitor = None
    try:
        if watch:
            monitor = handle.evaluate_handle(WATCH)
        box = handle.evaluate(BOUNDS)
        if box is None:
            return b"", False
        if move:
            handle.evaluate(DISPLACE)
        data = page.screenshot(clip=rect(box, align))
        if restore:
            handle.evaluate(
                "el=>{el.previousElementSibling.remove();el.style.removeProperty('top')}"
            )
        same = handle.evaluate(BOUNDS) == box and target.evaluate("(el,was)=>el===was", handle)
    finally:
        handle.dispose()
        if monitor is not None:
            dirty = monitor.evaluate("stop=>stop()")
            monitor.dispose()
    return data, same and (not watch or not dirty)


def pixels(data: bytes) -> tuple[tuple[int, int], bytes]:
    with Image.open(io.BytesIO(data)) as image:
        return image.size, image.convert("RGBA").tobytes()


def sample(
    page: Page, target: Locator, row: dict, mode: str, align: bool, watch: bool
) -> tuple[bytes, bool]:
    if mode == "locator":
        data = target.screenshot()
    else:
        data, valid = crop(page, target, align=align, watch=watch)
        require(valid, "Stationary target became unavailable")
    return data, qr_matches(data, row)


def median(values: list[float]) -> float:
    return round(statistics.median(values), 2)


def compare(
    page: Page, row: dict, left: float, rounds: int, align: bool, scroll: int, watch: bool
) -> dict[str, Any]:
    target = install(page, row, left=left, top=28 + scroll)
    if scroll:
        page.evaluate("s=>{document.body.style.height='2100px';scrollTo(0,s)}", scroll)
        require(page.evaluate("()=>scrollY>0"), "Scroll fixture failed")
    timings: dict[str, list[float]] = {"locator": [], "crop": []}
    states: Counter[str] = Counter()
    for i in range(rounds):
        state = ("correct", "foreign", "covered")[i % 3]
        target.evaluate(
            """async (el,state)=>{
            if (!window.first) window.first=el.src
            el.src = state==='foreign'?window.other:window.first
            document.querySelector('#cover').style.display=state==='covered'?'block':'none'
            await el.decode()
        }""",
            state,
        )
        before = page.evaluate("()=>[scrollX,scrollY,devicePixelRatio]")
        observations = {}
        for name in ("locator", "crop") if i % 2 == 0 else ("crop", "locator"):
            start = time.perf_counter()
            data, matched = sample(page, target, row, name, align, watch)
            timings[name].append((time.perf_counter() - start) * 1000)
            observations[name] = pixels(data)
            if matched != (state == "correct"):
                states[f"wrong_{name}_{state}"] += 1
        states["pairs"] += 1
        states["different_pixels"] += int(observations["locator"] != observations["crop"])
        states["changed_view"] += int(
            before != page.evaluate("()=>[scrollX,scrollY,devicePixelRatio]")
        )
    return {
        "x": left,
        "scroll": scroll,
        "ms": {k: median(v) for k, v in timings.items()},
        "sum_ms": {k: round(sum(v), 2) for k, v in timings.items()},
        **states,
    }


def displaced(page: Page, row: dict) -> dict[str, bool]:
    target = install(page, row, left=26)
    data, valid = crop(page, target, move=True)
    stale = qr_matches(data, row)
    require(not valid, "A moved QR was accepted at its original box")
    require(
        not qr_matches(target.screenshot(), row), "The displaced target must now be a foreign QR"
    )
    for watch in (False, True):
        returned = install(page, row, left=26)
        original, accepted = crop(page, returned, move=True, restore=True, watch=watch)
        require(qr_matches(original, row), "The stale location must show a readable copy")
        require(
            not qr_matches(returned.screenshot(), row), "The returned node must show a foreign card"
        )
        require(accepted != watch, "Only observing the interval should catch the return")
    offscreen = install(page, row, left=26, top=1100)
    _, allowed = crop(page, offscreen)
    require(not allowed, "Offscreen crop must decline")
    return {
        "stale_box_accepted_without_guard": stale,
        "guard_rejected": not valid,
        "offscreen_rejected": not allowed,
        "return_missed_by_bounds": True,
        "return_rejected_by_watch": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=12)
    parser.add_argument("--raw", action="store_true")
    parser.add_argument("--watch", action="store_true")
    args = parser.parse_args()
    if args.rounds <= 0 or args.rounds % 6:
        parser.error("Use a positive multiple of six")
    row = {"id": str(uuid4()), "credential": 1}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel="chromium", headless=True)
        try:
            for dpr in (1, 1.25, 2):
                page = browser.new_page(
                    viewport={"width": 390, "height": 844}, device_scale_factor=dpr
                )
                try:
                    records = [
                        compare(page, row, x, args.rounds, not args.raw, scroll, args.watch)
                        for x, scroll in ((32, 0), (31.5, 0), (31.5, 911))
                    ]
                    result = {
                        "version": browser.version,
                        "dpr": dpr,
                        "aligned": not args.raw,
                        "watch": args.watch,
                        "records": records,
                        **displaced(page, row),
                    }
                    sys.stdout.write(json.dumps(result) + "\n")
                    sys.stdout.flush()
                    for record in records:
                        require(
                            not any(k.startswith("wrong_") for k in record), "QR verdict changed"
                        )
                        require(not record["changed_view"], "Viewport or scroll changed")
                        if not args.raw:
                            require(not record["different_pixels"], "Aligned capture pixels differ")
                finally:
                    page.close()
        finally:
            browser.close()


if __name__ == "__main__":
    main()
