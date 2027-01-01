"""Simulate template storage. Reject all writes to units and activation endpoints."""

import unittest
from contextlib import nullcontext
from copy import deepcopy
from unittest.mock import patch

import test_panel
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api, template_manager
from custom_components.fritz_smart_control_plus import templates as t


class Library(unittest.IsolatedAsyncioTestCase):
    op = test_panel.Panel.op

    def setUp(self):
        test_panel.Panel.setUp(self)
        self.unit = unit(plan())
        self.h = self.unit["interfaces"]["thermostatInterface"]
        self.h["summerPeriod"] = {"enabled": True, "startTime": 1440, "endTime": 2880}
        self.probe = dict(self.unit, UID="second", name="Room B")
        self.raw = t.fixed_body("Old", {"test 1": "Test"}, 18)
        self.raw.update(UID="old", applyType=[t.TEMP])
        self.raw["template"]["isAutoCreated"] = False
        self.records = {"old": self.raw}
        self.effect = ""
        self.enterContext(
            patch.object(api, "session", return_value=nullcontext(self.box))
        )
        self.enterContext(patch.object(template_manager, "sleep"))

    def box(self, path, body=None, *, post=False):
        if body is None:
            self.assertFalse(post)
            if path == t.OVERVIEW:
                return [{"UID": k, "name": v["name"]} for k, v in self.records.items()]
            if path == "overview/units":
                return [self.unit, self.probe]
            if path == "configuration/units/test%201":
                return deepcopy(self.unit)
            self.assertTrue(path.startswith(t.ROOT + "/"))
            return deepcopy(self.records[path.split("/")[-1]])
        self.writes.append(deepcopy(body))
        if post:
            self.assertEqual(path, t.ROOT)
            raw = deepcopy(body)
            settings = raw["template"]
            self.assertEqual(settings["memberType"], "thermostat")
            settings["isAutoCreated"] = False
            actions = [t.TEMP]
            if "timer" in settings:
                actions = [t.TIME]
                if "interfaces" in settings:
                    actions.append("thermostatOnOff")
            raw.update(UID="new", applyType=actions)
            if self.effect == "lost":
                raise TimeoutError
            if self.effect == "wrong":
                raw["template"]["memberUnitUids"] = ["second"]
            if self.effect == "extra":
                raw["applyType"].append("extra")
            if self.effect != "ignored":
                self.records["new"] = raw
            return {"UID": "new"}
        self.assertEqual(path, t.ROOT + "/old")
        self.assertEqual(set(body), {"UID", "name"})
        self.raw.update(body)
        if self.effect == "alter":
            self.raw["delayTime"] = 30

    async def fixed(self, title="New", **kw):
        draft = {
            "kind": "fixed",
            "title": title,
            "rooms": {"test 1": "Test", "second": "Room B"},
            "temperature": 16.5,
        }
        return await self.op("library_review", draft=draft | kw)

    async def existing(self, kind):
        info = await self.op("template", uid="old")
        return await self.op(
            "library_review",
            uid="old",
            name="Old",
            revision=info["revision"],
            draft={"kind": kind, "title": "New"},
        )

    async def commit(self, result, **extra):
        return await test_panel.panel.handle(
            self.hass,
            "a",
            {
                "entry": "entry",
                "op": "library_commit",
                "ticket": result["ticket"],
                "confirm": True,
            }
            | extra,
        )

    async def test_fixed(self):
        result = await self.fixed()
        self.assertEqual(result["library"]["rooms"], ["Test", "Room B"])
        self.assertFalse(self.writes)
        self.assertEqual((await self.commit(result))["uid"], "new")
        with self.assertRaises(api.Problem):
            await self.commit(result)
        self.assertEqual(self.writes, [t.fixed_body("New", ["test 1", "second"], 16.5)])

    async def test_bad_names_and_payloads(self):
        for title in ["", " old ", "OLD", "Ｏｌｄ", "A" * 40, "😎" * 21, "A\nB"]:
            with self.assertRaises(api.Problem):
                await self.fixed(title)
        for arg in [
            {"temperature": False},
            {"temperature": 12.3},
            {"rooms": {}},
            {"rooms": {"test 1": "Renamed"}},
            {"triggerEvent": True},
        ]:
            with self.assertRaises(api.Problem):
                await self.fixed(**arg)
        self.assertFalse(self.writes)

    async def test_copy(self):
        await self.commit(await self.existing("copy"))
        self.assertEqual(self.writes, [t.fixed_body("New", ["test 1"], 18)])
        self.assertEqual(self.raw["name"], "Old")

    async def test_rename(self):
        before = deepcopy(self.raw)
        await self.commit(await self.existing("rename"))
        self.assertEqual(self.raw, before | {"name": "New"})
        self.assertEqual(len(self.records), 1)

    async def test_guard(self):
        review = await self.existing("copy")
        self.raw["template"]["interfaces"]["thermostatInterface"][
            "setPointTemperature"
        ]["celsius"] = 20
        with self.assertRaises(api.Problem):
            await self.commit(review)
        review = await self.fixed()
        self.records["race"] = {"name": "NEW"}
        with self.assertRaises(api.Problem):
            await self.commit(review)
        self.assertFalse(self.writes)

    async def test_wrong_ticket(self):
        for extra in [
            {"confirm": False},
            {"ticket": "bad"},
            {"uid": "old"},
            {"op": "template_commit"},
        ]:
            with self.assertRaises(api.Problem):
                await self.commit(await self.fixed(), **extra)
        self.assertFalse(self.writes)

    async def test_verification(self):
        for effect in ["lost", "ignored", "wrong", "extra", "alter"]:
            self.records.pop("new", None)
            self.effect = effect
            review = await self.existing("rename" if effect == "alter" else "copy")
            with self.assertRaisesRegex(api.Problem, "verification"):
                await self.commit(review)
        self.assertEqual(len(self.writes), 5)

    async def week(self, **changes):
        item = await self.op("library_source")
        fields = item["fields"] | changes
        return await self.op(
            "library_review",
            revision=item["revision"],
            draft={"kind": "week", "title": "Special", "fields": fields},
        )

    async def test_special(self):
        review = await self.week(sun="07:00-08:00, 17:00-18:00")
        self.assertEqual(review["library"]["fields"]["summerStart"], "02.01.")
        await self.commit(review)
        body = self.writes[0]["template"]
        self.assertEqual(
            body["interfaces"]["thermostatInterface"]["summerPeriod"],
            self.h["summerPeriod"],
        )
        self.assertEqual(
            set(body), {"memberType", "memberUnitUids", "timer", "interfaces"}
        )
        self.assertEqual(len(body["timer"]["weekly"]), 6)
        self.assertEqual(self.unit["timer"], unit(plan())["timer"])

    async def test_week_guard(self):
        for changes in [
            {"mon": "07:03-09:00"},
            {"sun": "06:00-10:00, 09:00-11:00"},
            {"summerStart": "31.02."},
            {"adaptive": True},
            {"temperature": 18},
        ]:
            with self.assertRaises(api.Problem):
                await self.week(**changes)
        review = await self.week()
        self.h["summerPeriod"] = {"enabled": False}
        with self.assertRaises(api.Problem):
            await self.commit(review)
        self.assertFalse(self.writes)
        await self.commit(await self.week())
        self.assertEqual(
            self.writes[0]["template"]["interfaces"]["thermostatInterface"][
                "summerPeriod"
            ],
            {"enabled": False},
        )

    async def test_copy_blocked_when_delayed_or_automatic(self):
        for change in [
            {"scenario": {"type": "test"}},
            {"delayTime": 30},
            {"applyType": [t.TEMP, "extra"]},
        ]:
            with patch.dict(self.raw, change), self.assertRaises(api.Problem):
                await self.op(
                    "library_review",
                    uid="old",
                    name="Old",
                    revision="old",
                    draft={"kind": "copy", "title": "Special"},
                )
        self.raw["template"]["isAutoCreated"] = True
        with self.assertRaises(api.Problem):
            await self.existing("rename")
        self.assertFalse(self.writes)

    async def test_catalog_changed(self):
        review = await self.fixed()
        self.raw["name"] = "Different"
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.commit(review)
        self.assertFalse(self.writes)

    async def test_weekly_copy(self):
        for season in [True, False]:
            self.records.pop("new", None)
            self.raw["applyType"] = [t.TIME]
            self.raw["template"].update(timer=self.unit["timer"], interfaces={})
            if season:
                self.raw["applyType"].append("thermostatOnOff")
                self.raw["template"]["interfaces"] = {
                    "thermostatInterface": {
                        "mode": "summerPeriod",
                        "summerPeriod": {"enabled": False},
                    }
                }
            await self.commit(await self.existing("copy"))
            self.assertEqual("interfaces" in self.writes[-1]["template"], season)
