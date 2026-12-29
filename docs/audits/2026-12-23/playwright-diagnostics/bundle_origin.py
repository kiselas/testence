"""Local main login server in the app interpreter. EOF closes it."""

import asyncio
import os
import sys
from pathlib import Path


async def serve():
    import uvicorn

    if (
        (Path.cwd() / ".env").exists()
        or os.environ["APP_HOST"] != "127.0.0.1"
        or os.environ["APP_PORT"] != "18058"
    ):
        raise RuntimeError("Only a local login origin is supported")
    from tests_e2e.testence.stand.service_environment import require_local_services

    require_local_services()
    server = uvicorn.Server(
        uvicorn.Config(
            "app.application:build_app",
            factory=True,
            host="127.0.0.1",
            port=18058,
            access_log=False,
            log_level="warning",
        )
    )
    job = asyncio.create_task(server.serve())
    try:
        async with asyncio.timeout(75):
            while not server.started:
                if job.done():
                    await job
                    raise RuntimeError("Login origin exited")
                await asyncio.sleep(0.05)
        await asyncio.to_thread(sys.stdin.readline)
    finally:
        server.should_exit = True
        await job


if __name__ == "__main__":
    asyncio.run(serve())
