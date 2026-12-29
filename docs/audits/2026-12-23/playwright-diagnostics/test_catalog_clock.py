"""Only by explicit lab command. Synthetic dashboard routes never reach a service."""

import copy

import pytest
from catalog_clock import CASES, DASHBOARD, WATCH, valid
from catalog_report import join
from playwright.sync_api import sync_playwright

SAMPLE = [1, 2, 4, 6, 3, 7, 8]


@pytest.mark.parametrize(
    "index,value",
    [(0, False), (1, 5), (2, 7), (3, 8), (4, 9), (5, 9), (6, None), (6, float("nan"))],
)
def test_bad_clocks(index, value):
    row = SAMPLE.copy()
    row[index] = value
    assert not valid(row)


def test_identity_and_buckets():
    groups = [(n, n + 500, (33, 2, 4)) for n in CASES.values()]
    rows = [[seq, n, *SAMPLE] for n, seq, _ in groups]
    rows[0][6] = 6
    data = dict(run="stand", rows=rows, errors=[], pending=0)
    result = join(data, "stand", groups)
    assert result["ready_paired_excess_ms"] == [30]
    assert result["later_first_seek_ms"] == [33] * 22
    assert result["response_minus_input_ms"] == [-2] + [1] * 22
    duplicate = copy.deepcopy(rows)
    duplicate[1] = duplicate[0]
    for patch in (
        dict(run="old"),
        dict(pending=False),
        dict(errors=[1]),
        dict(rows=rows[:-1]),
        dict(rows=duplicate),
        dict(rows=rows[::-1]),
    ):
        with pytest.raises(AssertionError):
            join(data | patch, "stand", groups)


APP = """<!doctype html><meta charset="utf-8">
<button id="new">Новый шаблон</button>
<script>
document.querySelector('#new').onclick = async () => {
    const mode = window.mode;
    const panel = document.createElement('section');
    panel.className = 'banquet-panel';
    panel.innerHTML = '<h2>Новый шаблон</h2><label>Название шаблона<input></label>';
    document.body.append(panel);
    const url = '/api/banquets/establishments/123/catalog';
    if (mode === 'twice') await fetch(url);
    if (mode !== 'missing') await (await fetch(url)).text();
    panel.insertAdjacentHTML('beforeend', '<div class="banquet-row"><span class="banquet-source">Item</span><button id="dish">В шаблон</button></div>');
    if (mode === 'replace') {
        document.querySelector('#dish').onpointerdown = e =>
          e.target.replaceWith(e.target.cloneNode(true));
    }
};
</script>"""


def test_browser_controls():
    with sync_playwright() as api:
        browser = api.chromium.launch(headless=True)
        try:
            page = browser.new_page(service_workers="block")
            page.route(
                "**/*",
                lambda route: route.fulfill(
                    content_type="text/html", body=APP if route.request.url == DASHBOARD else "{}"
                ),
            )
            for mode in ("good", "missing", "twice", "replace", "keyboard"):
                with page.add_init_script(script=WATCH.read_text(encoding="utf-8")):
                    page.goto(DASHBOARD)
                page.evaluate(
                    "mode => { window.mode=mode; performance.setResourceTimingBufferSize(0); }",
                    mode,
                )
                page.locator("#new").click()
                page.locator("input").fill("Несколько букв")
                dish = page.locator("#dish")
                if mode == "keyboard":
                    dish.press("Enter")
                else:
                    dish.click()
                read = "() => window.__testenceCatalog422?.()"
                observed = page.evaluate(read)
                if mode == "good":
                    assert valid(observed)
                else:
                    assert observed is None
                assert page.evaluate(read) is None
        finally:
            browser.close()
