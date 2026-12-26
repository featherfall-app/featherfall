"""Connects the Python brain to the Featherfall overlay's secure local bus."""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import websockets
import websockets.exceptions


def bus_file() -> Path:
    if os.environ.get("FEATHERFALL_BUS"):
        return Path(os.environ["FEATHERFALL_BUS"])
    if sys.platform == "win32":
        base = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "Featherfall" / "bus.json"


def start_overlay() -> bool:
    """Opens the overlay, so one command starts everything."""
    folder = Path(__file__).resolve().parent.parent
    if sys.platform != "win32":
        return False
    exe = next((p for p in (folder / "runtime" / "electron" / "electron.exe", folder / "node_modules" / "electron" / "dist" / "electron.exe") if p.exists()), None)
    try:
        if exe:                                                   # straight, without any extra window
            clean = {k: v for k, v in os.environ.items() if k not in ("ELECTRON_RUN_AS_NODE", "NODE_OPTIONS")}       # (some editors set these)
            subprocess.Popen([str(exe), str(folder)], cwd=folder, env=clean, creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        if not (folder / "node_modules").exists():
            return False
        look = subprocess.STARTUPINFO()
        look.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        look.wShowWindow = 7                                  # minimized, and your window stays in front
        subprocess.Popen(["cmd", "/c", "npm start"], cwd=folder, startupinfo=look,
                         creationflags=subprocess.CREATE_NEW_CONSOLE)
        return True
    except OSError:
        return False


class Bus:
    def __init__(self, ws):
        self.ws, self.app = ws, ""                                # app: the folder this window was started from
        self._req = 0
        self.events: asyncio.Queue = asyncio.Queue()
        self._reader = asyncio.create_task(self._read())

    @classmethod
    async def _join(cls) -> "Bus":
        info = json.loads(bus_file().read_text(encoding="utf-8"))
        bus = cls(await websockets.connect(f"ws://127.0.0.1:{info['port']}/?token={info['token']}", max_size=2**20))
        bus.app = info.get("app") or ""
        return bus

    async def _ours(self) -> bool:
        """A window from an older copy doesn't know everything this one says: it has to close first."""
        if os.environ.get("FEATHERFALL_BUS") or self.app and Path(self.app).resolve() == Path(__file__).resolve().parent.parent:
            return True
        if self.app:
            await self.send("quit")
        else:                                                     # so old that it can't be asked
            print("An older Featherfall is still open. Press Ctrl+Shift+Q to close it. I'm waiting for that…")
            await self.send("answer", text="An older Featherfall is still open. Press Ctrl+Shift+Q to close it, then the new one starts.", ttl=60000)
        clock = asyncio.get_running_loop().time
        end = clock() + 90
        while clock() < end:
            try:
                if (await asyncio.wait_for(self.events.get(), max(.1, end - clock())))["event"] == "disconnected":
                    return False
            except asyncio.TimeoutError:
                break
        raise SystemExit("The older Featherfall is still open. Press Ctrl+Shift+Q, then start this one again.")

    @classmethod
    async def connect(cls, wait: float = 45) -> "Bus":
        """Joins the drawing window (the overlay). If it isn't open, opens it and waits for it."""
        missing = (OSError, ValueError, KeyError, websockets.exceptions.WebSocketException)
        try:
            bus = await cls._join()
            if await bus._ours():
                return bus
            await asyncio.sleep(1)                                # it's closing
        except missing:
            pass
        print("The drawing window isn't open. Opening it for you…" if start_overlay() else
              "The drawing window isn't open. Waiting for you to start it: run  npm start  in the featherfall folder.")
        end = asyncio.get_running_loop().time() + wait
        while asyncio.get_running_loop().time() < end:
            await asyncio.sleep(0.5)
            try:
                bus = await cls._join()
                print("Drawing window connected.")
                return bus
            except missing:
                continue
        raise SystemExit("\nFeatherfall's drawing window didn't open. Double-click Install.bat again, or in another PowerShell window, go to the featherfall folder,\n"
                         "run  npm start  and leave it open. Then start the brain again.")

    async def _read(self):
        try:
            async for raw in self.ws:
                msg = json.loads(raw)
                if "event" in msg:
                    await self.events.put(msg)
                elif not msg.get("ok"):
                    print("overlay error:", msg.get("error"), file=sys.stderr)
        except websockets.ConnectionClosed:
            await self.events.put({"event": "disconnected"})

    async def send(self, op: str, **fields):
        """Fire-and-forget: never wait on the overlay, speed first."""
        self._req += 1
        await self.ws.send(json.dumps({"req": self._req, "op": op, **fields}))


class NullBus:
    """Used in test modes when Featherfall isn't running: prints instead of drawing."""
    def __init__(self, verbose=False):
        self.events: asyncio.Queue = asyncio.Queue()
        self.verbose = verbose

    async def send(self, op, **fields):
        if self.verbose:
            print("  [overlay]", op, fields)
