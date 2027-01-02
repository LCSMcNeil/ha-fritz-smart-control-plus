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
# FRITZ!OS can return this placeholder when no holiday has been configured.
# It is a read format only. Never accept it as a draft or send it to the box.
EMPTY_HOLIDAY = {"periods": [], "temperature": {"mode": "unknown"}}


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


def sensor_info(offset, rows, uid):
    """Describe an unresolved external source without making it selectable."""
    if not isinstance(offset, dict) or offset.get("sensorMode") != "external":
        return None
    key = offset.get("externalSensorUid")
    available = offset.get("externalAvailableSensors")
    if not isinstance(key, str) or not key.strip() or key == uid:
        return {"reason": "missing"}
    if not windows.ids(available) or key in available:
        return {"reason": "invalid"}
    info = {"reason": "unlisted"}
    matches = [r for r in rows if r.get("UID") == key]
    if len(matches) == 1 and matches[0].get("isGroupUnit") is False:
        name = matches[0].get("name")
        label = windows.normalized(name)
        if label and sum(windows.normalized(r.get("name")) == label for r in rows) == 1:
            info["name"] = name
    return info


@dataclass
class Snapshot:
    uid: str
    name: str
    guard: dict
    choices: list
    current: dict
    reason: str
    sensor_info: dict | None = None

    @property
    def ready(self):
        return not self.reason

    def comparison_guard(self):
        # Keep the original snapshot intact for diagnostics. Never sort other lists.
        return {
            **self.guard,
            "windowOpenMode": windows.comparable_mode(self.guard["windowOpenMode"]),
        }

    def revision(self):
        return windows.revision(
            [self.uid, self.name, self.comparison_guard(), self.choices, self.ready]
        )

    def source_revision(self):
        """Order-sensitive reference for diagnosing differences from 0.9.11."""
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
            "sensorInfo": self.sensor_info,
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
    info = None
    try:
        choices, sensor = sensors(h.get("temperatureOffset"), rows, uid)
    except api.Problem:
        info = sensor_info(h.get("temperatureOffset"), rows, uid)
    summer = h.get("summerPeriod")
    holiday = h.get("holidayPeriods")
    if holiday == EMPTY_HOLIDAY and h.get("isHolidayActive") is False:
        holiday = {"periods": []}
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
    return Snapshot(uid, name, guard, choices, current, reason, info)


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
                {k: v for k, v in snapshot.comparison_guard().items() if k not in ignore},
            ]
        )

    if unchanged(new) != unchanged(old):
        raise api.Problem("verification")
    if kind == "boost":
        value = new.current[kind]
        return value["enabled"] is True and value["endTime"] == sent["endTime"]
    if (
        kind == "holiday"
        and expected["periods"] == []
        and new.guard["holidayPeriods"] == EMPTY_HOLIDAY
    ):
        return new.current[kind] == {"periods": []}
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
