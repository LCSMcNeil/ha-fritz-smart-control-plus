"""Lossless weekly schedule editing in local FRITZ!Box time."""

import re
from dataclasses import dataclass

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PRESETS = ("reduced", "comfort")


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

    def __post_init__(self):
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
        result = {"reduced": self.reduced, "comfort": self.comfort}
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
        return cls(tuple(week), data["reduced"], data["comfort"])

    @classmethod
    def read(cls, unit):
        timer = unit["timer"]
        check(timer["timerMode"] == "weekly" and set(timer) == {"timerMode", "weekly"})
        events = timer["weekly"]
        check(isinstance(events, list) and 1 <= len(events) <= 56)
        week = [events[-1]["temperaturePreset"] == "comfort"] * 672
        for e in events:
            t = e["time"]
            check(type(t) is int and 0 <= t < 10080 and t % 15 == 0)
            week[t // 15 :] = [e["temperaturePreset"] == "comfort"] * (672 - t // 15)
        interface = unit["interfaces"]["thermostatInterface"]

        def temp(key):
            obj = interface[key + "Temperature"]
            check(obj["mode"] == "temperature")
            return obj["celsius"]

        plan = cls(tuple(week), temp("reduced"), temp("comfort"))
        check(plan.events() == events)
        return plan

    def patch(self, new):
        body = {}
        if self.week != new.week:
            body["timer"] = {"timerMode": "weekly", "weekly": new.events()}
        for p in PRESETS:
            if getattr(self, p) != getattr(new, p):
                body.setdefault("interfaces", {}).setdefault("thermostatInterface", {})[
                    p + "Temperature"
                ] = {"mode": "temperature", "celsius": getattr(new, p)}
        return body
