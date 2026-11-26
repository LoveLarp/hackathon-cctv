"""WebSocket fan-out. `publish` is safe to call from any thread."""
from __future__ import annotations

import asyncio
import dataclasses
import enum
import json
import logging
import threading

import numpy as np
from fastapi import WebSocket, WebSocketDisconnect

log = logging.getLogger("hub")


def _default(o):
    if isinstance(o, enum.Enum):
        return o.value
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return None
    if dataclasses.is_dataclass(o):
        return {f.name: getattr(o, f.name) for f in dataclasses.fields(o) if f.name != "crop"}
    if isinstance(o, (set, tuple)):
        return list(o)
    return str(o)


def dumps(obj) -> str:
    return json.dumps(obj, default=_default, ensure_ascii=False, separators=(",", ":"))


class Hub:
    def __init__(self) -> None:
        self.loop: asyncio.AbstractEventLoop | None = None
        self._clients: set[asyncio.Queue] = set()
        self._lock = threading.Lock()
        self.sent = 0

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def publish(self, type_: str, data) -> None:
        if self.loop is None or not self._clients:
            return
        try:
            text = dumps({"type": type_, "data": data})
        except (TypeError, ValueError):
            log.exception("cannot encode %s message", type_)
            return
        try:
            self.loop.call_soon_threadsafe(self._fanout, text)
        except RuntimeError:  # loop closed during shutdown
            pass

    def _fanout(self, text: str) -> None:
        for q in list(self._clients):
            if q.full():
                try:
                    q.get_nowait()   # drop the oldest message for a slow client
                except asyncio.QueueEmpty:
                    pass
            q.put_nowait(text)
        self.sent += 1

    async def serve(self, ws: WebSocket, hello: list[tuple[str, object]] | None = None) -> None:
        if self.loop is None:
            self.bind(asyncio.get_running_loop())
        q: asyncio.Queue = asyncio.Queue(maxsize=400)
        with self._lock:
            self._clients.add(q)
        try:
            for t, d in hello or []:
                await ws.send_text(dumps({"type": t, "data": d}))
            sender = asyncio.create_task(self._pump(ws, q))
            try:
                while True:
                    msg = await ws.receive_text()   # clients may send pings; we ignore content
                    if msg == "ping":
                        await ws.send_text('{"type":"pong","data":null}')
            except WebSocketDisconnect:
                pass
            finally:
                sender.cancel()
        finally:
            with self._lock:
                self._clients.discard(q)

    @staticmethod
    async def _pump(ws: WebSocket, q: asyncio.Queue) -> None:
        try:
            while True:
                await ws.send_text(await q.get())
        except Exception:  # noqa: BLE001 - socket closed
            return
