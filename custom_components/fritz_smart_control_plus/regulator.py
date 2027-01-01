"""One reviewed change to a single thermostat, with router-side timers only."""

import itertools
import time
from dataclasses import dataclass

from . import api, controls, templates, windows

KEYS = {
    "sensor": "temperatureOffset",
    "summer": "summerPeriod",
    "holiday": "holidayPeriods",
    "boost": "boost",
}
DAY = 1440
YEAR = 366 * DAY


def require(condition):
    if not condition:
        raise api.Problem("invalid")


def degrees(value, low=8, high=28):
    return type(value) in (float, int) and low <= value <= high and value * 2 % 1 == 0


def span(start, end, step):
    require(
        all(type(x) is int and 0 <= x < YEAR and x % step == 0 for x in (start, end))
    )
    require(start != end)
    # End dates are inclusive. Also reserve the end day for cross-mode checks.
    last = (end // DAY + 1) * DAY
    if end < start:
        require(start // DAY != end // DAY)
        return [(start, YEAR), (0, last)]
    return [(start, last)]


def validate_periods(summer, holiday):
    intervals = []
    require(isinstance(summer, dict) and type(summer.get("enabled")) is bool)
    if summer["enabled"]:
        require(set(summer) == {"enabled", "startTime", "endTime"})
        intervals.extend(span(summer["startTime"], summer["endTime"], DAY))
    else:
        require(set(summer) == {"enabled"})
    require(isinstance(holiday, dict) and set(holiday) <= {"periods", "temperature"})
    periods = holiday.get("periods")
    require(isinstance(periods, list) and len(periods) <= 4)
    if periods or "temperature" in holiday:
        t = holiday.get("temperature")
        require(
            isinstance(t, dict)
            and set(t) == {"mode", "celsius"}
            and t["mode"] == "temperature"
            and degrees(t["celsius"])
        )
    for p in periods:
        require(
            isinstance(p, dict)
            and set(p) <= {"startTime", "endTime", "deleteAfterEndActive"}
            and p.get("deleteAfterEndActive", False) is False
        )
        intervals.extend(span(p.get("startTime"), p.get("endTime"), 60))
    intervals.sort()
    require(all(a[1] <= b[0] for a, b in itertools.pairwise(intervals)))


def sensors(offset, rows, uid):
    require(
        isinstance(offset, dict)
        and set(offset)
        <= {
            "sensorMode",
            "externalAvailableSensors",
            "internalOffset",
            "externalSensorUid",
        }
    )
    available = offset.get("externalAvailableSensors", [])
    require(windows.ids(available) and uid not in available)
    choices = []
    seen = set()
    for key in sorted(available):
        matches = [r for r in rows if r.get("UID") == key]
        require(len(matches) == 1)
        row = matches[0]
        label = windows.normalized(row.get("name"))
        require(
            label
            and label not in seen
            and row.get("isConnected") is True
            and row.get("isGroupUnit") is False
        )
        seen.add(label)
        choices.append((key, row["name"]))
    mode = offset.get("sensorMode")
    if mode == "internal":
        require(degrees(offset.get("internalOffset"), -5, 5))
        value = {"mode": mode, "offset": offset["internalOffset"]}
    else:
        require(mode == "external" and offset.get("externalSensorUid") in available)
        value = {
            "mode": mode,
            "index": sorted(available).index(offset["externalSensorUid"]),
        }
    return choices, value


def format_info(value, key="", depth=0):
    if depth > 4:
        return "nested"
    if isinstance(value, dict):
        allowed = {
            "enabled",
            "startTime",
            "endTime",
            "temperature",
            "periods",
            "deleteAfterEndActive",
            "mode",
            "celsius",
            "sensorMode",
            "internalOffset",
            "externalSensorUid",
            "externalAvailableSensors",
            "active",
            "isActive",
            "id",
            "index",
            "offset",
            "valid",
            "year",
        }
        return {
            k: format_info(v, k, depth + 1) for k, v in value.items() if k in allowed
        } | {"extra": len(set(value) - allowed)}
    if isinstance(value, list):
        if key == "externalAvailableSensors":
            return len(value)
        return [format_info(v, key, depth + 1) for v in value[:5]]
    if key in ("mode", "sensorMode") and value in (
        "temperature",
        "external",
        "internal",
        "off",
        "on",
        "unknown",
    ):
        return value
    if isinstance(value, bool) or value is None:
        return value
    if type(value) in (float, int):
        if key in ("internalOffset", "celsius") and -10 <= value <= 40:
            return value
        if key in ("startTime", "endTime"):
            return [
                type(value).__name__,
                value == 0,
                0 <= value < YEAR,
                value % DAY == 0,
                value % 60 == 0,
            ]
    return type(value).__name__


def analyse(h, rows, uid):
    info = {
        k: format_info(h.get(k))
        for k in ("summerPeriod", "holidayPeriods", "temperatureOffset")
    }
    off = h.get("temperatureOffset")
    if isinstance(off, dict):
        keys = off.get("externalAvailableSensors", [])
        if windows.ids(keys):
            info["self"] = uid in keys
            info["selected"] = off.get("externalSensorUid") in keys
            matched = [r for r in rows if r.get("UID") in keys]
            info["counts"] = [
                len(matched),
                len({r.get("UID") for r in matched}),
                len({windows.normalized(r.get("name")) for r in matched}),
                sum(not windows.normalized(r.get("name")) for r in matched),
                sum(r.get("isConnected") is not True for r in matched),
                sum(r.get("isGroupUnit") is not False for r in matched),
            ]
    return info


@dataclass
class Snapshot:
    uid: str
    name: str
    guard: dict
    choices: list
    current: dict
    reason: str
    format: dict

    @property
    def ready(self):
        return not self.reason

    def revision(self):
        return windows.revision(
            [self.uid, self.name, self.guard, self.choices, self.ready]
        )

    def public(self):
        return {
            "revision": self.revision(),
            "ready": self.ready,
            "reason": self.reason,
            "choices": [n for _, n in self.choices],
            "current": self.current,
            "format": self.format,
        }


def read(call, uid, name):
    path = "configuration/units/" + templates.valid_id(uid)
    rows = call("overview/units")
    matched = [r for r in rows if r.get("UID") == uid]
    unit = call(path)
    label = windows.normalized(name)
    if (
        len(matched) != 1
        or not label
        or sum(
            api.eligible(r) and windows.normalized(r.get("name")) == label for r in rows
        )
        != 1
        or any(
            not api.eligible(r) or (r.get("UID"), r.get("name")) != (uid, name)
            for r in (unit, matched[0])
        )
    ):
        raise api.Problem("changed")
    h = unit["interfaces"]["thermostatInterface"]
    choices, sensor = [], None
    try:
        choices, sensor = sensors(h.get("temperatureOffset"), rows, uid)
    except api.Problem:
        pass
    summer = h.get("summerPeriod")
    holiday = h.get("holidayPeriods")
    try:
        validate_periods(summer, holiday)
    except api.Problem:
        summer = holiday = None
    boost = h.get("boost") or {}
    reason = ""
    if h.get("lockedDeviceApiEnabled") is True:
        reason = "locked"
    elif boost.get("enabled") is True:
        reason = "boost"
    elif h.get("windowOpenMode", {}).get("enabled") is True:
        reason = "window"
    elif h.get("isHolidayActive") is True:
        reason = "holiday"
    elif h.get("isSummertimeActive") is True:
        reason = "summer"
    elif h.get("temperatureRangeLock", {}).get("temperatureLockEnabled") is True:
        reason = "range"
    elif (
        not controls.ready(h)
        or not degrees(h["setPointTemperature"].get("celsius"))
        or h.get("temperatureRangeLock", {}).get("temperatureLockEnabled", False)
        is not False
        or set(boost) - {"enabled", "endTime"}
        or (
            boost.get("endTime") is not None
            and (type(boost["endTime"]) is not int or boost["endTime"] < -1)
        )
    ):
        reason = "state"
    # Don't bind tickets to volatile telemetry such as the measured temperature.
    guard = {
        k: h.get(k)
        for k in (
            *KEYS.values(),
            "windowOpenMode",
            "adaptiveHeatingModeEnabled",
            "lockedDeviceLocalEnabled",
            "lockedDeviceApiEnabled",
            "temperatureRangeLock",
            "comfortTemperature",
            "reducedTemperature",
            "state",
            "thermostatState",
            "isHolidayActive",
            "isSummertimeActive",
            "setPointTemperature",
        )
    }
    guard["timer"] = unit.get("timer")
    current = {
        "sensor": sensor,
        "summer": summer,
        "holiday": holiday,
        "boost": {"enabled": boost.get("enabled"), "endTime": boost.get("endTime")},
    }
    return Snapshot(uid, name, guard, choices, current, reason, analyse(h, rows, uid))


def inspect(cfg, uid, name):
    with api.session(cfg) as call:
        return read(call, uid, name).public()


def patch(old, draft):
    require(isinstance(draft, dict) and len(draft) == 1)
    kind, value = next(iter(draft.items()))
    require(kind in KEYS and isinstance(value, dict) and old.current[kind] is not None)
    if kind == "boost":
        require(
            set(value) == {"minutes"}
            and type(value["minutes"]) is int
            and value["minutes"] in controls.MINUTES
        )
        return {"enabled": True, "endTime": int(time.time()) + value["minutes"] * 60}
    require(value != old.current[kind])
    if kind == "sensor":
        if value.get("mode") == "internal":
            require(
                set(value) == {"mode", "offset"} and degrees(value["offset"], -5, 5)
            )
            return {"sensorMode": "internal", "internalOffset": value["offset"]}
        index = value.get("index")
        require(
            set(value) == {"mode", "index"}
            and value["mode"] == "external"
            and type(index) is int
            and 0 <= index < len(old.choices)
        )
        return {"sensorMode": "external", "externalSensorUid": old.choices[index][0]}
    updated = old.current | draft
    validate_periods(updated["summer"], updated["holiday"])
    if kind == "holiday":
        require("temperature" in value or "temperature" not in old.current[kind])
        if not value["periods"]:
            require(
                old.current[kind]["periods"]
                and value.get("temperature") == old.current[kind].get("temperature")
            )
    return value


def prepare(cfg, uid, name, revision, draft):
    with api.session(cfg) as call:
        old = read(call, uid, name)
    if not old.ready or old.revision() != revision:
        raise api.Problem("changed")
    patch(old, draft)
    return old, draft


def verify(old, new, kind, expected, sent):
    ignore = {KEYS[kind]}
    if kind == "boost":
        ignore.add("setPointTemperature")
    if kind in ("summer", "holiday"):
        state = "isSummertimeActive" if kind == "summer" else "isHolidayActive"
        if new.guard[state] is True:
            ignore.update((state, "setPointTemperature"))

    def unchanged(snapshot):
        return windows.revision(
            [
                snapshot.choices,
                {k: v for k, v in snapshot.guard.items() if k not in ignore},
            ]
        )

    if unchanged(new) != unchanged(old):
        raise api.Problem("verification")
    if kind == "boost":
        value = new.current[kind]
        return value["enabled"] is True and value["endTime"] == sent["endTime"]
    return new.current[kind] == expected


def save(cfg, old, draft):
    with api.session(cfg) as call:
        fresh = read(call, old.uid, old.name)
        if not fresh.ready or old.revision() != fresh.revision():
            raise api.Problem("changed")
        kind = next(iter(draft))
        sent = patch(fresh, draft)
        path = "configuration/units/" + templates.valid_id(old.uid)
        try:
            call(path, {"interfaces": {"thermostatInterface": {KEYS[kind]: sent}}})
            for delay in (0, 0.6, 1.2):
                if delay:
                    time.sleep(delay)
                after = read(call, old.uid, old.name)
                if verify(old, after, kind, draft[kind], sent):
                    return after.public()
                if after.revision() != old.revision():
                    break
        except api.ERRORS:
            raise api.Problem("verification") from None
        raise api.Problem("verification")
