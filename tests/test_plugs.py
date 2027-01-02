"""Simulated outlets only. No router, credentials or hardware."""

import asyncio
import unittest
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState

from custom_components.fritz_smart_control_plus import api, panel, plugs


class Plugs(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        entry = SimpleNamespace(
            entry_id="demo",
            state=ConfigEntryState.LOADED,
            runtime_data=asyncio.Lock(),
            modified_at=1,
            data={},
        )
        self.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: [entry]),
            data={panel.PENDING: {}},
            async_add_executor_job=asyncio.to_thread,
        )
        self.row = {
            "UID": "test 1",
            "name": "Demo",
            "unitType": "avmPlugSocket",
            "isGroupUnit": False,
            "groupUid": "",
            "isConnected": True,
        }
        self.rows = [
            self.row,
            dict(self.row, UID="b", name="Other", unitType="avmThermostat"),
            dict(self.row, UID="g", name="Group", isGroupUnit=True),
        ]
        self.relay = {
            "state": "valid",
            "active": False,
            "outletState": "valid",
            "lockedDeviceApiEnabled": False,
            "lockedDeviceLocalEnabled": False,
            "standbyAutoTurnOff": {
                "enabled": True,
                "powerThreshold": 250,
                "duration": 30,
            },
        }
        self.meter = {
            "state": "valid",
            "power": 875,
            "voltage": 230500,
            "current": 4,
            "energy": 1234,
        }
        self.unit = dict(
            self.row,
            interfaces={
                "onOffInterface": self.relay,
                "multimeterInterface": self.meter,
                "temperatureInterface": {"state": "valid", "celsius": 19.5},
            },
            timer=dict(timerMode="disabled", **deepcopy(plugs.EMPTY)),
            statistics={
                "powers": [
                    {
                        "period": "hour",
                        "statisticsState": "valid",
                        "interval": 10,
                        "values": [1100, -1, None, 0],
                    }
                ],
                "energies": [
                    {
                        "period": "week",
                        "statisticsState": "valid",
                        "interval": 21600,
                        "values": [2345, 3456],
                    }
                ],
            },
        )
        self.writes = []
        self.effect = "normal"
        self.reads = 0
        self.sleep = self.enterContext(patch.object(plugs, "sleep"))
        self.enterContext(
            patch.object(api, "session", return_value=nullcontext(self.box))
        )

    def box(self, path, body=None):
        if path == "overview/units":
            self.assertIsNone(body)
            return deepcopy(self.rows)
        self.assertEqual(path, "configuration/units/test%201")
        if body is None:
            self.reads += 1
            return deepcopy(self.unit)
        self.writes.append(deepcopy(body))
        if self.effect == "timeout":
            raise TimeoutError
        if self.effect == "ignore":
            return
        if "timer" in body:
            previous = self.unit["timer"]
            self.unit["timer"] = deepcopy(body["timer"])
            if self.effect == "retain_plans":
                self.unit["timer"] = {**previous, **self.unit["timer"]}
                if "countdown" not in body["timer"]:
                    self.unit["timer"]["countdown"] = {}
            if self.effect == "retain_daily":
                self.unit["timer"]["daily"] = previous["daily"]
        else:
            self.relay.update(body["interfaces"]["onOffInterface"])
            if self.effect == "relay":
                self.relay["active"] = not self.relay["active"]
            if self.effect == "timer":
                self.unit["timer"] = {"timerMode": "daily"}

    async def op(self, op, **kw):
        return await panel.handle(
            self.hass,
            "tester",
            dict(entry="demo", uid="test 1", name="Demo", op=op, **kw),
        )

    async def review(self, **draft):
        initial = await self.op("plug_read")
        return await self.op("plug_review", revision=initial["revision"], draft=draft)

    async def commit(self, result, **extra):
        return await self.op(
            "plug_commit", ticket=result["ticket"], confirm=True, **extra
        )

    async def test_list_and_offline(self):
        self.assertEqual(await self.op("plugs"), {"test 1": "Demo"})
        self.row["isConnected"] = False
        self.assertEqual((await self.op("plug_read"))["reason"], "offline")
        self.assertEqual(self.reads, 0)

    async def test_units_history_and_standby(self):
        result = await self.op("plug_read")
        self.assertEqual(
            result["measurements"],
            {"power": 0.875, "voltage": 230.5, "current": 0.004, "energy": 1.234},
        )
        self.assertEqual(result["temperature"], 19.5)
        self.assertEqual(result["history"]["hour"]["values"], [0, None, None, 1.1])
        self.assertEqual(result["history"]["week"]["values"], [3.456, 2.345])
        self.assertEqual(
            result["automatic"],
            {"enabled": True, "type": "standby", "watts": 2.5, "seconds": 30},
        )
        self.relay["autoTurnOff"] = {
            "enabled": True,
            "type": "overload",
            "powerThreshold": 12345,
            "duration": 60,
        }
        self.assertEqual((await self.op("plug_read"))["automatic"]["watts"], 123.45)
        self.meter["state"] = "invalid"
        self.unit["statistics"]["powers"][0]["statisticsState"] = "invalid"
        result = await self.op("plug_read")
        self.assertEqual(result["measurements"], {})
        self.assertNotIn("hour", result["history"])

    async def test_diagnosis_limits_fields_and_does_not_unlock_rules(self):
        self.unit["timer"]["astronomic"] = {
            "sunset": {"turnOff": {"mode": "PRIVATE"}, "enabled": False},
            "PRIVATE": "PRIVATE",
        }
        self.relay["autoTurnOff"] = {
            "availableTypes": ["standby", "PRIVATE"],
            "enabled": False,
            "PRIVATE": 42,
        }
        self.row["interfaces"] = {"onOffInterface": {"autoTurnOff": {"enabled": True}}}
        result = await self.op("plug_read")
        self.assertIsNone(result["timer"])
        self.assertIsNone(result["autoConfig"])
        self.assertNotIn("PRIVATE", str(result))
        info = result["diagnosis"]
        self.assertIs(info["astronomic"]["sunset"]["enabled"], False)
        self.assertIs(info["overview"]["autoTurnOff"]["enabled"], True)
        self.assertEqual(
            info["unit"]["autoTurnOff"]["availableTypes"], ["standby", "other"]
        )
        self.assertFalse(self.writes)

    async def test_confirm_single_target(self):
        r = await self.review(active=True)
        self.assertEqual(r["before"], {"active": False})
        self.assertEqual(r["after"], {"active": True})
        self.assertFalse(self.writes)
        self.meter["power"] = 2000
        saved = await self.commit(r, draft={"active": False})
        self.assertIs(saved["active"], True)
        with self.assertRaises(api.Problem):
            await self.commit(r)
        self.assertEqual(
            self.writes, [{"interfaces": {"onOffInterface": {"active": True}}}]
        )

    async def test_timers(self):
        weekly = {
            "timerMode": "weekly",
            "weekly": [{"time": 10079, "onOff": False}, {"time": 1, "onOff": True}],
        }
        countdown = {
            "timerMode": "countdown",
            "countdown": {"mode": "turnOff", "time": 35},
        }
        for t in (weekly, countdown, {"timerMode": "disabled"}):
            r = await self.review(timer=t)
            saved = await self.commit(r)
            self.assertEqual(self.writes[-1], {"timer": saved["timer"]})
            self.assertEqual(saved["timer"], r["after"]["timer"])
        self.assertEqual(self.writes[0]["timer"]["weekly"][0]["time"], 1)
        self.assertEqual(len(self.writes), 3)

    async def test_unknown_schedule_is_preserved(self):
        for t in (
            {"timerMode": "astronomic"},
            {"timerMode": "disabled", "random": {"future": 1}},
            {
                "timerMode": "disabled",
                "astronomic": {"sunrise": {"enabled": 0}, "sunset": {"enabled": False}},
            },
            None,
        ):
            self.unit["timer"] = t
            self.assertIsNone((await self.op("plug_read"))["timer"])
            with self.assertRaises(api.Problem):
                await self.review(timer={"timerMode": "disabled"})
        self.assertFalse(self.writes)

    async def test_bad_requests(self):
        invalid = [
            {},
            {"active": 1},
            {"active": False},
            {"active": True, "timer": {}},
            {"timer": {"timerMode": "disabled"}},
            {"timer": {"timerMode": "daily"}},
            {"timer": {"timerMode": "disabled", "weekly": []}},
        ]
        for minute in (True, 0, 60001, 1.5):
            invalid.append(
                {
                    "timer": {
                        "timerMode": "countdown",
                        "countdown": {"mode": "turnOn", "time": minute},
                    }
                }
            )
        for event in (
            {"time": 1, "onOff": False},
            {"time": 2, "onOff": True},
            {"time": 10080, "onOff": False},
            {"time": 2, "onOff": 0},
            {"time": 2, "onOff": False, "level": 1},
        ):
            invalid.append(
                {
                    "timer": {
                        "timerMode": "weekly",
                        "weekly": [{"time": 1, "onOff": True}, event],
                    }
                }
            )
        for d in invalid:
            with self.assertRaises(api.Problem):
                await self.review(**d)
        self.assertFalse(self.writes)

    async def test_guards(self):
        for change in (
            {"lockedDeviceApiEnabled": True},
            {"lockedDeviceApiEnabled": None},
            {"state": "pending"},
            {"outletState": "overcurrent"},
            {"outletState": "relayStuck"},
            {"active": 0},
        ):
            with patch.dict(self.relay, change), self.assertRaises(api.Problem):
                await self.review(active=True)
        for change in (
            {"groupUid": "g"},
            {"unitType": "other"},
            {"name": "Changed"},
            {"UID": "new"},
        ):
            with patch.dict(self.unit, change), self.assertRaises(api.Problem):
                await self.op("plug_read")
        self.rows.append(dict(self.row, name=" DEMO ", UID="new"))
        with self.assertRaises(api.Problem):
            await self.review(active=True)
        self.assertFalse(self.writes)

    async def test_overview_conflict(self):
        for state in (
            {"isLockedDeviceApi": True},
            {"active": True},
            {"state": "invalid"},
        ):
            self.row["interfaces"] = {"onOffInterface": state}
            with self.assertRaises(api.Problem):
                await self.review(active=True)
        self.assertFalse(self.writes)

    async def test_race(self):
        for obj, change in (
            (self.relay, {"active": True}),
            (self.unit, {"timer": {}}),
            (self.row, {"isConnected": False}),
            (self.relay, {"lockedDeviceApiEnabled": True}),
        ):
            r = await self.review(active=True)
            with patch.dict(obj, change), self.assertRaises(api.Problem):
                await self.commit(r)
        self.assertFalse(self.writes)

    async def test_no_retry(self):
        for i, self.effect in enumerate(("timeout", "ignore"), 1):
            with self.assertRaisesRegex(api.Problem, "verification"):
                await self.commit(await self.review(active=True))
            self.assertEqual(len(self.writes), i)
        self.assertEqual(self.sleep.call_count, len(plugs.RECHECK_DELAYS))

    async def test_delayed_switch_with_disagreeing_overview(self):
        self.effect = "ignore"
        self.row["interfaces"] = {"onOffInterface": {"active": False}}

        def advance(_):
            if self.relay["active"]:
                self.row["interfaces"]["onOffInterface"]["active"] = True
            self.relay["active"] = True

        self.sleep.side_effect = advance
        result = await self.commit(await self.review(active=True))
        self.assertIs(result["active"], True)
        self.assertEqual(self.sleep.call_count, 2)
        self.assertEqual(len(self.writes), 1)

    async def test_unrecognized_timer_change_stops_verification(self):
        self.unit["timer"] = {"timerMode": "calendar", "calendar": {"name": "a"}}
        self.effect = "timer"
        with self.assertRaisesRegex(api.Problem, "verification"):
            await self.commit(await self.review(active=True))
        self.sleep.assert_not_called()
        self.assertEqual(len(self.writes), 1)

    async def test_lock_change_during_switch(self):
        self.effect = "ignore"
        self.sleep.side_effect = lambda _: self.relay.update(
            active=True, lockedDeviceLocalEnabled=True
        )
        with self.assertRaisesRegex(api.Problem, "verification"):
            await self.commit(await self.review(active=True))
        self.sleep.assert_called_once()
        self.assertEqual(len(self.writes), 1)

    async def test_timer_info_is_redacted_and_read_only(self):
        for raw, status in (
            (None, "missing"),
            ({"timerMode": "weekly", "weekly": []}, "invalid"),
            ({"timerMode": "calendar", "calendar": {"name": "PRIVATE"}}, "unsupported"),
            ({"timerMode": "PRIVATE"}, "unsupported"),
            ({"timerMode": "disabled", "PRIVATE": "value"}, "additional"),
        ):
            self.unit["timer"] = raw
            result = await self.op("plug_read")
            self.assertEqual(result["timerInfo"]["status"], status)
            self.assertIsNone(result["timer"])
            self.assertNotIn("PRIVATE", str(result))
            with self.assertRaises(api.Problem):
                await self.review(timer={"timerMode": "disabled"})
        self.assertFalse(self.writes)

    async def test_wrong_ticket_type_or_confirmation(self):
        for op, confirm in (("window_commit", True), ("plug_commit", False)):
            r = await self.review(active=True)
            with self.assertRaises(api.Problem):
                await self.op(op, ticket=r["ticket"], confirm=confirm)
        self.assertFalse(self.writes)

    async def lock_review(self, local=True, api_lock=True):
        snapshot = await self.op("lock_read")
        return await self.op(
            "lock_review",
            revision=snapshot["revision"],
            draft={"api": api_lock, "local": local},
        )

    async def lock_commit(self, review):
        return await self.op("lock_commit", confirm=True, ticket=review["ticket"])

    async def test_locks_only(self):
        for state in (True, False):
            self.relay["active"] = state
            for desired in (True, False):
                review = await self.lock_review(desired, desired)
                self.assertEqual(
                    review["before"], {"local": not desired, "api": not desired}
                )
                self.assertIs(review["active"], state)
                after = await self.lock_commit(review)
                self.assertIs(after["active"], state)
                self.assertEqual(after["locks"], review["after"])
                self.assertEqual(
                    self.writes[-1],
                    {
                        "interfaces": {
                            "onOffInterface": {
                                "lockedDeviceLocalEnabled": desired,
                                "lockedDeviceApiEnabled": desired,
                            }
                        }
                    },
                )
                with self.assertRaises(api.Problem):
                    await self.lock_commit(review)
        self.assertEqual(len(self.writes), 4)

    async def test_single_lock_and_relay_guard(self):
        await self.lock_commit(await self.lock_review(False, True))
        self.assertEqual(
            self.writes,
            [{"interfaces": {"onOffInterface": {"lockedDeviceApiEnabled": True}}}],
        )
        with self.assertRaises(api.Problem):
            await self.review(active=True)
        await self.lock_commit(await self.lock_review(True, True))
        self.assertEqual(
            self.writes[-1],
            {"interfaces": {"onOffInterface": {"lockedDeviceLocalEnabled": True}}},
        )

    async def test_invalid_lock_draft(self):
        snapshot = await self.op("lock_read")
        for draft in (
            {"local": True},
            {"local": True, "api": 1},
            {"local": False, "api": False},
            {"local": True, "api": True, "active": False},
            {"api": True, "local": True, "timer": {}},
        ):
            with self.assertRaises(api.Problem):
                await self.op("lock_review", revision=snapshot["revision"], draft=draft)
        with self.assertRaises(api.Problem):
            await self.review(locks={"local": True, "api": True})
        self.assertFalse(self.writes)

    async def test_changed_lock_target_or_state(self):
        for obj, change in (
            (self.relay, {"active": True}),
            (self.relay, {"lockedDeviceLocalEnabled": None}),
            (self.row, {"isConnected": False}),
            (self.unit, {"timer": {}}),
            (
                self.row,
                {"interfaces": {"onOffInterface": {"isLockedDeviceLocal": True}}},
            ),
            (self.relay, {"lockedDeviceApiEnabled": True}),
        ):
            review = await self.lock_review()
            with patch.dict(obj, change), self.assertRaises(api.Problem):
                await self.lock_commit(review)
        self.rows.append(dict(self.row, UID="dup", name="demo"))
        self.relay["lockedDeviceApiEnabled"] = True
        with self.assertRaises(api.Problem):
            await self.lock_review(False, False)
        self.assertFalse(self.writes)

    async def test_lock_ticket_binding(self):
        for op, confirm, uid in (
            ("plug_commit", True, "test 1"),
            ("lock_commit", False, "test 1"),
            ("lock_commit", True, "different"),
        ):
            review = await self.lock_review()
            with self.assertRaises(api.Problem):
                await panel.handle(
                    self.hass,
                    "tester",
                    {
                        "entry": "demo",
                        "uid": uid,
                        "name": "Demo",
                        "op": op,
                        "confirm": confirm,
                        "ticket": review["ticket"],
                    },
                )
        self.assertFalse(self.writes)

    async def test_lock_readback_no_retry(self):
        for count, effect in enumerate(("timeout", "ignore", "relay", "timer"), 1):
            self.effect = effect
            self.relay.update(
                active=False,
                lockedDeviceApiEnabled=False,
                lockedDeviceLocalEnabled=False,
            )
            with self.assertRaisesRegex(api.Problem, "verification"):
                await self.lock_commit(await self.lock_review())
            self.assertEqual(len(self.writes), count)

    async def test_daily_and_rhythmic(self):
        for t in (
            {
                "timerMode": "daily",
                "daily": {"turnOn": {"time": 1439}, "turnOff": {"time": 0}},
            },
            {"timerMode": "rhythmic", "rhythmic": {"onTime": 720, "offTime": 1}},
        ):
            r = await self.review(timer=t)
            self.assertEqual((await self.commit(r))["timer"], t)
            self.assertEqual(self.writes[-1], {"timer": t})
        for a, b in [(False, 1), (0, 0), (-1, 5), (100, 1440), (1.2, 10)]:
            with self.assertRaises(api.Problem):
                await self.review(
                    timer={
                        "timerMode": "daily",
                        "daily": {"turnOn": {"time": a}, "turnOff": {"time": b}},
                    }
                )
        for v in (0, -1, 721, True, 1.5):
            with self.assertRaises(api.Problem):
                await self.review(
                    timer={
                        "timerMode": "rhythmic",
                        "rhythmic": {"onTime": v, "offTime": 1},
                    }
                )
        self.assertEqual(len(self.writes), 2)

    async def test_all_timer_mode_transitions(self):
        schedules = [
            {"timerMode": "disabled"},
            {"timerMode": "countdown", "countdown": {"mode": "turnOff", "time": 1}},
            {"timerMode": "rhythmic", "rhythmic": {"onTime": 1, "offTime": 720}},
            {
                "timerMode": "daily",
                "daily": {"turnOn": {"time": 1439}, "turnOff": {"time": 0}},
            },
            {
                "timerMode": "weekly",
                "weekly": [{"time": 0, "onOff": False}, {"time": 10079, "onOff": True}],
            },
        ]
        for source in schedules:
            for target in schedules:
                with self.subTest(source=source["timerMode"], target=target["timerMode"]):
                    self.writes.clear()
                    self.unit["timer"] = {**deepcopy(plugs.EMPTY), **deepcopy(source)}
                    if source["timerMode"] == "disabled":
                        self.unit["timer"]["daily"] = deepcopy(schedules[3]["daily"])
                    if source == target:
                        with self.assertRaises(api.Problem):
                            await self.review(timer=target)
                        self.assertFalse(self.writes)
                        continue
                    preview = await self.review(timer=target)
                    self.assertEqual(preview["before"], {"timer": source})
                    self.assertFalse(self.writes)
                    result = await self.commit(preview)
                    self.assertEqual(result["timer"], target)
                    self.assertEqual(self.writes, [{"timer": target}])

    async def test_retained_plans_round_trip(self):
        daily = {"turnOn": {"time": 480}, "turnOff": {"time": 1200}}
        weekly = [{"time": 6240, "onOff": True}, {"time": 10020, "onOff": False}]
        disabled = {"timerMode": "disabled"}
        self.unit["timer"]["daily"] = deepcopy(daily)
        self.unit["timer"]["astronomic"]["location"] = {"latitude": 1, "longitude": 2}
        self.effect = "retain_plans"
        previous = disabled
        week = {"timerMode": "weekly", "weekly": weekly}
        day = {"timerMode": "daily", "daily": daily}
        countdown = {
            "timerMode": "countdown",
            "countdown": {"mode": "turnOff", "time": 720},
        }
        interval = {
            "timerMode": "rhythmic",
            "rhythmic": {"onTime": 720, "offTime": 720},
        }
        interval_saved = False
        for desired in (
            week, disabled, day, week, day, disabled,
            countdown, disabled, interval, disabled,
            countdown, disabled, day, week, interval, disabled,
        ):
            self.writes.clear()
            review = await self.review(timer=desired)
            self.assertEqual(review["before"], {"timer": previous})
            self.assertEqual(review["after"], {"timer": desired})
            self.assertFalse(self.writes)
            saved = await self.commit(review)
            self.assertEqual(self.writes, [{"timer": desired}])
            self.assertEqual(self.unit["timer"]["daily"], daily)
            self.assertEqual(self.unit["timer"]["weekly"], weekly)
            self.assertEqual(saved["timer"], desired)
            self.assertIsNone(saved["timerInfo"])
            expected = [k for k in ("daily", "weekly") if k not in desired]
            interval_saved |= desired == interval
            if interval_saved:
                self.assertEqual(self.unit["timer"]["rhythmic"], interval["rhythmic"])
                if desired != interval:
                    expected.append("rhythmic")
            self.assertEqual(saved["retainedPlans"], expected)
            self.assertEqual((await self.op("plug_read"))["timer"], desired)
            previous = desired

    async def test_disabled_retains_interval_and_invalidates_changed_preview(self):
        rhythm = {"onTime": 720, "offTime": 720}
        self.unit["timer"].update(timerMode="rhythmic", rhythmic=rhythm)
        self.effect = "retain_plans"
        disabled = {"timerMode": "disabled"}
        saved = await self.commit(await self.review(timer=disabled))
        self.assertEqual(saved["timer"], disabled)
        self.assertEqual(saved["retainedPlans"], ["rhythmic"])
        self.assertIsNone(saved["timerInfo"])
        self.assertEqual(self.unit["timer"]["rhythmic"], rhythm)
        target = {"timerMode": "countdown", "countdown": {"mode": "turnOff", "time": 5}}
        with self.assertRaises(api.Problem):
            await self.review(timer=dict(target, rhythmic=rhythm))
        preview = await self.review(timer=target)
        self.unit["timer"]["rhythmic"]["offTime"] = 719
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(preview)
        self.assertEqual(self.writes, [{"timer": disabled}])

    async def test_retained_interval_rejects_malformed_and_ambiguous_data(self):
        rhythm = {"onTime": 1, "offTime": 720}
        for value in (
            None, [], {"onTime": 1}, dict(rhythm, extra=True),
            *(dict(rhythm, offTime=v) for v in (0, -1, 721, False, 2.5, "1")),
        ):
            with self.subTest(value=value):
                self.unit["timer"]["rhythmic"] = value
                report = await self.op("plug_read")
                self.assertIsNone(report["timer"])
                self.assertEqual(report["timerInfo"]["fields"], ["rhythmic"])
        for key, value in (
            ("rhytmic", rhythm),
            ("countdown", {"time": 1, "mode": "turnOn"}),
        ):
            self.unit["timer"] = {"timerMode": "disabled", "rhythmic": rhythm, key: value}
            report = await self.op("plug_read")
            self.assertIsNone(report["timer"])
            self.assertEqual(report["timerInfo"]["fields"], [key])
            with self.assertRaises(api.Problem):
                await self.review(timer={"timerMode": "rhythmic", "rhythmic": rhythm})
        self.assertFalse(self.writes)

    async def test_duration_modes_keep_inactive_times_read_only(self):
        plans = {
            "daily": {"turnOn": {"time": 1}, "turnOff": {"time": 2}},
            "weekly": [{"time": 3, "onOff": True}, {"time": 4, "onOff": False}],
        }
        for mode, value in (
            ("countdown", {"time": 30, "mode": "turnOn"}),
            ("rhythmic", {"onTime": 5, "offTime": 10}),
        ):
            target = {"timerMode": mode, mode: value}
            for key, plan in plans.items():
                with self.subTest(mode=mode, key=key):
                    self.unit["timer"] = {"timerMode": "disabled", **plans}
                    with self.assertRaises(api.Problem):
                        await self.review(timer={**target, key: plan})
                    self.unit["timer"].update(target)
                    preview = await self.review(timer={"timerMode": "disabled"})
                    self.unit["timer"][key] = deepcopy(plugs.EMPTY[key])
                    with self.assertRaisesRegex(api.Problem, "changed"):
                        await self.commit(preview)
        self.assertFalse(self.writes)

    async def test_duration_modes_reject_invalid_or_conflicting_metadata(self):
        countdown = {"time": 5, "mode": "turnOff"}
        interval = {"onTime": 20, "offTime": 10}
        for mode, value, conflict in (
            ("countdown", countdown, {"rhythmic": dict(interval, onTime=0)}),
            ("rhythmic", interval, {"countdown": countdown}),
        ):
            for extra in (
                {"daily": {"turnOn": {"time": 1}}},
                {"weekly": [{"time": 0, "onOff": True}]},
                {"other": True},
                conflict,
            ):
                with self.subTest(mode=mode, extra=extra):
                    self.unit["timer"] = {"timerMode": mode, mode: value, **extra}
                    report = await self.op("plug_read")
                    self.assertIsNone(report["timer"])
                    self.assertEqual(report["timerInfo"]["fields"], list(extra))
                    with self.assertRaises(api.Problem):
                        await self.review(timer={"timerMode": "disabled"})
        self.assertFalse(self.writes)

    async def test_retained_weekly_is_read_only_and_revision_bound(self):
        events = [{"time": 15, "onOff": False}, {"time": 10079, "onOff": True}]
        self.unit["timer"]["weekly"] = events
        target = {
            "timerMode": "daily",
            "daily": {"turnOn": {"time": 480}, "turnOff": {"time": 1200}},
        }
        with self.assertRaises(api.Problem):
            await self.review(timer=dict(target, weekly=events))
        review = await self.review(timer=target)
        events[0]["time"] = 16
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(review)
        self.assertFalse(self.writes)

    async def test_retained_weekly_rejects_malformed_or_conflicting_fields(self):
        a = {"time": 12, "onOff": True}
        b = {"time": 34, "onOff": False}
        for events in (
            None, {}, [a], [a, a], [a, dict(b, onOff=True)], [a, dict(b, onOff=0)],
            [a, dict(b, time=True)], [a, dict(b, time=10080)], [a, dict(b, level=5)],
        ):
            with self.subTest(events=events):
                self.unit["timer"]["weekly"] = events
                report = await self.op("plug_read")
                self.assertIsNone(report["timer"])
                self.assertEqual(report["timerInfo"]["fields"], ["weekly"])
        self.unit["timer"].update(timerMode="weekly", weekly=[a, b])
        for key, value in (
            ("daily", {"turnOn": {"time": 3}}),
            ("countdown", {"time": 5, "mode": "turnOff"}),
            ("private", "SECRET"),
        ):
            with patch.dict(self.unit["timer"], {key: value}):
                report = await self.op("plug_read")
                self.assertIsNone(report["timer"])
                self.assertNotIn("SECRET", str(report))
                with self.assertRaises(api.Problem):
                    await self.review(timer={"timerMode": "disabled"})
        self.assertFalse(self.writes)

    async def test_retained_daily_after_disabling(self):
        daily = {"turnOn": {"time": 0}, "turnOff": {"time": 1439}}
        self.unit["timer"] = {"timerMode": "daily", "daily": daily}
        self.effect = "retain_daily"
        disabled = {"timerMode": "disabled"}
        result = await self.commit(await self.review(timer=disabled))
        self.assertEqual(self.unit["timer"]["daily"], daily)
        self.assertEqual(result["timer"], disabled)
        self.assertIsNone(result["timerInfo"])
        self.assertEqual(self.writes, [{"timer": disabled}])
        self.effect = "normal"
        target = {
            "timerMode": "daily",
            "daily": {"turnOn": {"time": 420}, "turnOff": {"time": 960}},
        }
        self.assertEqual(
            (await self.commit(await self.review(timer=target)))["timer"], target
        )
        self.assertEqual(self.writes[-1], {"timer": target})

    async def test_retained_daily_read_only_and_revision(self):
        current = self.unit["timer"]
        current["daily"] = {"turnOn": {"time": 1420}, "turnOff": {"time": 10}}
        preview = await self.review(
            timer={
                "timerMode": "countdown",
                "countdown": {"mode": "turnOff", "time": 10},
            }
        )
        current["daily"]["turnOff"]["time"] = 20
        with self.assertRaises(api.Problem):
            await self.commit(preview)
        with self.assertRaises(api.Problem):
            plugs.timer({"timerMode": "disabled", "daily": current["daily"]})
        self.assertFalse(self.writes)

    async def test_retained_daily_malformed_or_conflicting_stays_locked(self):
        current = self.unit["timer"]
        daily = {"turnOn": {"time": 1}, "turnOff": {"time": 2}}
        for value in (
            None,
            [],
            {"turnOn": {"time": 1}},
            dict(daily, extra=True),
            dict(daily, turnOn={"time": 1, "other": 0}),
            *(dict(daily, turnOff={"time": v}) for v in (1, False, 1.5, -1, 1440, "5")),
        ):
            with self.subTest(value=value):
                current["daily"] = value
                report = await self.op("plug_read")
                self.assertIsNone(report["timer"])
                self.assertEqual(report["timerInfo"]["fields"], ["daily"])
        current["daily"] = daily
        current.update(other=True)
        report = await self.op("plug_read")
        self.assertIsNone(report["timer"])
        self.assertEqual(report["timerInfo"]["fields"], ["other"])
        with self.assertRaises(api.Problem):
            await self.review(timer={"timerMode": "disabled"})
        self.assertFalse(self.writes)

    async def test_disabled_solar_location_is_read_only_metadata(self):
        solar = self.unit["timer"]["astronomic"]
        solar["location"] = {"latitude": 12.345, "longitude": -2.222}
        report = await self.op("plug_read")
        self.assertEqual(report["timer"], {"timerMode": "disabled"})
        self.assertNotIn("12.345", str(report))
        target = {
            "timerMode": "countdown",
            "countdown": {"mode": "turnOff", "time": 30},
        }
        review = await self.review(timer=target)
        with patch.dict(solar["location"], latitude=13), self.assertRaises(api.Problem):
            await self.commit(review)
        self.assertFalse(self.writes)
        with self.assertRaises(api.Problem):
            await self.review(timer=dict(target, astronomic=solar))
        # A box dropping the stored location is not a verified save.
        with self.assertRaisesRegex(api.Problem, "verification"):
            await self.commit(await self.review(timer=target))
        self.assertEqual(self.writes, [{"timer": target}])

    async def test_solar_unknown_active_or_malformed_stays_locked(self):
        solar = self.unit["timer"]["astronomic"]
        solar["location"] = {}
        self.assertIsNotNone((await self.op("plug_read"))["timer"])
        for change in (
            {"location": {"latitude": True, "longitude": 1}},
            {"location": {"latitude": 1, "longitude": 181}},
            {"location": {"private": "PRIVATE"}},
            {"sunrise": {"enabled": 0}},
            {"sunset": {"enabled": True}},
            {"sunrise": {"enabled": False, "turnOn": {}}},
            {"extra": 0},
        ):
            with patch.dict(solar, change):
                result = await self.op("plug_read")
                self.assertIsNone(result["timer"])
                self.assertNotIn("PRIVATE", str(result))
        self.assertFalse(self.writes)

    async def test_solar_location_retained_by_box(self):
        solar = deepcopy(plugs.EMPTY["astronomic"])
        solar["location"] = {"latitude": 1.2345, "longitude": -2.222}
        self.unit["timer"]["astronomic"] = solar
        target = {"timerMode": "rhythmic", "rhythmic": {"onTime": 10, "offTime": 2}}

        def retain(path, body=None):
            if body is None:
                return self.box(path)
            self.writes.append(deepcopy(body))
            self.unit["timer"] = dict(body["timer"], astronomic=solar)

        with patch.object(api, "session", return_value=nullcontext(retain)):
            after = await self.commit(await self.review(timer=target))
        self.assertEqual(after["timer"], target)
        self.assertEqual(self.writes, [{"timer": target}])
        self.unit["timer"]["astronomic"]["unknown"] = True
        blocked = await self.op("plug_read")
        self.assertIsNone(blocked["timer"])
        self.assertEqual(blocked["diagnosis"]["astronomic"]["location"], "present")
        self.assertNotIn("1.2345", str(blocked))

    async def test_off_rule_without_threshold_requires_explicit_activation(self):
        off = {
            "enabled": False,
            "type": "standby",
            "availableTypes": ["standby", "overload"],
        }
        self.relay.update(autoTurnOff=off, standbyAutoTurnOff={"enabled": False})
        desired = {
            "enabled": True,
            "type": "standby",
            "duration": 40,
            "powerThreshold": 210,
        }
        for invalid in (
            {"enabled": True, "type": "standby"},
            dict(desired, enabled=False),
            dict(desired, duration=None),
        ):
            with self.assertRaises(api.Problem):
                await self.review(autoRule=invalid)
        for change in (
            {"duration": 20},
            {"duration": None, "powerThreshold": None},
            {"enabled": True},
            {"enabled": 0},
            {"type": "other"},
            {"new": False},
        ):
            with patch.dict(off, change):
                self.assertIsNone((await self.op("plug_read"))["autoConfig"])
        with patch.dict(self.relay["standbyAutoTurnOff"], enabled=True):
            self.assertIsNone((await self.op("plug_read"))["autoConfig"])
        review = await self.review(autoRule=desired)
        self.assertEqual(
            review["before"]["autoRule"], {"enabled": False, "type": "standby"}
        )
        self.assertFalse(self.writes)

        def compact(path, body=None):
            if body is None:
                return self.box(path)
            self.writes.append(deepcopy(body))
            rule = body["interfaces"]["onOffInterface"]["autoTurnOff"]
            if rule["enabled"]:
                self.relay["autoTurnOff"] = dict(off, **rule)
                self.relay["standbyAutoTurnOff"] = {
                    k: v for k, v in rule.items() if k != "type"
                }
            else:
                self.relay.update(
                    autoTurnOff=off, standbyAutoTurnOff={"enabled": False}
                )

        with patch.object(api, "session", return_value=nullcontext(compact)):
            self.assertEqual(
                (await self.commit(review))["autoConfig"]["value"], desired
            )
            disabled = await self.review(autoRule=dict(desired, enabled=False))
            self.assertEqual(
                (await self.commit(disabled))["automatic"], {"enabled": False}
            )
        self.assertEqual(len(self.writes), 2)
        self.assertEqual(
            self.writes[0], {"interfaces": {"onOffInterface": {"autoTurnOff": desired}}}
        )

    def modern(self):
        value = self.relay.pop("standbyAutoTurnOff")
        self.relay["autoTurnOff"] = dict(
            value, type="standby", availableTypes=["standby", "overload"]
        )
        return dict(value, type="standby")

    async def test_auto_standby_and_overload(self):
        value = self.modern()
        desired = dict(value, type="overload", powerThreshold=368000, duration=20)
        r = await self.review(autoRule=desired)
        self.assertEqual(r["before"], {"autoRule": value})
        self.assertFalse(self.writes)

        def apply(path, body=None):
            if body is not None:
                self.writes.append(deepcopy(body))
                self.relay["autoTurnOff"].update(
                    body["interfaces"]["onOffInterface"]["autoTurnOff"]
                )
                return
            return self.box(path)

        with patch.object(api, "session", return_value=nullcontext(apply)):
            after = await self.commit(r)
            self.assertEqual(after["autoConfig"]["value"], desired)
            self.assertEqual(
                self.writes,
                [{"interfaces": {"onOffInterface": {"autoTurnOff": desired}}}],
            )
            with self.assertRaises(api.Problem):
                await self.commit(r)
            disabled = dict(desired, enabled=False)
            await self.commit(await self.review(autoRule=disabled))
            self.assertEqual(len(self.writes), 2)

    async def test_auto_legacy_only_standby(self):
        rule = dict(self.relay["standbyAutoTurnOff"], powerThreshold=10)
        with self.assertRaises(api.Problem):
            await self.review(autoRule=dict(rule, type="overload"))
        await self.commit(await self.review(autoRule=dict(rule, type="standby")))
        self.assertEqual(
            self.writes,
            [{"interfaces": {"onOffInterface": {"standbyAutoTurnOff": rule}}}],
        )

    async def test_auto_bad_values_and_guards(self):
        current = self.modern()
        for change in (
            {"duration": 10},
            {"duration": 25},
            {"duration": True},
            {"powerThreshold": 9},
            {"powerThreshold": 368001},
            {"powerThreshold": 20.5},
            {"powerThreshold": "10"},
            {"type": "future"},
            {"active": False},
            {"enabled": 0},
            {"enabled": False, "duration": 50},
            {},
        ):
            with self.assertRaises(api.Problem):
                await self.review(autoRule=dict(current, **change))
        desired = dict(current, type="overload")
        for obj, change in (
            (self.relay, {"lockedDeviceApiEnabled": True}),
            (self.relay, {"lockedDeviceLocalEnabled": None}),
            (self.relay, {"standbyAutoTurnOff": {"enabled": False}}),
            (self.relay["autoTurnOff"], {"availableTypes": ["standby"]}),
            (self.relay["autoTurnOff"], {"availableTypes": None}),
            (self.relay["autoTurnOff"], {"future": 1}),
        ):
            with patch.dict(obj, change), self.assertRaises(api.Problem):
                await self.review(autoRule=desired)
        with self.assertRaises(api.Problem):
            await self.review(autoRule=desired, active=True)
        for obj, change in (
            (self.relay, {"active": True}),
            (self.unit, {"timer": {}}),
            (self.relay["autoTurnOff"], {"availableTypes": ["standby"]}),
        ):
            r = await self.review(autoRule=desired)
            with patch.dict(obj, change), self.assertRaises(api.Problem):
                await self.commit(r)
        self.assertFalse(self.writes)

    async def test_auto_unconfirmed_single_write(self):
        for i, effect in enumerate(("timeout", "ignore", "timer", "relay"), 1):
            self.effect = effect
            rule = dict(
                self.relay["standbyAutoTurnOff"], duration=30 + i * 10, type="standby"
            )
            with self.assertRaisesRegex(api.Problem, "verification"):
                await self.commit(await self.review(autoRule=rule))
            self.assertEqual(len(self.writes), i)
