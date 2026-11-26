"""Delivery channels. Each `send` raises ChannelError on failure; the dispatcher retries."""
from __future__ import annotations

import json
from typing import Protocol

import requests


class ChannelError(Exception):
    pass


class Channel(Protocol):
    def send(self, text: str, payload: dict, image: bytes | None = None) -> None: ...


class TelegramChannel:
    API = "https://api.telegram.org"

    def __init__(self, config: dict, timeout: float = 10.0):
        self.token = str(config.get("bot_token") or "").strip()
        self.chat_id = str(config.get("chat_id") or "").strip()
        self.timeout = timeout
        if not self.token or not self.chat_id:
            raise ChannelError("telegram needs bot_token and chat_id")

    def send(self, text: str, payload: dict, image: bytes | None = None) -> None:
        base = f"{self.API}/bot{self.token}"
        try:
            if image:
                r = requests.post(f"{base}/sendPhoto", data={"chat_id": self.chat_id, "caption": text[:1024]},
                                  files={"photo": ("snapshot.jpg", image, "image/jpeg")}, timeout=self.timeout)
            else:
                r = requests.post(f"{base}/sendMessage", json={"chat_id": self.chat_id, "text": text[:4096]},
                                  timeout=self.timeout)
        except requests.RequestException as e:
            raise ChannelError(f"telegram unreachable: {e.__class__.__name__}") from e
        if r.status_code != 200:
            try:
                desc = r.json().get("description", r.text)
            except ValueError:
                desc = r.text
            raise ChannelError(f"telegram {r.status_code}: {str(desc)[:200]}")


class WebhookChannel:
    def __init__(self, config: dict, timeout: float = 10.0):
        self.url = str(config.get("url") or "").strip()
        self.secret = str(config.get("secret") or "")
        self.timeout = timeout
        if not self.url.startswith(("http://", "https://")):
            raise ChannelError("webhook needs an http(s) url")

    def send(self, text: str, payload: dict, image: bytes | None = None) -> None:
        headers = {"Content-Type": "application/json"}
        if self.secret:
            headers["X-Webhook-Secret"] = self.secret
        body = dict(payload)
        body["text"] = text
        try:
            r = requests.post(self.url, data=json.dumps(body, ensure_ascii=False).encode(), headers=headers,
                              timeout=self.timeout)
        except requests.RequestException as e:
            raise ChannelError(f"webhook unreachable: {e.__class__.__name__}") from e
        if not 200 <= r.status_code < 300:
            raise ChannelError(f"webhook answered {r.status_code}")


class MqttChannel:
    def __init__(self, config: dict, timeout: float = 8.0):
        self.host = str(config.get("host") or "").strip()
        self.port = int(config.get("port") or 1883)
        self.topic = str(config.get("topic") or "cctv/events").strip()
        self.username = str(config.get("username") or "") or None
        self.password = str(config.get("password") or "") or None
        self.timeout = timeout
        if not self.host:
            raise ChannelError("mqtt needs a host")

    def send(self, text: str, payload: dict, image: bytes | None = None) -> None:
        import paho.mqtt.publish as publish

        body = dict(payload)
        body["text"] = text
        auth = {"username": self.username, "password": self.password} if self.username else None
        try:
            publish.single(self.topic, json.dumps(body, ensure_ascii=False), qos=1, hostname=self.host,
                           port=self.port, auth=auth, keepalive=int(self.timeout) + 2)
        except Exception as e:  # paho raises socket errors and its own exceptions
            raise ChannelError(f"mqtt {self.host}:{self.port}: {e}") from e


_TYPES = {"telegram": TelegramChannel, "webhook": WebhookChannel, "mqtt": MqttChannel}


def make_channel(kind: str, config: dict) -> Channel:
    cls = _TYPES.get(kind)
    if cls is None:
        raise ChannelError(f"unknown channel type {kind!r}")
    return cls(config or {})
