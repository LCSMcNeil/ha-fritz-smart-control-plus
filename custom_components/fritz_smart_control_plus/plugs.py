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
    "rhythmic": {},
    "once": {},
    "weekly": [],
    "countdown": {},
}

RECHECK_DELAYS = (0.4, 1, 2, 3)


def rule_diagnosis(timer_data, relay, status):
    """Only expose recognised switch settings. Never return arbitrary device data."""

    def fields(obj, allowed):
        if not isinstance(obj, dict):
            return "invalid"
        result = {}
        for key, value in obj.items():
            if key not in allowed:
                result["other"] = True
            elif key == "location":
                result[key] = "present" if isinstance(value, dict) else "invalid"
            elif key in ("sunrise", "sunset"):
                result[key] = fields(value, {"enabled", "turnOn", "turnOff"})
            elif key in ("turnOn", "turnOff"):
                result[key] = fields(value, {"mode", "fixedTime", "offsetTime"})
            elif key == "availableTypes" and isinstance(value, list):
                result[key] = [
                    v if v in ("standby", "overload") else "other" for v in value[:4]
                ]
            elif key in ("type", "mode"):
                result[key] = (
                    value
                    if value
                    in ("standby", "overload", "nextSunEvent", "fixed", "offset")
                    else "other"
                )
            elif type(value) in (bool, int):
                result[key] = value
            else:
                result[key] = "invalid"
        return result

    report = {}
    if isinstance(timer_data, dict) and "astronomic" in timer_data:
        report["astronomic"] = fields(
            timer_data["astronomic"], {"sunrise", "sunset", "location"}
        )
    for label, source in (("unit", relay), ("overview", status)):
        report[label] = {
            key: fields(
                source[key],
                {"type", "availableTypes", "enabled", "duration", "powerThreshold"},
            )
            for key in ("autoTurnOff", "standbyAutoTurnOff")
            if key in source
        }
    return report


def timer_info(data):
    """Report only known field names and modes, never raw values or identifiers."""
    if data is None:
        return {"status": "missing"}
    if not isinstance(data, dict):
        return {"status": "invalid"}
    mode = data.get("timerMode")
    if mode not in (*EMPTY, "disabled"):
        return {"status": "unsupported" if mode else "invalid"}
    if mode not in ("disabled", "weekly", "countdown", "daily", "rhythmic"):
        return {"status": "unsupported", "mode": mode}
    extra = []
    for key in data:
        if key == "timerMode" or (mode != "disabled" and key == mode):
            continue
        try:
            check_inactive(key, data[key])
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
        return catalog_from(call)


def catalog_from(call):
    return {
        u["UID"]: u["name"]
        for u in call("overview/units")
        if single(u) and windows.normalized(u.get("name"))
    }


def require(ok):
    if not ok:
        raise api.Problem("invalid")


def inactive_solar(value):
    """The box can retain a location with both solar events disabled."""
    if not isinstance(value, dict) or set(value) != {"sunrise", "sunset", "location"}:
        return False
    for event in ("sunrise", "sunset"):
        row = value[event]
        if (
            not isinstance(row, dict)
            or set(row) != {"enabled"}
            or row["enabled"] is not False
        ):
            return False
    location = value["location"]
    return isinstance(location, dict) and (
        not location
        or (
            set(location) == {"latitude", "longitude"}
            and all(
                type(location[key]) in (int, float) and -bound <= location[key] <= bound
                for key, bound in (("latitude", 90), ("longitude", 180))
            )
        )
    )


def daily_schedule(daily):
    require(isinstance(daily, dict) and set(daily) == {"turnOn", "turnOff"})
    for event in daily.values():
        require(isinstance(event, dict) and set(event) == {"time"})
        require(type(event["time"]) is int and 0 <= event["time"] < 1440)
    require(daily["turnOn"] != daily["turnOff"])
    return {k: dict(v) for k, v in daily.items()}


def weekly_schedule(events):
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
    return [dict(e) for e in ordered]


def interval_schedule(rhythm):
    require(isinstance(rhythm, dict) and set(rhythm) == {"onTime", "offTime"})
    require(all(type(v) is int and 1 <= v <= 720 for v in rhythm.values()))
    return dict(rhythm)


def check_inactive(key, value):
    """Validate metadata on reads only. The revision still covers the raw timer."""
    require(key in EMPTY)
    if key == "astronomic" and inactive_solar(value):
        return
    if key != "weekly" and value == {}:
        return
    # FRITZ!OS can retain daily, weekly and interval times when switching or disabling
    # schedules. Only accept complete, independently valid inactive plans.
    if key == "daily":
        daily_schedule(value)
        return
    if key == "weekly" and value != []:
        weekly_schedule(value)
        return
    if key == "rhythmic":
        interval_schedule(value)
        return
    # Reject numeric 0 instead of False, even in nested disabled fields.
    require(json.dumps(value, sort_keys=True) == json.dumps(EMPTY[key], sort_keys=True))


def timer(data, *, reading=False):
    """Accept only pure switching schedules. Preserve other modes in the box."""
    require(isinstance(data, dict))
    mode = data.get("timerMode")
    require(mode in ("disabled", "countdown", "weekly", "daily", "rhythmic"))
    result = {"timerMode": mode}
    for key, value in data.items():
        if key == "timerMode" or (mode != "disabled" and key == mode):
            continue
        require(reading)
        check_inactive(key, value)
    if mode == "daily":
        result[mode] = daily_schedule(data.get(mode))
    if mode == "rhythmic":
        result[mode] = interval_schedule(data.get(mode))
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
        result[mode] = weekly_schedule(data.get(mode))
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


