"""Private pytest plugin and local handoff for a single ND-058 build."""

import hashlib
import json
import os
import re
import shutil
import subprocess
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch

PORTS = {15158: 18058, 15166: 18066, 15167: 18067}
PROFILE = {
    "VITE_INSTANCE_PROFILE": "ru",
    "VITE_SITE_ROOT_DOMAIN": "nextdish.test",
    "VITE_METRIKA_COUNTER_ID": "0",
    "VITE_API_PROXY_TARGET": "http://127.0.0.1:18058",
}
WATCH = Path(__file__).with_name("bundle_watch.mjs").resolve().as_uri()


def require(condition):
    if not condition:
        raise ValueError("Invalid local build or client routing")


def receipt(output, dist, nonce):
    require(re.fullmatch("[0-9a-f]{32}", nonce))
    require({k: v for k, v in os.environ.items() if k.startswith("VITE_")} == PROFILE)
    require(dist.is_dir() and not dist.is_symlink() and not dist.is_junction())
    require(
        dist.resolve().parent == output.resolve() and re.fullmatch("vite-[0-9a-f]{32}", dist.name)
    )
    files = {}
    for file in sorted(dist.rglob("*")):
        require(not file.is_symlink() and not file.is_junction())
        if file.is_file():
            files[file.relative_to(dist).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    require(
        "index.html" in files and any(k.startswith("assets/") and k.endswith(".js") for k in files)
    )
    return dict(nonce=nonce, directory=dist.name, profile=PROFILE, files=files)


def checked(output, dist, nonce, expected):
    require(receipt(output, dist, nonce) == expected)
    return dist


def routes(path, port):
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    require(
        rows
        and all(
            p == PORTS[port] and type(s) is int and k in {"other", "command", "login", "template"}
            for p, k, s in rows
        )
    )
    return rows


@contextmanager
def preview(root, port, dist):
    from stand.report_session import wait_ready

    node = shutil.which("node")
    if not node:
        raise ValueError("Missing Node.js for the lab preview")
    # One server per client, with its own Vite cache. The CLI reserves one
    # preview command per project even when the ports are different.
    script = (
        "import { preview } from 'vite';"
        "const [outDir,port,cacheDir] = process.argv.slice(1);"
        "await preview({cacheDir,build:{outDir},"
        "preview:{host:'127.0.0.1',port:Number(port),strictPort:true}});"
    )
    argv = [
        node,
        "--input-type=module",
        "--eval",
        script,
        str(dist),
        str(port),
        str(dist.parent / f"cache-{port}"),
    ]
    diagnostic = Path(os.environ["S8293_ROUTES"]).with_suffix(".stderr")
    with (
        diagnostic.open("xb") as err,
        subprocess.Popen(
            argv,
            cwd=root / "frontend",
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=err,
            env={**os.environ, "VITE_API_PROXY_TARGET": f"http://127.0.0.1:{PORTS[port]}"},
        ) as ui,
    ):
        try:
            try:
                wait_ready(ui, port)
            except Exception:
                print("preview exit", port, ui.poll(), flush=True)
                raise
            yield
        finally:
            if ui.poll() is None:
                ui.terminate()
            ui.wait(timeout=12)


@contextmanager
def watched(server, port, log):
    require(not log.exists() and not os.environ.get("NODE_OPTIONS"))
    with ExitStack() as stack:
        with patch.dict(
            os.environ, {"NODE_OPTIONS": "--import=" + WATCH, "S8293_ROUTES": str(log)}
        ):
            stack.enter_context(server)
        yield
    routes(log, port)


def pytest_collection_finish(session):
    import stand.banquet_session as stand
    from stand.service_environment import require_local_services

    require_local_services()
    output = Path(os.environ["S8293_OUT"])
    folder = output / os.environ["ND058_RUN_ID"]
    require(folder.resolve().parent == output.resolve() and folder.is_dir())
    mode = os.environ["S8293_MODE"]
    manifest = "bundle.json"
    probes = [
        key
        for key in ("S8371_DASHBOARD", "S8375_POLL", "S8422_CATALOG", "S8523_SAVE")
        if key in os.environ
    ]
    if "S8524_POLLS" in os.environ:
        require(probes == ["S8523_SAVE"] and os.environ["S8524_POLLS"] == "1")
    if "S8464_TRANSITION" in os.environ:
        require(probes == ["S8371_DASHBOARD"] and "S8386_VISIBILITY" not in os.environ)
        require(os.environ["S8464_TRANSITION"] == "1")
    if "S8435_SEEK" in os.environ:
        require(probes == ["S8371_DASHBOARD"] and "S8386_VISIBILITY" not in os.environ)
        require(os.environ["S8435_SEEK"] in ("native", "denser"))
    if "S8386_VISIBILITY" in os.environ:
        require(probes == ["S8371_DASHBOARD"])
        require(os.environ["S8386_VISIBILITY"] in ("split", "joined"))
    if probes:
        require(len(probes) == 1 and __debug__)
        if probes[0] == "S8375_POLL":
            require(os.environ["S8375_POLL"] in ("split", "paced"))
        else:
            require(os.environ[probes[0]] == "1")
        require(mode == "pairedcss" and os.environ.get("S8305_ARM") == "shell-port")
        require(
            all(
                os.environ.get(key) == "1"
                for key in (
                    "S8307_CHANNEL",
                    "S8310_CLICK",
                    "S8315_FINGERPRINT",
                    "S8316_SCAN",
                    "S8335_CLOCK",
                    "S8339_DETAIL",
                )
            )
        )
    if os.environ.get("S8307_CHANNEL") == "1":
        from close_probe import install as watch_module

        require(output.name.startswith("s8295-ch") and mode == "pairedcss")
        require(os.environ.get("S8301_CHANNELS") == "1")
        require(os.environ.get("S8305_ARM") in {"full-port", "shell-port"})
        watch_module(session, folder)
        if os.environ.get("S8310_CLICK") == "1":
            from click_probe import install as watch_clicks

            watch_clicks(session, folder, seek=os.environ.get("S8435_SEEK"))
            if os.environ.get("S8315_FINGERPRINT") == "1":
                from fingerprint_probe import install as watch_fingerprints

                watch_fingerprints(session, folder)
                if os.environ.get("S8316_SCAN") == "1":
                    from fingerprint_trace import install as watch_scan

                    watch_scan(session, folder)
                    if os.environ.get("S8335_CLOCK") == "1":
                        from step_clock import install as watch_steps

                        require(not os.environ.get("S8328_BOUNDARY"))
                        watch_steps(
                            session,
                            folder,
                            stand,
                            detail=os.environ.get("S8339_DETAIL") == "1",
                            saves="S8523_SAVE" in os.environ,
                            polls="S8524_POLLS" in os.environ,
                        )
                        if "S8422_CATALOG" in os.environ:
                            from catalog_clock import install as watch_catalog

                            watch_catalog(session, folder)
                        if "S8371_DASHBOARD" in os.environ:
                            from dashboard_clock import install as watch_dashboard

                            watch_dashboard(
                                session,
                                folder,
                                os.environ.get("S8386_VISIBILITY"),
                                transition="S8464_TRANSITION" in os.environ,
                            )
                        if "S8375_POLL" in os.environ:
                            from poll_probe import install as watch_polls

                            watch_polls(session, folder, os.environ["S8375_POLL"])
                        if os.environ.get("S8342_QR") == "1":
                            from qr_session import install as compare_qr

                            require(os.environ.get("S8339_DETAIL") == "1")
                            compare_qr(session.config, folder)
                        if qr := os.environ.get("S8345_READER"):
                            from reader_clock import install as probe_reader

                            require(not os.environ.get("S8342_QR"))
                            require(os.environ.get("S8339_DETAIL") == "1")
                            if os.environ.get("S8348_EARLY") == "1":
                                from early_reader import install as early

                                require(os.environ.get("ND058_BANQUET_READS") == "1")
                                early(session.config, folder, stand)
                            probe_reader(session.config, folder, stand, qr)
                        if os.environ.get("S8344_PORT") in {"1", "normal"}:
                            from port_ready import install as probe_port

                            probe_port(
                                session.config, folder, inject=os.environ["S8344_PORT"] == "1"
                            )
                    if mode328 := os.environ.get("S8328_BOUNDARY"):
                        from click_boundary import install as watch_boundary

                        require(os.environ["S8305_ARM"] == "shell-port")
                        watch_boundary(session, folder, mode328)
    if output.name.startswith("s8296-"):
        from presence_probe import instrument

        require(mode == "pairedcss")
        instrument(session, folder, os.environ["S8296_TRIAL"])
        if os.environ.get("S8299_CLOSE") == "1":
            from close_probe import install as watch_close

            watch_close(session, folder)
    if output.name.startswith(("s8294-", "s8295-", "s8296-", "s8297-")):
        from bundle_processes import install

        module = output.name.startswith(("s8295-", "s8296-", "s8297-"))
        require(mode in ("serial", "paired") or (module and mode in ("paireddev", "pairedcss")))
        install(session, stand, folder, "serial" if mode == "serial" else "paired")
        if mode == "pairedcss":
            manifest = "private.json"
        mode = "dev" if module and mode in ("serial", "paireddev") else "built"
    require(mode in ("dev", "built"))
    original = stand.frontend

    @contextmanager
    def frontend(root, *, secondary=False):
        port = 15167 if secondary else 15166
        if mode == "built":
            dist = checked(
                output,
                Path(os.environ["S8293_DIST"]),
                os.environ["S8293_NONCE"],
                json.loads((output / manifest).read_text(encoding="utf-8")),
            )
            server = preview(root, port, dist)
        else:
            server = original(root, secondary=secondary)
        with watched(server, port, folder / f"{port}.jsonl"):
            yield

    stand.frontend = frontend
    session.config.add_cleanup(lambda: setattr(stand, "frontend", original))
