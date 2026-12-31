"""On-demand outlet snapshots and single-use, narrowly scoped updates."""

import json
from math import isfinite
from time import sleep

from . import api, templates, windows

EMPTY = {
    "astronomic": {"sunrise": {"enabled": False}, "sunset": {"enabled": False}},
    "calendar": {"name": ""},
    "daily": {},
    "random": {},
    "rhytmic": {},
    "once": {},
    "weekly": [],
    "countdown": {},
}

RECHECK_DELAYS = (0.4, 1, 2, 3)


def timer_info(data):
    """Report only known field names and modes, never raw values or identifiers."""
    if data is None:
        return {"status": "missing"}
    if not isinstance(data, dict):
        return {"status": "invalid"}
    mode = data.get("timerMode")
    if mode not in (*EMPTY, "disabled"):
        return {"status": "unsupported" if mode else "invalid"}
    if mode not in ("disabled", "weekly", "countdown"):
        return {"status": "unsupported", "mode": mode}
    extra = []
    for key in data:
        if key in ("timerMode", mode):
            continue
        try:
            timer({"timerMode": "disabled", key: data[key]}, reading=True)
        except api.Problem:
            extra.append(key if key in EMPTY else "other")
    return {
        "status": "additional" if extra else "invalid",
        "mode": mode,
        "fields": sorted(set(extra)),
    }


def single(u):
    return (
        u.get("unitType") == "avmPlugSocket"
        and u.get("isGroupUnit") is False
        and u.get("groupUid") in (None, "")
    )


def catalog(cfg):
    with api.session(cfg) as call:
        return {
            u["UID"]: u["name"]
            for u in call("overview/units")
            if single(u) and windows.normalized(u.get("name"))
        }


def require(ok):
    if not ok:
        raise api.Problem("invalid")


def timer(data, *, reading=False):
    """Accept only pure switching schedules. Preserve other modes in the box."""
    require(isinstance(data, dict))
    mode = data.get("timerMode")
    require(mode in ("disabled", "countdown", "weekly"))
    result = {"timerMode": mode}
    for key, value in data.items():
        if key == "timerMode" or (mode != "disabled" and key == mode):
            continue
        require(reading and key in EMPTY)
        if key != "weekly" and value == {}:
            continue
        # Reject numeric 0 instead of False, even in nested disabled fields.
        require(
            json.dumps(value, sort_keys=True) == json.dumps(EMPTY[key], sort_keys=True)
        )
    if mode == "countdown":
        c = data.get(mode)
        require(isinstance(c, dict) and set(c) == {"time", "mode"})
        require(
            c["mode"] in ("turnOff", "turnOn")
            and type(c["time"]) is int
            and 1 <= c["time"] <= 60000
        )
        result[mode] = dict(c)
    if mode == "weekly":
        events = data.get(mode)
        require(isinstance(events, list) and 2 <= len(events) <= 10080)
        for event in events:
            require(isinstance(event, dict) and set(event) == {"time", "onOff"})
            require(
                type(event["time"]) is int
                and 0 <= event["time"] < 10080
                and type(event["onOff"]) is bool
            )
        ordered = sorted(events, key=lambda e: e["time"])
        for i, event in enumerate(ordered):
            previous = ordered[i - 1]
            require(
                event["time"] != previous["time"]
                and event["onOff"] != previous["onOff"]
            )
        result[mode] = [dict(e) for e in ordered]
    return result


def scale(value, divisor=1000):
    if type(value) is int and 0 <= value < 2**53:
        return value / divisor
    return None


def history(stats):
    output = {}
    if isinstance(stats, dict):
        for key, periods in (
            ("powers", ("hour",)),
            ("energies", ("day", "week", "month")),
        ):
            rows = stats.get(key)
            if not isinstance(rows, list):
                continue
            for row in rows:
                if (
                    not isinstance(row, dict)
                    or row.get("statisticsState") != "valid"
                    or row.get("period") not in periods
                ):
                    continue
                interval, values = row.get("interval"), row.get("values")
                if (
                    type(interval) is int
                    and interval > 0
                    and isinstance(values, list)
                    and 0 < len(values) <= 4096
                ):
                    series = [scale(v) for v in reversed(values)]
                    if any(v is not None for v in series):
                        output[row["period"]] = {"interval": interval, "values": series}
    return output


