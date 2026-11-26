"""URL templates for common camera brands. Shape matches GET /api/cameras/presets."""
from __future__ import annotations

from urllib.parse import quote

_FIELDS = ["ip", "port", "username", "password", "channel"]

PRESETS: list[dict] = [
    {"key": "hikvision", "label": "Hikvision",
     "url_template": "rtsp://{username}:{password}@{ip}:{port}/Streaming/Channels/{channel}01",
     "sub_template": "rtsp://{username}:{password}@{ip}:{port}/Streaming/Channels/{channel}02",
     "snapshot_template": "http://{ip}/ISAPI/Streaming/channels/{channel}01/picture",
     "fields": _FIELDS, "defaults": {"port": 554, "username": "admin", "channel": 1}},
    {"key": "dahua", "label": "Dahua",
     "url_template": "rtsp://{username}:{password}@{ip}:{port}/cam/realmonitor?channel={channel}&subtype=0",
     "sub_template": "rtsp://{username}:{password}@{ip}:{port}/cam/realmonitor?channel={channel}&subtype=1",
     "snapshot_template": "http://{ip}/cgi-bin/snapshot.cgi?channel={channel}",
     "fields": _FIELDS, "defaults": {"port": 554, "username": "admin", "channel": 1}},
    {"key": "uniview", "label": "Uniview",
     "url_template": "rtsp://{username}:{password}@{ip}:{port}/unicast/c{channel}/s0/live",
     "sub_template": "rtsp://{username}:{password}@{ip}:{port}/unicast/c{channel}/s1/live",
     "snapshot_template": "http://{ip}/images/snapshot.jpg",
     "fields": _FIELDS, "defaults": {"port": 554, "username": "admin", "channel": 1}},
    {"key": "ezviz", "label": "Ezviz",
     # Ezviz uses user "admin" and the 6-letter verification code on the camera label as the password
     "url_template": "rtsp://{username}:{password}@{ip}:{port}/h264/ch{channel}/main/av_stream",
     "sub_template": "rtsp://{username}:{password}@{ip}:{port}/h264/ch{channel}/sub/av_stream",
     "snapshot_template": None,
     "fields": _FIELDS, "defaults": {"port": 554, "username": "admin", "channel": 1}},
]
_BY_KEY = {p["key"]: p for p in PRESETS}


def list_presets() -> list[dict]:
    """The API shape: [{key, label, url_template, fields}] (+ extra informational keys)."""
    return [dict(p) for p in PRESETS]


def build_url(key: str, ip: str, port: int | str | None = None, username: str = "", password: str = "",
              channel: int | str | None = None, substream: bool = False) -> str:
    p = _BY_KEY.get((key or "").lower())
    if p is None:
        raise KeyError(f"unknown preset {key!r}")
    d = p["defaults"]
    tpl = p["sub_template"] if substream else p["url_template"]
    url = tpl.format(ip=ip, port=port or d["port"], username=quote(username or d["username"], safe=""),
                     password=quote(password or "", safe=""), channel=channel or d["channel"])
    if not password and not username:
        url = url.replace(f"{quote(d['username'], safe='')}:@", "")
    return url.replace(":@", "@")
