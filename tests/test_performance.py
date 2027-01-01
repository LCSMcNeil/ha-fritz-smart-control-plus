"""Simulated exports and panel reads. No network or support files."""

import asyncio
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

import test_plugs
import test_windows
import voluptuous as vol
from test_plan import plan, unit

from custom_components import fritz_smart_control_plus as integration
from custom_components.fritz_smart_control_plus import (
    api,
    button,
    config_flow,
    panel,
    sensor,
    templates,
)


class Browse(unittest.TestCase):
    def browse(self, tab, handler, uid=None):
        call = Mock(side_effect=handler)
        with patch.object(api, "session", return_value=nullcontext(call)) as login:
            result = panel.browse({}, tab, uid)
        login.assert_called_once_with({})
        paths = [arg.args[0] for arg in call.call_args_list]
        self.assertTrue(
            all(len(arg.args) == 1 and not arg.kwargs for arg in call.call_args_list)
        )
        self.assertEqual(paths.count("overview/units"), 1)
        return result, paths

    def test_schedule(self):
        first = unit(plan())
        second = dict(first, UID="second", name="Second")
        rows = {"overview/units": [first, second], "configuration/units/second": second}
        view, paths = self.browse("plan", rows.__getitem__, "second")
        self.assertEqual(paths, list(rows))
        self.assertEqual(view["uid"], "second")
        self.assertEqual(view["item"]["mon"], "05:30-08:00")

    def test_unsupported_keeps_picker(self):
        row = unit(plan())
        view, _ = self.browse(
            "plan",
            lambda path: [row] if path == "overview/units" else dict(row, timer={}),
        )
        self.assertIn("error", view)
        self.assertIsNone(view["item"])
        self.assertEqual(view["list"], {"test 1": "Test"})

    def test_empty(self):
        view, paths = self.browse("plan", lambda path: [])
        self.assertEqual(paths, ["overview/units"])
        self.assertIsNone(view["uid"])

    def test_outlet_and_window(self):
        for tab, cls in [
            ("plugs", test_plugs.Plugs),
            ("windows", test_windows.Windows),
        ]:
            obj = cls()
            self.addCleanup(obj.doCleanups)
            obj.setUp()
            view, paths = self.browse(tab, obj.box)
            self.assertIn("revision", view["item"])
            self.assertEqual(len(paths), 2)
            self.assertFalse(obj.writes)

    def test_template(self):
        raw = templates.fixed_body("Test", {"test 1": "Test"}, 18)
        raw.update(UID="a", applyType=[templates.TEMP])
        raw["template"]["isAutoCreated"] = False
        rows = {
            "overview/templates": [raw],
            "configuration/templates/a": raw,
            "overview/units": [unit(plan())],
        }
        view, paths = self.browse("templates", rows.__getitem__)
        self.assertEqual(paths, list(rows))
        self.assertEqual(view["item"]["editable"], {"temperature": 18})


class Diagnostics(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.entry = SimpleNamespace(
            data={},
            entry_id="demo",
            title="Test",
            runtime_data=integration.Runtime(),
            options={},
        )
        self.runtime = self.entry.runtime_data
        self.hass = SimpleNamespace(is_stopping=False)
        self.coordinator = SimpleNamespace(
            hass=self.hass, config_entry=self.entry, async_refresh=AsyncMock()
        )
        self.refresh = button.RefreshDiagnostics(self.entry)

    async def start(self):
        task = asyncio.create_task(sensor.ValveCoordinator.run(self.coordinator))

        async def shutdown():
            self.hass.is_stopping = True
            self.runtime.wake.set()
            await asyncio.wait_for(task, 1)

        self.addAsyncCleanup(shutdown)
        await asyncio.sleep(0)

    async def change(self, minutes):
        self.entry.options["support_interval"] = minutes
        await integration._updated(self.hass, self.entry)
        await asyncio.sleep(0)

    async def test_default_and_options(self):
        flow = config_flow.Editor()
        flow.handler = "test"
        flow.hass = MagicMock()
        flow.hass.config_entries.async_get_known_entry.return_value = self.entry
        flow.hass.async_add_executor_job = asyncio.to_thread
        flow.hass.config.language = "de"
        self.entry.options = {"unrelated": True}
        with patch.object(api, "devices", return_value={"test": "Test"}):
            init = await flow.async_step_init()
            data = init["data_schema"]({"uid": "__diagnostics__"})
            form = await flow.async_step_init(data)
        schema = form["data_schema"]
        self.assertEqual(schema({}), {"support_interval": "15"})
        for minutes in (0, 5, 10, 15, 30, 60):
            result = await flow.async_step_diagnostics(
                schema({"support_interval": str(minutes)})
            )
            self.assertEqual(
                result["data"], {"unrelated": True, "support_interval": minutes}
            )
        with self.assertRaises(vol.Invalid):
            schema({"support_interval": "1"})

    async def test_manual_only_and_coalescing(self):
        self.entry.options["support_interval"] = 0
        await self.start()
        self.coordinator.async_refresh.assert_not_called()
        await self.refresh.async_press()
        await self.refresh.async_press()
        await asyncio.sleep(0)
        self.coordinator.async_refresh.assert_awaited_once()
        self.assertFalse(self.runtime.manual)
        self.assertFalse(self.runtime.exporting)

    async def test_press_while_running(self):
        async def running():
            self.assertTrue(self.runtime.exporting)
            await self.refresh.async_press()
            self.assertFalse(self.runtime.manual)

        self.coordinator.async_refresh.side_effect = running
        await self.start()
        self.coordinator.async_refresh.assert_awaited_once()
        self.assertFalse(self.runtime.exporting)

    async def test_interval_changes_without_restart(self):
        with patch.object(sensor, "monotonic", return_value=1000) as clock:
            await self.start()
            self.coordinator.async_refresh.assert_awaited_once()
            clock.return_value = 1301
            await self.change(10)
            self.coordinator.async_refresh.assert_awaited_once()
            await self.change(5)
            self.assertEqual(self.coordinator.async_refresh.await_count, 2)
            await self.change(0)
            clock.return_value = 9000
            await self.change(0)
            self.assertEqual(self.coordinator.async_refresh.await_count, 2)
            await self.change(60)
            self.assertEqual(self.coordinator.async_refresh.await_count, 3)

    async def test_slow_export_has_no_catch_up_burst(self):
        self.entry.options["support_interval"] = 5
        with patch.object(sensor, "monotonic", return_value=100) as clock:

            async def delay():
                clock.return_value = 430

            self.coordinator.async_refresh.side_effect = delay
            await self.start()
            self.coordinator.async_refresh.assert_awaited_once()

    async def test_platform_setup(self):
        hass = MagicMock()
        hass.config_entries.async_forward_entry_setups = AsyncMock()
        hass.http.async_register_static_paths = AsyncMock()
        hass.data = {}
        entry = MagicMock(pref_disable_polling=False)
        with patch.object(panel, "register", new=AsyncMock()) as register:
            self.assertTrue(await integration.async_setup(hass, {}))
            register.assert_awaited_once_with(hass)
        self.assertTrue(await integration.async_setup_entry(hass, entry))
        self.assertIsInstance(entry.runtime_data, integration.Runtime)
        self.assertEqual(set(integration.PLATFORMS), {"button", "sensor"})
        entry.add_update_listener.assert_called_once()
