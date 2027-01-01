"""Reviewed creation and renaming of stored heating templates only."""

from copy import deepcopy
from time import sleep

from . import api, windows
from . import template_editor as editor
from . import templates as t
from .plan import DAYS, Plan


def require(ok, code="invalid"):
    if not ok:
        raise api.Problem(code)


def source(call, uid, name):
    """Read both sections from one consistent unit response."""
    unit = call("configuration/units/" + t.valid_id(uid))
    plan = api.read_plan(lambda _: unit, uid, name).fields()
    summer = unit["interfaces"]["thermostatInterface"].get("summerPeriod")
    require(isinstance(summer, dict), "unsupported")
    fields = {d: plan[d] for d in DAYS}
    fields.update(summerStart="", summerEnd="")
    if summer.get("enabled") is True:
        require(
            set(summer) == {"enabled", "startTime", "endTime"}
            and summer["startTime"] != summer["endTime"],
            "unsupported",
        )
        fields.update(
            summerStart=editor.calendar_day(summer["startTime"]),
            summerEnd=editor.calendar_day(summer["endTime"]),
        )
    else:
        require(
            summer == {"enabled": False} and summer["enabled"] is False, "unsupported"
        )
    return {"fields": fields, "revision": editor.signature([uid, name, plan], summer)}


def read_source(cfg, uid, name):
    with api.session(cfg) as call:
        return source(call, uid, name)


def weekly(fields, include_summer):
    require(set(fields) == set(DAYS) | {"summerStart", "summerEnd"})
    require(all(isinstance(x, str) and len(x) <= 90 for x in fields.values()))
    try:
        p = Plan.parse(dict(fields, reduced=8, comfort=28))
        require(all(p.fields()[k] == fields[k] for k in DAYS))
    except api.ERRORS:
        raise api.Problem("invalid") from None
    data = {"timer": {"timerMode": "weekly", "weekly": p.events()}}
    if include_summer:
        summer = (
            editor.summer_patch(fields)
            if fields["summerStart"] or fields["summerEnd"]
            else {"enabled": False}
        )
        data["interfaces"] = {
            "thermostatInterface": {"mode": "summerPeriod", "summerPeriod": summer}
        }
    return data


def catalog(call):
    rows = call(t.OVERVIEW)
    require(
        windows.ids([r["UID"] for r in rows])
        and all(windows.normalized(r["name"]) for r in rows),
        "changed",
    )
    return {r["UID"]: r["name"] for r in rows}


def check_name(name, existing):
    key = windows.normalized(name)
    require(
        key
        and name.strip() == name
        and name.isprintable()
        and len(name) <= 39
        and len(name.encode()) <= 79,
        "bad_name",
    )
    require(
        all(key != windows.normalized(other) for other in existing.values()),
        "duplicate",
    )


def inspect(call, uid, name, revision, draft):
    """Rebuild from trusted source data. Never forward a user-supplied payload."""
    existing = catalog(call)
    title = draft.get("title")
    check_name(title, existing)
    kind = draft.get("kind")
    original = None
    if kind in ("copy", "rename"):
        require(set(draft) == {"kind", "title"})
        original, rooms, fields = editor.inspect(call, uid)
        require(
            existing.get(uid) == name == original["name"]
            and editor.signature(original, rooms) == revision,
            "changed",
        )
        season = editor.ON_OFF in original["applyType"]
    elif kind == "week":
        require(set(draft) == {"kind", "title", "fields"})
        require(source(call, uid, name)["revision"] == revision, "changed")
        rooms = t.targets(call, [uid])
        require(rooms == {uid: name}, "changed")
        fields = draft["fields"]
        require(isinstance(fields, dict) and "temperature" not in fields)
        season = True
    else:
        require(
            kind == "fixed" and set(draft) == {"kind", "title", "rooms", "temperature"}
        )
        selected = draft["rooms"]
        require(isinstance(selected, dict) and selected and windows.ids(list(selected)))
        rooms = t.targets(call, list(selected))
        require(
            rooms == selected and (uid, name) == next(iter(rooms.items())), "changed"
        )
        fields = {"temperature": draft["temperature"]}
        season = False
    names = {windows.normalized(n) for n in rooms.values()}
    require("" not in names and len(names) == len(rooms), "changed")
    if "temperature" in fields:
        require(t.valid_temp(fields["temperature"]))
        body = t.fixed_body(title, rooms, fields["temperature"])
        actions = [t.TEMP]
    else:
        body = {
            "name": title,
            "template": {
                "memberType": "thermostat",
                "memberUnitUids": list(rooms),
                **weekly(fields, season),
            },
        }
        actions = [t.TIME] + ([editor.ON_OFF] if season else [])
    if kind == "rename":
        body = {"UID": uid, "name": title}
    preview = {
        "kind": kind,
        "title": title,
        "rooms": list(rooms.values()),
        "fields": fields,
        "summerAction": season,
    }
    return preview, body, rooms, sorted(actions), original, existing


def prepare(cfg, uid, name, revision, draft):
    args = (uid, name, revision, deepcopy(draft))
    with api.session(cfg) as call:
        state = inspect(call, *args)
    return state[0], (args, editor.signature(state, {}))


def save(cfg, change):
    args, signature = change
    with api.session(cfg) as call:
        fresh = inspect(call, *args)
        require(editor.signature(fresh, {}) == signature, "changed")
        preview, body, rooms, actions, original, existing = fresh
        uid = args[0]
        rename = preview["kind"] == "rename"
        try:
            if rename:
                call(t.ROOT + "/" + t.valid_id(uid), body)
            else:
                uid = call(t.ROOT, body, post=True)["UID"]
                t.valid_id(uid)
                require(uid not in existing)
            expected = existing | {uid: preview["title"]}
            for delay in (0, 0.4, 1):
                if delay:
                    sleep(delay)
                after = catalog(call)
                if after == existing:
                    continue
                require(after == expected)
                raw, names, fields = editor.inspect(call, uid)
                if rename and raw == original:
                    continue
                require(
                    raw["name"] == preview["title"]
                    and names == rooms
                    and fields == preview["fields"]
                    and sorted(raw["applyType"]) == actions
                )
                if rename:
                    require(
                        editor.signature(raw, rooms)
                        == editor.signature(
                            original | {"name": preview["title"]}, rooms
                        )
                    )
                return {"verified": True, "uid": uid}
        except api.ERRORS:
            raise api.Problem("verification") from None
        raise api.Problem("verification")
