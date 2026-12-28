# Engine capabilities and strict actions

Inspect the selected backend before collection:

```bash
testence capabilities --project . --json
```

The output uses `testence/engine-capabilities/1`. A PlanSpec scenario may require
capabilities such as `browser.dom`, `browser.frames`, or `browser.files`; collection
fails before execution when the backend does not declare every requirement.

The R1 Playwright backend declares lifecycle, session, navigation, DOM and open shadow
DOM, network/WebSocket, screenshot, accessibility, JavaScript, keyboard/focus/scroll,
frames, popups and tabs, upload/download, dialogs, fake timers (`browser.clock`,
`ex.clock`), context emulation (`browser.emulation`), recorded request mocking (`browser.network_mock`,
`ex.route`), a recorded WebSocket gate (`browser.websocket_mock`, `ex.ws_gate`) and
`browser.native` (`ex.native`). Its DSL wrappers use strict locators:
multiple matches fail unless the author deliberately supplies `Target(..., nth=N)`.
`fast=True` is an explicit actionability weakening. It is recorded on `step.start` and
changes an otherwise verified attempt to `unverified` for review.
Both `step.start` and `step.end` must omit `weakenings` or record `[]` for strict
credit. A weakened UI check loses all observations in that check. A weakened
click cannot anchor a fresh read, even when the API returns the expected value.
An independent decisive failure can still establish a violation. Malformed
flags invalidate proof with `invalid step weakenings`. The pytest status is preserved.

`ex.expect_settled(target, intent=None, *, timeout_ms=None)` (`browser.dom`) waits
until the target's `getBoundingClientRect` is the same in two consecutive
`requestAnimationFrame` frames. The box must be visible and wholly inside the
viewport in both frames. A gap restarts the pair. As in Playwright, opacity
alone does not hide a box for this geometry check. With native locators
on Playwright Python 1.62.0, the measurement command checks that the locator
still resolves to the same single node as the visibility wait. A replacement,
removal or duplicate at that point fails the step. Other bindings use a
separate lookup after visibility. The locator is not queried on every frame.

Use this check before measuring an animated drawer. `expect_visible` can
return while its width is still changing. The page measures both frames
in one command. The wait ledger records `expect_settled`.
An element that never stops, or stays outside the viewport, fails as an
assertion naming its last box. Lookup, visibility, acquiring the element
and receiving the frame result share one timeout. A reply received after
the deadline fails even if the rectangle is stable. A blocked renderer
can still delay return. Successful observations report the remaining
time before releasing the element. Cleanup errors still fail the step.

Use `ex.goto(url)` for a known server-rendered destination that needs a fresh
document. It skips the router probe. Use `ex.open(route, intent=None)`
(`browser.navigation`) when client-side routing is appropriate and a document
load is also acceptable. If the scenario tests a link or button, click that
control and verify the resulting screen.

On a rendered page under `base_url`, `open` tries an in-app route under the
same base by pushing history and dispatching `popstate`. Any observed DOM
mutation within 500 ms can signal `navigate`, which keeps mounted state.
Otherwise the engine loads the document (`goto`). The first visit, a page
without rendered content, or a route outside the base goes straight to
`goto`. The return value also appears in `step.end.navigation`.

For a base such as `https://example.test/app`, both `open("/next")`
and `navigate("/next")` keep the `/app` prefix. A parent path segment
under a subdirectory base selects a document load. On eligible pages,
`open` checks for mounted content and pushes the route in one Playwright
call. The 500 ms window includes dispatch and ends on the first observed
mutation or timeout. The `open(navigate)` timer includes the mount check.
`open(unmounted)` records a check without a push. If the driver loses
the result, the step fails because the push may already have occurred.

A background clock can change the DOM while the old screen remains visible.
Always assert a visible value specific to the destination, such as the
invoice number from the test seed. The URL and `navigate` alone cannot
verify that invoice. When investigating delays, look for `open(navigate)`
in `engine.wait_ledger()` followed by `goto` for the same step. A standalone
`goto` can also be a direct load without a probe.

After a document load the engine probes whether the application has painted
anything (`wait_until_rendered`). Under the DSL the probe waits for the next step: a
step with a target skips it, because waiting for its own element is the stronger
readiness signal (`wait_until_rendered(skipped)` in the wait ledger); a step without
a target (a URL check, a screenshot, an oracle, `ex.native`) runs it first; a probe
still due when the test ends runs then. An engine used directly, without the DSL,
probes right after `goto` as before, and a direct engine call that follows a deferred
probe (outside a DSL step) runs it first.

`ex.reset_storage(keys, intent=None, *, session=False)` (`session`) removes the named
`localStorage` (or `sessionStorage`) keys and returns how many were set; under
`page_reuse: module` it clears what a previous test left on the shared page.

Inside `with ex.frame(...)`, locator actions, `eval_js`, and `wait_for_predicate_js`
share the same active iframe. Leaving the context restores the previous page or nested
frame scope. Page-level session and network operations remain page-level.

Adapters can implement `CapabilityProvider`, `LifecycleEngine`, and `EvidenceEngine`
without importing Playwright. A platform-neutral fake therefore exercises lifecycle,
evidence and export code while a browser action raises `UnsupportedCapability` with
the operation, required capability and available set. Pre-capability custom engines
retain the old composite surface as a migration path, but cannot claim conformance
until they declare their set.

## Readers

