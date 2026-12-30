"""Synthetic template editing via the actual websocket handler."""

import unittest
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch

import test_panel
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api, templates


class Editing(unittest.IsolatedAsyncioTestCase):
    op = test_panel.Panel.op

    def setUp(self):
        test_panel.Panel.setUp(self)
        self.raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        self.raw.update(UID="test 1", applyType=["thermostatOnOff", templates.TIME])
        self.raw["template"].update(
            isAutoCreated=False,
            timer=unit(plan())["timer"],
            interfaces={
                "thermostatInterface": {
                    "mode": "summerPeriod",
                    "summerPeriod": {"enabled": False},
                }
            },
        )
        self.ignore = False

        def call(path, body=None):
            if path == "configuration/units/test%201" and body is None:
                return unit(plan())
            if path == "overview/units" and body is None:
                return [unit(plan())]
            self.assertEqual(path, "configuration/templates/test%201")
            if body is not None:
                self.assertEqual(set(body), {"UID", "template"})
                self.assertEqual(body["UID"], "test 1")
                self.writes.append(body["template"])
                if not self.ignore:
                    self.raw["template"].update(deepcopy(body["template"]))
            return deepcopy(self.raw)

        self.enterContext(patch.object(api, "session", return_value=nullcontext(call)))

    async def review(self, **changes):
        p = await self.op("template")
        base = p["editable"]
        draft = {**base, **(changes or {"mon": "06:00-07:00, 16:00-18:00"})}
        r = await self.op(
            "template_review", base=base, draft=draft, revision=p["revision"]
        )
        self.assertEqual(r["after"], draft)
        self.assertFalse(self.writes)
        return r["ticket"]

    async def test_companion_preserved(self):
        old = deepcopy(self.raw["template"]["interfaces"])
        self.assertTrue((await self.op("template"))["limited"])
        ticket = await self.review()
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"timer"})
        self.assertEqual(self.raw["template"]["interfaces"], old)
        self.assertEqual(
            (await self.op("template"))["times"]["mon"], "06:00-07:00, 16:00-18:00"
        )
        with self.assertRaises(api.Problem):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(len(self.writes), 1)

    async def test_fixed(self):
        self.raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        self.raw.update(UID="test 1", applyType=[templates.TEMP])
        self.raw["template"]["isAutoCreated"] = False
        ticket = await self.review(temperature=19.5)
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"interfaces"})
        self.assertEqual((await self.op("template"))["setting"], "19.5 °C")

    async def test_conflict(self):
        ticket = await self.review()
        self.raw["template"]["interfaces"]["thermostatInterface"]["summerPeriod"][
            "enabled"
        ] = True
        with self.assertRaises(api.Problem):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertFalse(self.writes)

    async def test_mixed_ticket(self):
        ticket = await self.review()
        with self.assertRaises(api.Problem):
            await self.op("commit", ticket=ticket, confirm=True)
        self.assertFalse(self.writes)

    async def test_stale(self):
        ticket = await self.review()
        with (
            patch.object(test_panel.panel, "monotonic", return_value=float("inf")),
            self.assertRaises(api.Problem),
        ):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertFalse(self.writes)

    async def test_verification(self):
        self.ignore = True
        ticket = await self.review()
        with self.assertRaisesRegex(api.Problem, "verification"):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(len(self.writes), 1)

    async def test_invalid(self):
        for changes in (
            {"mon": "10:00-09:00"},
            {"comfort": 25},
            {"mon": "05:00-07:00, 06:00-08:00"},
        ):
            with self.assertRaises(api.Problem):
                await self.review(**changes)
        self.raw["applyType"].append("other")
        self.assertNotIn("editable", await self.op("template"))
        self.assertFalse(self.writes)

    async def test_approval(self):
        ticket = await self.review()
        with self.assertRaises(api.Problem):
            await self.op("template_commit", ticket=ticket, user="b", confirm=True)
        with self.assertRaises(api.Problem):
            await self.op("template_commit", ticket=ticket)
        self.assertFalse(self.writes)

    async def test_week_only(self):
        self.raw["applyType"] = [templates.TIME]
        self.raw["template"].pop("interfaces")
        ticket = await self.review(sat="08:00-09:00")
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"timer"})

    async def test_foreign_action(self):
        self.raw["template"]["interfaces"]["thermostatInterface"] = {"mode": "boost"}
        self.assertNotIn("editable", await self.op("template"))
        self.assertFalse(self.writes)

    async def test_revision_before_review(self):
        preview = await self.op("template")
        self.raw["template"]["interfaces"]["thermostatInterface"]["summerPeriod"][
            "enabled"
        ] = True
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.op(
                "template_review",
                base=preview["editable"],
                draft=dict(preview["editable"], fri="08:00-09:00"),
                revision=preview["revision"],
            )
        self.assertFalse(self.writes)

    async def test_inactive_holiday_settings(self):
        h = self.raw["template"]["interfaces"]["thermostatInterface"]
        h.update(
            mode="summerAndHolidayPeriods",
            holidayPeriods={
                "periods": [],
                "temperature": {"mode": "temperature", "celsius": 16},
            },
        )
        expected = deepcopy(h)
        ticket = await self.review()
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(
            self.raw["template"]["interfaces"]["thermostatInterface"], expected
        )
        self.assertEqual(set(self.writes[0]), {"timer"})
        self.assertTrue((await self.op("template"))["limited"])

    async def test_holiday_action_stays_blocked(self):
        self.raw["applyType"].append("thermostatHoliday")
        self.assertNotIn("editable", await self.op("template"))
        self.assertFalse(self.writes)

    async def test_inactive_mode(self):
        self.raw["applyType"] = [templates.TIME]
        self.raw["template"]["interfaces"] = {
            "thermostatInterface": {"mode": "unknown"}
        }
        ticket = await self.review()
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"timer"})