def automatic(relay):
    source = relay.get("autoTurnOff", relay.get("standbyAutoTurnOff"))
    if not isinstance(source, dict):
        return None
    if source.get("enabled") is False:
        return {"enabled": False}
    kind = source.get("type") if "autoTurnOff" in relay else "standby"
    seconds = source.get("duration")
    threshold = scale(source.get("powerThreshold"), 100)
    if (
        source.get("enabled") is True
        and kind in ("standby", "overload")
        and threshold is not None
        and type(seconds) is int
        and seconds >= 20
        and seconds % 10 == 0
    ):
        return {"enabled": True, "type": kind, "seconds": seconds, "watts": threshold}
    return None


LOCK_FIELDS = {"local": "lockedDeviceLocalEnabled", "api": "lockedDeviceApiEnabled"}


def lock_state(relay, status):
    """Treat missing configuration or contradictory lock reports as unknown."""
    result = {}
    for key, field in LOCK_FIELDS.items():
        value = relay.get(field)
        alias = "isLockedDevice" + key.capitalize()
        if type(value) is not bool or any(
            report.get(k, value) is not value
            for report in (relay, status)
            for k in (field, alias)
        ):
            return None
        result[key] = value
    return result


def read(call, uid, name):
    path = "configuration/units/" + templates.valid_id(uid)
    overview = call("overview/units")
    matches = [r for r in overview if r.get("UID") == uid]
    if len(matches) != 1 or not single(matches[0]) or matches[0].get("name") != name:
        raise api.Problem("changed")
    if matches[0].get("isConnected") is not True:
        return {"reason": "offline", "active": None, "timer": None, "history": {}}
    unit = call(path)
    if not single(unit) or (unit.get("UID"), unit.get("name")) != (uid, name):
        raise api.Problem("changed")
    if unit.get("isConnected") is not True:
        return {"reason": "offline", "active": None, "timer": None, "history": {}}
    interfaces = unit["interfaces"]
    relay = interfaces.get("onOffInterface") or {}
    active = relay.get("active")
    status = (matches[0].get("interfaces") or {}).get("onOffInterface", {})
    locks = lock_state(relay, status)
    reason = ""
    if (
        relay.get("state") != "valid"
        or relay.get("outletState") != "valid"
        or type(active) is not bool
        or status.get("active", active) is not active
        or status.get("state", "valid") != "valid"
        or status.get("outletState", "valid") != "valid"
    ):
        reason, active = "state", None
    elif (
        not windows.normalized(name)
        or sum(
            windows.normalized(r.get("name")) == windows.normalized(name)
            for r in overview
        )
        != 1
    ):
        reason = "names"
    elif (
        relay.get("lockedDeviceApiEnabled") is not False
        or relay.get("isLockedDeviceApi", False) is not False
        or status.get("isLockedDeviceApi", False) is not False
        or status.get("lockedDeviceApiEnabled", False) is not False
    ):
        reason = "locked"
    try:
        schedule = timer(unit.get("timer"), reading=True)
    except api.Problem:
        schedule = None
    meter = interfaces.get("multimeterInterface") or {}
    temp = interfaces.get("temperatureInterface") or {}
    celsius = temp.get("celsius")
    guard = [uid, name, relay, unit.get("timer")]
    unchanged = {
        k: v
        for k, v in relay.items()
        if k not in (*LOCK_FIELDS.values(), "isLockedDeviceApi", "isLockedDeviceLocal")
    }
    return {
        "reason": reason,
        "active": active,
        "timer": schedule,
        "timerInfo": timer_info(unit.get("timer")) if schedule is None else None,
        "revision": windows.revision(guard),
        "switchGuard": windows.revision(
            [
                uid,
                name,
                unit.get("timer"),
                locks,
                {
                    k: relay.get(k)
                    for k in (
                        *LOCK_FIELDS.values(),
                        "autoTurnOff",
                        "standbyAutoTurnOff",
                    )
                },
            ]
        ),
        "locks": locks,
        "lockGuard": windows.revision([uid, name, unchanged, unit.get("timer")]),
        "automatic": automatic(relay),
        "measurements": {
            k: scale(meter.get(k))
            for k in ("power", "energy", "voltage", "current")
            if meter.get("state") == "valid"
        },
        "temperature": celsius
        if temp.get("state") == "valid"
        and type(celsius) in (float, int)
        and isfinite(celsius)
        else None,
        "history": history(unit.get("statistics")),
    }


