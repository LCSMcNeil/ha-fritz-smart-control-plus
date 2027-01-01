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

        self.realistic_unit = unit(plan())
        self.realistic_unit["interfaces"]["thermostatInterface"]["summerPeriod"] = {
            "enabled": False
        }
        self.activations = 0

        def call(path, body=None, *, post=False):
            if post:
                self.assertEqual(path, "overview/templates/test%201")
                self.assertEqual(body, {"triggerEvent": True})
                self.activations += 1
                return
            if path == "configuration/units/test%201" and body is None:
                return deepcopy(self.realistic_unit)
            if path == "overview/units" and body is None:
                return [unit(plan())]
            self.assertEqual(path, "configuration/templates/test%201")
            if body is not None:
                self.assertEqual(set(body), {"UID", "template"})
                self.assertEqual(body["UID"], "test 1")
                self.writes.append(body["template"])
                if not self.ignore:
                    submitted = deepcopy(body["template"])
                    settings = submitted.get("interfaces", {}).get(
                        "thermostatInterface", {}
                    )
                    actions = []
                    if settings.get("mode") == "summerPeriod":
                        actions.append("thermostatOnOff")
                        h = (
                            self.raw["template"]
                            .setdefault("interfaces", {})
                            .setdefault("thermostatInterface", {})
                        )
                        h.setdefault("mode", "summerPeriod")
                        h["summerPeriod"] = settings["summerPeriod"]
                    elif settings:
                        actions.append(templates.TEMP)
                        self.raw["template"]["interfaces"] = submitted["interfaces"]
                    if "timer" in submitted:
                        actions.append(templates.TIME)
                        self.raw["template"]["timer"] = submitted["timer"]
                    self.raw["applyType"] = actions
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
        self.assertFalse((await self.op("template"))["limited"])
        ticket = await self.review()
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"interfaces", "timer"})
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
        self.raw["template"]["interfaces"]["thermostatInterface"][
            "summerPeriod"
        ].update(startTime=1440, endTime=2880)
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
        self.assertEqual(set(self.writes[0]), {"interfaces", "timer"})
        self.assertFalse((await self.op("template"))["limited"])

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

    async def activation(self):
        rev = (await self.op("template"))["revision"]
        return await self.op("activate_review", revision=rev)

    async def compare(self):
        rev = (await self.op("template"))["revision"]
        return await self.op("template_compare", revision=rev)

    async def test_comparison_has_no_ticket_and_preserves_pending_approval(self):
        self.raw["template"]["timer"] = unit(plan(mon="-", fri="08:00-11:00"))["timer"]
        report = await self.compare()
        self.assertNotIn("ticket", report)
        self.assertFalse(self.hass.data[test_panel.panel.PENDING])
        self.assertEqual(
            report["devices"][0]["previous"], {"mon": "05:30-08:00", "fri": "-"}
        )
        self.assertEqual(report["fields"]["fri"], "08:00-11:00")
        self.assertNotIn("test 1", str(report))
        ticket = await self.review()
        await self.compare()
        self.assertEqual(
            self.hass.data[test_panel.panel.PENDING][("a", "entry")][0], ticket
        )
        self.assertEqual(self.activations, 0)
        self.assertFalse(self.writes)

    async def test_compare_always_refreshes_and_rejects_stale_preview(self):
        rev = (await self.op("template"))["revision"]
        first = await self.op("template_compare", revision=rev)
        self.assertFalse(first["devices"][0]["changes"])
        self.realistic_unit["timer"] = unit(plan(sat="08:00-09:00"))["timer"]
        second = await self.op("template_compare", revision=rev)
        self.assertEqual(second["devices"][0]["previous"], {"sat": "08:00-09:00"})
        self.raw["name"] = "New"
        with self.assertRaisesRegex(api.Problem, "changed"):
            await self.op("template_compare", revision=rev)
        self.assertEqual(self.activations, 0)
        self.assertFalse(self.writes)

    async def test_fixed_comparison_uses_only_explicit_target(self):
        self.raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        self.raw.update(UID="test 1", applyType=[templates.TEMP])
        self.raw["template"]["isAutoCreated"] = False
        h = self.realistic_unit["interfaces"]["thermostatInterface"]
        for value, label in [
            ({"mode": "temperature", "celsius": 20.5}, "20,5 °C"),
            ({"mode": "comfort"}, "Komfort"),
            ({"mode": "reduced"}, "Eco"),
            ({"mode": "unknown", "celsius": 20}, None),
        ]:
            h["setPointTemperature"] = value
            result = await self.compare()
            self.assertEqual(result["devices"][0]["target"], label)
            self.assertEqual(result["fields"], {"temperature": 18})
        self.assertFalse(self.writes)

    async def test_duplicate_unit_id_blocks_activation_after_review(self):
        approval = await self.activation()
        original = api.session(None).__enter__()

        def duplicate(path, *args, **kwargs):
            if path == "overview/units":
                return [unit(plan()), unit(plan())]
            return original(path, *args, **kwargs)

        with patch.object(api, "session", return_value=nullcontext(duplicate)):
            with self.assertRaises(templates.TemplateError):
                await self.op("template")
            with self.assertRaises(templates.TemplateError):
                await self.op(
                    "activate_commit", ticket=approval["ticket"], confirm=True
                )
        self.assertEqual(self.activations, 0)

    async def test_ambiguous_names_block_combined_template(self):
        self.raw["template"]["memberUnitUids"].append("test 2")
        original = api.session(None).__enter__()

        def ambiguous(path, *args, **kwargs):
            if path == "overview/units":
                return [unit(plan()), dict(unit(plan()), UID="test 2", name=" TEST ")]
            return original(path, *args, **kwargs)

        with patch.object(api, "session", return_value=nullcontext(ambiguous)):
            result = await self.op("template")
            self.assertTrue(result["limited"])
            self.assertEqual(result["edit_reason"], "members")
            self.assertNotIn("editable", result)
            with self.assertRaises(templates.TemplateError):
                await self.op("template_compare", revision="obsolete")
        self.assertEqual(self.activations, 0)

    async def test_combined_invalid_summer_stays_blocked(self):
        h = self.raw["template"]["interfaces"]["thermostatInterface"]
        h["summerPeriod"] = {"enabled": True, "startTime": 0, "endTime": 0}
        result = await self.op("template")
        self.assertTrue(result["limited"])
        self.assertNotIn("editable", result)
        with self.assertRaises(api.Problem):
            await self.op("template_compare", revision="obsolete")
        self.assertEqual(self.activations, 0)

    async def test_activation_waits_only_for_reads(self):
        self.raw["template"]["timer"] = unit(plan(fri="10:00-12:00"))["timer"]
        r = await self.activation()
        original = api.session(None).__enter__()
        reads = []

        def delayed(path, body=None, *, post=False):
            if self.activations and path.startswith("configuration/units/"):
                reads.append(path)
                if len(reads) == 1:
                    raise TimeoutError
                if len(reads) == 3:
                    self.realistic_unit["timer"] = deepcopy(
                        self.raw["template"]["timer"]
                    )
            return original(path, body, post=post)

        with (
            patch.object(api, "session", return_value=nullcontext(delayed)),
            patch.object(test_panel.panel, "sleep"),
        ):
            result = await self.op("activate_commit", ticket=r["ticket"], confirm=True)
        self.assertTrue(result["verified"])
        self.assertEqual(len(reads), 3)
        self.assertEqual(self.activations, 1)

    async def test_activation_conflicting_readback_is_final(self):
        r = await self.activation()
        original = api.session(None).__enter__()

        def changed(path, body=None, *, post=False):
            result = original(path, body, post=post)
            if post:
                self.realistic_unit["timer"] = unit(plan(tue="06:00-07:00"))["timer"]
            return result

        with (
            patch.object(api, "session", return_value=nullcontext(changed)),
            patch.object(test_panel.panel, "sleep") as pause,
        ):
            result = await self.op("activate_commit", ticket=r["ticket"], confirm=True)
        self.assertFalse(result["verified"])
        pause.assert_not_called()
        self.assertEqual(self.activations, 1)

    async def test_activation_failed_post_is_never_retried(self):
        r = await self.activation()
        original = api.session(None).__enter__()

        def uncertain(path, body=None, *, post=False):
            result = original(path, body, post=post)
            if post:
                raise TimeoutError
            return result

        with (
            patch.object(api, "session", return_value=nullcontext(uncertain)),
            self.assertRaisesRegex(api.Problem, "verification"),
        ):
            await self.op("activate_commit", ticket=r["ticket"], confirm=True)
        self.assertEqual(self.activations, 1)

    async def test_activation(self):
        r = await self.activation()
        self.assertIn("Aus", r["activation"]["summer"])
        self.assertEqual(self.activations, 0)
        self.assertTrue(
            (await self.op("activate_commit", ticket=r["ticket"], confirm=True))[
                "verified"
            ]
        )
        with self.assertRaises(api.Problem):
            await self.op("activate_commit", ticket=r["ticket"], confirm=True)
        self.assertEqual(self.activations, 1)
        self.assertFalse(self.writes)

    async def test_wrong_approval(self):
        with self.assertRaises(api.Problem):
            await self.op("activate_commit", ticket=await self.review(), confirm=True)
        with self.assertRaises(api.Problem):
            await self.op("activate_commit", ticket=(await self.activation())["ticket"])
        self.assertEqual(self.activations, 0)

    async def test_activation_conflict(self):
        r = await self.activation()
        self.realistic_unit["timer"] = unit(plan(fri="09:00-10:00"))["timer"]
        with self.assertRaises(api.Problem):
            await self.op("activate_commit", ticket=r["ticket"], confirm=True)
        self.assertEqual(self.activations, 0)

    async def test_unverified(self):
        self.raw["template"]["timer"] = unit(plan(fri="09:00-10:00"))["timer"]
        r = await self.activation()
        self.assertFalse(
            (await self.op("activate_commit", ticket=r["ticket"], confirm=True))[
                "verified"
            ]
        )
        self.assertEqual(self.activations, 1)

    async def test_bad_summer(self):
        self.raw["template"]["interfaces"]["thermostatInterface"]["summerPeriod"] = {
            "enabled": True
        }
        self.assertNotIn("revision", await self.op("template"))
        with self.assertRaises(api.Problem):
            await self.op("activate_review", revision="obsolete")
        self.assertEqual(self.activations, 0)

    async def test_add_summer(self):
        self.raw["applyType"] = [templates.TIME]
        self.raw["template"].pop("interfaces")
        ticket = await self.review(summerStart="29.02.", summerEnd="30.09.")
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"interfaces", "timer"})
        self.assertEqual((await self.op("template"))["summer"], "29.02. bis 30.09.")
        self.assertEqual(self.activations, 0)

    async def test_summer_and_time(self):
        ticket = await self.review(
            summerStart="01.05.", summerEnd="31.08.", tue="06:00-07:00"
        )
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(set(self.writes[0]), {"interfaces", "timer"})
        self.assertEqual((await self.op("template"))["summer"], "01.05. bis 31.08.")
        self.assertEqual(self.activations, 0)

    async def test_invalid_calendar(self):
        for start, end in [("31.04.", "30.05."), ("01.01.", ""), ("01.05.", "01.05.")]:
            with self.assertRaises(api.Problem):
                await self.review(summerStart=start, summerEnd=end)
        self.assertFalse(self.writes)

    async def test_preserve_enabled_summer_on_week_change(self):
        h = self.raw["template"]["interfaces"]["thermostatInterface"]
        h["summerPeriod"] = {
            "enabled": True,
            "startTime": 120 * 1440,
            "endTime": 229 * 1440,
        }
        original = deepcopy(h["summerPeriod"])
        ticket = await self.review()
        await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(
            self.writes[0]["interfaces"]["thermostatInterface"]["summerPeriod"],
            original,
        )
        self.assertEqual(self.raw["applyType"], ["thermostatOnOff", templates.TIME])
        self.assertEqual(self.activations, 0)

    async def test_old_snapshot_then_normalized_response(self):
        old = deepcopy(self.raw)
        ticket = await self.review()
        original = api.session(None).__enter__()
        stale = [old, TimeoutError()]

        def read(path, body=None):
            data = original(path, body)
            if (
                self.writes
                and body is None
                and path.startswith("configuration/templates/")
            ):
                if stale:
                    item = stale.pop(0)
                    if isinstance(item, Exception):
                        raise item
                    return item
                data["applyType"].reverse()
                data["template"]["interfaces"]["thermostatInterface"].update(
                    mode="summerAndHolidayPeriods", holidayPeriods={"periods": []}
                )
            return data

        with (
            patch.object(api, "session", return_value=nullcontext(read)),
            patch("custom_components.fritz_smart_control_plus.template_editor.sleep"),
        ):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertFalse(stale)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.activations, 0)

    async def test_unexpected_post_write_change(self):
        ticket = await self.review()
        original = api.session(None).__enter__()

        def read(path, body=None):
            data = original(path, body)
            if body is not None:
                self.raw["name"] = "Different"
            return data

        with (
            patch.object(api, "session", return_value=nullcontext(read)),
            self.assertRaisesRegex(api.Problem, "verification"),
        ):
            await self.op("template_commit", ticket=ticket, confirm=True)
        self.assertEqual(len(self.writes), 1)
