"""Application services behind onboarding and inspection CLI commands."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from typing import Any

from testence import __version__
from testence.config import Settings, default_browser_channel
from testence.contracts import SCHEMA_INVENTORY, load_plan, load_verdict
from testence.contracts.versions import DEMO_RUN_SCHEMA, SCAFFOLD_SCHEMA, SUBMISSION_SCHEMA
from testence.controls import (
    ControlError,
    declared_controls,
    evaluate_negative_proof,
    run_control,
)
from testence.export import LoadedRun
from testence.managed_paths import ManagedPathError, atomic_write_bytes, checked_member


class ApplicationError(ValueError):
    pass


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _managed(project: Path, relative: str) -> Path:
    try:
        return checked_member(project, relative)
    except ManagedPathError as exc:
        raise ApplicationError(str(exc)) from exc


def _atomic_write(project: Path, relative: str, raw: bytes) -> Path:
    try:
        return atomic_write_bytes(project, relative, raw)
    except (ManagedPathError, OSError) as exc:
        raise ApplicationError(f"cannot write managed file {relative!r}: {exc}") from exc


def _project_id(root: Path) -> str:
    value = re.sub(r"[^a-z0-9._-]+", "-", root.name.lower()).strip("-._")
    return value[:128] or "testence-project"


def _scaffold(project_id: str) -> dict[str, bytes]:
    settings = {
        "project_id": project_id,
        "base_url": "http://127.0.0.1:8000",
        "auth": "none",
        "headed": False,
        "runs_root": "runs",
        # `testence run --control drop-save` runs the onboarding test against a save
        # that is acknowledged but never stored: the test must fail on its claim,
        # which shows that it can (ADR-0033).
        "controls": {
            "drop-save": {
                "description": "The save is acknowledged but never stored",
                "claims": ["onboarding.proof.recorded"],
            }
        },
        "extra": {
            "capture_policy": {
                "network_bodies": False,
                "screenshots": True,
                "body_content_types": ["application/json"],
                "body_cap_bytes": 65536,
            },
            # `plan prepare` is strict on purpose: a scenario with no declared
            # prerequisites is a scenario nobody has thought about. The scaffold
            # therefore ships the mapping it needs, so the generated plan reports
            # `ready` instead of teaching new projects that the gate always blocks.
            # The onboarding run owns its loopback server, so the only real
            # prerequisite is the generated test file itself.
            "readiness": {
                "schema": "testence/readiness/1",
                "oracle_adapters": ["api"],
                "checks": [
                    {
                        "id": "onboarding-test",
                        "type": "file",
                        "path": ".testence/examples/test_onboarding.py",
                    }
                ],
                "scenarios": {
                    "synthetic-proof": ["onboarding-test"],
                    "intentional-failure": ["onboarding-test"],
                    "harmless-change": ["onboarding-test"],
                },
            },
        },
    }
    plan = f'''# Testence synthetic proof

```testence-planspec
{{
  "schema": "testence/planspec/2",
  "project_id": "{project_id}",
  "id": "onboarding.synthetic-proof",
  "title": "Verify the Testence proof loop",
  "source": "local onboarding scaffold",
  "owner": "project-qa",
  "claims": [
    {{
      "id": "onboarding.proof.recorded",
      "statement": "The required assertion is recorded and verified.",
      "oracles": ["api"],
      "required": true
    }},
    {{
      "id": "onboarding.defect.detected",
      "statement": "A visible success must agree with authoritative state.",
      "oracles": ["api"],
      "required": true
    }},
    {{
      "id": "onboarding.harmless.accepted",
      "statement": "A harmless presentation change preserves persisted state.",
      "oracles": ["api"],
      "required": true
    }}
  ],
  "assertions": [
    {{
      "id": "assert.onboarding.proof",
      "claim_id": "onboarding.proof.recorded",
      "oracle": "api",
      "required": true
    }},
    {{
      "id": "assert.onboarding.defect",
      "claim_id": "onboarding.defect.detected",
      "oracle": "api",
      "required": true
    }},
    {{
      "id": "assert.onboarding.harmless",
      "claim_id": "onboarding.harmless.accepted",
      "oracle": "api",
      "required": true
    }}
  ],
  "scenarios": [
    {{
      "id": "synthetic-proof",
      "title": "Record one deterministic proof",
      "claims": ["onboarding.proof.recorded"],
      "risk": "onboarding evidence is incomplete"
    }},
    {{
      "id": "intentional-failure",
      "title": "Expose a false green with an independent observation",
      "claims": ["onboarding.defect.detected"],
      "risk": "the UI reports success without persisted state"
    }},
    {{
      "id": "harmless-change",
      "title": "Accept a presentation change with preserved semantics",
      "claims": ["onboarding.harmless.accepted"],
      "risk": "presentation changes are misclassified as product defects"
    }}
  ]
}}
```
'''
    conftest = """import json
import threading
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit

import pytest

from testence.loopback import LoopbackHTTPServer


