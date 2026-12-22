"""Private loopback launcher. No exchange secrets or order permissions required."""

import asyncio
import os
import secrets
import socket
import sys
import webbrowser
from pathlib import Path


def configure(folder):
    for name in (
        "KRAKEN_KEY",
        "KRAKEN_SECRET",
        "COINBASE_KEY",
        "COINBASE_SECRET",
        "NEXUS_DAILY_USD",
        "NEXUS_PASSWORD",
        "NEXUS_ORIGIN",
        "SOLANA_RPC_URL",
    ):
        os.environ.pop(name, None)
    folder.mkdir(exist_ok=True, parents=True)
    os.environ.update(
        NEXUS_LIVE="off",
        COOKIE_SECURE="0",
        DATABASE_URL="sqlite:///" + (folder / "nexus.db").as_posix(),
    )


def exclusive(folder):
    lock = (folder / "instance.lock").open("a+b")
    if os.name == "nt":
        import msvcrt

        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return lock


async def run(sock, smoke):
    import uvicorn

    from . import main
    from .desktop import Desktop
    from .model import VERSIONS, frozen

    origin = "http://127.0.0.1:" + str(sock.getsockname()[1])
    main.password = secrets.token_urlsafe(32)
    main.app.state.desktop = Desktop(origin)
    server = uvicorn.Server(
        uvicorn.Config(
            main.app,
            host="127.0.0.1",
            port=sock.getsockname()[1],
            log_level="error",
            access_log=False,
            proxy_headers=False,
        )
    )
    task = asyncio.create_task(server.serve(sockets=[sock]))
    while not server.started:
        if task.done():
            await task
            raise RuntimeError("Server startup failed")
        await asyncio.sleep(0.1)
    if smoke:
        import httpx

        async with httpx.AsyncClient(base_url=origin, trust_env=False) as c:
            assert (await c.get("/health")).json()["ok"]
            home = await c.get("/")
            assert home.is_success and 'id="root"' in home.text
            import re

            for asset in re.findall(r'(?:src|href)="(/assets/[^"]+)"', home.text):
                assert (await c.get(asset)).is_success
            headers = {"Origin": origin, "X-Nexus": "1"}
            assert (
                await c.post(
                    "/api/login", json={"password": main.password}, headers=headers
                )
            ).is_success
            state = (await c.get("/api/paper/state")).json()
            assert state["desktop"] and not any(state["live"]["available"].values())
            assert (
                await c.post("/api/live/start", headers=headers, json={})
            ).status_code == 403
            models = (await c.get("/api/research")).json()["reports"]
            assert {m["version"] for m in models} == set(VERSIONS)
            print(
                "Local website, SQLite, login, trading lock and model verified",
                [frozen(k)["version"] for k in VERSIONS],
                flush=True,
            )
        server.should_exit = True
    else:
        print("NEXUS AI   |   Kraken read-only + paper trading", flush=True)
        print("Your private website is running at", origin, flush=True)
        print("Keep this window open. Press Ctrl+C here to stop.", flush=True)
        if not await asyncio.to_thread(
            webbrowser.open, origin + "/#desktop=" + main.password
        ):
            print(
                "Could not open the default browser. Set Edge or Chrome as the default and relaunch."
            )
            server.should_exit = True
    await task


def start():
    os.chdir(Path(__file__).resolve().parents[1])
    smoke = "--self-test" in sys.argv or os.getenv("NEXUS_WINDOWS_SELFTEST") == "1"
    folder = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "NexusAI"
    if smoke:
        os.environ["NEXUS_OFFLINE"] = "1"
        import tempfile

        temp = tempfile.TemporaryDirectory()
        folder = Path(temp.name)
    configure(folder)
    try:
        lock = exclusive(folder)
    except OSError:
        sys.exit(
            "NEXUS is already open or its data folder is unavailable. Close the other window and try again."
        )
    with lock, socket.socket() as sock:
        if os.name == "nt":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", 0))
        sock.setblocking(False)
        try:
            asyncio.run(run(sock, smoke))
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    start()
