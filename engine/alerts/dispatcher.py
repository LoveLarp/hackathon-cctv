"""Background alert delivery with retry and backoff.

The dispatcher knows nothing about the database: a store object supplies rules and channels
and records each delivery attempt.
"""
from __future__ import annotations

import heapq
import itertools
import logging
import threading
import time
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .channels import ChannelError, make_channel
from .rules import Rule, matches

log = logging.getLogger("alerts")


class AlertStore(Protocol):
    def rules(self) -> list[Rule]: ...
    def channel(self, channel_id: int) -> dict | None: ...              # {type, config, name}
    def create_record(self, *, ts: float, event_type: str, channel_id: int, message: str,
                      payload: dict) -> int: ...
    def update_record(self, record_id: int, *, status: str, error: str | None, attempts: int) -> None: ...
    def get_record(self, record_id: int) -> dict | None: ...           # {channel_id, message, payload}
    def image_for(self, payload: dict) -> bytes | None: ...


@dataclass(order=True)
class _Job:
    due: float
    seq: int
    record_id: int = field(compare=False)
    channel_id: int = field(compare=False)
    text: str = field(compare=False)
    payload: dict = field(compare=False)
    attempt: int = field(compare=False, default=0)


class AlertDispatcher:
    def __init__(self, store: AlertStore, caption: Callable[[dict], str],
                 backoff: tuple[float, ...] = (2.0, 10.0, 30.0), synchronous: bool = False):
        self.store = store
        self.caption = caption
        self.backoff = backoff
        self.synchronous = synchronous
        self._heap: list[_Job] = []
        self._seq = itertools.count()
        self._cv = threading.Condition()
        self._stop = False
        self._thread: threading.Thread | None = None

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> None:
        if self.synchronous or self._thread:
            return
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="alerts", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        with self._cv:
            self._stop = True
            self._cv.notify_all()
        if self._thread:
            self._thread.join(timeout=3)
            self._thread = None

    # ---------------------------------------------------------------- entry points
    def handle_event(self, event: dict, only_rules: list[Rule] | None = None) -> list[int]:
        """Match the event against rules and queue one delivery per channel. Returns record ids."""
        ids: list[int] = []
        rules = only_rules if only_rules is not None else self.store.rules()
        channels: set[int] = set()
        for r in rules:
            if matches(r, event):
                channels.update(r.channel_ids)
        if not channels:
            return ids
        text = self.caption(event)
        for cid in sorted(channels):
            if self.store.channel(cid) is None:
                continue
            rid = self.store.create_record(ts=event.get("ts") or time.time(), event_type=event.get("type", ""),
                                           channel_id=cid, message=text, payload=event)
            ids.append(rid)
            self._enqueue(_Job(time.time(), next(self._seq), rid, cid, text, event))
        return ids

    def retry(self, record_id: int) -> bool:
        rec = self.store.get_record(record_id)
        if rec is None:
            return False
        self.store.update_record(record_id, status="pending", error=None, attempts=int(rec.get("attempts") or 0))
        self._enqueue(_Job(time.time(), next(self._seq), record_id, rec["channel_id"], rec["message"],
                           rec.get("payload") or {}, attempt=0))
        return True

    def test(self, channel_id: int, text: str) -> tuple[bool, str | None]:
        ch = self.store.channel(channel_id)
        if ch is None:
            return False, "channel not found"
        try:
            make_channel(ch["type"], ch.get("config") or {}).send(text, {"type": "test", "text": text})
            return True, None
        except ChannelError as e:
            return False, str(e)
        except Exception as e:  # noqa: BLE001 - report anything to the operator
            return False, f"{e.__class__.__name__}: {e}"

    # ---------------------------------------------------------------- internals
    def _enqueue(self, job: _Job) -> None:
        if self.synchronous:
            self._deliver(job)
            return
        with self._cv:
            heapq.heappush(self._heap, job)
            self._cv.notify()

    def _run(self) -> None:
        while True:
            with self._cv:
                while not self._stop and (not self._heap or self._heap[0].due > time.time()):
                    wait = None if not self._heap else max(0.05, self._heap[0].due - time.time())
                    self._cv.wait(timeout=wait)
                if self._stop:
                    return
                job = heapq.heappop(self._heap)
            self._deliver(job)

    def _deliver(self, job: _Job) -> None:
        ch = self.store.channel(job.channel_id)
        attempts = job.attempt + 1
        if ch is None:
            self.store.update_record(job.record_id, status="failed", error="channel deleted", attempts=attempts)
            return
        try:
            image = self.store.image_for(job.payload) if ch["type"] == "telegram" else None
            make_channel(ch["type"], ch.get("config") or {}).send(job.text, job.payload, image)
        except Exception as e:  # noqa: BLE001
            err = str(e) if isinstance(e, ChannelError) else f"{e.__class__.__name__}: {e}"
            if job.attempt < len(self.backoff) and not self.synchronous:
                self.store.update_record(job.record_id, status="pending", error=err, attempts=attempts)
                job.attempt += 1
                job.due = time.time() + self.backoff[job.attempt - 1]
                job.seq = next(self._seq)
                with self._cv:
                    heapq.heappush(self._heap, job)
                    self._cv.notify()
            else:
                log.warning("alert %s to channel %s failed: %s", job.record_id, job.channel_id, err)
                self.store.update_record(job.record_id, status="failed", error=err, attempts=attempts)
            return
        self.store.update_record(job.record_id, status="sent", error=None, attempts=attempts)
