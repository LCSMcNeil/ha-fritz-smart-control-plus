"""One confirmed operation per request. No background activation."""

from dataclasses import dataclass
from urllib.parse import quote

from . import api
from .plan import DAYS, Plan

ROOT = "configuration/templates"
OVERVIEW = "overview/templates"
TEMP = "thermostatTemperature"
TIME = "thermostatTimetable"


class TemplateError(api.Problem):
    def __init__(self, field):
        self.field = field
        super().__init__("unsafe_template")


def ensure(ok, field="template"):
    if not ok:
        raise TemplateError(field)


def valid_id(uid):
    ensure(isinstance(uid, str) and uid and uid not in (".", ".."))
    return quote(uid, safe="")


def catalog(cfg):
    with api.session(cfg) as call:
        return catalog_from(call)


def catalog_from(call):
    return {
        row["UID"]: row["name"]
        for row in call(OVERVIEW)
        if row.get("template", {}).get("memberType") == "thermostat"
        and not row["template"].get("isAutoCreated", False)
        and not row.get("scenario")
    }


def targets(call, ids):
    ensure(isinstance(ids, list) and ids and len(set(ids)) == len(ids))
    rows = call("overview/units")
    ensure(len({u["UID"] for u in rows}) == len(rows), "members")
    available = {u["UID"]: u["name"] for u in rows if api.eligible(u)}
    if any(uid not in available for uid in ids):
        raise api.Problem("changed")
    return {uid: available[uid] for uid in ids}


@dataclass(frozen=True)
class Snapshot:
    raw: dict
    rooms: dict
    mode: str
    value: float | None
    times: dict | None
    before: dict

    @property
    def uid(self):
        return self.raw["UID"]

    @property
    def name(self):
        return self.raw["name"]


def read(call, uid):
    raw = call(ROOT + "/" + valid_id(uid))
    ensure(
        raw["UID"] == uid and not raw.get("scenario") and raw.get("delayTime", 0) == 0,
        "UID / scenario / delayTime",
    )
    t = raw["template"]
    ensure(
        t.get("memberType") == "thermostat" and t.get("isAutoCreated") is False,
        "memberType / isAutoCreated",
    )
    ensure(
        set(t)
        <= {"memberUnitUids", "memberType", "isAutoCreated", "timer", "interfaces"},
        "template.keys",
    )
    rooms = targets(call, t["memberUnitUids"])
    interfaces = t.get("interfaces", {})
    ensure(isinstance(interfaces, dict), "interfaces")
    # Firmware may include empty objects for inactive interfaces.
    interfaces = {key: value for key, value in interfaces.items() if value != {}}
    ensure(raw.get("applyType") in ([TIME], [TEMP]), "applyType")
    timer = t.get("timer", {})
    before = {}
    if raw["applyType"] == [TIME] and not interfaces:
        times = None
        for key in rooms:
            unit = call("configuration/units/" + valid_id(key))
            ensure(
                api.eligible(unit) and unit["UID"] == key and unit["name"] == rooms[key]
            )
            current = Plan.read(unit)
            before[key] = current
            proposed = Plan.from_timer(timer, current.reduced, current.comfort)
            times = {day: proposed.fields()[day] for day in DAYS}
        return Snapshot(raw, rooms, "weekly", None, times, before)
    ensure(
        raw["applyType"] == [TEMP]
        and not timer
        and set(interfaces) == {"thermostatInterface"},
        "timer / interfaces",
    )
    h = interfaces["thermostatInterface"]
    ensure(
        set(h) == {"mode", "setPointTemperature"}
        and h["mode"] == "setPointTemperature",
        "thermostatInterface.mode / keys",
    )
    spec = h["setPointTemperature"]
    mode = spec["mode"]
    ensure(mode in ("temperature", "comfort", "reduced"), "setPointTemperature.mode")
    value = spec.get("celsius")
    if mode == "temperature":
        ensure(
            set(spec) == {"mode", "celsius"} and valid_temp(value),
            "setPointTemperature.celsius",
        )
    else:
        ensure(set(spec) == {"mode"}, "setPointTemperature.keys")
    return Snapshot(raw, rooms, mode, value, None, before)


def inspect_template(cfg, uid):
    with api.session(cfg) as call:
        return read(call, uid)


def valid_temp(value):
    return (
        type(value) in (float, int) and 8 <= value <= 28 and value * 2 == int(value * 2)
    )


def fixed_body(name, rooms, temp):
    ensure(
        name.strip() == name
        and 1 <= len(name) <= 39
        and len(name.encode()) <= 79
        and name.isprintable()
    )
    ensure(rooms and valid_temp(temp))
    return {
        "name": name,
        "template": {
            "memberType": "thermostat",
            "memberUnitUids": list(rooms),
            "interfaces": {
                "thermostatInterface": {
                    "mode": "setPointTemperature",
                    "setPointTemperature": {"mode": "temperature", "celsius": temp},
                }
            },
        },
    }


def commit(cfg, previous, draft):
    """None draft means apply. A nonempty draft only writes a stored template."""
    with api.session(cfg) as call:
        if previous is not None and read(call, previous.uid) != previous:
            raise api.Problem("changed")
        if draft is None:
            ensure(previous is not None)
            path = OVERVIEW + "/" + valid_id(previous.uid)
            try:
                call(path, {"triggerEvent": True}, post=True)
            except api.ERRORS:
                raise api.Problem("verification") from None
            return
        name, rooms, value = draft
        body = fixed_body(name, rooms, value)
        if targets(call, list(rooms)) != rooms:
            raise api.Problem("changed")
        if any(
            x["name"].casefold() == name.casefold()
            and (previous is None or x["UID"] != previous.uid)
            for x in call(OVERVIEW)
        ):
            raise api.Problem("duplicate")
        if previous:
            ensure(previous.mode == "temperature")
            body["UID"] = previous.uid
            del body["template"]["memberType"]
        try:
            if previous:
                uid = previous.uid
                call(ROOT + "/" + valid_id(uid), body)
            else:
                uid = call(ROOT, body, post=True)["UID"]
            saved = read(call, uid)
            if (
                saved.name,
                saved.rooms,
                saved.value,
            ) != draft or saved.mode != "temperature":
                raise api.Problem("verification")
        except api.ERRORS:
            raise api.Problem("verification") from None