def auto_config(relay):
    """Offer edits only for an unambiguous rule reported by this outlet."""
    modern = "autoTurnOff" in relay
    field = "autoTurnOff" if modern else "standbyAutoTurnOff"
    raw = relay.get(field)
    keys = {"enabled", "powerThreshold", "duration"}
    if not isinstance(raw, dict):
        return None
    if modern:
        keys.update(("type", "availableTypes"))
    if set(raw) - keys:
        return None
    modes = raw.get("availableTypes", ["standby"])
    if (
        not isinstance(modes, list)
        or not modes
        or any(mode not in ("standby", "overload") for mode in modes)
        or len(modes) != len(set(modes))
    ):
        return None
    value = {
        "enabled": raw.get("enabled"),
        "type": raw.get("type") if modern else "standby",
        "duration": raw.get("duration"),
        "powerThreshold": raw.get("powerThreshold"),
    }
    # Some devices omit both limits when off. Accept this only on reads.
    # A new rule still has to supply both validated integer values.
    if (
        modern
        and set(raw) == {"enabled", "type", "availableTypes"}
        and raw["enabled"] is False
        and raw["type"] in modes
    ):
        value = {"enabled": False, "type": raw["type"]}
    elif not valid_auto(value, modes):
        return None
    if modern and "standbyAutoTurnOff" in relay:
        legacy = relay["standbyAutoTurnOff"]
        if not isinstance(legacy, dict):
            return None
        if legacy.get("enabled") is not (
            value["enabled"] and value["type"] == "standby"
        ):
            return None
        if set(legacy) == {"enabled"}:
            if legacy["enabled"] is not False:
                return None
        else:
            if (
                not valid_auto({**legacy, "type": "standby"}, ["standby"])
                or "type" in legacy
            ):
                return None
            if value["type"] == "standby" and any(
                legacy[k] != value.get(k) for k in ("duration", "powerThreshold")
            ):
                return None
    return {"field": field, "modes": modes, "value": value}


def valid_auto(value, modes):
    return (
        isinstance(value, dict)
        and set(value) == {"enabled", "type", "duration", "powerThreshold"}
        and type(value["enabled"]) is bool
        and value["type"] in modes
        and type(value["duration"]) is int
        and 20 <= value["duration"] <= 2**31 - 1
        and value["duration"] % 10 == 0
        and type(value["powerThreshold"]) is int
        and 10 <= value["powerThreshold"] <= 368000
    )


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
    auto = auto_config(relay)
    if any(
        field in status and status[field] != relay.get(field)
        for field in ("autoTurnOff", "standbyAutoTurnOff")
    ):
        auto = None
    unchanged = {
        k: v
        for k, v in relay.items()
        if k not in (*LOCK_FIELDS.values(), "isLockedDeviceApi", "isLockedDeviceLocal")
    }
    raw_timer = unit.get("timer")
    solar = raw_timer.get("astronomic") if isinstance(raw_timer, dict) else None
    return {
        "reason": reason,
        "active": active,
        "timer": schedule,
        "retainedPlans": [
            key for key in ("daily", "weekly", "rhythmic")
            if schedule is not None and key != schedule["timerMode"] and raw_timer.get(key)
        ],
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
        "autoConfig": auto,
        "diagnosis": rule_diagnosis(unit.get("timer"), relay, status)
        if schedule is None or auto is None
        else None,
        "autoGuard": windows.revision(
            [
                uid,
                name,
                unit.get("timer"),
                locks,
                {
                    k: v
                    for k, v in relay.items()
                    if k not in ("autoTurnOff", "standbyAutoTurnOff")
                },
            ]
        ),
        "timerGuard": windows.revision(
            [
                uid,
                name,
                locks,
                {k: v for k, v in relay.items() if k != "active"},
                solar["location"]
                if inactive_solar(solar) and solar["location"]
                else None,
            ]
        ),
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
    require(isinstance(draft, dict))
    if set(draft) == {"autoRule"}:
        config = snapshot.get("autoConfig")
        desired = draft["autoRule"]
        require(config is not None and snapshot["locks"] is not None)
        require(valid_auto(desired, config["modes"]) and desired != config["value"])
        if not desired["enabled"]:
            require(desired == dict(config["value"], enabled=False))
        return {"autoRule": dict(desired)}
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
    if "autoRule" in after:
        return {
            "revision": revision,
            "before": {"autoRule": current["autoConfig"]["value"]},
        }, after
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
        if "autoRule" in change:
            field = before["autoConfig"]["field"]
            rule = dict(change["autoRule"])
            if field == "standbyAutoTurnOff":
                rule.pop("type")
            body = {"interfaces": {"onOffInterface": {field: rule}}}
        try:
            call(path, body)
            if switching:
                return verify_switch(call, uid, name, before, change["active"])
            after = read(call, uid, name)
            if after["reason"]:
                raise api.Problem("verification")
            if "autoRule" in change:
                requested = change["autoRule"]
                expected = dict(before["autoConfig"], value=requested)
                accepted = [expected]
                if requested["enabled"] is False:
                    accepted.append(
                        dict(
                            expected,
                            value={"enabled": False, "type": requested["type"]},
                        )
                    )
                if (
                    after["autoGuard"] != before["autoGuard"]
                    or after["autoConfig"] not in accepted
                ):
                    raise api.Problem("verification")
            elif (
                after["timer"] != change["timer"]
                or after["timerGuard"] != before["timerGuard"]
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
