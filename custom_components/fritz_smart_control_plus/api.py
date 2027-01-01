"""Synchronous LAN client. Run in an executor."""

import hashlib
import http.client
import json
import re
import secrets
import ssl
import time
import urllib.parse
import xml.etree.ElementTree as ET
from contextlib import contextmanager, suppress

from . import valves
from .plan import Plan, Unsupported


class Problem(Exception):
    pass


class PlanError(Problem):
    def __init__(self, field):
        self.field = field
        super().__init__("unsupported")


ERRORS = (
    Problem,
    OSError,
    http.client.HTTPException,
    ET.ParseError,
    ValueError,
    TypeError,
    KeyError,
    IndexError,
    AttributeError,
    OverflowError,
)


def connect(host, port, pin=None):
    # Explicit certificate pin checked on every socket before transmitting data.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    c = http.client.HTTPSConnection(host, port, context=ctx, timeout=15)
    c.connect()
    got = hashlib.sha256(c.sock.getpeercert(binary_form=True)).hexdigest()
    if pin is None:
        c.close()
        return got
    if not pin or not secrets.compare_digest(pin, got):
        c.close()
        raise Problem("certificate_changed")
    c.auto_open = 0
    return c


@contextmanager
def session(cfg, *, diagnostics=False):
    def request(path, data=None, sid=None, *, post=False):
        headers = {"Connection": "close"}
        method = "GET"
        if sid:
            headers["Authorization"] = "AVM-SID " + sid
        if data is not None:
            if sid:
                method = "POST" if post else "PUT"
                headers["Content-Type"] = "application/json"
                data = json.dumps(data).encode()
            else:
                method = "POST"
                headers["Content-Type"] = "application/x-www-form-urlencoded"
                data = urllib.parse.urlencode(data).encode()
        c = connect(cfg["host"], cfg["port"], cfg["pin"])
        try:
            c.request(method, path, data, headers)
            res = c.getresponse()
            if res.status != 200:
                raise Problem("access" if res.status in (401, 403) else "connection")
            return res.read(2097152)
        finally:
            c.close()

    url = "/login_sid.lua?version=2"
    doc = ET.fromstring(request(url))
    if int(doc.findtext("BlockTime", "0")):
        raise Problem("login_blocked")
    parts = doc.findtext("Challenge", "").split("$")
    if len(parts) != 5 or parts[0] != "2":
        raise Problem("unsupported_login")
    _, n, salt, n2, salt2 = parts
    key = cfg["password"].encode()
    for count, value in [(n, salt), (n2, salt2)]:
        if not 0 < int(count) <= 2000000:
            raise Problem("invalid_challenge")
        key = hashlib.pbkdf2_hmac("sha256", key, bytes.fromhex(value), int(count))
    auth = ET.fromstring(
        request(url, {"username": cfg["user"], "response": salt2 + "$" + key.hex()})
    )
    sid = auth.findtext("SID", "")
    if not re.fullmatch("[0-9a-fA-F]{16}", sid) or not int(sid, 16):
        raise Problem("login_failed")

    def call(path, body=None, *, post=False):
        raw = request("/api/v0/smarthome/" + path, body, sid, post=post)
        if body is None or (post and path == "configuration/templates"):
            return json.loads(raw)

    try:

        def collect():
            units = valves.inventory(call("overview/units"))
            if not units:
                return {}
            boundary = secrets.token_hex(18)
            body = (
                "".join(
                    f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'
                    for k, v in (("sid", sid), ("SupportData", ""))
                )
                + f"--{boundary}--\r\n"
            )
            c = connect(cfg["host"], cfg["port"], cfg["pin"])
            try:
                c.sock.settimeout(240)
                deadline = time.monotonic() + 300
                c.request(
                    "POST",
                    "/cgi-bin/firmwarecfg",
                    body.encode(),
                    {
                        "Content-Type": "multipart/form-data; boundary=" + boundary,
                        "Connection": "close",
                    },
                )
                response = c.getresponse()
                if response.status != 200:
                    raise Problem("export_failed")
                return valves.parse(response, units, deadline=deadline)
            finally:
                c.close()

        yield collect if diagnostics else call
    finally:
        with suppress(Exception):
            request(url, {"sid": sid, "logout": "1"})


def eligible(u):
    return (
        u.get("unitType") == "avmThermostat"
        and u.get("isConnected") is True
        and u.get("isGroupUnit") is False
        and not u.get("groupUid")
    )


def devices(cfg):
    with session(cfg) as call:
        return devices_from(call)


def devices_from(call):
    return {u["UID"]: u["name"] for u in call("overview/units") if eligible(u)}


def read_plan(call, uid, name):
    path = "configuration/units/" + urllib.parse.quote(uid, safe="")
    u = call(path)
    if not eligible(u) or u["UID"] != uid or u["name"] != name:
        raise Problem("changed")
    try:
        return Plan.read(u)
    except Unsupported as exc:
        raise PlanError(str(exc)) from None
    except KeyError as exc:
        raise PlanError("missing " + str(exc.args[0])) from None
    except (TypeError, ValueError, IndexError):
        raise PlanError("weekly / interfaces") from None


def transact(cfg, uid, name, old=None, new=None):
    path = "configuration/units/" + urllib.parse.quote(uid, safe="")
    with session(cfg) as call:
        current = read_plan(call, uid, name)
        if new is None:
            return current
        if current != old or current == new:
            raise Problem("changed")
        try:
            call(path, current.patch(new))
            if read_plan(call, uid, name) != new:
                raise Problem("verification")
        except ERRORS:
            raise Problem("verification") from None
        return new


def read_valves(cfg):
    with session(cfg, diagnostics=True) as collect:
        return collect()