@pytest.fixture
def demo_server():
    state = {"id": "item-42", "state": "missing", "revision": 1}

    class Handler(BaseHTTPRequestHandler):
        def send_json(self, value, status=200):
            raw = json.dumps(value).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == "/api/item/item-42":
                self.send_json(state)
                return
            mode = parse_qs(parsed.query).get("mode", ["healthy"])[0]
            wrapper = '<section class="new-layout">' if mode == "harmless" else "<section>"
            html = f'''<!doctype html><meta charset="utf-8"><title>Testence demo</title>
            {wrapper}<h1>Deterministic save</h1>
            <button id="save">Save</button><p id="status">pending</p></section>
            <script>
            document.getElementById('save').addEventListener('click', async () => {{
              await fetch('/api/save?mode={mode}', {{method: 'POST'}});
              document.getElementById('status').textContent = 'saved';
            }});
            </script>'''.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)

        def do_POST(self):
            mode = parse_qs(urlsplit(self.path).query).get("mode", ["healthy"])[0]
            if mode != "buggy":
                state.update(id="item-42", state="saved", revision=2)
            self.send_json({"accepted": True})

        def log_message(self, format, *args):
            return

    server = LoopbackHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
"""
    test = """import pytest

from testence.api import ApiClient
from testence.engine import Target
from testence.oracle import ExpectedState


@pytest.mark.testence(
    plan=".testence/specs/onboarding.md",
    case_id="synthetic-proof",
    claims=["onboarding.proof.recorded"],
)
def test_testence_synthetic_proof(demo_server, ex, testence_control):
    saved = {"id": "item-42", "state": "saved", "revision": 2}
    # `testence run --control drop-save` (testence.json "controls") breaks the save on
    # purpose. This test must then fail on its claim: proof that it can.
    broken = testence_control is not None and testence_control.name == "drop-save"
    mode = "buggy" if broken else "healthy"
    ex.goto(demo_server + f"/?mode={mode}", intent=f"open the {mode} save target")
    ex.click(Target("role", "button", name="Save"), intent="save item-42 once")
    ex.expect_text(Target("css", "#status"), "saved", intent="visible save confirmation")
    ex.verify_state(
        "authoritative item state after one save",
        lambda: ApiClient(demo_server).get_fresh("/api/item/item-42"),
        ExpectedState.fields("item-42 is persisted as saved", saved),
        assertion_id="assert.onboarding.proof",
        claim_id="onboarding.proof.recorded",
    )
"""
    failure_test = """import pytest

from testence.api import ApiClient
from testence.engine import Target
from testence.oracle import ExpectedState


@pytest.mark.testence(
    plan=".testence/specs/onboarding.md",
    case_id="intentional-failure",
    claims=["onboarding.defect.detected"],
)
def test_testence_exposes_intentional_false_green(demo_server, ex):
    saved = {"id": "item-42", "state": "saved", "revision": 2}
    ex.goto(demo_server + "/?mode=buggy", intent="open the buggy save target")
    ex.click(Target("role", "button", name="Save"), intent="save item-42 once")
    ex.expect_text(Target("css", "#status"), "saved", intent="visible save confirmation")
    ex.verify_state(
        "visible success agrees with persisted state",
        lambda: ApiClient(demo_server).get_fresh("/api/item/item-42"),
        ExpectedState.fields("item-42 is persisted as saved", saved),
        assertion_id="assert.onboarding.defect",
        claim_id="onboarding.defect.detected",
    )
"""
    harmless_test = """import pytest

from testence.api import ApiClient
from testence.engine import Target
from testence.oracle import ExpectedState


@pytest.mark.testence(
    plan=".testence/specs/onboarding.md",
    case_id="harmless-change",
    claims=["onboarding.harmless.accepted"],
)
def test_testence_accepts_harmless_layout_change(demo_server, ex):
    saved = {"id": "item-42", "state": "saved", "revision": 2}
    ex.goto(demo_server + "/?mode=harmless", intent="open the harmless layout variant")
    ex.click(Target("role", "button", name="Save"), intent="save item-42 once")
    ex.expect_text(Target("css", "#status"), "saved", intent="visible save confirmation")
    ex.verify_state(
        "authoritative state survives presentation change",
        lambda: ApiClient(demo_server).get_fresh("/api/item/item-42"),
        ExpectedState.fields("item-42 is persisted as saved", saved),
        assertion_id="assert.onboarding.harmless",
        claim_id="onboarding.harmless.accepted",
    )
"""
    readme = """# Testence onboarding files

