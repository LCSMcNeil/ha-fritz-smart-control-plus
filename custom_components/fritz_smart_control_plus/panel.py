"""Admin-only local panel. No background writes."""

import http.client
import secrets
from contextlib import suppress
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from time import monotonic, sleep

import voluptuous as vol
from homeassistant.components import panel_custom
from homeassistant.components import websocket_api as ws
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState

from . import (
    DOMAIN,
    Runtime,
    api,
    firmware,
    plugs,
    regulator,
    template_editor,
    template_manager,
    templates,
    windows,
)
from .plan import DAYS, Plan

URL = "/fritz-smart-control-plus/0.9.12/panel.js"
PENDING = f"{DOMAIN}_reviews"


async def register(hass):
    await hass.http.async_register_static_paths(
        [StaticPathConfig(URL, str(Path(__file__).with_name("panel.js")), False)]
    )
    hass.data[PENDING] = {}
    ws.async_register_command(hass, command)
    ws.async_register_command(hass, lock_command)
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path="fritz-heizplan",
        webcomponent_name="fritz-heat-week",
        module_url=URL,
        sidebar_title="Smart Control+",
        sidebar_icon="mdi:home-automation",
        require_admin=True,
        embed_iframe=False,
    )


def summer_period(h):
    """FRITZ!OS numbers days from Jan 1 of a leap year, including Feb 29."""
    if h.get("mode") not in ("summerPeriod", "summerAndHolidayPeriods"):
        return None
    data = h.get("summerPeriod")
    if not isinstance(data, dict):
        return None
    if data.get("enabled") is False:
        return "Aus"
    bounds = [data.get(k) for k in ("startTime", "endTime")]
    if bounds[0] == bounds[1]:
        return None
    if data.get("enabled") is not True or not all(
        type(v) is int and 0 <= v <= 525600 and v % 1440 == 0 for v in bounds
    ):
        return None
    return " bis ".join(
        (date(2000, 1, 1) + timedelta(days=v // 1440)).strftime("%d.%m.")
        for v in bounds
    )


def current_presets(unit):
    """Return only explicit temperature presets, never values from the name."""
    h = (unit.get("interfaces") or {}).get("thermostatInterface") or {}
    result = {}
    for key in ("comfort", "reduced"):
        spec = h.get(key + "Temperature") or {}
        if not isinstance(spec, dict):
            continue
        value = spec.get("celsius")
        if spec.get("mode") == "temperature" and templates.valid_temp(value):
            result[key] = value
    return result


def preview(cfg, uid):
    """Only return display data. Unknown template actions remain locked."""
    with api.session(cfg) as call:
        return preview_from(call, uid)


def preview_from(call, uid):
    raw = call(templates.ROOT + "/" + templates.valid_id(uid))
    t = raw["template"]
    if (
        raw["UID"] != uid
        or t.get("memberType") != "thermostat"
        or t.get("isAutoCreated") is not False
        or raw.get("scenario")
    ):
        raise api.Problem("unsafe_template")
    rows = call("overview/units")
    units = {r["UID"]: r for r in rows}
    templates.ensure(len(units) == len(rows), "members")
    names = {k: r["name"] for k, r in units.items()}
    rooms = [names.get(k, "Unbekannter Regler") for k in t["memberUnitUids"]]
    result = {
        "name": raw["name"],
        "rooms": rooms,
        "presets": [current_presets(units.get(k, {})) for k in t["memberUnitUids"]],
        "delay": raw.get("delayTime", 0)
        if type(raw.get("delayTime", 0)) is int
        else None,
        "reason": "unknown",
        "times": None,
        "setting": None,
        "limited": True,
        "actions": [],
    }
    actions = raw.get("applyType")
    if isinstance(actions, list):
        result["actions"] = [s[:48] for s in actions if isinstance(s, str)][:10]
    # Never pass the raw response, IDs, login data or executable actions through.
    h = (t.get("interfaces") or {}).get("thermostatInterface") or {}
    result["summer"] = (
        summer_period(h) if "thermostatOnOff" in result["actions"] else None
    )
    spec = h.get("setPointTemperature") or {}
    if templates.TEMP in result["actions"] and h.get("mode") == "setPointTemperature":
        if spec.get("mode") == "temperature" and templates.valid_temp(
            spec.get("celsius")
        ):
            result["setting"] = f"{spec['celsius']:g} °C"
        elif spec.get("mode") in ("reduced", "comfort"):
            result["setting"] = "Eco" if spec["mode"] == "reduced" else "Komfort"
    if templates.TIME in result["actions"] and t.get("timer"):
        try:
            # The timetable only contains labels, never infer temperatures.
            fields = Plan.from_timer(t["timer"], 8, 28).fields()
            result["times"] = {d: fields[d] for d in DAYS}
        except api.ERRORS:
            pass
    result["edit_reason"] = "members"
    try:
        members = t["memberUnitUids"]
        if (
            isinstance(members, list)
            and members
            and len(members) == len(set(members))
            and all(api.eligible(units[k]) for k in members)
        ):
            labels = {k: names[k] for k in members}
            result["edit_reason"] = "format"
            values = template_editor.editable(raw, labels)
            result["revision"] = template_editor.signature(raw, labels)
            result["editable"] = values
            result.pop("edit_reason")
    except templates.TemplateError as exc:
        if exc.field in {"members", "interfaces", "mode", "periods", "summer"}:
            result["edit_reason"] = exc.field
    except api.ERRORS:
        pass
    # A combined schedule has its own validator. The legacy configuration
    # dialog only accepts a single action and is not the panel's authority.
    if "editable" in result and template_editor.ON_OFF in result["actions"]:
        result.update(limited=False, reason=None)
        return result
    try:

        def snapshot(path):
            return (
                raw
                if path == templates.ROOT + "/" + templates.valid_id(uid)
                else call(path)
            )

        known = templates.read(snapshot, uid)
    except templates.TemplateError as exc:
        result["reason"] = {
            "template.keys": "extra",
            "thermostatInterface.mode / keys": "extra",
            "applyType": "actions",
            "timer / interfaces": "extra",
            "UID / scenario / delayTime": "delay",
        }.get(exc.field, "unknown")
        return result
    except api.Problem as exc:
        result["reason"] = "devices" if str(exc) == "changed" else "connection"
        return result
    except api.ERRORS:
        return result
    result["limited"] = False
    result["reason"] = None
    result["rooms"] = list(known.rooms.values())
    result["times"] = known.times
    return result


def activation_snapshot(call, uid, name, revision):
    """Allow only explicitly enumerated effects. Read every member before activation."""
    raw, rooms, fields = template_editor.inspect(call, uid)
    if name != raw["name"] or template_editor.signature(raw, rooms) != revision:
        raise api.Problem("changed")
    summer = None
    if template_editor.ON_OFF in raw["applyType"]:
        h = raw["template"]["interfaces"]["thermostatInterface"]
        summer = summer_period(h)
        templates.ensure(summer is not None)
    states = {}
    for member, label in rooms.items():
        u = call("configuration/units/" + templates.valid_id(member))
        if not api.eligible(u) or u["UID"] != member or u["name"] != label:
            raise api.Problem("changed")
        h = u["interfaces"]["thermostatInterface"]
        states[member] = {
            "name": label,
            "plan": Plan.read(u).fields(),
            "summer": h.get("summerPeriod"),
            "holidays": h.get("holidayPeriods"),
            "target": h.get("setPointTemperature"),
        }
    return states, fields, summer


def target_label(target):
    """Only show explicit set points and recognised presets."""
    if not isinstance(target, dict):
        return None
    mode = target.get("mode")
    if mode == "temperature" and templates.valid_temp(target.get("celsius")):
        return f"{target['celsius']:g} °C".replace(".", ",")
    if mode in ("reduced", "comfort"):
        return "Eco" if mode == "reduced" else "Komfort"
    return None


def activation_review(cfg, uid, name, revision):
    with api.session(cfg) as call:
        states, fields, summer = activation_snapshot(call, uid, name, revision)
    devices = []
    for state in states.values():
        plan = state["plan"]
        changes = [k for k in DAYS if k in fields and plan[k] != fields[k]]
        devices.append(
            {
                "name": state["name"],
                "comfort": plan["comfort"],
                "reduced": plan["reduced"],
                "changes": changes,
                "previous": {k: plan[k] for k in changes},
                "adaptive": plan["adaptive"],
                "target": target_label(state["target"])
                if "temperature" in fields
                else None,
                "summer": summer_period(
                    {"mode": "summerPeriod", "summerPeriod": state["summer"]}
                )
                if summer
                else None,
            }
        )
    return states, {"fields": fields, "summer": summer, "devices": devices}


def activation_status(after, expected, fields, summer):
    """Return stale only when every observed value is old or requested."""
    if after.keys() != expected.keys():
        return "conflict"
    stale = False
    for key, state in after.items():
        old = expected[key]
        plan = state["plan"]
        if state["holidays"] != old["holidays"] or any(
            plan[k] != old["plan"][k] for k in ("adaptive", "comfort", "reduced")
        ):
            return "conflict"
        for day in DAYS:
            if plan[day] != fields.get(day, old["plan"][day]):
                if plan[day] != old["plan"][day]:
                    return "conflict"
                stale = True
        if "temperature" in fields:
            target = state["target"] or {}
            if (
                target.get("mode") != "temperature"
                or target.get("celsius") != fields["temperature"]
            ):
                if state["target"] != old["target"]:
                    return "conflict"
                stale = True
        if summer is None:
            if state["summer"] != old["summer"]:
                return "conflict"
        elif (
            summer_period({"mode": "summerPeriod", "summerPeriod": state["summer"]})
            != summer
        ):
            if state["summer"] != old["summer"]:
                return "conflict"
            stale = True
    return "stale" if stale else "verified"


def activate(cfg, uid, name, revision, expected):
    with api.session(cfg) as call:
        states, fields, summer = activation_snapshot(call, uid, name, revision)
        if states != expected:
            raise api.Problem("changed")
        try:
            call(
                templates.OVERVIEW + "/" + templates.valid_id(uid),
                {"triggerEvent": True},
                post=True,
            )
            # Never repeat the activation, including on a failed POST.
            for delay in (0, 0.4, 1.0):
                if delay:
                    sleep(delay)
                try:
                    after, _, _ = activation_snapshot(call, uid, name, revision)
                except (OSError, http.client.HTTPException):
                    continue
                status = activation_status(after, expected, fields, summer)
                if status != "stale":
                    return status == "verified"
            return False
        except api.ERRORS:
            raise api.Problem("verification") from None


def review(cfg, uid, name, base, fields):
    old = api.transact(cfg, uid, name)
    if old.fields() != base:
        raise api.Problem("changed")
    try:
        if set(fields) != set(base) or any(
            not isinstance(fields[k], str) or len(fields[k]) > 90 for k in DAYS
        ):
            raise ValueError
        new = Plan.parse(fields)
        old.patch(new)
        if old == new:
            raise ValueError
    except (ValueError, TypeError, KeyError, AttributeError):
        raise api.Problem("invalid") from None
    return old, new


def related_views(cache, tab, uid, name):
    """Derive display fields only from this request's responses. No extra GET."""
    related = {}
    if tab != "windows":
        with suppress(*api.ERRORS):
            related["windows"] = windows.read(cache.__getitem__, uid, name).public()
    if tab != "plan":
        with suppress(*api.ERRORS):
            related["plan"] = api.read_plan(cache.__getitem__, uid, name).fields()
    if tab != "regulator":
        with suppress(*api.ERRORS):
            related["regulator"] = regulator.read(cache.__getitem__, uid, name).public()
    return related


def browse(get, tab, preferred=None):
    """Share the overview and selected unit within a single read job."""
    cache = {}

    def read(path):
        if path not in cache:
            cache[path] = get(path)
        return cache[path]

    if tab == "templates":
        items = templates.catalog_from(read)
    elif tab == "plugs":
        items = plugs.catalog_from(read)
    elif tab in ("plan", "regulator", "windows"):
        items = api.devices_from(read)
    else:
        raise api.Problem("invalid")
    uid = preferred if preferred in items else next(iter(items), None)
    response = {"list": items, "uid": uid, "item": None}
    if uid is None:
        return response
    try:
        name = items[uid]
        if tab == "templates":
            item = preview_from(read, uid)
            if item["name"] != name:
                raise api.Problem("changed")
        elif tab == "plugs":
            item = plugs.read(read, uid, name)
        elif tab == "regulator":
            item = regulator.read(read, uid, name).public()
        elif tab == "windows":
            item = windows.read(read, uid, name).public()
        else:
            item = api.read_plan(read, uid, name).fields()
    except api.ERRORS as exc:
        if isinstance(exc, api.Problem) and str(exc) == "access":
            raise
        # Keep the selector usable even if the first device is unsupported.
        reason = str(exc) if isinstance(exc, api.Problem) else "connection"
        response["error"] = (
            reason
            if reason in ("unsupported", "changed", "unsafe_template", "access")
            else "connection"
        )
    else:
        response["item"] = item
        if tab in ("plan", "windows", "regulator"):
            response["related"] = related_views(cache, tab, uid, name)
    return response


def read_once(cfg, function, *args):
    with api.session(cfg) as get:
        return function(get, *args)


def detail(get, op, uid, name, include_source=False):
    if op == "regulator_read":
        state = regulator.read(get, uid, name)
        result = state.public()
        if include_source:
            result["sourceRevision"] = state.source_revision()
        return result
    if op == "window_read":
        return windows.read(get, uid, name).public()
    if op == "plug_read":
        return plugs.read(get, uid, name)
    if op == "read":
        return api.read_plan(get, uid, name).fields()
    raise api.Problem("invalid")


async def handle(hass, user, msg):
    entries = {
        e.entry_id: e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state == ConfigEntryState.LOADED
    }
    op = msg["op"]
    entry = entries.get(msg.get("entry"))
    if op in ("routers", "open"):
        routers = {key: e.title for key, e in entries.items()}
        if op == "routers":
            return routers
        if not routers:
            return {"routers": {}, "entry": None}
        if entry is None:
            entry = next(iter(entries.values()))
    if entry is None:
        raise api.Problem("changed")
    pending = hass.data[PENDING]
    key = (user, entry.entry_id)
    lock = entry.runtime_data
    async with lock:
        if entry.state != ConfigEntryState.LOADED or entry.runtime_data is not lock:
            raise api.Problem("changed")
        cfg = entry.data
        run = hass.async_add_executor_job

        async def fetch(function, *args):
            if isinstance(lock, Runtime) and user:
                return await lock.read(hass, user, cfg, function, *args)
            return await run(read_once, cfg, function, *args)

        if op == "open":
            # Never carry a remembered device over to a different router.
            uid = msg.get("uid") if msg.get("entry") == entry.entry_id else None
            result = {"routers": routers, "entry": entry.entry_id}
            try:
                if msg["tab"] == "firmware":
                    result["view"] = await fetch(firmware.inventory_from)
                else:
                    result["view"] = await fetch(browse, msg["tab"], uid)
            except api.ERRORS as exc:
                # A failed login must not strand users with multiple boxes.
                result["error"] = (
                    "access" if isinstance(exc, api.Problem) and str(exc) == "access"
                    else "connection"
                )
            return result
        if op == "browse":
            return await fetch(browse, msg["tab"], msg.get("uid"))
        if op == "firmware":
            return await fetch(firmware.inventory_from)
        if op == "plugs":
            return await fetch(plugs.catalog_from)
        if op == "rooms":
            return await fetch(api.devices_from)
        if op == "templates":
            return await fetch(templates.catalog_from)
        if op == "template":
            return await fetch(preview_from, msg["uid"])
        if op in (
            "commit",
            "template_commit",
            "library_commit",
            "activate_commit",
            "window_commit",
            "plug_commit",
            "regulator_commit",
            "lock_commit",
        ):
            record = pending.pop(key, None)
            if not record or msg.get("confirm") is not True:
                raise api.Problem("changed")
            token, expires, origin, version, uid, name, old, new, operation = record
            if (
                op != operation
                or msg.get("ticket") != token
                or msg.get("uid", uid) != uid
                or msg.get("name", name) != name
                or monotonic() >= expires
                or lock is not origin
                or entry.modified_at != version
            ):
                raise api.Problem("changed")
            if op == "library_commit":
                if set(msg) - {"id", "type", "entry", "op", "ticket", "confirm"}:
                    raise api.Problem("invalid")
                return await run(template_manager.save, cfg, new)
            if op == "regulator_commit":
                if set(msg) - {"id", "type", "entry", "op", "ticket", "confirm"}:
                    raise api.Problem("invalid")
                return await run(regulator.save, cfg, old, new)
            if op == "lock_commit":
                if (msg.get("uid"), msg.get("name")) != (uid, name):
                    raise api.Problem("changed")
                return await run(plugs.save_locks, cfg, uid, name, old, new)
            if op == "plug_commit":
                return await run(plugs.save, cfg, uid, name, old, new)
            if op == "window_commit":
                return await run(windows.save, cfg, uid, name, old, new)
            if op == "activate_commit":
                return {"verified": await run(activate, cfg, uid, name, new, old)}
            if op == "template_commit":
                await run(template_editor.save, cfg, uid, old, new)
                return {"verified": True}
            saved = await run(api.transact, cfg, uid, name, old, new)
            return saved.fields()
        uid, name = msg["uid"], msg["name"]
        templates.valid_id(uid)
        if op == "library_source":
            return await run(template_manager.read_source, cfg, uid, name)
        if op in ("read", "regulator_read", "window_read", "plug_read"):
            return await fetch(detail, op, uid, name, msg.get("include_source", False))
        if op == "lock_read":
            snapshot = await run(plugs.inspect, cfg, uid, name)
            return {
                k: snapshot.get(k) for k in ("active", "locks", "revision", "reason")
            }
        if op == "template_compare":
            _, summary = await run(activation_review, cfg, uid, name, msg["revision"])
            return summary
        if op not in (
            "review",
            "template_review",
            "library_review",
            "activate_review",
            "window_review",
            "plug_review",
            "regulator_review",
            "lock_review",
        ):
            raise api.Problem("invalid")
        pending.pop(key, None)
        version = entry.modified_at
        if op == "library_review":
            old, new = await run(
                template_manager.prepare,
                cfg,
                uid,
                name,
                msg.get("revision"),
                msg["draft"],
            )
        elif op == "regulator_review":
            old, new = await run(
                regulator.prepare, cfg, uid, name, msg["revision"], msg["draft"]
            )
        elif op == "lock_review":
            old, new = await run(
                plugs.prepare_locks, cfg, uid, name, msg["revision"], msg["draft"]
            )
        elif op == "plug_review":
            old, new = await run(
                plugs.prepare, cfg, uid, name, msg["revision"], msg["draft"]
            )
        elif op == "window_review":
            old, new = await run(
                windows.prepare, cfg, uid, name, msg["revision"], msg["draft"]
            )
        elif op == "activate_review":
            new = msg["revision"]
            old, summary = await run(activation_review, cfg, uid, name, new)
        elif op == "template_review":
            old, new = await run(
                template_editor.prepare,
                cfg,
                uid,
                name,
                msg["base"],
                msg["draft"],
                msg["revision"],
            )
        else:
            old, new = await run(review, cfg, uid, name, msg["base"], msg["draft"])
        token = secrets.token_urlsafe(24)
        pending[key] = (
            token,
            monotonic() + 300,
            lock,
            version,
            uid,
            name,
            old,
            new,
            op.replace("review", "commit"),
        )
        if op == "library_review":
            return {"ticket": token, "library": deepcopy(old)}
        if op == "activate_review":
            return {"ticket": token, "activation": summary}
        if op == "regulator_review":
            kind = next(iter(new))
            return {
                "ticket": token,
                "kind": kind,
                "before": old.current[kind],
                "after": new[kind],
            }
        if op == "lock_review":
            return {
                "ticket": token,
                "name": name,
                "active": old["active"],
                "before": old["before"],
                "after": new,
                "locks": True,
            }
        if op == "plug_review":
            return {"ticket": token, "before": old["before"], "after": new}
        if op == "window_review":
            return {"ticket": token, "before": old.summary(), "after": new.summary()}
        if op == "template_review":
            return {"ticket": token, "before": old, "after": new[1]}
        return {"ticket": token, "before": old.fields(), "after": new.fields()}


@ws.websocket_command(
    {
        "type": DOMAIN + "/week",
        vol.Required("op"): vol.In(
            (
                "routers",
                "open",
                "browse",
                "rooms",
                "read",
                "templates",
                "template",
                "template_compare",
                "review",
                "commit",
                "template_review",
                "template_commit",
                "library_review",
                "library_commit",
                "library_source",
                "firmware",
                "plugs",
                "plug_read",
                "plug_review",
                "plug_commit",
                "regulator_read",
                "regulator_review",
                "regulator_commit",
                "window_read",
                "window_review",
                "window_commit",
                "activate_review",
                "activate_commit",
            )
        ),
        vol.Optional("entry"): str,
        vol.Optional("tab"): vol.In(
            ("plan", "regulator", "windows", "templates", "plugs", "firmware")
        ),
        vol.Optional("uid"): str,
        vol.Optional("name"): str,
        vol.Optional("draft"): dict,
        vol.Optional("base"): dict,
        vol.Optional("include_source"): bool,
        vol.Optional("confirm"): bool,
        vol.Optional("revision"): str,
        vol.Optional("ticket"): str,
    }
)
@ws.require_admin
@ws.async_response
async def command(hass, connection, msg):
    await respond(hass, connection, msg)


@ws.websocket_command(
    {
        "type": DOMAIN + "/plug_locks",
        vol.Required("op"): vol.In(("lock_read", "lock_review", "lock_commit")),
        vol.Required("entry"): str,
        vol.Required("uid"): str,
        vol.Required("name"): str,
        vol.Optional("revision"): str,
        vol.Optional("draft"): {vol.Required("local"): bool, vol.Required("api"): bool},
        vol.Optional("confirm"): bool,
        vol.Optional("ticket"): str,
    }
)
@ws.require_admin
@ws.async_response
async def lock_command(hass, connection, msg):
    await respond(hass, connection, msg)


async def respond(hass, connection, msg):
    try:
        result = await handle(hass, connection.user.id, msg)
    except api.ERRORS as exc:
        reason = str(exc) if isinstance(exc, api.Problem) else "connection"
        if reason not in (
            "changed",
            "unsupported",
            "access",
            "invalid",
            "verification",
            "bad_name",
            "duplicate",
            "unsafe_template",
        ):
            reason = "connection"
        connection.send_error(
            msg["id"], reason, "Anfrage konnte nicht verarbeitet werden."
        )
    else:
        connection.send_result(msg["id"], result)
