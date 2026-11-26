"""ONVIF camera discovery with WS-Discovery over UDP multicast. Standard library only."""
from __future__ import annotations

import re
import socket
import struct
import time
import uuid
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

MCAST_ADDR = ("239.255.255.250", 3702)

_PROBE = """<?xml version="1.0" encoding="UTF-8"?>
<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope"
 xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing"
 xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"
 xmlns:dn="http://www.onvif.org/ver10/network/wsdl">
 <e:Header>
  <w:MessageID>uuid:{msg_id}</w:MessageID>
  <w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>
  <w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action>
 </e:Header>
 <e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body>
</e:Envelope>"""


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def parse_probe_match(xml: bytes | str, sender_ip: str | None = None) -> list[dict]:
    """Parse one ProbeMatches reply into [{ip, xaddr, manufacturer?, model?, name?}]."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return []
    out = []
    for el in root.iter():
        if _local(el.tag) != "ProbeMatch":
            continue
        xaddrs, scopes = "", ""
        for ch in el.iter():
            n = _local(ch.tag)
            if n == "XAddrs" and ch.text:
                xaddrs = ch.text.strip()
            elif n == "Scopes" and ch.text:
                scopes = ch.text.strip()
        addrs = xaddrs.split()
        # prefer an IPv4 address
        xaddr = next((a for a in addrs if re.match(r"https?://\d+\.\d+\.\d+\.\d+", a)), addrs[0] if addrs else "")
        ip = urlsplit(xaddr).hostname if xaddr else sender_ip
        item = {"ip": ip or sender_ip or "", "xaddr": xaddr}
        for sc in scopes.split():
            m = re.match(r"onvif://www\.onvif\.org/(\w+)/(.+)", sc)
            if not m:
                continue
            key, val = m.group(1).lower(), unquote(m.group(2)).replace("_", " ")
            if key in ("mfr", "manufacturer"):
                item["manufacturer"] = val
            elif key == "hardware":
                item["model"] = val
            elif key == "name":
                item["name"] = val
        if "manufacturer" not in item and "name" in item:
            item["manufacturer"] = item["name"].split()[0]
        out.append(item)
    return out


def discover(timeout: float = 3.0, interface_ip: str | None = None) -> list[dict]:
    """Send a WS-Discovery Probe and collect replies for `timeout` seconds."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    found: dict[str, dict] = {}
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, struct.pack("b", 2))
        if interface_ip:
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(interface_ip))
        sock.bind(("", 0))
        msg = _PROBE.format(msg_id=uuid.uuid4()).encode()
        for _ in range(2):  # UDP is lossy: send twice
            try:
                sock.sendto(msg, MCAST_ADDR)
            except OSError:
                return []
        end = time.time() + timeout
        while True:
            left = end - time.time()
            if left <= 0:
                break
            sock.settimeout(left)
            try:
                data, addr = sock.recvfrom(65535)
            except (socket.timeout, OSError):
                break
            for item in parse_probe_match(data, addr[0]):
                key = item["xaddr"] or item["ip"]
                found.setdefault(key, item)
    finally:
        sock.close()
    return sorted(found.values(), key=lambda d: tuple(int(x) if x.isdigit() else 0 for x in d["ip"].split(".")))
