"""One-shot router-side boost and read-only sensor information."""

import time
from dataclasses import dataclass
from urllib.parse import quote

from . import api

MINUTES = (5, 10, 15, 20, 30, 45, 60)


@dataclass(frozen=True)
class Status:
    uid: str
    name: str
    sensor: str
    target: dict
    boost: dict
    ready: bool


def read(call, uid, name):
    if not uid or uid in (".", ".."):
        raise api.Problem("changed")
    unit = call("configuration/units/" + quote(uid, safe=""))
    if not api.eligible(unit) or (unit["UID"], unit["name"]) != (uid, name):
        raise api.Problem("changed")
    h = unit["interfaces"]["thermostatInterface"]
    offset = h.get("temperatureOffset", {})
    sensor = "—"
    if offset.get("sensorMode") == "internal" and type(
        offset.get("internalOffset")
    ) in (float, int):
        sensor = f"{offset['internalOffset']:+g} °C"
    elif offset.get("sensorMode") == "external" and (
        key := offset.get("externalSensorUid")
    ):
        sensor = next(
            (x["name"] for x in call("overview/units") if x["UID"] == key), key
        )
        sensor = f"Extern · {sensor}"
    boost = h.get("boost", {})
    target = h.get("setPointTemperature", {})
    return Status(uid, name, sensor, target, boost, ready(h))


def ready(h):
    """Require explicit readiness for a manual regulator change."""
    return (
        h.get("state") == "valid"
        and h.get("thermostatState") == "noError"
        and h.get("boost", {}).get("enabled") is False
        and h.get("isHolidayActive") is False
        and h.get("isSummertimeActive") is False
        and h.get("lockedDeviceApiEnabled") is False
        and h.get("windowOpenMode", {}).get("enabled") is False
        and h.get("setPointTemperature", {}).get("mode") == "temperature"
    )


def inspect(cfg, uid, name):
    with api.session(cfg) as call:
        return read(call, uid, name)


def start(cfg, previous, minutes):
    if type(minutes) is not int or minutes not in MINUTES or not previous.ready:
        raise api.Problem("changed")
    with api.session(cfg) as call:
        if read(call, previous.uid, previous.name) != previous:
            raise api.Problem("changed")
        end = int(time.time()) + minutes * 60
        body = {
            "interfaces": {
                "thermostatInterface": {"boost": {"enabled": True, "endTime": end}}
            }
        }
        try:
            call("configuration/units/" + quote(previous.uid, safe=""), body)
            current = read(call, previous.uid, previous.name)
            if (
                current.boost.get("enabled") is not True
                or current.boost.get("endTime") != end
            ):
                raise api.Problem("verification")
        except api.ERRORS:
            raise api.Problem("verification") from None
