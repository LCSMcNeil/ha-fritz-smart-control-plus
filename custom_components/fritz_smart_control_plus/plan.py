"""Lossless weekly schedule editing in local FRITZ!Box time."""

import re
from dataclasses import dataclass

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PRESETS = ("reduced", "comfort")


class Unsupported(ValueError):
    """Only field paths and static reasons, never device data."""


def shape(value):
    """Report only structural metadata, without raw values."""
    if isinstance(value, dict):
        return (
            "object("
            + ", ".join(
                sorted(k for k in value if re.fullmatch("[a-zA-Z]{1,36}", k))[:10]
            )
            + ")"
        )
    if isinstance(value, list):
        return f"list({len(value)})"
    return type(value).__name__


def require(valid, reason):
    if not valid:
        raise Unsupported(reason)


def check(valid):
    if not valid:
        raise ValueError("unsupported plan")


def clock(slot):
    return f"{slot // 4:02}:{slot % 4 * 15:02}"


def slot(text):
    check(re.fullmatch(r"(?:[01]\d|2[0-3]):(?:00|15|30|45)|24:00", text))
    return int(text[:2]) * 4 + int(text[3:]) // 15


@dataclass(frozen=True)
class Plan:
    week: tuple
    reduced: float
    comfort: float
    adaptive: bool | None = None

    def __post_init__(self):
        check(self.adaptive is None or type(self.adaptive) is bool)
        check(len(self.week) == 672 and any(self.week))
        for t in (self.reduced, self.comfort):
            check(type(t) in (float, int) and 8 <= t <= 28 and t * 2 == int(t * 2))
        check(self.reduced <= self.comfort)
        events = self.events()
        for d in range(7):
            for preset in PRESETS:
                check(
                    sum(
                        e["time"] // 1440 == d and e["temperaturePreset"] == preset
                        for e in events
                    )
                    <= 4
                )

    def events(self):
        return [
            {"time": i * 15, "temperaturePreset": PRESETS[v]}
            for i, v in enumerate(self.week)
            if v != self.week[i - 1]
        ] or [{"time": 0, "temperaturePreset": "comfort"}]

    def fields(self):
        result = {
            "reduced": self.reduced,
            "comfort": self.comfort,
            "adaptive": self.adaptive,
        }
        for d, key in enumerate(DAYS):
            row = self.week[d * 96 : (d + 1) * 96]
            periods = []
            for i, v in enumerate(row + (False,)):
                if v and (not i or not row[i - 1]):
                    start = i
                if not v and i and row[i - 1]:
                    periods.append(clock(start) + "-" + clock(i))
            result[key] = ", ".join(periods) or "-"
        return result

    @classmethod
    def parse(cls, data):
        week = []
        for day in DAYS:
            row = [False] * 96
            line = data[day].strip()
            if line != "-":
                for period in line.split(","):
                    a, b = (slot(x.strip()) for x in period.split("-"))
                    check(a < b and not any(row[a:b]))
                    row[a:b] = [True] * (b - a)
            week.extend(row)
        return cls(tuple(week), data["reduced"], data["comfort"], data.get("adaptive"))

    @classmethod
    def from_timer(cls, timer, reduced, comfort, adaptive=None):
        require(isinstance(timer, dict), "timer")
        require(
            timer.get("timerMode") == "weekly",
            "timer.disabled"
            if timer.get("timerMode") == "disabled"
            else "timer.timerMode " + shape(timer),
        )
        # Ignore only empty, inactive lists. Never discard an active schedule.
        for key, value in timer.items():
            if key not in {"timerMode", "weekly"}:
                require(
                    value is None or value == [] or value == {},
                    "timer.extra " + shape(timer),
                )
        raw = timer.get("weekly")
        require(isinstance(raw, list) and 1 <= len(raw) <= 56, "timer.weekly")
        events = []
        for e in raw:
            require(isinstance(e, dict), "weekly.item")
            require(
                all(
                    k in ("time", "temperaturePreset") or v is None
                    for k, v in e.items()
                ),
                "weekly.extra " + shape(e),
            )
            t = e.get("time")
            require(
                type(t) in (float, int) and 0 <= t < 10080 and t % 15 == 0,
                "weekly.time",
            )
            preset = e.get("temperaturePreset")
            require(preset in PRESETS, "weekly.temperaturePreset " + shape(preset))
            events.append({"time": int(t), "temperaturePreset": preset})
        events.sort(key=lambda e: e["time"])
        week = [events[-1]["temperaturePreset"] == "comfort"] * 672
        for e in events:
            idx = e["time"] // 15
            week[idx:] = [e["temperaturePreset"] == "comfort"] * (672 - idx)
        require(any(week), "weekly.no_comfort")
        plan = cls(
            tuple(week), reduced, comfort, adaptive if type(adaptive) is bool else None
        )
        require(plan.events() == events, "weekly.transitions")
        return plan

    @classmethod
    def read(cls, unit):
        interface = unit["interfaces"]["thermostatInterface"]

        def temp(key):
            field = key + "Temperature"
            obj = interface[field]
            require(isinstance(obj, dict), field + " " + shape(obj))
            require(obj.get("mode") == "temperature", field + ".mode " + shape(obj))
            value = obj.get("celsius")
            require(
                type(value) in (int, float)
                and 8 <= value <= 28
                and value * 2 == int(value * 2),
                field + ".celsius",
            )
            return value

        reduced, comfort = temp("reduced"), temp("comfort")
        require(reduced <= comfort, "reduced > comfort")
        return cls.from_timer(
            unit["timer"], reduced, comfort, interface.get("adaptiveHeatingModeEnabled")
        )

    def patch(self, new):
        body = {}
        if self.week != new.week:
            body["timer"] = {"timerMode": "weekly", "weekly": new.events()}
        for p in PRESETS:
            if getattr(self, p) != getattr(new, p):
                body.setdefault("interfaces", {}).setdefault("thermostatInterface", {})[
                    p + "Temperature"
                ] = {"mode": "temperature", "celsius": getattr(new, p)}
        if self.adaptive != new.adaptive:
            check(self.adaptive is not None and new.adaptive is not None)
            body.setdefault("interfaces", {}).setdefault("thermostatInterface", {})[
                "adaptiveHeatingModeEnabled"
            ] = new.adaptive
        return body