Run the synthetic proof explicitly with `testence run`. This hidden directory is not
added to your project's normal pytest paths, so initialization does not opt the existing
suite into Testence.
"""
    return {
        "testence.json": (json.dumps(settings, indent=2) + "\n").encode(),
        ".testence/specs/onboarding.md": plan.encode(),
        ".testence/examples/conftest.py": conftest.encode(),
        ".testence/examples/test_onboarding.py": test.encode(),
        ".testence/examples/test_demo_failure.py": failure_test.encode(),
        ".testence/examples/test_demo_harmless.py": harmless_test.encode(),
        ".testence/README.md": readme.encode(),
        # Evidence and the cached login session (runs/.session-*.json) stay out of
        # version control without touching the project's own .gitignore.
        "runs/.gitignore": b"# Testence evidence and session caches; never commit them.\n*\n",
    }


def init_project(root: Path | str) -> dict[str, Any]:
    from testence.quality import QualityPackError, managed_writer

    project = Path(root).absolute()
    project.mkdir(parents=True, exist_ok=True)
    project = project.resolve(strict=True)
    try:
        with managed_writer(project) as commit:
            content = _scaffold(_project_id(project))
            artifacts = [
                {"path": relative, "sha256": _sha256(raw), "bytes": len(raw)}
                for relative, raw in sorted(content.items())
            ]
            manifest = {
                "schema": SCAFFOLD_SCHEMA,
                "testence_version": __version__,
                "project_id": _project_id(project),
                "artifacts": artifacts,
            }
            raw_manifest = (json.dumps(manifest, ensure_ascii=False, indent=1) + "\n").encode()
            desired = {**content, ".testence/scaffold-manifest.json": raw_manifest}
            conflicts: list[str] = []
            created: list[str] = []
            operations: list[tuple[str, bytes | None]] = []
            for relative, raw in desired.items():
                target = _managed(project, relative)
                if target.exists() and (not target.is_file() or target.read_bytes() != raw):
                    conflicts.append(relative)
                elif not target.exists():
                    operations.append((relative, raw))
                    if relative != ".testence/scaffold-manifest.json":
                        created.append(relative)
            if conflicts:
                raise ApplicationError(
                    "scaffold conflicts with existing file(s): " + ", ".join(conflicts)
                )
            commit(operations)
            manifest_path = _managed(project, ".testence/scaffold-manifest.json")
            return {**manifest, "created": created, "manifest": str(manifest_path)}
    except QualityPackError as exc:
        raise ApplicationError(f"cannot initialize project transaction: {exc}") from exc


#: `playwright._impl._errors.Error: BrowserType.launch: Executable doesn't exist ...`
_EXCEPTION_LINE = re.compile(r"^(?:[\w.]+\.)?\w*(?:Error|Exception):\s*(.+)$")


def _browser_failure(stderr: str) -> str:
    """The one line of a Playwright launch failure worth putting in a report.

    The message sits at the end of the traceback, before Playwright's advice box,
    so scan backwards for the exception rather than forwards into stack frames.
    """

    lines = [line.strip() for line in stderr.splitlines() if line.strip()]
    for line in reversed(lines):
        match = _EXCEPTION_LINE.match(line)
        if match:
            return match.group(1)[:200]
    for line in lines:
        if not line.startswith(("Traceback", "File ", "╔", "║", "╚")):
            return line[:200]
    return "browser did not start"


#: How often a long doctor probe says it is still running.
_STILL_WAITING_S = 15.0
#: The browser probe's limit; a launch that hangs longer is reported, not waited for.
_BROWSER_PROBE_S = 90


@contextmanager
def _still_waiting(say: Callable[[str], None], what: str) -> Iterator[None]:
    """Say every ``_STILL_WAITING_S`` seconds that ``what`` is still running.

    One line before a probe that may hang for 90 seconds left the terminal silent long
    enough to read as a hung command.
    """
    done = threading.Event()
    started = time.monotonic()

    def beat() -> None:
        while not done.wait(_STILL_WAITING_S):
            say(f"still {what} ({round(time.monotonic() - started)} s)...")

    thread = threading.Thread(target=beat, name="doctor-progress", daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def _login_failure(exc: BaseException) -> str:
    """One line for a failed login: the error's first line and what the page said."""
    from testence.auth import LoginFailed

    text = str(exc).strip()
    line = f"{type(exc).__name__}: {text.splitlines()[0] if text else ''}".rstrip(": ")
    if isinstance(exc, LoginFailed) and exc.page_errors:
        line += "; the page says: " + " | ".join(exc.page_errors)
    return line


def _browser_fix(channel: str, failure: str = "Executable doesn't exist") -> str:
    from testence.engine import browser_launch_hint

    return browser_launch_hint(channel, failure)


