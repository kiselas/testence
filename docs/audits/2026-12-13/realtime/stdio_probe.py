"""Exercise an actual stdio client against synthetic live frames."""

import asyncio
import json
import sys
import tempfile
import time
from pathlib import Path

from tests.ws_app import WsApp


async def exercise(app, project):
    child = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "testence.cli",
        "mcp",
        "--project",
        str(project),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    seq = 0

    async def rpc(method, **params):
        nonlocal seq
        seq += 1
        request = {"jsonrpc": "2.0", "method": method, "params": params}
        notification = method.startswith("notifications/")
        if not notification:
            request["id"] = seq
        child.stdin.write((json.dumps(request) + "\n").encode())
        await child.stdin.drain()
        if notification:
            return
        response = json.loads(await asyncio.wait_for(child.stdout.readline(), 15))
        assert response["id"] == seq and "error" not in response
        return response["result"]

    async def call(name, expect_error=False, **arguments):
        reply = await rpc("tools/call", name=name, arguments=arguments)
        assert bool(reply.get("isError")) == expect_error, name
        raw = reply["content"][0]["text"]
        if name == "testence_wait_ws":
            assert "synthetic-private" not in raw and arguments["mark"] not in raw
        return json.loads(raw)

    try:
        version = (
            await rpc(
                "initialize",
                protocolVersion="2025-06-18",
                capabilities={},
                clientInfo={"name": "local-probe", "version": "1"},
            )
        )["protocolVersion"]
        await rpc("notifications/initialized")
        tools = {t["name"] for t in (await rpc("tools/list"))["tools"]}
        assert {"testence_wait", "testence_ws_mark", "testence_wait_ws"} <= tools
        await call("testence_snapshot", url="/raw", settle=False)
        app.wait_for_clients(1)
        samples = []
        for i in range(1, 11):
            mark = (await call("testence_ws_mark"))["mark"]
            criteria = {"mark": mark, "path": "/raw-ws", "fields": {"id": i, "flag": True}}
            start = time.perf_counter()
            assert app.push(json.dumps({"id": i, "flag": 1})) == 1
            assert app.push(json.dumps({"id": i, "flag": True, "note": "synthetic-private"})) == 1
            assert (await call("testence_wait_ws", **criteria))["received"]
            assert (
                await call(
                    "testence_wait",
                    target={"kind": "css", "value": "#log li"},
                    state="count",
                    count=i * 2,
                )
            )["satisfied"]
            samples.append(round((time.perf_counter() - start) * 1000, 3))
        criteria["mark"] = (await call("testence_ws_mark"))["mark"]
        stale = await call("testence_wait_ws", expect_error=True, timeout_ms=150, **criteria)
        assert stale["error"] == "timeout" and not stale["received"]
    finally:
        child.stdin.close()
        try:
            await asyncio.wait_for(child.wait(), 15)
        except asyncio.TimeoutError:
            child.kill()
            await child.wait()
            raise
    assert child.returncode == 0
    return {
        "protocol": version,
        "rounds": len(samples),
        "push_to_dom_ms": samples,
        "stale_timeout_ms": stale["elapsed_ms"],
        "exit_code": child.returncode,
    }


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("run with assertions enabled")
    with WsApp() as app, tempfile.TemporaryDirectory() as tmp:
        project = Path(tmp)
        (project / "testence.json").write_text(
            json.dumps({"base_url": app.base_url, "auth": "none"}), encoding="utf-8"
        )
        print(json.dumps(asyncio.run(exercise(app, project))))
