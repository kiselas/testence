# S8-117 · Chromium print events and CSS emulation

Testence `c538ad3` on Windows 11 build 26300, Python 3.13.11,
Playwright Python 1.62.0, Chromium 151.0.7922.34 headless via CDP.
The two observations below are specific to this environment.
The application worktree is NextDish `04f436f9` with local tests
`6c7e6c56`. For the complete case and replay commands see
`tests_e2e/testence/BANQUETS.md` and
`docs/testcases/runs/2026-12-20-testence-banquet-offer.yaml`.

## Navigation stays hidden

After a successful first print check in CORE-447, `nd058-150` could
no longer reach the link back to the editor. The Python binding's
implementation of `Page.emulate_media` drops parameters set to None.
For a fresh page with the default media, explicitly clearing the print
override restored the toolbar. No second click was attempted.

```powershell
@'
from testence.engine.playwright_cdp import PlaywrightCdpEngine
engine=PlaywrightCdpEngine(headed=False,debug_port=0)
engine.start()
try:
 p=engine.native_page()
 p.set_content('<style>@media print {a {display:none}}</style><a href="#go">Back</a>')
 def check(label):
  row=(p.evaluate("matchMedia('print').matches"),p.get_by_role('link',name='Back').count())
  print(label,row)
  return row
 assert check("screen")== (False,1)
 p.emulate_media(media="print")
 assert check("print")== (True,0)
 p.emulate_media(media=None)
 assert check("None")== (True,0)
 p.emulate_media(media="null")
 assert check("null")== (False,1)
finally:
 engine.stop()
'@ | uv run --no-sync python -
```

The four output pairs were `(False, 1)`, `(True, 0)`, `(True, 0)` and
`(False, 1)` in order. The test uses a finally block to clear emulation.
This does not restore an arbitrary previous setting.

## Printing again within the same document

The next attempt, `nd058-151`, failed while waiting for the second
`beforeprint` after returning to the editor and changing a price.
A local page reproduces this independently of Vue, the backend and
the network. Run from the same environment as above.

```powershell
@'
from testence.engine.playwright_cdp import PlaywrightCdpEngine
engine=PlaywrightCdpEngine(headed=False,debug_port=0)
engine.start()
try:
 p=engine.native_page()
 p.on("console",lambda msg:print(msg.text[:130]))
 p.set_content('<button onclick="Promise.resolve().then(()=>window.print())">print</button>')
 p.evaluate("()=>{window.n=0;window.a=0;window.onbeforeprint=()=>window.n++;window.onafterprint=()=>window.a++}")
 for step in ('one','two','pdf','three','four'):
  if step=='pdf':
   p.emulate_media(media='print')
   p.pdf()
   p.emulate_media(media='null')
  else:
   p.get_by_role('button').click()
  print(step,p.evaluate('[n,a,matchMedia("print").matches]'))
finally:
 engine.stop()
'@ | uv run --no-sync python -
```

| Operation | beforeprint count | afterprint count | print media after operation |
|---|---:|---:|---|
| First click | 1 | 0 | false |
| Second click | 1 | 0 | false |
| Generate PDF and clear emulation | 2 | 1 | false |
| Third click | 2 | 1 | false |
| Fourth click | 2 | 1 | false |

The PDF command itself produced events. An observer left armed while
generating the artifact could incorrectly credit a missing user action.
Checking CSS visibility alone would also miss a disconnected button.

The following separate control creates a new document before click three.

```powershell
@'
from testence.engine.playwright_cdp import PlaywrightCdpEngine
engine=PlaywrightCdpEngine(headed=False,debug_port=0)
engine.start()
try:
 p=engine.native_page()
 p.on("console",lambda msg:print(msg.text[:130]))
 p.goto('data:text/html,<button onclick="Promise.resolve().then(()=>window.print())">print</button>')
 def arm():
  p.evaluate("()=>{window.n=0;window.a=0;window.onbeforeprint=()=>window.n++;window.onafterprint=()=>window.a++}")
 arm()
 for step in ('one','two','pdf','three','four'):
  if step=='pdf':
   p.emulate_media(media='print')
   p.pdf()
   p.emulate_media(media='null')
  else:
   if step=='three':
    p.reload()
    arm()
   p.get_by_role('button').click()
  print(step,p.evaluate('[n,a,matchMedia("print").matches]'))
finally:
 engine.stop()
'@ | uv run --no-sync python -
```

Counts after clicks three and four were both `[1, 0, False]` in the
new document. CORE-447 now reloads the working sheet after checking
the changed price and amount. It verifies the persisted total again
before opening the original offer. It requires a new response and
a print event on each click before emulation or PDF generation.
This leaves two uninterrupted print actions on the same SPA document
unverified. Neither a system print dialog nor a physical printer is
part of this test.

## Acceptance criteria for a framework helper

- Record an action and its print signal before collecting any PDF.
  A disconnected print handler and a stale event must both fail.
- Isolate observers by page and action. Clean up after exceptions
  and timeouts. Never reload or issue another click internally.
- Scope print CSS to a block. Restore known previous media on normal
  and exceptional exits. Test nesting, default media, explicit screen
  and print settings. Reject unsupported restore cases explicitly.
- Keep the DSL check of the print total separate from document checks.
  A changed UI amount must fail even when the PDF is correct. Missing
  content, working totals in the old offer and links in the PDF
  must fail independently of a passing visible total.
- Keep output limited to sanitized booleans and counts. Keep user data
  out of the committed evidence.
