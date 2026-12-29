"""Read only selected thermostat fields from a local FRITZ!Box support stream."""

import re
import time
from collections import defaultdict

LIMIT = 32 * 1024 * 1024
MAPPING = re.compile(r"\s*\[DEV\]\s+ain='(\d{5}\s?\d{7})',\s*id=(\d+)\b")
VALVE = re.compile(
    r"valve_position:\s*(\d+),\s*valve_motions:\s*(\d+),\s*valve_steps:\s*(\d+)"
)
SECTION = re.compile(
    r"\[Support Data for (?:hkr|temp)-(\d+) function avm_home_function_(hkr_temp|temp)\]"
)
MODEL = re.compile(r"\s*\[\w+\] ID (\d+),.*?productname '([^']{1,80})'")
TEMPS = re.compile(r"\b(tist|tsoll|offset)\s+(-?\d+)\s+\[")
AIN = re.compile(r"\d{5}\s?\d{7}")


def canonical(value):
    if not isinstance(value, str) or not AIN.fullmatch(value):
        return None
    return value[:5] + " " + value[-7:]


def inventory(units):
    """Filter physical thermostats, including group members, by AIN."""
    if not isinstance(units, list):
        raise TypeError("invalid inventory")
    found = {}
    for u in units:
        if (
            not isinstance(u, dict)
            or u.get("unitType") != "avmThermostat"
            or u.get("isGroupUnit") is not False
        ):
            continue
        ain = canonical(u.get("ain") or u.get("deviceUid") or u.get("UID"))
        if ain is None:
            continue
        if ain in found:
            raise ValueError("ambiguous device")
        found[ain] = {
            "name": u.get("name") or "FRITZ!",
            "online": u.get("isConnected") is True,
        }
    return found


def parse(stream, units, *, deadline=None):
    """Discard raw lines in the executor. Never log the export or use display names as keys."""
    ids = defaultdict(set)
    reverse = defaultdict(set)
    models = {}
    readings = defaultdict(dict)
    seen = set()
    invalid = set()
    current = section = None
    last = ""
    total = 0
    while True:
        if deadline is not None and time.monotonic() > deadline:
            raise TimeoutError
        raw = stream.readline(LIMIT + 1 - total)
        if not raw:
            break
        total += len(raw)
        if total > LIMIT:
            raise ValueError("oversized export")
        line = raw.decode("utf-8", "replace").rstrip()
        if not line:
            continue
        last = line
        if m := MAPPING.match(line):
            ain = canonical(m[1])
            ids[m[2]].add(ain)
            reverse[ain].add(m[2])
        elif m := MODEL.match(line):
            models[m[1]] = m[2]
        if line.startswith("ule_id:"):
            section = None
            m = re.match(r"ule_id:\s*(\d+),", line)
            current = m[1] if m else None
            if current in seen:
                invalid.add(current)
            seen.add(current)
        elif line.startswith("[Support Data for "):
            current = None
            section = SECTION.match(line)
        elif current and line.startswith("valve_position:"):
            m = VALVE.match(line)
            if not m or int(m[1]) > 254 or "position" in readings[current]:
                invalid.add(current)
                continue
            readings[current].update(
                position=int(m[1]), motions=int(m[2]), steps=int(m[3])
            )
        elif current and line.startswith("time(last) validmsg:"):
            m = re.search(r"validmsg:\s*(\d+)", line)
            if m and 0 < int(m[1]) < 2**32:
                readings[current]["last_message"] = int(m[1])
        elif section:
            row = readings[section[1]]
            if section[2] == "hkr_temp" and "heiztemp " in line:
                for key, value in TEMPS.findall(line):
                    num = int(value)
                    if key == "tsoll":
                        if 16 <= num <= 56:
                            row["target"] = num / 2
                    elif -100 <= num <= 150:
                        row[key] = num / 2
            elif section[2] == "temp" and "Precise" in line:
                m = re.match(r"\s*(-?\d+)\s+\[", line)
                if m and -500 <= int(m[1]) <= 750:
                    row["temperature"] = int(m[1]) / 10
    if not last.endswith("End Of Support Data"):
        raise ValueError("incomplete export")
    result = {}
    for ain, device in units.items():
        if len(reverse[ain]) != 1:
            continue
        uid = next(iter(reverse[ain]))
        if len(ids[uid]) != 1 or uid in invalid or "position" not in readings[uid]:
            continue
        result[ain] = {**device, "model": models.get(uid), "values": readings[uid]}
    if units and not result:
        raise ValueError("no unambiguous valves")
    return result
