"""Private browser controls for the optional menu-to-button timing observer."""

import json
import sys
from pathlib import Path

from dashboard_clock import DASHBOARD, observe
from playwright.sync_api import expect, sync_playwright
from transition_report import spans

from testence.evidence import EvidenceWriter

MODES = (
    "template",
    "create",
    "late",
    "hidden-link",
    "replace-link",
    "reinsert-link",
    "restore-href",
    "stale",
    "two",
    "wrong",
    "hidden",
    "disabled",
    "inert",
    "pointer",
    "replace",
    "reinsert",
    "route",
    "synthetic",
    "twice",
    "failed",
    "missing",
    "new-document",
)


def document(mode, caption):
    label = "Другой" if mode == "wrong" else caption
    button = f"<button>{label}</button>"
    attr = {
        "hidden": "hidden",
        "inert": "inert",
        "pointer": "style='pointer-events:none'",
        "late": "disabled",
        "disabled": "disabled",
    }.get(mode, "")
    result = f"<button {attr}>{label}</button>" * (2 if mode == "two" else 1)
    delayed = mode in ("hidden-link", "replace-link", "reinsert-link", "restore-href")
    return f"""<!doctype html><meta charset="utf-8">
    <a href="/banquets" {"hidden" if delayed else ""}>Банкеты</a>
    <main class="banquet-page">{button if mode == "stale" else ""}</main>
    <script>
    let link = document.querySelector("a");
    link.onclick = e => {{
      e.preventDefault();
      if ({json.dumps(mode)} !== "route") history.pushState({{}}, "", "/banquets");
      document.querySelector("main").innerHTML = {json.dumps(result)};
      if ({json.dumps(mode)} === "late")
        setTimeout(() => {{ document.querySelector('button').disabled=false; }}, 80);
    }};
    if (link.hidden) setTimeout(() => {{
      const fault = {json.dumps(mode)};
      if (fault === "replace-link") {{
        const clone = link.cloneNode(true);
        clone.onclick = link.onclick;
        link.replaceWith(clone);
        link = clone;
      }} else if (fault === "reinsert-link") {{
        link.remove();
        document.body.prepend(link);
      }} else if (fault === "restore-href") {{
        link.removeAttribute("href");
        link.setAttribute("href", "/banquets");
      }}
      link.hidden = false;
    }}, 160);
    </script>"""


def exercise(browser, folder, mode):
    folder.mkdir()
    context = browser.new_context(service_workers="block")
    create = mode == "create"
    case, number, caption = (460, 10, "Создать банкет") if create else (442, 8, "Новый шаблон")
    valid = mode in ("create", "template", "late", "hidden-link")
    try:

        def local(route):
            if route.request.url != DASHBOARD:
                route.abort()
                return
            route.fulfill(
                status=200, content_type="text/html; charset=utf-8", body=document(mode, caption)
            )

        context.route("**/*", local)
        page = context.new_page()
        page.set_default_timeout(3000)
        with (
            EvidenceWriter(folder, run_id="control", worker="") as writer,
            observe(folder, transition=True),
        ):

            def mark(kind, step, status="ok"):
                return writer.emit(
                    kind,
                    step=f"s{step}",
                    case_id=f"banquets.ru.core-{case}",
                    status=status,
                    proof_id="one",
                    attempt_id="first",
                    variant_id="default",
                    depth=int(create and step >= number),
                    weakenings=[],
                )

            mark("step.start", 7)
            page.goto(DASHBOARD, wait_until="domcontentloaded")
            mark("step.end", 7)
            mark("step.start", number)
            link = page.locator('a[href="/banquets"]')
            if mode == "synthetic":
                link.evaluate("a => a.click()")
            else:
                link.click()
            click = mark("step.end", number)
            if mode != "missing":
                mark("step.start", number + 1)
                if valid:
                    button = page.get_by_role("button", name=caption, exact=True)
                    expect(button).to_be_enabled(timeout=3000)
                    expect(button).to_be_visible(timeout=3000)
                elif mode == "twice":
                    link.click()
                elif mode == "replace":
                    page.locator("button").evaluate("b => b.replaceWith(b.cloneNode(true))")
                elif mode == "reinsert":
                    page.locator("button").evaluate(
                        "b => {const p=b.parentNode;b.remove();p.append(b)}"
                    )
                elif mode == "new-document":
                    page.goto("about:blank")
                mark("step.end", number + 1, "fail" if mode == "failed" else "ok")
    finally:
        context.close()
    clock = json.loads((folder / "transition-clock.json").read_bytes())
    dashboard = json.loads((folder / "dashboard-clock.json").read_bytes())
    if not valid:
        assert not clock["rows"] and not dashboard["rows"]
        assert clock["pending"] or clock["errors"]
        return
    assert not dashboard["errors"] and not dashboard["pending"]
    (row,) = spans(clock, dashboard, folder.name, {click.seq: (case, 0, 0)})
    assert row["host"] > 0 and row["input_to_button"] >= 0
    if mode == "late":
        assert row["input_to_button"] >= 70
    if mode == "hidden-link":
        assert row["match_to_link"] >= 130


def main(root):
    root.mkdir()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            for mode in MODES:
                exercise(browser, root / mode, mode)
                print("checked", mode)
        finally:
            browser.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable validation")
    main(Path(sys.argv[1]))
