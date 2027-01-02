"""Simulated router. No live thermostat or credentials required."""

import asyncio
import unittest
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api, panel, regulator

DAY = regulator.DAY
TEMP = {"mode": "temperature", "celsius": 16}
EXT = {"sensor": {"mode": "external", "index": 0}}
BOOST = {"boost": {"minutes": 10}}


def trip(start, end):
    return {"startTime": start, "endTime": end, "deleteAfterEndActive": False}


def vacation(*periods):
    return {"holiday": {"periods": list(periods), "temperature": TEMP}}


class Regulator(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(
            entry_id="box",
            state=ConfigEntryState.LOADED,
            modified_at=1,
            runtime_data=asyncio.Lock(),
            data={},
        )
        self.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: [self.entry]),
            data={panel.PENDING: {}},
            async_add_executor_job=asyncio.to_thread,
        )
        self.unit = unit(plan())
        self.h = self.unit["interfaces"]["thermostatInterface"]
        self.h.update(
            state="valid",
            thermostatState="noError",
            boost={"enabled": False},
            isHolidayActive=False,
            isSummertimeActive=False,
            lockedDeviceApiEnabled=False,
            windowOpenMode={"enabled": False},
            adaptiveHeatingModeEnabled=True,
            setPointTemperature={"mode": "temperature", "celsius": 18},
            temperatureOffset={
                "sensorMode": "internal",
                "internalOffset": 0,
                "externalAvailableSensors": ["probe"],
            },
            summerPeriod={
                "enabled": True,
                "startTime": 100 * DAY,
                "endTime": 200 * DAY,
            },
            holidayPeriods={"periods": [], "temperature": TEMP},
        )
        self.probe = {
            "UID": "probe",
            "name": "Probe",
            "isConnected": True,
            "isGroupUnit": False,
        }
        self.rows = [self.unit, self.probe]
        self.writes = []
        self.effect = ""
        self.enterContext(
            patch.object(api, "session", return_value=nullcontext(self.box))
        )
        self.enterContext(patch.object(regulator.time, "sleep"))

    def box(self, path, body=None):
        if path == "overview/units":
            self.assertIsNone(body)
            return deepcopy(self.rows)
        self.assertEqual(path, "configuration/units/test%201")
        if body is None:
            return deepcopy(self.unit)
        self.writes.append(deepcopy(body))
        if self.effect == "lost":
            raise TimeoutError
        if self.effect == "ignored":
            return
        change = deepcopy(body["interfaces"]["thermostatInterface"])
        self.assertEqual(len(change), 1)
        if "temperatureOffset" in change:
            self.h["temperatureOffset"].update(change["temperatureOffset"])
        else:
            self.h.update(change)
        if self.effect == "reorder":
            self.h["windowOpenMode"]["externalSensorUids"].reverse()
        if self.effect == "other_contact":
            self.h["windowOpenMode"]["externalSensorUids"] = ["a", "c"]
        if self.effect == "empty_placeholder":
            self.h["holidayPeriods"] = {
                "periods": [],
                "temperature": {"mode": "unknown"},
            }
        if self.effect == "timer":
            self.unit["timer"] = {}
        if self.effect == "boost":
            self.h["boost"]["endTime"] += 60

    async def op(self, op, user="a", **data):
        msg = {"op": "regulator_" + op, "entry": "box"}
        if op != "commit":
            msg.update(uid="test 1", name="Test")
        return await panel.handle(self.hass, user, msg | data)

    async def review(self, draft):
        rev = (await self.op("read"))["revision"]
        return await self.op("review", revision=rev, draft=draft)

    async def commit(self, r, **data):
        return await self.op("commit", ticket=r["ticket"], confirm=True, **data)

    async def test_list_and_sensor(self):
        view = await panel.handle(
            self.hass, "user", {"entry": "box", "op": "browse", "tab": "regulator"}
        )
        item = view["item"]
        self.assertEqual(item["choices"], ["Probe"])
        self.assertNotIn("probe", str(item))
        r = await self.review(EXT)
        self.assertEqual(r["before"], {"mode": "internal", "offset": 0})
        self.assertFalse(self.writes)
        result = await self.commit(r)
        self.assertEqual(result["current"]["sensor"], EXT["sensor"])
        self.assertEqual(
            self.writes,
            [
                {
                    "interfaces": {
                        "thermostatInterface": {
                            "temperatureOffset": {
                                "sensorMode": "external",
                                "externalSensorUid": "probe",
                            }
                        }
                    }
                }
            ],
        )
        await self.commit(
            await self.review({"sensor": {"mode": "internal", "offset": -2.5}})
        )
        self.assertEqual(
            self.writes[-1]["interfaces"]["thermostatInterface"]["temperatureOffset"],
            {"sensorMode": "internal", "internalOffset": -2.5},
        )

    async def test_offset_round_trip_and_external_sensor_selection(self):
        self.rows.append(dict(self.probe, UID="first", name="Another probe"))
        raw = self.h["temperatureOffset"]
        raw["externalAvailableSensors"].append("first")
        original = await self.op("read")
        self.assertEqual(original["choices"], ["Another probe", "Probe"])
        for offset in (0.5, 0):
            draft = {"sensor": {"mode": "internal", "offset": offset}}
            result = await self.commit(await self.review(draft))
            self.assertEqual(result["current"]["sensor"], draft["sensor"])
        self.assertEqual(await self.op("read"), original)

        chosen = {"sensor": {"mode": "external", "index": 1}}
        preview = await self.review(chosen)
        raw["externalAvailableSensors"].reverse()
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(preview)
        self.assertEqual(len(self.writes), 2)
        self.assertEqual((await self.op("read"))["choices"], original["choices"])
        preview = await self.review(chosen)
        self.rows.reverse()
        selected = await self.commit(preview)
        self.assertEqual(selected["current"]["sensor"], chosen["sensor"])
        self.assertEqual(raw["externalSensorUid"], "probe")
        await self.commit(await self.review({"sensor": original["current"]["sensor"]}))
        self.assertEqual((await self.op("read"))["current"], original["current"])
        self.assertEqual(len(self.writes), 4)

    async def test_unsafe_sensors(self):
        for row in (
            dict(self.probe, isConnected=False),
            dict(self.probe, isGroupUnit=True),
            dict(self.probe, name=" "),
            dict(self.probe, UID="different"),
        ):
            self.rows = [self.unit, row]
            with self.assertRaises(api.Problem):
                await self.review(EXT)
        self.rows = [self.unit, self.probe, self.probe]
        with self.assertRaises(api.Problem):
            await self.review(EXT)
        self.rows = [self.unit, self.probe, dict(self.probe, UID="new", name=" PROBE ")]
        self.h["temperatureOffset"]["externalAvailableSensors"].append("new")
        with self.assertRaises(api.Problem):
            await self.review(EXT)
        self.assertFalse(self.writes)

    async def test_empty_placeholder_first_holiday(self):
        self.h["holidayPeriods"] = {"periods": [], "temperature": {"mode": "unknown"}}
        current = (await self.op("read"))["current"]
        self.assertEqual(current["summer"], self.h["summerPeriod"])
        self.assertEqual(current["holiday"], {"periods": []})
        await self.commit(await self.review({"summer": {"enabled": False}}))
        self.assertEqual(
            self.writes[0]["interfaces"]["thermostatInterface"],
            {"summerPeriod": {"enabled": False}},
        )
        self.assertEqual(self.h["holidayPeriods"]["temperature"]["mode"], "unknown")
        draft = vacation(trip(DAY, 3 * DAY))
        await self.commit(await self.review(draft))
        self.assertEqual(self.h["holidayPeriods"], draft["holiday"])
        self.effect = "empty_placeholder"
        result = await self.commit(await self.review(vacation()))
        self.assertEqual(result["current"]["holiday"], {"periods": []})
        self.assertNotIn("unknown", str(self.writes))
        self.assertEqual(len(self.writes), 3)

    async def test_two_holidays_then_clear_preserves_summer_and_week(self):
        self.h["holidayPeriods"] = deepcopy(regulator.EMPTY_HOLIDAY)
        initial = await self.op("read")
        periods = [trip(35 * DAY + 720, 36 * DAY + 720), trip(283 * DAY, 284 * DAY)]
        draft = vacation(*periods)
        result = await self.commit(await self.review(draft))
        self.assertEqual(result["current"]["holiday"], draft["holiday"])
        self.assertEqual(result["current"]["summer"], initial["current"]["summer"])
        with self.assertRaises(api.Problem):
            await self.review({"holiday": {"periods": []}})
        self.effect = "empty_placeholder"
        restored = await self.commit(await self.review(vacation()))
        self.assertEqual(restored, initial)
        self.assertEqual(
            self.writes,
            [
                {"interfaces": {"thermostatInterface": {"holidayPeriods": d["holiday"]}}}
                for d in (draft, vacation())
            ],
        )

    async def test_placeholder_is_read_only(self):
        empty = {"periods": [], "temperature": {"mode": "unknown"}}
        self.h["holidayPeriods"] = vacation(trip(DAY, 3 * DAY))["holiday"]
        with self.assertRaises(api.Problem):
            await self.review({"holiday": empty})
        for invalid in [
            empty | {"periods": [trip(DAY, 3 * DAY)]},
            empty | {"extra": False},
            empty | {"temperature": {"mode": "unknown", "celsius": 16}},
        ]:
            self.h["holidayPeriods"] = invalid
            current = (await self.op("read"))["current"]
            self.assertIsNone(current["holiday"])
            self.assertIsNone(current["summer"])
        self.h.update(holidayPeriods=empty, isHolidayActive=True)
        self.assertFalse((await self.op("read"))["ready"])
        self.assertIsNone((await self.op("read"))["current"]["holiday"])
        self.assertFalse(self.writes)

    async def test_raw_placeholder_bound_to_review(self):
        self.h["holidayPeriods"] = {"periods": [], "temperature": {"mode": "unknown"}}
        review = await self.review({"summer": {"enabled": False}})
        self.h["holidayPeriods"] = {"periods": []}
        with self.assertRaises(api.Problem):
            await self.commit(review)
        self.assertFalse(self.writes)

    async def test_unlisted_external_sensor_is_display_only(self):
        self.h["temperatureOffset"].update(
            sensorMode="external", externalSensorUid="unlisted-id"
        )
        self.rows.append(dict(self.probe, UID="unlisted-id", name="Room probe"))
        item = await self.op("read")
        self.assertEqual(
            item["sensorInfo"], {"reason": "unlisted", "name": "Room probe"}
        )
        self.assertNotIn("unlisted-id", str(item))
        self.assertIsNone(item["current"]["sensor"])
        self.assertEqual(item["choices"], [])
        for draft in (EXT, {"sensor": {"mode": "internal", "offset": 0}}):
            with self.assertRaises(api.Problem):
                await self.review(draft)
        await self.review({"summer": {"enabled": False}})
        self.rows.append(dict(self.probe, UID="second", name=" ROOM probe "))
        self.assertEqual((await self.op("read"))["sensorInfo"], {"reason": "unlisted"})
        self.h["temperatureOffset"]["externalSensorUid"] = ""
        self.assertEqual((await self.op("read"))["sensorInfo"], {"reason": "missing"})
        self.assertFalse(self.writes)

    async def test_incomplete(self):
        self.h.pop("holidayPeriods")
        state = await self.op("read")
        self.assertIsNone(state["current"]["summer"])
        with self.assertRaises(api.Problem):
            await self.review({"summer": {"enabled": False}})
        self.assertFalse(self.writes)

    async def test_seasons(self):
        holiday = vacation(trip(365 * DAY, DAY + 60), trip(2 * DAY, 4 * DAY))
        await self.commit(await self.review(holiday))
        self.assertEqual(self.h["holidayPeriods"], holiday["holiday"])
        await self.commit(await self.review({"summer": {"enabled": False}}))
        self.assertEqual(self.h["holidayPeriods"], holiday["holiday"])
        await self.commit(await self.review(vacation()))
        self.assertEqual(self.h["holidayPeriods"]["periods"], [])
        summer = {"enabled": True, "startTime": 365 * DAY, "endTime": DAY}
        await self.commit(await self.review({"summer": summer}))
        self.assertEqual(self.h["summerPeriod"], summer)
        self.assertEqual(len(self.writes), 4)

    async def test_invalid(self):
        for draft in [
            EXT | BOOST,
            {},
            {"boost": {"minutes": True}},
            {"boost": {"minutes": 90}},
            {"boost": {"minutes": 5, "endTime": 0}},
            {"sensor": {"mode": "external", "index": True}},
            {"sensor": {"mode": "internal", "offset": 0}},
            {"summer": {"enabled": False, "startTime": 0}},
            {"summer": {"enabled": 1}},
            {"summer": {"enabled": True, "startTime": 60, "endTime": DAY}},
            vacation(trip(0, 0)),
            vacation(trip(-60, 120)),
            vacation(trip(0, 366 * DAY)),
            vacation(trip(0, 31)),
            vacation(trip(90 * DAY, 100 * DAY)),
            vacation(trip(200 * DAY + 60, 250 * DAY)),
            vacation(trip(365 * DAY, DAY), trip(0, DAY)),
            vacation(trip(0, DAY) | {"deleteAfterEndActive": True}),
            vacation(*(trip(i * 2 * DAY, (i * 2 + 1) * DAY) for i in range(5))),
            *[
                {"sensor": {"mode": "internal", "offset": v}}
                for v in (False, 0.2, 5.5, -6, "1")
            ],
            *[
                {"sensor": {"mode": "external", "index": v}}
                for v in (-1, 1, 1.0, "probe")
            ],
        ]:
            with self.subTest(draft=draft), self.assertRaises(api.Problem):
                await self.review(draft)
        self.assertFalse(self.writes)

    async def test_boost_end(self):
        with patch.object(regulator.time, "time", return_value=1800000000):
            r = await self.review(BOOST)
        with patch.object(regulator.time, "time", return_value=1800000100):
            result = await self.commit(r)
        self.assertEqual(
            result["current"]["boost"], {"enabled": True, "endTime": 1800000700}
        )
        self.assertFalse(result["ready"])
        self.assertEqual(len(self.writes), 1)

    async def test_five_minute_boost_ends_only_when_box_reports_it(self):
        initial = await self.op("read")
        draft = {"boost": {"minutes": 5}}
        preview = await self.review(draft)
        with patch.object(regulator.time, "time", return_value=1800000000):
            active = await self.commit(preview)
        expected = {"enabled": True, "endTime": 1800000300}
        self.assertEqual(active["current"]["boost"], expected)
        with patch.object(regulator.time, "time", return_value=1800000301):
            # A passed timestamp alone must never re-enable editing.
            stale = await self.op("read")
            self.assertFalse(stale["ready"])
            self.assertEqual(stale["reason"], "boost")
            with self.assertRaises(api.Problem):
                await self.review(draft)
            self.h["boost"] = {"enabled": False}
            restored = await self.op("read")
        self.assertEqual(restored, initial)
        self.assertEqual(
            self.writes, [{"interfaces": {"thermostatInterface": {"boost": expected}}}]
        )

    def contacts(self):
        mode = self.h["windowOpenMode"]
        mode.update(
            sensorMode="external", externalAvailableSensors=["c", "a", "b"],
            externalSensorUids=["b", "a"], internalDuration=10,
        )
        return mode

    async def test_only_order_changes_during_review_save_and_readback(self):
        mode = self.contacts()
        initial = await self.op("read", include_source=True)
        self.assertNotEqual(initial["sourceRevision"], initial["revision"])
        self.assertNotIn("sourceRevision", await self.op("read"))
        self.assertEqual(mode["externalSensorUids"], ["b", "a"])
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.op("review", revision=initial["sourceRevision"], draft=EXT)
        mode["externalSensorUids"].reverse()
        after = await self.op("read", include_source=True)
        self.assertEqual(initial["revision"], after["revision"])
        self.assertNotEqual(initial["sourceRevision"], after["sourceRevision"])
        review = await self.op("review", revision=initial["revision"], draft=EXT)
        mode["externalAvailableSensors"].reverse()
        self.effect = "reorder"
        result = await self.commit(review)
        self.assertEqual(result["current"]["sensor"], EXT["sensor"])
        self.assertEqual(len(self.writes), 1)
        self.assertNotIn("windowOpenMode", self.writes[0]["interfaces"]["thermostatInterface"])

    async def test_contact_change_invalidates_review(self):
        mode = self.contacts()
        for change in (
            {"externalSensorUids": ["c", "a"]},
            {"externalAvailableSensors": ["a", "b", "d"]},
            {"externalSensorUids": ["a", "a", "b"]},
            {"externalSensorUids": ["a", 1]},
            {"internalDuration": 20},
            {"sensorMode": "internal", "externalSensorUids": []},
            {"unknown": True},
        ):
            with self.subTest(change=change):
                review = await self.review(EXT)
                with patch.dict(mode, change), self.assertRaisesRegex(api.Problem, "changed"):
                    await self.commit(review)
        self.assertFalse(self.writes)

    async def test_contact_change_during_write_is_not_verified(self):
        self.contacts()
        self.effect = "other_contact"
        review = await self.review(EXT)
        with self.assertRaisesRegex(api.Problem, "verification"):
            await self.commit(review)
        self.assertEqual(len(self.writes), 1)

    async def test_malformed_and_unknown_modes_keep_order(self):
        mode = self.contacts()
        for change in (
            {"externalSensorUids": ["a", "a"]},
            {"externalSensorUids": ["d", "a"]},
            {"sensorMode": "internal"},
            {"unknown": True},
        ):
            with self.subTest(change=change), patch.dict(mode, change):
                before = await self.op("read")
                mode["externalAvailableSensors"] = list(reversed(mode["externalAvailableSensors"]))
                self.assertNotEqual((await self.op("read"))["revision"], before["revision"])

    async def test_intervention(self):
        for change in (
            {"isHolidayActive": True},
            {"isSummertimeActive": True},
            {"windowOpenMode": {"enabled": True}},
            {"adaptiveHeatingModeEnabled": False},
            {"lockedDeviceApiEnabled": True},
            {"boost": {"enabled": True}},
            {"temperatureRangeLock": {"temperatureLockEnabled": True}},
        ):
            r = await self.review(BOOST)
            with patch.dict(self.h, change), self.assertRaises(api.Problem):
                await self.commit(r)
        r = await self.review(EXT)
        self.probe["name"] = "Different"
        with self.assertRaises(api.Problem):
            await self.commit(r)
        self.assertFalse(self.writes)

    async def test_ticket(self):
        r = await self.review(BOOST)
        with self.assertRaises(api.Problem):
            await self.commit(r, user="other")
        with self.assertRaises(api.Problem):
            await self.commit(r, draft=EXT)
        with self.assertRaises(api.Problem):
            await self.commit(r)
        r = await self.review(BOOST)
        with self.assertRaises(api.Problem):
            await self.op("commit", ticket=r["ticket"], confirm=False)
        with self.assertRaises(api.Problem):
            await self.commit(r)
        self.assertFalse(self.writes)

    async def test_one_attempt(self):
        for effect in ("lost", "ignored", "timer", "boost"):
            with self.subTest(effect=effect), patch.dict(self.h), patch.dict(self.unit):
                self.effect = effect
                self.writes.clear()
                r = await self.review(BOOST)
                with self.assertRaisesRegex(api.Problem, "verification"):
                    await self.commit(r)
                with self.assertRaises(api.Problem):
                    await self.commit(r)
                self.assertEqual(len(self.writes), 1)

    async def test_expiry_and_stale_device(self):
        with patch.object(panel, "monotonic", return_value=100):
            r = await self.review(EXT)
        with (
            patch.object(panel, "monotonic", return_value=400),
            self.assertRaises(api.Problem),
        ):
            await self.commit(r)
        rev = (await self.op("read"))["revision"]
        self.unit["timer"] = {}
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.op("review", revision=rev, draft=BOOST)
        self.assertFalse(self.writes)

    async def test_special_modes(self):
        for state, reason in [
            ({"windowOpenMode": {"enabled": True}}, "window"),
            ({"isSummertimeActive": True}, "summer"),
            ({"isHolidayActive": True}, "holiday"),
            ({"lockedDeviceApiEnabled": True}, "locked"),
            ({"temperatureRangeLock": {"temperatureLockEnabled": True}}, "range"),
            ({"thermostatState": "unknown"}, "state"),
        ]:
            with patch.dict(self.h, state):
                data = await self.op("read")
                self.assertEqual(data["reason"], reason)
                self.assertFalse(data["ready"])
                with self.assertRaises(api.Problem):
                    await self.review(EXT)
        self.assertFalse(self.writes)