def doctor(
    root: Path | str,
    *,
    target: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Check the runtime; with ``target``, also the configured application.

    ``progress`` hears what is about to take time: starting a browser is tens of
    seconds on a cold machine, and a silent first command reads as a hang.
    """
    project = Path(root).resolve()
    checks: list[dict[str, Any]] = []
    browser_channel = default_browser_channel()
    settings: Settings | None = None
    say = progress or (lambda _message: None)

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    check("python", sys.version_info >= (3, 10), platform_python())
    try:
        settings = Settings.load(project)
        browser_channel = settings.browser_channel
        detail = f"project_id={settings.project_id or 'unconfigured'}"
        masked = settings.auto_masked_env()
        if masked:
            # Names only. A person reads what evidence hides before a test shows a
            # surprising `<redacted>`; `evidence.redact.auto_env: false` turns it off.
            detail += "; masked variables (by name): " + ", ".join(masked)
        check("settings", True, detail)
    except Exception as exc:
        check("settings", False, f"{type(exc).__name__}: {exc}")
    try:
        schema_root = files("testence.contracts").joinpath("schemas")
        packaged = len(list(schema_root.iterdir()))
        check("schemas", packaged >= len(SCHEMA_INVENTORY), f"{packaged} packaged schema files")
    except Exception as exc:
        check("schemas", False, f"{type(exc).__name__}: {exc}")
    try:
        version = importlib.metadata.version("playwright")
        say(f"starting {browser_channel} to check that it launches...")
        # Start the browser the project is configured to use, rather than checking that
        # a bundled executable path exists. A present file that cannot launch is the
        # failure people actually hit, and a project on `chrome`/`msedge` was reported
        # as broken while its runs worked. The video folder outlives the browser: on
        # Windows the recorder can still hold the .webm after context.close(), and a
        # failed removal of a temporary folder is not a browser that failed to start.
        with _still_waiting(say, f"starting {browser_channel}"):
            browser_probe = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    "import sys, tempfile\n"
                    "from playwright.sync_api import sync_playwright\n"
                    "with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:\n"
                    "    with sync_playwright() as p:\n"
                    "        browser = p.chromium.launch(channel=sys.argv[1], headless=True)\n"
                    "        print(browser.version)\n"
                    "        if sys.argv[2] != 'off':\n"
                    "            context = browser.new_context(record_video_dir=directory)\n"
                    "            context.new_page()\n"
                    "            context.close()\n"
                    "        browser.close()\n",
                    browser_channel,
                    str(settings.evidence_config().get("video", "off")) if settings else "off",
                ],
                text=True,
                capture_output=True,
                check=False,
                timeout=_BROWSER_PROBE_S,
            )
        started = browser_probe.returncode == 0
        detail = f"playwright={version}; channel={browser_channel}"
        if settings and settings.evidence_config().get("video", "off") != "off":
            detail += "; video=checked"
        if started:
            detail += f"; {browser_probe.stdout.strip()}"
        else:
            failure = _browser_failure(browser_probe.stderr)
            detail += f"; {failure}; fix: {_browser_fix(browser_channel, failure)}"
        check("browser", started, detail)
    except subprocess.TimeoutExpired:
        # The exception's text is the probe's whole command line, script included.
        failure = f"did not start within {_BROWSER_PROBE_S} s"
        check(
            "browser",
            False,
            f"channel={browser_channel}; {failure}; fix: {_browser_fix(browser_channel, failure)}",
        )
    except Exception as exc:
        check("browser", False, f"{type(exc).__name__}: {exc}")
    try:
        relative_probe = f".testence/doctor-{os.getpid()}.tmp"
        workspace_probe = _atomic_write(project, relative_probe, b"ok")
        workspace_probe.unlink()
        check("workspace", True, str(project))
    except OSError as exc:
        check("workspace", False, str(exc))
    if target and settings is not None:
        checks.extend(_target_checks(settings, say))
    return {"ok": all(item["ok"] for item in checks), "checks": checks}


def export_auth(
    root: Path | str,
    out: Path | str,
    *,
    force: bool = False,
    progress: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    """Log in as the project's ``auth`` says and save the session as a storage state.

    The file is what ``auth: "storage-state"`` reads: sign in once here, then start every
    test from it. It holds a live session, so it is written owner-only and an existing
    file is left alone unless ``force`` says otherwise.
    """
    import urllib.parse

    from testence.auth import AuthContext, from_settings
    from testence.auth.strategies import api_headers_from_storage
    from testence.engine import create_engine

    say = progress or (lambda _message: None)
    project = Path(root).resolve()
    settings = Settings.load(project)
    scheme = str(settings.auth or "none").strip().lower()
    if scheme in ("none", "", "attached", "storage-state"):
        raise ApplicationError(
            f"auth is {scheme or 'none'!r}: there is no login to save; set auth to form, "
            "api-session, bearer, basic or module:factory"
        )
    if not settings.base_url:
        raise ApplicationError(
            "base_url is not set; fix: set it in testence.json or TESTENCE_BASE_URL"
        )
    target = Path(out)
    if target.exists() and not force:
        raise ApplicationError(f"{target} exists; pass --force to replace it")
    origin = urllib.parse.urlsplit(settings.base_url)
    origin_text = f"{origin.scheme}://{origin.netloc}"

    say(f"logging in with auth={settings.auth}...")
    engine = create_engine(settings)
    if hasattr(engine, "headed"):
        engine.headed = False
    try:
        engine.start()
        context = from_settings(settings).authenticate(engine)
        spec = settings.extra.get("api_auth_from_storage")
        if spec:
            api_headers_from_storage(spec, engine, timeout_ms=min(settings.timeout_ms, 10_000))
        try:
            if engine.current_url() in ("about:blank", ""):
                engine.goto("/")
        except Exception:  # noqa: BLE001 - cookies are enough when the page will not load
            pass
        saved = AuthContext(
            cookies=engine.cookies(), storage=engine.storage_snapshot(), scheme=context.scheme
        )
    except Exception as exc:
        raise ApplicationError(f"login failed: {_login_failure(exc)}") from exc
    finally:
        engine.stop()
    document = json.dumps(saved.storage_state(origin_text), indent=2, ensure_ascii=False) + "\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        target.unlink()
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    if os.name == "nt":
        # The mode bits restrict nothing on Windows: the file inherited the folder's
        # ACL (Users, Administrators). Restrict it before the session is written.
        from testence.auth.strategies import _restrict_to_current_user

        if not _restrict_to_current_user(target):
            os.close(descriptor)
            target.unlink()
            raise ApplicationError(
                f"could not restrict {target} to the current user; the session was not "
                "written. Choose a folder only you can read with -o"
            )
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(document)
    return {
        "path": str(target),
        "origin": origin_text,
        "cookies": sorted(cookie["name"] for cookie in saved.cookies),
        "storage_keys": sorted(saved.storage),
    }


def _target_checks(settings: Settings, say: Callable[[str], None]) -> list[dict[str, Any]]:
    """Is the application there, are its credentials set, does the login work.

    The misconfigurations people hit first — the app is not running, the URL is
    wrong, a variable is missing, the password is wrong — each get one line that
    names the fix instead of a timeout inside the first test.
    """
    import urllib.error
    import urllib.request

    from testence.auth import from_settings
    from testence.auth.strategies import api_headers_from_storage, needs_credentials
    from testence.engine import create_engine

    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    base_url = settings.base_url
    if not base_url:
        check(
            "target",
            False,
            "base_url is not set; fix: set it in testence.json or TESTENCE_BASE_URL",
        )
        return checks
    if not base_url.lower().startswith(("http://", "https://")):
        check(
            "target",
            False,
            f"base_url must start with http:// or https://, not {base_url!r}; "
            f"fix: base_url http://{base_url}",
        )
        return checks
    say(f"reaching {base_url}...")
    try:
        with urllib.request.urlopen(base_url, timeout=10) as response:  # noqa: S310
            status = response.status
    except urllib.error.HTTPError as exc:
        status = exc.code  # the app answered; an error page is still an answer
    except (urllib.error.URLError, OSError, ValueError) as exc:
        reason = getattr(exc, "reason", exc)
        check(
            "target",
            False,
            f"cannot reach {base_url}: {reason}; fix: start the app or correct base_url",
        )
        return checks
    answered = f"{base_url} answered HTTP {status}"
    if status >= 400:
        # The server is up, which is what this check proves; a 404 on base_url is still
        # worth a look before the first test navigates there.
        answered += "; check that base_url is the application's address"
    check("target", True, answered)

    scheme = str(settings.auth or "none").strip()
    if scheme.lower() in ("none", "", "attached"):
        check("login", True, f"auth={scheme or 'none'}; nothing to log in with")
        return checks
    if needs_credentials(scheme):
        try:
            settings.credentials()
        except Exception as exc:  # MissingCredentials names the variables
            check("credentials", False, f"{exc}")
            return checks
        check(
            "credentials",
            True,
            f"auth={scheme}; {settings.user_var} and {settings.password_var} set",
        )

    say(f"logging in with auth={scheme}...")
    engine = create_engine(settings)
    if hasattr(engine, "headed"):
        engine.headed = False
    try:
        with _still_waiting(say, f"logging in with auth={scheme}"):
            engine.start()
            context = from_settings(settings).authenticate(engine)
        spec = settings.extra.get("api_auth_from_storage")
        if spec:
            context.headers.update(
                api_headers_from_storage(spec, engine, timeout_ms=min(settings.timeout_ms, 10_000))
            )
        described = context.describe()
        check(
            "login",
            True,
            f"auth={scheme}; cookies={described['cookies']}; headers={described['headers']}",
        )
    except Exception as exc:  # noqa: BLE001 - reported, never raised
        check("login", False, _login_failure(exc))
    finally:
        engine.stop()
    return checks


def platform_python() -> str:
    return f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"


def inspect_run(run_dir: Path | str, *, include_timing: bool = False) -> dict[str, Any]:
    """Inspect one fresh snapshot, optionally including the single-run timing report."""
    return _inspect_snapshot(Path(run_dir), include_timing=include_timing)[0]


def _inspect_snapshot(
    root: Path, *, include_timing: bool = False
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    from testence.evidence.reconcile import _reconcile
    from testence.metrics import read_raw_run
    from testence.profiling import summarize

    timing = None
    try:
        events, ends = _reconcile(read_raw_run(root), copy_events=False)
        run = LoadedRun._from_reconciled(events, root, for_inspection=True)
        if include_timing:
            from copy import deepcopy

            from testence.timing import _from_reconciled

            timing = _from_reconciled(root, events, ends)
            # Inspection keeps its original top three. Keep the two JSON
            # views independent without running the profiler a second time.
            short = dict(timing["profile"])
            for name in ("slow_steps", "operations", "wait_sites"):
                short[name] = short[name][:3]
            profile = deepcopy(short)
        else:
            profile = summarize(events, limit=3)
    except (OSError, ValueError) as exc:
        raise ApplicationError(f"cannot inspect run {root}: {exc}") from exc
    assurance: dict[str, int] = {}
    execution: dict[str, int] = {}
    for test in run.tests:
        assurance[test.assurance] = assurance.get(test.assurance, 0) + 1
        execution[test.status] = execution.get(test.status, 0) + 1
    try:
        control = run_control(run)
    except ControlError as exc:
        raise ApplicationError(f"cannot inspect run {root}: {exc}") from exc
    negative: dict[str, str] = {}
    if control is not None:
        # Within one run the digests match by construction, so this answers only
        # whether each targeted claim failed for its own reason (ADR-0033).
        claims = evaluate_negative_proof(run, [run])["claims"]
        negative = {
            claim: claims[claim]["outcome"] if claim in claims else "not_run"
            for claim in control.claims
        }
    return {
        "run_id": run.run_id,
        "project_id": run.project_id,
        "schema": run.schema,
        "run_status": run.run_status,
        "tests": len(run.tests),
        "execution": execution,
        "assurance": assurance,
        "integrity_errors": run.integrity_errors,
        "profile": profile,
        "packs": [
            attempt.pack_dir
            for test in run.tests
            for attempt in (*test.reruns, test)
            if attempt.pack_dir
        ],
        "reruns": sum(len(test.reruns) for test in run.tests),
        "flaky": [test.nodeid for test in run.tests if test.flaky],
        "target": {
            "start": run.target_start,
            "end": run.target_end,
            "changed": run.target_changed,
        }
        if run.target_start is not None or run.target_end is not None
        else None,
        "control": control.to_json() if control else None,
        **({"negative_proof": negative} if control else {}),
        **({"timing": timing} if timing is not None else {}),
    }, events


#: What ``testence run`` and ``testence prove`` run when no test is named.
QUICK_START_ARGS = (".testence/examples/test_onboarding.py", "-q")

_RUN_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}")


def run_pytest(
    project: Path,
    run_id: str,
    pytest_args: list[str] | tuple[str, ...],
    *,
    control: str | None = None,
    environment: dict[str, str] | None = None,
    stdout_to_stderr: bool = False,
) -> int:
    """One pytest session of ``project`` recorded under ``run_id``; its exit code.

    ``stdout_to_stderr`` keeps a ``--json`` caller's stdout parseable: pytest's own
    output goes to the error stream instead.
    """
    from testence.evidence import RUN_ID_ENV

    env = dict(os.environ if environment is None else environment)
    env[RUN_ID_ENV] = run_id
    control_args = ["--testence-control", control] if control else []
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", "--rootdir", str(project), *control_args, *pytest_args],
        cwd=project,
        env=env,
        check=False,
        stdout=2 if stdout_to_stderr else None,
    )
    return int(completed.returncode)


def prove(
    project: Path | str,
    *,
    pytest_args: list[str] | tuple[str, ...] = (),
    controls: list[str] | tuple[str, ...] = (),
    run_id: str | None = None,
    receipt: Path | str | None = None,
    say: Callable[[str], None] = print,
    stdout_to_stderr: bool = False,
) -> dict[str, Any]:
    """Strict mode in one call: a green run, one run per control, ``proven`` evaluation.

    Equivalent to ``testence run``, ``testence run --control NAME`` for each control and
    ``testence ci evaluate --quality-mode proven --negative-run ...`` with one receipt
    (ADR-0033). The run directories are ``runs/<ID>`` and ``runs/<ID>-<control>``. A
    green run that is not green stops the command: a negative run would prove nothing
    about a test that already fails. Every negative run executes the same selection as
    the green run; it is not narrowed to the tests of the targeted claims, because the
    claims of a test are only known to the ledger once the test ran.

    The result carries ``final_exit``, the exit code ``ci evaluate`` would give.
    """
    from testence.ci import CIError, evaluate_ci, write_ci_receipt
    from testence.controls import blunt_warning
    from testence.evidence import new_run_id
    from testence.reruns import RERUNS_ENV

    root = Path(project).resolve()
    try:
        settings = Settings.load(root)
        declared = declared_controls(settings.extra)
    except (RuntimeError, ControlError, OSError) as exc:
        raise ApplicationError(f"cannot read the project settings: {exc}") from exc
    if not declared:
        raise ApplicationError(
            "no negative control is declared in testence.json, so there is nothing to prove "
            "against; declare one under controls (docs/en/configuration.md) or use "
            "`testence run`"
        )
    chosen = list(dict.fromkeys(controls)) if controls else sorted(declared)
    unknown = [name for name in chosen if name not in declared]
    if unknown:
        raise ApplicationError(
            f"unknown control {', '.join(map(repr, unknown))}; declared: "
            + ", ".join(sorted(declared))
        )
    arguments = [part for part in pytest_args if part != "--"]
    if any(
        part == "--testence-reruns" or part.startswith("--testence-reruns=") for part in arguments
    ):
        raise ApplicationError(
            "--testence-reruns cannot be combined with a control: a repeat can erase the "
            "defect a negative run exists to show (ADR-0033)"
        )
    if not arguments:
        arguments = list(QUICK_START_ARGS)
    green_id = run_id or new_run_id()
    if not _RUN_ID_RE.fullmatch(green_id):
        raise ApplicationError("run id must contain only letters, digits, '.', '_' or '-'")
    runs_root = root / settings.runs_root
    negative_ids = {name: f"{green_id}-{name}" for name in chosen}
    taken = [
        identifier
        for identifier in (green_id, *negative_ids.values())
        if (runs_root / identifier).exists()
    ]
    if taken:
        raise ApplicationError(
            "run directory already exists, a reused id would append to its ledger: "
            + ", ".join(str(runs_root / identifier) for identifier in taken)
        )
    receipt_path = Path(receipt) if receipt is not None else runs_root / f"{green_id}.receipt.json"

    result: dict[str, Any] = {
        "run_id": green_id,
        "project_id": settings.project_id,
        "runs": [],
        "receipt": None,
        "warnings": [],
        "stopped": None,
        "final_exit": 0,
    }

    def execute(identifier: str, control: str | None, label: str) -> int:
        say(f"testence prove: {label} {identifier}")
        code = run_pytest(
            root,
            identifier,
            arguments,
            control=control,
            environment=(
                # A repeat would erase the defect a negative run exists to show.
                {**os.environ, RERUNS_ENV: "0"} if control else None
            ),
            stdout_to_stderr=stdout_to_stderr,
        )
        result["runs"].append(
            {
                "run_id": identifier,
                "control": control,
                "exit_code": code,
                "run_dir": str(runs_root / identifier),
            }
        )
        return code

    green_code = execute(green_id, None, "green run")
    if green_code != 0:
        result["stopped"] = "green_run_failed"
        result["final_exit"] = green_code
        say(
            f"testence prove: the green run exited {green_code}; the negative runs were "
            "not executed, because a test that fails without a defect proves nothing. "
            f"Read what failed: testence inspect {runs_root / green_id}"
        )
        return result

    for name, identifier in negative_ids.items():
        code = execute(identifier, name, f"negative run (control {name})")
        # A failure is the point of a negative run; exit codes above 1 are the runner's.
        if code > 1:
            say(f"testence prove: pytest exited {code} in the run of control {name!r}")

    try:
        evaluation = evaluate_ci(
            run_dir=runs_root / green_id,
            run_id=green_id,
            test_exit=0,
            quality_mode="proven",
            negative_runs=[runs_root / identifier for identifier in negative_ids.values()],
        )
        write_ci_receipt(receipt_path, evaluation)
    except CIError as exc:
        codes = ", ".join(f"{item['control']}={item['exit_code']}" for item in result["runs"][1:])
        raise ApplicationError(
            f"cannot evaluate the proof ({exc}); pytest exit codes: {codes}"
        ) from exc

    proof = evaluation["quality"]["negative_proof"]
    result["receipt"] = str(receipt_path)
    result["quality"] = evaluation["quality"]
    result["counts"] = proof["counts"]
    result["claims"] = {claim: entry["outcome"] for claim, entry in proof["claims"].items()}
    result["warnings"] = [
        warning
        for item in proof["controls"]
        if (warning := blunt_warning(str(item["control"]), item)) is not None
    ]
    result["final_exit"] = int(evaluation["final_exit"])

    proven = proof["counts"]["proven"]
    say(f"testence prove: {proven} of {len(proof['claims'])} required claims proven")
    for claim, outcome in result["claims"].items():
        say(f"  {claim}: {outcome}")
    for error in evaluation["quality"]["errors"]:
        say(f"  not satisfied: {error}")
    for warning in result["warnings"]:
        say(f"warning: {warning}")
    say(
        f"prove -> {receipt_path}: quality={evaluation['quality']['exit_code']} "
        f"final={evaluation['final_exit']}"
    )
    return result


def run_demo(root: Path | str, *, run_prefix: str | None = None) -> dict[str, Any]:
    """Run the portable healthy/failure demo and render both local reports."""
    from testence.evidence import RUN_ID_ENV, new_run_id
    from testence.report.html import _render_reconciled

    project = Path(root).resolve()
    initialized = init_project(project)
    prefix = run_prefix or new_run_id().removeprefix("r-")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}", prefix):
        raise ApplicationError("demo run prefix must contain only letters, digits, '.', '_' or '-'")

    onboarding = ".testence/examples/test_onboarding.py"
    # name, test, extra pytest arguments, expected exit, run status, assurance
    scenarios: tuple[tuple[str, str, tuple[str, ...], int, str, str], ...] = (
        ("healthy", onboarding, (), 0, "passed", "verified"),
        (
            "intentional_failure",
            ".testence/examples/test_demo_failure.py",
            (),
            1,
            "failed",
            "violated",
        ),
        (
            "harmless_change",
            ".testence/examples/test_demo_harmless.py",
            (),
            0,
            "passed",
            "verified",
        ),
        # The healthy test again, with its save broken on purpose: it must fail on its
        # own claim, which proves it can detect the defect (ADR-0033).
        (
            "negative_control",
            onboarding,
            ("--testence-control", "drop-save"),
            1,
            "failed",
            "violated",
        ),
    )
    run_ids = [f"r-{prefix}-{scenario[0].replace('_', '-')}" for scenario in scenarios]
    conflicts = [run_id for run_id in run_ids if (project / "runs" / run_id).exists()]
    if conflicts:
        raise ApplicationError("demo run id already exists: " + ", ".join(conflicts))
    results: list[dict[str, Any]] = []
    for (
        name,
        test_path,
        extra_args,
        expected_exit,
        expected_status,
        expected_assurance,
    ) in scenarios:
        run_id = f"r-{prefix}-{name.replace('_', '-')}"
        environment = dict(os.environ)
        environment[RUN_ID_ENV] = run_id
        completed = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "--rootdir",
                str(project),
                *extra_args,
                test_path,
                "-q",
            ],
            cwd=project,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        run_dir = project / "runs" / run_id
        summary, events = _inspect_snapshot(run_dir)
        report = _render_reconciled(events, run_dir, run_dir / "report.html")
        del events
        pack_indexes = sorted(run_dir.glob("*/pack/pack.json"))
        pack_dir = pack_indexes[0].parent if len(pack_indexes) == 1 else None
        pack_files = (
            sorted(path.name for path in pack_dir.iterdir() if path.is_file())
            if pack_dir is not None
            else []
        )
        required_pack_files = {
            "TRIAGE.md",
            "aria.txt",
            "browser.json",
            "manifest.json",
            "oracle.json",
            "pack.json",
            "screenshot.png",
        }
        pack_accepted = (
            not pack_indexes
            if expected_exit == 0
            else len(pack_indexes) == 1 and required_pack_files <= set(pack_files)
        )
        # A red negative run is accepted only when it failed on the claim its control
        # targets; failing for any other reason proves nothing about the test.
        negative_accepted = name != "negative_control" or summary.get("negative_proof") == {
            "onboarding.proof.recorded": "proven"
        }
        accepted = (
            completed.returncode == expected_exit
            and summary["run_status"] == expected_status
            and summary["assurance"] == {expected_assurance: 1}
            and pack_accepted
            and negative_accepted
        )
        artifact_paths = [report]
        if pack_dir is not None:
            artifact_paths.extend(path for path in pack_dir.iterdir() if path.is_file())
        artifacts = [
            {
                "path": path.relative_to(project).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": _sha256(path.read_bytes()),
            }
            for path in sorted(artifact_paths)
        ]
        results.append(
            {
                "name": name,
                "run_id": run_id,
                "expected_exit": expected_exit,
                "test_exit": completed.returncode,
                "accepted": accepted,
                "summary": summary,
                "report": str(report),
                "pack": str(pack_dir) if pack_dir is not None else None,
                "pack_files": pack_files,
                "artifacts": artifacts,
                "cleanup": {"pytest_process_exited": True},
            }
        )
    return {
        "schema": DEMO_RUN_SCHEMA,
        "testence_version": __version__,
        "project_id": initialized["project_id"],
        "project": str(project),
        "status": "passed" if all(item["accepted"] for item in results) else "failed",
        "runs": results,
    }


def submit_verdict(
    candidate_path: Path | str,
    *,
    plan_path: Path | str,
    pack_dir: Path | str,
    output_path: Path | str | None = None,
) -> dict[str, Any]:
    candidate = Path(candidate_path)
    pack = Path(pack_dir).resolve()
    output = Path(output_path).absolute() if output_path is not None else pack / "verdict.json"
    try:
        output_relative = output.relative_to(pack).as_posix()
    except ValueError as exc:
        raise ApplicationError("submitted verdict path must stay inside the evidence pack") from exc
    output = _managed(pack, output_relative)
    plan = load_plan(plan_path)
    verdict = load_verdict(candidate, pack_dir=pack, plan=plan)
    raw = candidate.read_bytes()
    if output.exists() and output.read_bytes() != raw:
        raise ApplicationError("submitted verdict already exists with different content")
    _atomic_write(pack, output_relative, raw)
    receipt = {
        "schema": SUBMISSION_SCHEMA,
        "project_id": verdict.project_id,
        "run_id": verdict.run_id,
        "case_id": verdict.case_id,
        "attempt_id": verdict.attempt_id,
        "proof_id": verdict.proof_id,
        "verdict_digest": _sha256(raw),
        "output": output.relative_to(pack).as_posix(),
    }
    receipt_path = pack / "verdict.submission.json"
    _atomic_write(
        pack,
        "verdict.submission.json",
        (json.dumps(receipt, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode(),
    )
    return {**receipt, "receipt": str(receipt_path)}
