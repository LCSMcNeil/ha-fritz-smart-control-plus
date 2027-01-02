"""Synthetic box, isolated panel state, no live connections."""

import asyncio
import json
import unittest
from contextlib import nullcontext
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import Unauthorized
from test_plan import plan, unit

from custom_components.fritz_smart_control_plus import api, panel, templates


class Panel(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(
            entry_id="entry",
            title="Test",
            runtime_data=asyncio.Lock(),
            state=ConfigEntryState.LOADED,
            modified_at=1,
            data={},
        )
        self.hass = SimpleNamespace(
            config_entries=SimpleNamespace(async_entries=lambda _: [self.entry]),
            data={panel.PENDING: {}},
            async_add_executor_job=asyncio.to_thread,
        )
        self.old = plan(adaptive=False)
        self.current = self.old
        self.writes = []

        def call(path, body=None):
            self.assertEqual(path, "configuration/units/test%201")
            if body is not None:
                self.writes.append(body)
                change = body["interfaces"]["thermostatInterface"]
                self.current = replace(
                    self.current, adaptive=change["adaptiveHeatingModeEnabled"]
                )
            data = unit(self.current)
            data["interfaces"]["thermostatInterface"]["adaptiveHeatingModeEnabled"] = (
                self.current.adaptive
            )
            return data

        self.enterContext(patch.object(api, "session", return_value=nullcontext(call)))

    async def op(self, op, user="a", **data):
        return await panel.handle(
            self.hass,
            user,
            {"entry": "entry", "uid": "test 1", "name": "Test", "op": op, **data},
        )

    async def review(self):
        return await self.op(
            "review", base=self.old.fields(), draft=plan(adaptive=True).fields()
        )

    async def test_admin(self):
        con = SimpleNamespace(user=SimpleNamespace(is_admin=False))
        with self.assertRaises(Unauthorized):
            panel.command(self.hass, con, {"op": "commit"})
        with self.assertRaises(Unauthorized):
            panel.lock_command(self.hass, con, {"op": "lock_commit"})
        self.assertFalse(self.writes)

    async def test_registration(self):
        self.hass.http = AsyncMock()
        with (
            patch.object(panel.ws, "async_register_command") as register,
            patch.object(panel.panel_custom, "async_register_panel") as show,
        ):
            await panel.register(self.hass)
            self.assertEqual(register.call_count, 2)
            register.assert_any_call(self.hass, panel.command)
            register.assert_any_call(self.hass, panel.lock_command)
            self.assertTrue(show.call_args.kwargs["require_admin"])
            self.assertEqual(show.call_args.kwargs["module_url"], panel.URL)
            cfg = self.hass.http.async_register_static_paths.call_args.args[0][0]
            self.assertTrue(panel.Path(cfg.path).is_file())

    async def test_read_review_commit(self):
        self.assertEqual(await self.op("read"), self.old.fields())
        r = await self.review()
        self.assertTrue(r["after"]["adaptive"])
        self.assertFalse(self.writes)
        with self.assertRaises(api.Problem):
            await self.op("commit", user="b", ticket=r["ticket"], confirm=True)
        result = await self.op("commit", ticket=r["ticket"], confirm=True)
        self.assertTrue(result["adaptive"])
        with self.assertRaises(api.Problem):
            await self.op("commit", ticket=r["ticket"], confirm=True)
        self.assertEqual(
            self.writes,
            [
                {
                    "interfaces": {
                        "thermostatInterface": {"adaptiveHeatingModeEnabled": True}
                    }
                }
            ],
        )

    async def test_adaptive_off_and_back_on_preserves_schedule_and_temperatures(self):
        self.current = plan(adaptive=True)
        original = await self.op("read")
        for enabled in (False, True):
            before = await self.op("read")
            draft = dict(original, adaptive=enabled)
            preview = await self.op("review", base=before, draft=draft)
            self.assertEqual(preview["before"], before)
            self.assertEqual(preview["after"], draft)
            result = await self.op("commit", ticket=preview["ticket"], confirm=True)
            self.assertEqual(result, draft)
            self.assertEqual(await self.op("read"), draft)
        self.assertEqual(
            self.writes,
            [
                {"interfaces": {"thermostatInterface": {"adaptiveHeatingModeEnabled": v}}}
                for v in (False, True)
            ],
        )

    def test_panel_asset_matches_manifest(self):
        root = panel.Path(panel.__file__).parent
        version = json.loads((root / "manifest.json").read_text("utf-8"))["version"]
        self.assertEqual(panel.URL, f"/fritz-smart-control-plus/{version}/panel.js")
        self.assertIn(
            f"<small>{version}</small>", (root / "panel.js").read_text("utf-8")
        )

    async def test_mismatched_target_consumes_ticket(self):
        for field in ("uid", "name"):
            review = await self.review()
            payload = {
                "entry": "entry",
                "op": "commit",
                "ticket": review["ticket"],
                "confirm": True,
            }
            with self.assertRaises(api.Problem):
                await panel.handle(self.hass, "a", {**payload, field: "another"})
            with self.assertRaises(api.Problem):
                await panel.handle(self.hass, "a", payload)
        self.assertFalse(self.writes)

    async def test_concurrent_confirmations_write_once(self):
        review = await self.review()
        results = await asyncio.gather(
            *(
                self.op("commit", ticket=review["ticket"], confirm=True)
                for _ in range(2)
            ),
            return_exceptions=True,
        )
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(sum(isinstance(r, api.Problem) for r in results), 1)
        self.assertIn(plan(adaptive=True).fields(), results)

    async def test_guards(self):
        for confirm, ticket in [(False, True), (True, False)]:
            r = await self.review()
            with self.assertRaises(api.Problem):
                await self.op(
                    "commit", ticket=r["ticket"] if ticket else "bad", confirm=confirm
                )
        r = await self.review()
        with (
            patch.object(panel, "monotonic", return_value=10**14),
            self.assertRaises(api.Problem),
        ):
            await self.op("commit", ticket=r["ticket"], confirm=True)
        r = await self.review()
        self.entry.modified_at = 2
        with self.assertRaises(api.Problem):
            await self.op("commit", ticket=r["ticket"], confirm=True)
        r = await self.review()
        self.current = plan(comfort=24, adaptive=False)
        with self.assertRaises(api.Problem):
            await self.op("commit", ticket=r["ticket"], confirm=True)
        with self.assertRaises(api.Problem):
            await self.review()
        self.assertFalse(self.writes)

    async def test_validation(self):
        for update in (
            {"mon": "10:00-11:00, 10:30-12:00"},
            {"comfort": 30},
            {"adaptive": None},
            {"mon": "05:05-08:00"},
            {"mon": "-"},
            {"reduced": 22},
        ):
            with self.assertRaises(api.Problem):
                await self.op(
                    "review",
                    base=self.old.fields(),
                    draft={**self.old.fields(), **update},
                )
        self.assertFalse(self.writes)

    async def test_template(self):
        raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        raw.update(UID="t", applyType=[templates.TEMP], private="private-content")
        raw["template"]["isAutoCreated"] = False

        def call(path):
            return {
                "configuration/templates/t": raw,
                "overview/units": [unit(plan())],
                "configuration/units/test%201": unit(plan()),
            }[path]

        with patch.object(api, "session", return_value=nullcontext(call)):
            result = await self.op("template", uid="t")
            self.assertFalse(result["limited"])
            self.assertNotIn("private-content", str(result))
            raw["applyType"] = ["other", templates.TEMP]
            result = await self.op("template", uid="t")
            self.assertTrue(result["limited"])
            self.assertEqual(result["setting"], "18 °C")
            raw["template"]["timer"] = unit(plan())["timer"]
            self.assertIsNone((await self.op("template", uid="t"))["times"])
            raw["applyType"] = [templates.TIME]
            weekly = await self.op("template", uid="t")
            self.assertIsNone(weekly["setting"])
            self.assertTrue(weekly["limited"])
            self.assertEqual(weekly["reason"], "extra")
            self.assertEqual(
                (await self.op("template", uid="t"))["times"]["mon"], "05:30-08:00"
            )
            raw["template"]["interfaces"] = {
                "thermostatInterface": {
                    "mode": "summerPeriod",
                    "summerPeriod": {"enabled": False},
                }
            }
            raw["applyType"] = ["thermostatOnOff", "thermostatTimetable"]
            result = await self.op("template", uid="t")
            self.assertFalse(result["limited"])
            self.assertIsNone(result["reason"])
            self.assertIn("Aus", result["summer"])
            raw["template"].pop("interfaces")
            raw["applyType"] = [templates.TIME]
            self.assertFalse((await self.op("template", uid="t"))["limited"])
        self.assertFalse(self.writes)

    def test_summer_calendar(self):
        h = {
            "mode": "summerPeriod",
            "summerPeriod": {
                "enabled": True,
                "startTime": 525600,
                "endTime": 59 * 1440,
            },
        }
        self.assertEqual(panel.summer_period(h), "31.12. bis 29.02.")
        h["summerPeriod"]["startTime"] = 1
        self.assertIsNone(panel.summer_period(h))
        h["summerPeriod"] = {"enabled": False}
        self.assertIn("Aus", panel.summer_period(h))
        self.assertIsNone(panel.summer_period({"mode": "unknown"}))

    def test_no_assumed_target(self):
        self.assertEqual(panel.current_presets({"name": "Example 19 degrees"}), {})
        self.assertEqual(
            panel.current_presets(unit(plan())), {"comfort": 20, "reduced": 18}
        )
