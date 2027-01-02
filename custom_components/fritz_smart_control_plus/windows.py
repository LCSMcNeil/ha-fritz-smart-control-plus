"""One regulator at a time. Only FRITZ!OS can nominate eligible contacts."""

import hashlib
import json
import unicodedata
from dataclasses import dataclass

from . import api, controls, templates

AVAILABLE = "externalAvailableSensors"
ASSIGNED = "externalSensorUids"
FIELDS = {
    AVAILABLE,
    ASSIGNED,
    "sensorMode",
    "enabled",
    "endTime",
    "internalSensitivity",
    "internalDuration",
}


def ids(values):
    return (
        isinstance(values, list)
        and all(isinstance(v, str) and v.strip() for v in values)
        and len(set(values)) == len(values)
    )


def comparable_mode(mode):
    """Only valid, unordered contact lists may ignore router ordering."""
    if not isinstance(mode, dict) or set(mode) - FIELDS:
        return mode
    available, assigned = mode.get(AVAILABLE), mode.get(ASSIGNED)
    if (
        not ids(available)
        or not ids(assigned)
        or not set(assigned).issubset(available)
        or mode.get("sensorMode") != ("external" if assigned else "internal")
    ):
        return mode
    return {**mode, AVAILABLE: sorted(available), ASSIGNED: sorted(assigned)}


def normalized(name):
    if not isinstance(name, str) or any(
        unicodedata.category(c) in ("Cf", "Cc") for c in name
    ):
        return ""
    return " ".join(unicodedata.normalize("NFKC", name).casefold().split())


@dataclass(frozen=True)
class Snapshot:
    mode: str
    selected: tuple[str, ...]
    contacts: tuple[tuple[str, str], ...]
    guard: str
    reason: str

    def summary(self):
        names = dict(self.contacts)
        return {
            "mode": self.mode,
            "names": [names.get(k) or "Unbekannter Kontakt" for k in self.selected],
        }

    def public(self):
        return {
            "current": self.summary(),
            "choices": [name for _, name in self.contacts],
            "selected": [
                i for i, (k, _) in enumerate(self.contacts) if k in self.selected
            ],
            "reason": self.reason,
            "revision": revision([self.guard, self.mode, self.selected]),
        }


def revision(data):
    return hashlib.sha256(
        json.dumps(data, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def read(call, uid, name):
    path = "configuration/units/" + templates.valid_id(uid)
    overview = call("overview/units")
    unit = call(path)
    if not api.eligible(unit) or (unit.get("UID"), unit.get("name")) != (uid, name):
        raise api.Problem("changed")
    h = unit["interfaces"]["thermostatInterface"]
    w = h.get("windowOpenMode")
    if not isinstance(w, dict):
        w = {}
    mode = w.get("sensorMode")
    if mode not in ("internal", "external"):
        mode = "unknown"
    available, assigned = w.get(AVAILABLE), w.get(ASSIGNED)
    valid = ids(available) and ids(assigned)
    selected = tuple(sorted(assigned)) if ids(assigned) else ()
    candidates = set(available if ids(available) else [])
    index = {}
    for row in overview:
        key = row["UID"]
        index[key] = row if key not in index else None
    target = index.get(uid)
    if not target or not api.eligible(target) or target.get("name") != name:
        raise api.Problem("changed")
    reason = ""
    pairs = []
    seen = set()
    for key in sorted(candidates.union(selected)):
        row = index.get(key) or {}
        label = row.get("name")
        norm = normalized(label)
        if not norm or norm in seen or key == uid:
            reason = "names"
        elif row.get("isConnected") is not True or row.get("isGroupUnit") is not False:
            reason = reason or "offline"
        seen.add(norm)
        pairs.append((key, label if norm else ""))
    if (
        not normalized(name)
        or sum(
            api.eligible(r) and normalized(r.get("name")) == normalized(name)
            for r in overview
        )
        != 1
    ):
        reason = "names"
    if (
        not valid
        or not candidates.issuperset(selected)
        or mode == "unknown"
        or (mode == "external") != bool(selected)
        or set(w) - FIELDS
    ) or (
        (
            "internalDuration" in w
            and (
                type(w["internalDuration"]) is not int
                or not 1 <= w["internalDuration"] <= 120
            )
        )
        or (
            "internalSensitivity" in w
            and w["internalSensitivity"] not in ("low", "medium", "high")
        )
        or (
            "endTime" in w
            and w["endTime"] is not None
            and (type(w["endTime"]) is not int or w["endTime"] < -1)
        )
    ):
        reason = "incomplete"
    elif not controls.ready(h):
        reason = "state"
    elif not candidates:
        reason = "empty"
    # Exclude changing measurements. Preserve unrelated settings across the PUT.
    guard = revision(
        [
            uid,
            name,
            pairs,
            unit.get("timer"),
            {k: w[k] for k in ("internalSensitivity", "internalDuration") if k in w},
            {
                k: h[k]
                for k in (
                    "temperatureOffset",
                    "comfortTemperature",
                    "reducedTemperature",
                    "adaptiveHeatingModeEnabled",
                    "summerPeriod",
                    "holidayPeriods",
                    "setPointTemperature",
                )
                if k in h
            },
        ]
    )
    return Snapshot(mode, selected, tuple(pairs), guard, reason)


def inspect(cfg, uid, name):
    with api.session(cfg) as call:
        return read(call, uid, name).public()


def prepare(cfg, uid, name, version, draft):
    with api.session(cfg) as call:
        old = read(call, uid, name)
    if old.reason or old.public()["revision"] != version:
        raise api.Problem("changed")
    mode = draft.get("mode")
    items = draft.get("selected")
    if (
        set(draft) != {"mode", "selected"}
        or mode not in ("internal", "external")
        or not isinstance(items, list)
        or len(items) > len(old.contacts)
        or any(type(i) is not int or not 0 <= i < len(old.contacts) for i in items)
        or len(set(items)) != len(items)
        or (mode == "external") != bool(items)
    ):
        raise api.Problem("invalid")
    new = Snapshot(
        mode,
        tuple(sorted(old.contacts[i][0] for i in items)),
        old.contacts,
        old.guard,
        "",
    )
    if old == new:
        raise api.Problem("invalid")
    return old, new


def save(cfg, uid, name, old, new):
    patch = {"sensorMode": new.mode}
    if new.mode == "external":
        patch[ASSIGNED] = list(new.selected)
    with api.session(cfg) as call:
        if old.reason or new.reason or read(call, uid, name) != old:
            raise api.Problem("changed")
        try:
            call(
                "configuration/units/" + templates.valid_id(uid),
                {"interfaces": {"thermostatInterface": {"windowOpenMode": patch}}},
            )
            if read(call, uid, name) != new:
                raise api.Problem("verification")
        except api.ERRORS:
            raise api.Problem("verification") from None
    return new.public()
