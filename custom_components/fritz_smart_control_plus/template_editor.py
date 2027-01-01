"""Edit one stored template, never activate it or write to a unit."""

import hashlib
import http.client
import json
from copy import deepcopy
from datetime import date, timedelta
from time import sleep

from . import api, templates, windows
from .plan import DAYS, Plan

ON_OFF = "thermostatOnOff"


def calendar_day(value):
    templates.ensure(type(value) is int and 0 <= value <= 525600 and value % 1440 == 0)
    return (date(2000, 1, 1) + timedelta(days=value // 1440)).strftime("%d.%m.")


def summer_patch(draft):
    try:
        values = []
        for key in ("summerStart", "summerEnd"):
            day, month, end = draft[key].split(".")
            minutes = (date(2000, int(month), int(day)) - date(2000, 1, 1)).days * 1440
            if end or calendar_day(minutes) != draft[key]:
                raise ValueError
            values.append(minutes)
        if values[0] == values[1]:
            raise ValueError
        return {"enabled": True, "startTime": values[0], "endTime": values[1]}
    except api.ERRORS:
        raise api.Problem("invalid") from None


def signature(raw, rooms):
    return hashlib.sha256(
        json.dumps([raw, rooms], sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def editable(raw, rooms):
    """Narrower than a generic template PUT. Preserve any companion mode verbatim."""
    check = templates.ensure
    t = raw["template"]
    check(
        type(raw.get("delayTime", 0)) is int
        and raw.get("delayTime", 0) == 0
        and not raw.get("scenario")
    )
    check(t.get("isAutoCreated") is False and t["memberType"] == "thermostat")
    check(
        set(t)
        <= {"memberUnitUids", "memberType", "isAutoCreated", "timer", "interfaces"}
    )
    labels = {windows.normalized(n) for n in rooms.values()}
    check(rooms and "" not in labels and len(labels) == len(rooms), "members")
    actions = raw["applyType"]
    check(isinstance(actions, list))
    interfaces = {k: v for k, v in t.get("interfaces", {}).items() if v != {}}
    check(
        set(interfaces) <= {"thermostatInterface"}
        or all(v is None or k == "thermostatInterface" for k, v in interfaces.items()),
        "interfaces",
    )
    h = interfaces.get("thermostatInterface") or {}
    check(isinstance(h, dict))
    if actions == [templates.TEMP]:
        check(
            not t.get("timer")
            and set(h) == {"mode", "setPointTemperature"}
            and h["mode"] == "setPointTemperature"
        )
        spec = h["setPointTemperature"]
        check(
            set(spec) == {"mode", "celsius"}
            and spec["mode"] == "temperature"
            and templates.valid_temp(spec["celsius"])
        )
        return {"temperature": spec["celsius"]}
    check(
        actions == [templates.TIME]
        or (len(actions) == 2 and set(actions) == {templates.TIME, ON_OFF})
    )
    # Only the actions listed by the box may be reconstructed on PUT.
    if h:
        check(
            h.get("mode")
            in (
                "summerPeriod",
                "summerAndHolidayPeriods",
                "setPointTemperature",
                "holidayPeriods",
                "unknown",
                None,
            ),
            "mode",
        )
        # The box can return holiday parameters even with no holiday action.
        # Never submit holiday settings for an inactive holiday action.
        holidays = h.get("holidayPeriods")
        check(holidays is None or isinstance(holidays, dict), "periods")
        if ON_OFF in actions:
            check(
                h.get("mode") in ("summerPeriod", "summerAndHolidayPeriods")
                and isinstance(h.get("summerPeriod"), dict),
                "summer",
            )
    p = Plan.from_timer(t["timer"], 8, 28).fields()
    fields = {d: p[d] for d in DAYS}
    summer = h.get("summerPeriod") or {}
    if ON_OFF in actions:
        check(type(summer.get("enabled")) is bool, "summer")
        if summer["enabled"]:
            check(summer.get("startTime") != summer.get("endTime"), "summer")
            fields.update(
                summerStart=calendar_day(summer.get("startTime")),
                summerEnd=calendar_day(summer.get("endTime")),
            )
            return fields
    fields.update(summerStart="", summerEnd="")
    return fields


def inspect(call, uid):
    raw = call(templates.ROOT + "/" + templates.valid_id(uid))
    templates.ensure(raw["UID"] == uid)
    rooms = templates.targets(call, raw["template"]["memberUnitUids"])
    return raw, rooms, editable(raw, rooms)


def prepare(cfg, uid, name, base, draft, revision):
    with api.session(cfg) as call:
        raw, rooms, fields = inspect(call, uid)
    if raw["name"] != name or signature(raw, rooms) != revision or base != fields:
        raise api.Problem("changed")
    if set(fields) != set(draft) or draft == fields:
        raise api.Problem("invalid")
    if "temperature" in fields:
        if not templates.valid_temp(draft["temperature"]):
            raise api.Problem("invalid")
    else:
        try:
            if any(not isinstance(v, str) or len(v) > 90 for v in draft.values()):
                raise ValueError
            if any(fields[k] != draft[k] for k in ("summerStart", "summerEnd")):
                summer_patch(draft)
            parsed = Plan.parse(dict(draft, reduced=8, comfort=28)).fields()
            if any(parsed[k] != draft[k] for k in DAYS):
                raise ValueError
        except api.ERRORS:
            raise api.Problem("invalid") from None
    return fields, (revision, draft)


def comparable(raw):
    """Normalize equivalent forms only after validating the readback."""
    value = deepcopy(raw)
    actions = value["applyType"]
    actions.sort()
    t = value["template"]
    t["memberUnitUids"].sort()
    if templates.TIME in actions:
        # Plan.from_timer validates all events. The caller compares every day.
        t.pop("timer")
        interfaces = t.get("interfaces") or {}
        h = interfaces.get("thermostatInterface") or {}
        holidays = h.get("holidayPeriods")
        if (
            isinstance(holidays, dict)
            and holidays.get("periods", []) == []
            and set(holidays) <= {"periods", "temperature"}
        ):
            h.pop("holidayPeriods")
        if (
            ON_OFF in actions
            and h.get("mode") == "summerAndHolidayPeriods"
            and "holidayPeriods" not in h
        ):
            h["mode"] = "summerPeriod"
        if h == {"mode": "unknown"}:
            h.clear()
        t["interfaces"] = {
            k: v for k, v in interfaces.items() if v is not None and v != {}
        }
    return value


def save(cfg, uid, base, change):
    revision, draft = change
    with api.session(cfg) as call:
        raw, rooms, fields = inspect(call, uid)
        if signature(raw, rooms) != revision or fields != base:
            raise api.Problem("changed")
        expected = deepcopy(raw)
        t = expected["template"]
        if "temperature" in draft:
            t["interfaces"]["thermostatInterface"]["setPointTemperature"]["celsius"] = (
                draft["temperature"]
            )
            patch = {"interfaces": t["interfaces"]}
        else:
            # The box derives applyType from the submitted sections. Omitting
            # one of them can silently remove that action from the template.
            t["timer"]["weekly"] = Plan.parse(
                dict(draft, reduced=8, comfort=28)
            ).events()
            patch = {"timer": {"timerMode": "weekly", "weekly": t["timer"]["weekly"]}}
            changed = any(fields[k] != draft[k] for k in ("summerStart", "summerEnd"))
            if changed or ON_OFF in expected["applyType"]:
                summer = (
                    summer_patch(draft) if draft["summerStart"] else {"enabled": False}
                )
                h = t.setdefault("interfaces", {}).setdefault("thermostatInterface", {})
                if not isinstance(h, dict):
                    raise api.Problem("invalid")
                if changed:
                    h["summerPeriod"] = summer
                if ON_OFF not in expected["applyType"]:
                    expected["applyType"] = [ON_OFF, templates.TIME]
                    h["mode"] = "summerPeriod"
                patch["interfaces"] = {
                    "thermostatInterface": {
                        "mode": "summerPeriod",
                        "summerPeriod": summer,
                    }
                }
        try:
            call(
                templates.ROOT + "/" + templates.valid_id(uid),
                {"UID": uid, "template": patch},
            )
            # Never repeat a PUT. Retry only a stale snapshot or a transport error.
            for delay in (0, 0.4, 1.0):
                if delay:
                    sleep(delay)
                try:
                    saved, names, after = inspect(call, uid)
                except (OSError, http.client.HTTPException):
                    continue
                if saved == raw and names == rooms:
                    continue
                if (
                    names == rooms
                    and after == draft
                    and comparable(saved) == comparable(expected)
                ):
                    return
                break
            raise api.Problem("verification")
        except api.ERRORS:
            raise api.Problem("verification") from None
