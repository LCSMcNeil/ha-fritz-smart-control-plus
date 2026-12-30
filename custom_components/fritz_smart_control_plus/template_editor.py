"""Edit one stored template, never activate it or write to a unit."""

import hashlib
import json
from copy import deepcopy

from . import api, templates
from .plan import DAYS, Plan

ON_OFF = "thermostatOnOff"


def signature(raw, rooms):
    return hashlib.sha256(
        json.dumps([raw, rooms], sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def editable(raw, rooms):
    """Narrower than a generic template PUT. Preserve any companion mode verbatim."""
    check = templates.ensure
    t = raw["template"]
    check(raw.get("delayTime", 0) == 0 and not raw.get("scenario"))
    check(t.get("isAutoCreated") is False and t["memberType"] == "thermostat")
    check(
        set(t)
        <= {"memberUnitUids", "memberType", "isAutoCreated", "timer", "interfaces"}
    )
    check(
        rooms
        and all(isinstance(n, str) and n for n in rooms.values())
        and len(set(rooms.values())) == len(rooms)
    )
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
    # A weekly edit targets the timer only. The companion payload is
    # read-only, included in the revision and compared in full after PUT.
    # This never grants permission to apply a mixed template.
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
        # Neither the interface nor any of its fields is in the timer PUT.
        holidays = h.get("holidayPeriods")
        check(holidays is None or isinstance(holidays, dict), "periods")
        if ON_OFF in actions:
            check(
                h.get("mode") in ("summerPeriod", "summerAndHolidayPeriods")
                and isinstance(h.get("summerPeriod"), dict),
                "summer",
            )
    p = Plan.from_timer(t["timer"], 8, 28).fields()
    return {d: p[d] for d in DAYS}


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
            parsed = Plan.parse(dict(draft, reduced=8, comfort=28)).fields()
            if any(parsed[k] != draft[k] for k in DAYS):
                raise ValueError
        except api.ERRORS:
            raise api.Problem("invalid") from None
    return fields, (revision, draft)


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
            t["timer"]["weekly"] = Plan.parse(
                dict(draft, reduced=8, comfort=28)
            ).events()
            patch = {"timer": {"timerMode": "weekly", "weekly": t["timer"]["weekly"]}}
        try:
            call(
                templates.ROOT + "/" + templates.valid_id(uid),
                {"UID": uid, "template": patch},
            )
            saved, names, after = inspect(call, uid)
            if saved != expected or names != rooms or after != draft:
                raise api.Problem("verification")
        except api.ERRORS:
            raise api.Problem("verification") from None
