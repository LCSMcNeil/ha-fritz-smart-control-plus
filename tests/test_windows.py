"""Synthetic FRITZ!OS contact assignment via the admin panel."""

import asyncio
import unittest
from contextlib import nullcontext
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api, panel


class Windows(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        entry = SimpleNamespace(
            entry_id="test",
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
        self.unit = unit(plan())
        self.h = self.unit["interfaces"]["thermostatInterface"]
        self.w = {
            "enabled": False,
            "endTime": -1,
            "sensorMode": "internal",
            "internalDuration": 10,
            "internalSensitivity": "low",
            "externalAvailableSensors": ["b", "a"],
            "externalSensorUids": [],
        }
        self.h.update(
            state="valid",
            thermostatState="noError",
            boost={"enabled": False},
            windowOpenMode=self.w,
            isHolidayActive=False,
            isSummertimeActive=False,
            lockedDeviceApiEnabled=False,
            setPointTemperature={"mode": "temperature", "celsius": 18},
        )
        self.rows = [
            self.unit,
            {"UID": "a", "name": "Nord", "isConnected": True, "isGroupUnit": False},
            {"UID": "b", "name": "Süd", "isConnected": True, "isGroupUnit": False},
            {
                "UID": "other",
                "name": "Nicht zugelassen",
                "isConnected": True,
                "isGroupUnit": False,
            },
        ]
        self.effect = "normal"
        self.writes = []
        self.enterContext(
            patch.object(api, "session", return_value=nullcontext(self.box))
        )

    def box(self, path, body=None):
        if path == "overview/units":
            self.assertIsNone(body)
            return deepcopy(self.rows)
        self.assertEqual(path, "configuration/units/test%201")
        if body is None:
            return deepcopy(self.unit)
        self.writes.append(body)
        if self.effect == "lost":
            raise TimeoutError
        if self.effect == "ignored":
            return
        patch = body["interfaces"]["thermostatInterface"]["windowOpenMode"]
        self.w.update(patch)
        self.w["externalSensorUids"] = list(
            reversed(patch.get("externalSensorUids", []))
        )
        if self.effect == "timer":
            self.unit["timer"] = {}
        if self.effect == "partial":
            self.w["externalSensorUids"].pop()

    async def op(self, op, user="tester", **data):
        return await panel.handle(
            self.hass,
            user,
            dict(entry="test", uid="test 1", name="Test", op=op, **data),
        )

    async def review(self, chosen=(1, 0), mode="external"):
        state = await self.op("window_read")
        return await self.op(
            "window_review",
            revision=state["revision"],
            draft={"mode": mode, "selected": list(chosen)},
        )

    async def commit(self, review, **kw):
        return await self.op(
            "window_commit", confirm=True, ticket=review["ticket"], **kw
        )

    async def test_roundtrip(self):
        state = await self.op("window_read")
        self.assertEqual(state["choices"], ["Nord", "Süd"])
        check = await self.review()
        self.assertEqual(check["before"], {"mode": "internal", "names": []})
        self.assertEqual(check["after"], {"mode": "external", "names": ["Nord", "Süd"]})
        self.assertFalse(self.writes)
        self.rows.reverse()
        self.w["externalAvailableSensors"].reverse()
        result = await self.commit(check, draft={"mode": "internal", "selected": []})
        self.assertEqual(result["current"], check["after"])
        await self.commit(await self.review([1]))
        await self.commit(await self.review([], "internal"))
        self.assertEqual(
            self.writes,
            [
                {"interfaces": {"thermostatInterface": {"windowOpenMode": p}}}
                for p in (
                    {"sensorMode": "external", "externalSensorUids": ["a", "b"]},
                    {"sensorMode": "external", "externalSensorUids": ["b"]},
                    {"sensorMode": "internal"},
                )
            ],
        )

    async def test_add_fourth_contact_and_restore_three(self):
        for uid, name in (("c", "West"), ("d", "Ost")):
            self.rows.append(dict(self.rows[1], UID=uid, name=name))
        self.w.update(
            sensorMode="external",
            externalAvailableSensors=["d", "b", "c", "a"],
            externalSensorUids=["a", "c", "d"],
        )
        original = await self.op("window_read")
        before = await self.op("regulator_read", include_source=True)
        self.assertEqual(original["selected"], [0, 2, 3])
        self.assertEqual(original["current"]["names"], ["Nord", "West", "Ost"])
        preview = await self.review([3, 0, 2, 1])
        self.assertEqual(preview["before"], original["current"])
        self.assertEqual(preview["after"]["names"], ["Nord", "Süd", "West", "Ost"])
        self.assertFalse(self.writes)
        added = await self.commit(preview)
        self.assertEqual(added["current"], preview["after"])
        self.assertEqual(added, await self.op("window_read"))
        self.assertNotEqual(before["revision"], (await self.op("regulator_read"))["revision"])
        restored = await self.commit(await self.review(original["selected"]))
        self.assertEqual(restored, original)
        after = await self.op("regulator_read", include_source=True)
        self.assertNotEqual(before.pop("sourceRevision"), after.pop("sourceRevision"))
        self.assertEqual(before, after)
        self.assertEqual(await self.op("window_read"), original)
        self.assertEqual(
            self.writes,
            [
                {"interfaces": {"thermostatInterface": {"windowOpenMode": {
                    "sensorMode": "external", "externalSensorUids": selected,
                }}}}
                for selected in (["a", "b", "c", "d"], ["a", "c", "d"])
            ],
        )

    async def test_open_window_blocks_pending_assignment_until_new_review(self):
        self.w.update(sensorMode="external", externalSensorUids=["a"])
        original = await self.op("window_read")
        preview = await self.review()
        self.w["enabled"] = True
        self.assertEqual((await self.op("window_read"))["reason"], "state")
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(preview)
        self.w["enabled"] = False
        self.assertEqual(await self.op("window_read"), original)
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(preview)
        self.assertFalse(self.writes)
        self.assertEqual((await self.commit(await self.review()))["selected"], [0, 1])
        self.assertEqual(len(self.writes), 1)

    async def test_bad_drafts(self):
        for draft in ([], [2], [-1], [0, 0], [True], ["a"], [0.0], ["other"]):
            with self.assertRaisesRegex(api.Problem, "invalid"):
                await self.review(draft)
        for draft in ([], [0]):
            with self.assertRaisesRegex(api.Problem, "invalid"):
                await self.review(draft, "internal")
        self.assertFalse(self.writes)

    async def test_read_only(self):
        for obj, change in (
            (self.h, {"lockedDeviceApiEnabled": True}),
            (self.h, {"state": "unknown"}),
            (self.w, {"enabled": True}),
            (self.w, {"newField": 0}),
            (self.w, {"sensorMode": "other"}),
            (self.w, {"externalAvailableSensors": None}),
            (self.w, {"externalAvailableSensors": ["a", "a"]}),
            (self.w, {"internalSensitivity": "unknown"}),
            (self.w, {"sensorMode": "external", "externalSensorUids": ["missing"]}),
            (self.rows[1], {"isConnected": False}),
            (self.rows[2], {"name": " NORD "}),
            (self.rows[2], {"UID": "a"}),
        ):
            with self.subTest(change=change), patch.dict(obj, change):
                self.assertTrue((await self.op("window_read"))["reason"])
                with self.assertRaisesRegex(api.Problem, "changed"):
                    await self.review()
        self.assertFalse(self.writes)

    async def test_stale(self):
        initial = await self.op("window_read")
        self.rows[1]["name"] = "Geändert"
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.op(
                "window_review",
                revision=initial["revision"],
                draft={"mode": "external", "selected": [0]},
            )
        for obj, change in (
            (self.rows[2], {"name": "Neu"}),
            (self.h, {"boost": {"enabled": True}}),
            (self.w, {"externalAvailableSensors": ["b", "other"]}),
            (self.w, {"sensorMode": "external", "externalSensorUids": ["b"]}),
        ):
            review = await self.review()
            with (
                patch.dict(obj, change),
                self.assertRaisesRegex(api.Problem, "changed"),
            ):
                await self.commit(review)
        self.assertFalse(self.writes)

    async def test_confirm(self):
        review = await self.review()
        with self.assertRaises(api.Problem):
            await self.commit(review, user="other")
        with self.assertRaises(api.Problem):
            await self.op("window_commit", ticket=review["ticket"])
        with self.assertRaises(api.Problem):
            await self.commit(review)
        review = await self.review()
        with self.assertRaises(api.Problem):
            await self.op("commit", confirm=True, ticket=review["ticket"])
        self.assertFalse(self.writes)

    async def test_expired_preview(self):
        with patch.object(panel, "monotonic", return_value=10):
            review = await self.review()
        with (
            patch.object(panel, "monotonic", return_value=310),
            self.assertRaisesRegex(api.Problem, "changed"),
        ):
            await self.commit(review)
        self.assertFalse(self.writes)

    async def test_orphan_display(self):
        self.w.update(sensorMode="external", externalSensorUids=["a", "deleted"])
        state = await self.op("window_read")
        self.assertEqual(state["reason"], "incomplete")
        self.assertEqual(state["current"]["names"], ["Nord", "Unbekannter Kontakt"])
        self.assertFalse(self.writes)

    async def test_no_retry(self):
        for i, effect in enumerate(("ignored", "lost", "partial", "timer"), 1):
            self.effect = effect
            review = await self.review()
            with self.assertRaisesRegex(api.Problem, "verification"):
                await self.commit(review)
            with self.assertRaisesRegex(api.Problem, "changed"):
                await self.commit(review)
            self.assertEqual(len(self.writes), i)