def inspect(cfg, uid, name):
    with api.session(cfg) as call:
        return read(call, uid, name)


def validate(snapshot, revision, draft):
    if snapshot["reason"] or snapshot["revision"] != revision:
        raise api.Problem("changed")
    if set(draft) == {"active"}:
        require(type(draft["active"]) is bool and draft["active"] != snapshot["active"])
        return dict(draft)
    require(set(draft) == {"timer"} and snapshot["timer"] is not None)
    value = timer(draft["timer"])
    require(value != snapshot["timer"])
    return {"timer": value}


def prepare(cfg, uid, name, revision, draft):
    current = inspect(cfg, uid, name)
    after = validate(current, revision, draft)
    return {"revision": revision, "before": {k: current[k] for k in after}}, after


def verify_switch(call, uid, name, before, desired):
    """Only poll reads while the relay or the two views are catching up."""
    for delay in (0, *RECHECK_DELAYS):
        if delay:
            sleep(delay)
        after = read(call, uid, name)
        if (
            after["reason"] not in ("", "state")
            or after["switchGuard"] != before["switchGuard"]
        ):
            break
        if not after["reason"] and after["active"] is desired:
            return after
    raise api.Problem("verification")


def save(cfg, uid, name, old, new):
    path = "configuration/units/" + templates.valid_id(uid)
    with api.session(cfg) as call:
        before = read(call, uid, name)
        change = validate(before, old["revision"], new)
        switching = "active" in change
        body = {"interfaces": {"onOffInterface": change}} if switching else change
        try:
            call(path, body)
            if switching:
                return verify_switch(call, uid, name, before, change["active"])
            after = read(call, uid, name)
            if (
                after["reason"]
                or any(after[k] != v for k, v in change.items())
                or after["automatic"] != before["automatic"]
                or after["locks"] != before["locks"]
            ):
                raise api.Problem("verification")
            return after
        except api.ERRORS:
            raise api.Problem("verification") from None


def validate_locks(snapshot, revision, draft):
    if (
        snapshot["reason"] not in ("", "locked")
        or snapshot.get("locks") is None
        or snapshot["revision"] != revision
    ):
        raise api.Problem("changed")
    require(
        isinstance(draft, dict)
        and set(draft) == set(LOCK_FIELDS)
        and all(type(value) is bool for value in draft.values())
        and draft != snapshot["locks"]
    )
    return dict(draft)


def prepare_locks(cfg, uid, name, revision, draft):
    snapshot = inspect(cfg, uid, name)
    desired = validate_locks(snapshot, revision, draft)
    return {
        "revision": revision,
        "before": snapshot["locks"],
        "active": snapshot["active"],
    }, desired


def save_locks(cfg, uid, name, old, new):
    """One explicit update. Never send active, timers or lock aliases."""
    path = "configuration/units/" + templates.valid_id(uid)
    with api.session(cfg) as call:
        before = read(call, uid, name)
        desired = validate_locks(before, old["revision"], new)
        patch = {
            field: desired[key]
            for key, field in LOCK_FIELDS.items()
            if desired[key] != before["locks"][key]
        }
        try:
            call(path, {"interfaces": {"onOffInterface": patch}})
            after = read(call, uid, name)
            if (
                after["reason"] not in ("", "locked")
                or after.get("locks") != desired
                or after["active"] is not before["active"]
                or after["lockGuard"] != before["lockGuard"]
            ):
                raise api.Problem("verification")
            return after
        except api.ERRORS:
            raise api.Problem("verification") from None