A reader returns what the page shows to the test, as one recorded step with the
target's diagnostics when it fails. It is as strict as a click: a target that matches
two elements fails and names both. The step records how much it read (`read` on its
`step.end`: characters, items, a box size), never the value, and leaves the page fit to
hand to the next test under `page_reuse: module`, which `ex.native` does not.

| Reader | Returns | Waits |
|---|---|---|
| `ex.text(target)` | the visible text of one element | for the element |
| `ex.texts(target, minimum=1)` | the texts of every match, in document order | for `minimum` matches; `0` reads what is there |
| `ex.count(target)` | how many elements match now | no (use `expect_count` to wait for a number) |
| `ex.is_visible(target)` | whether the one element is visible now | no |
| `ex.attribute(target, name)` | the attribute, or `None` | for the element |
| `ex.box(target, settled=False)` | a `Box` (`x`, `y`, `width`, `height`, `right`, `bottom`, `center`) | for a visible element; `settled=True` also until it stops moving |
| `ex.boxes(target, minimum=1)` | the boxes of every visible match | for `minimum` matches |
| `ex.url()` | the current page's address | no |
| `ex.storage_item(key, session=False)` | one `localStorage` (`sessionStorage`) value, or `None` | no |
| `ex.read_js(intent, function, arg=None, target=None)` | what a JavaScript function returns; with `target`, `function(element, arg)` on its one element | for the element, when there is a target |

`read_js` is for what no other reader expresses, such as a computed style or a value the
product keeps in a global. The function must only read: anything that acts on the page
belongs in an action or in `ex.native`, because a page changed by a reader would still
be handed on. Coordinates are CSS pixels of the page viewport, the ones the pointer uses.

For `ex.box`, Testence keeps the visible handle on the native Playwright
1.62.0 path. After measuring it in page coordinates, Testence checks
that the same node is still the only match and visible. With `settled=True`
the node must also retain its settled rectangle in the local viewport.
The settlement and measurement have separate time limits. Timing reports
record them as `expect_settled` and `box`. Movement and return between
samples can escape detection. A frame itself can move while the local
rectangle stays fixed. Other bindings keep separate lookups.

For `ex.boxes` the minimum counts matched elements. An element without
a Playwright box counts toward the minimum but has no entry in the result.
Check the result length separately when the layout requires a specific
number of boxes. Playwright measures each matched node in page coordinates
and checks the ordered list again at the end. A changed node or order fails
the step. The measurements are sequential and can span animation frames.

For `ex.texts` a positive minimum applies to the actual returned list.
Playwright reads an already populated list in one selector evaluation.
If it is short, the engine waits for the required row within the remaining
time and takes a fresh sample. A list that shrinks below the minimum fails
the step. A zero minimum still performs one immediate read. This counts
matched elements, including rows with empty text.

## Actions beyond click and fill

| Action | What it does |
|---|---|
| `ex.double_click(target)`, `ex.right_click(target)` | a double click (open a diagram node, reset a column); a right click (a context menu) |
| `ex.click(target, modifiers=["Control"])` | a click with keys held: `Alt`, `Control`, `ControlOrMeta`, `Meta`, `Shift` |
| `ex.drag_by(target, dx, dy=0, steps=8)` | press in the middle, move by an offset in `steps` moves, release: a panel edge, a column border, a slider |
| `ex.drag(source, destination, html5=True, handle=None)` | the HTML5 drag-and-drop events, one frame apart with one `DataTransfer`, after a mousedown on `handle`: rows outside the viewport, `draggable` that turns on under a grip |
| `ex.type(target, text, delay_ms=0)` | key by key at the caret: editors, masked inputs, fields that react to each key |
| `ex.set_viewport(width, height)`, `ex.viewport()` | resize this page's window (`browser.emulation`); read its size |
| `ex.reload()` | load the current document again; waits for the app to draw, as `goto` does |
| `ex.set_storage({...}, session=False)` | set `localStorage` (`sessionStorage`) keys; before the first navigation, for every document |
| `ex.new_page(url=None)` | a second tab of the same login, made current and brought to the front: another client of the same user. Back with `ex.switch_page(0)` or `ex.close_page()` |

Typed text and stored values are not echoed in the ledger. A page whose window was
resized, or that opened a tab with `ex.new_page`, is not handed to the next test under
`page_reuse: module`. `ex.switch_page` brings the tab it switches to to the front: a
background tab may not draw.

## Raw Playwright: `ex.native`

When the DSL cannot express an interaction, `ex.native` hands over the Playwright
`Page` inside one recorded step:

```python
with ex.native("sign on the signature pad") as page:
    box = page.locator("canvas#signature").bounding_box()
    page.mouse.move(box["x"] + 10, box["y"] + 10)
    page.mouse.down()
    page.mouse.move(box["x"] + 120, box["y"] + 40, steps=8)
    page.mouse.up()
ex.expect_enabled(Target("role", "button", name="Submit"))
```

The step carries the intent, duration and any failure like every other step, and a
`native.used` ledger event marks that the interactions inside were not recorded one by
one. A failure inside produces the usual pack; no heal is proposed, because no target
went through the DSL. The block runs in the page, not in an active `ex.frame`; use
`page.frame_locator(...)` inside it for frames. An engine without the `browser.native`
capability refuses before the block runs ([ADR-0027](adr/0027-native-escape-hatch.md)).
